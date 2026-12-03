"""사용자: 검색·프로필·팔로우·차단(2·7절), 달력·날짜 상세·사진 목록(5절).

handle이 누구든 결과는 항상 "토큰의 사용자가 볼 수 있는 사진"(app.authz)만이다.
차단 관계(어느 방향이든)면 상대는 없는 사용자처럼 404로 보인다.
"""

import calendar as cal
import uuid
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, Response
from pydantic import BaseModel
from sqlalchemy import delete, exists, func, or_, select, tuple_
from sqlalchemy.dialects.postgresql import aggregate_order_by
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import enforce_rate_limit, get_current_user, get_db
from app.authz import blocked_between, visible_photos
from app.core.cursor import decode_cursor, encode_cursor
from app.core.errors import AppError
from app.models import Block, Category, Comment, Friendship, Like, Photo, PhotoCategory, User
from app.notify import notify

router = APIRouter(prefix="/users", tags=["users"])


class DayOut(BaseModel):
    date: date
    count: int
    cover_thumb_url: str


class CalendarOut(BaseModel):
    month: str
    days: list[DayOut]


class CategoryRef(BaseModel):
    id: uuid.UUID
    name: str


class DayPhoto(BaseModel):
    id: uuid.UUID
    label: str | None
    memo: str | None
    visibility: str
    # 숨김 버튼으로 '나만 보기'가 된 상태. 나만 보기 사진은 주인에게만 나오므로 남에게는 늘 False
    hidden: bool
    categories: list[CategoryRef]
    image_url: str  # 영상이면 첫 화면(포스터)
    thumb_url: str
    media_type: str
    video_url: str | None
    duration_ms: int | None
    like_count: int
    comment_count: int
    liked_by_me: bool


class DayDetailOut(BaseModel):
    date: date
    photos: list[DayPhoto]


HANDLE_LOOKUPS_PER_MINUTE = 60


def _limit_lookup(request: Request, viewer: User, handle: str) -> None:
    """남의 handle 조회는 200/404 차이로 계정 존재를 알 수 있으므로 모든 경로에 횟수 제한."""
    if handle != viewer.handle:
        enforce_rate_limit(request, [(f"lookup:{viewer.id}", HANDLE_LOOKUPS_PER_MINUTE, 60)])


def _owner(db: Session, handle: str, viewer: User, request: Request) -> User:
    """handle의 사용자. 없거나 탈퇴했거나 차단 관계면 모두 같은 404."""
    _limit_lookup(request, viewer, handle)
    q = select(User).where(User.handle == handle, User.deleted_at.is_(None))
    u = db.scalar(q.where(or_(User.id == viewer.id, ~blocked_between(viewer.id, User.id))))
    if u is None:
        raise AppError(404, "USER_NOT_FOUND", "사용자를 찾을 수 없습니다.")
    return u


# ---------- 검색·프로필 ----------


class RelationOut(BaseModel):
    i_follow: str
    follows_me: str


class CountsOut(BaseModel):
    posts: int  # 보는 사람이 볼 수 있는 기록 수
    followers: int
    following: int


class ProfileOut(BaseModel):
    handle: str
    display_name: str
    bio: str
    is_private: bool
    avatar_url: str | None
    # 기록(사진 격자·달력)을 볼 수 있는가: 본인, 공개 계정, 또는 비공개 계정의 친구
    can_view_posts: bool
    relation: RelationOut
    counts: CountsOut


def _status(db: Session, follower: uuid.UUID, followee: uuid.UUID) -> str:
    st = db.scalar(
        select(Friendship.status).where(
            Friendship.follower_id == follower, Friendship.followee_id == followee
        )
    )
    return st or "none"


def avatar_url(request: Request, u: User) -> str | None:
    return request.app.state.storage.presign(u.avatar_key) if u.avatar_key else None


def _profile(request: Request, db: Session, viewer: User, u: User) -> ProfileOut:
    def count(col) -> int:
        return db.scalar(select(func.count()).where(col == u.id, Friendship.status == "accepted"))

    i_follow = _status(db, viewer.id, u.id)
    posts = db.scalar(select(func.count()).select_from(Photo).where(*_shown(viewer, u)))
    return ProfileOut(
        handle=u.handle,
        display_name=u.display_name,
        bio=u.bio,
        is_private=u.is_private,
        avatar_url=avatar_url(request, u),
        can_view_posts=viewer.id == u.id or not u.is_private or i_follow == "accepted",
        relation=RelationOut(i_follow=i_follow, follows_me=_status(db, u.id, viewer.id)),
        counts=CountsOut(
            posts=posts,
            followers=count(Friendship.followee_id),
            following=count(Friendship.follower_id),
        ),
    )


# /search 는 /{handle} 보다 먼저 등록해야 한다(경로 충돌 방지).
@router.get("/search", response_model=ProfileOut)
def search_user(
    request: Request,
    handle: Annotated[str, Query(min_length=1, max_length=64)],
    viewer: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    # 정확히 일치만(부분 검색·와일드카드 없음) + 분당 30회: 회원 목록 수집 방지
    enforce_rate_limit(request, [(f"search:{viewer.id}", 30, 60)])
    return _profile(request, db, viewer, _owner(db, handle.strip().lower(), viewer, request))


@router.get("/{handle}", response_model=ProfileOut)
def get_profile(
    handle: str,
    request: Request,
    viewer: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return _profile(request, db, viewer, _owner(db, handle, viewer, request))


# ---------- 팔로우 ----------


class FollowOut(BaseModel):
    status: str


@router.post("/{handle}/follow", status_code=201, response_model=FollowOut)
def follow(
    handle: str,
    request: Request,
    viewer: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    target = _owner(db, handle, viewer, request)
    if target.id == viewer.id:
        raise AppError(400, "CANNOT_FOLLOW_SELF", "자기 자신은 팔로우할 수 없습니다.")
    enforce_rate_limit(request, [(f"follow:{viewer.id}", 30, 3600)])
    existing = db.scalar(
        select(Friendship).where(
            Friendship.follower_id == viewer.id, Friendship.followee_id == target.id
        )
    )
    if existing is not None:  # 멱등: 이미 요청했거나 친구면 그 상태를 돌려준다
        return FollowOut(status=existing.status)
    db.add(Friendship(follower_id=viewer.id, followee_id=target.id, status="pending"))
    notify(db, target.id, viewer.id, "follow_request")
    try:
        db.commit()
    except IntegrityError:  # 동시 요청
        db.rollback()
    return FollowOut(status=_status(db, viewer.id, target.id))


@router.delete("/{handle}/follow", status_code=204)
def unfollow(
    handle: str,
    request: Request,
    viewer: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    target = _owner(db, handle, viewer, request)
    db.execute(
        delete(Friendship).where(
            Friendship.follower_id == viewer.id, Friendship.followee_id == target.id
        )
    )
    db.commit()
    return Response(status_code=204)


# ---------- 차단 ----------


def _quiet_target(db: Session, handle: str, viewer: User, request: Request) -> uuid.UUID | None:
    """차단·해제용 대상 id. 없는 사용자여도 오류를 내지 않는다.

    응답(204)이 상대의 존재 여부와 관계없이 같아야, 차단당한 사람이 차단/해제를 시도해
    상대 계정이 있는지 확인하는 통로가 생기지 않는다.
    """
    _limit_lookup(request, viewer, handle)
    target = db.scalar(select(User.id).where(User.handle == handle, User.deleted_at.is_(None)))
    if target == viewer.id:
        raise AppError(400, "CANNOT_BLOCK_SELF", "자기 자신은 차단할 수 없습니다.")
    return target


@router.post("/{handle}/block", status_code=204)
def block(
    handle: str,
    request: Request,
    viewer: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    target = _quiet_target(db, handle, viewer, request)
    # 없는 사용자, 또는 이미 나를 차단한 사용자면 아무것도 기록하지 않는다.
    # (기록하면 내 차단 목록에 상대가 나타나 존재를 확인하는 통로가 된다)
    if target is None or db.get(Block, (target, viewer.id)) is not None:
        return Response(status_code=204)
    # 양방향 팔로우·요청을 모두 끊고 차단 기록(한 트랜잭션)
    db.execute(
        delete(Friendship).where(
            or_(
                (Friendship.follower_id == viewer.id) & (Friendship.followee_id == target),
                (Friendship.follower_id == target) & (Friendship.followee_id == viewer.id),
            )
        )
    )
    if db.get(Block, (viewer.id, target)) is None:
        db.add(Block(blocker_id=viewer.id, blocked_id=target))
    try:
        db.commit()
    except IntegrityError:  # 동시 요청으로 이미 차단됨
        db.rollback()
    return Response(status_code=204)


@router.delete("/{handle}/block", status_code=204)
def unblock(
    handle: str,
    request: Request,
    viewer: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    target = _quiet_target(db, handle, viewer, request)
    if target is not None:
        # 내가 건 차단만 지운다(차단당한 쪽은 풀 수 없음)
        db.execute(delete(Block).where(Block.blocker_id == viewer.id, Block.blocked_id == target))
        db.commit()
    return Response(status_code=204)


# ---------- 사진 목록 탭 (커서 페이지네이션) ----------


class ListPhoto(BaseModel):
    id: uuid.UUID
    taken_date: date
    label: str | None
    thumb_url: str
    media_type: str


class PhotoPage(BaseModel):
    photos: list[ListPhoto]
    next_cursor: str | None


@router.get("/{handle}/photos", response_model=PhotoPage)
def photo_list(
    handle: str,
    request: Request,
    cursor: str | None = Query(default=None, max_length=200),
    limit: int = Query(default=20, ge=1, le=50),
    viewer: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    owner = _owner(db, handle, viewer, request)
    q = select(Photo).where(*_shown(viewer, owner))
    if cursor:
        ts, pid = decode_cursor(cursor)
        q = q.where(tuple_(Photo.created_at, Photo.id) < tuple_(ts, pid))
    rows = list(db.scalars(q.order_by(Photo.created_at.desc(), Photo.id.desc()).limit(limit + 1)))
    page, more = rows[:limit], len(rows) > limit
    storage = request.app.state.storage
    return PhotoPage(
        photos=[
            ListPhoto(
                id=p.id,
                taken_date=p.taken_date,
                label=p.label,
                thumb_url=storage.presign(p.thumb_key),
                media_type=p.media_type,
            )
            for p in page
        ],
        next_cursor=encode_cursor(page[-1].created_at, page[-1].id) if more else None,
    )


def _shown(viewer: User, owner: User):
    """달력·상세에 나오는 사진: 게시됨 + viewer가 볼 수 있음 + 해당 사용자 것."""
    return (Photo.owner_id == owner.id, Photo.status == "published", visible_photos(viewer.id))


@router.get("/{handle}/calendar", response_model=CalendarOut)
def month_calendar(
    handle: str,
    request: Request,
    month: Annotated[str, Query(pattern=r"^\d{4}-(0[1-9]|1[0-2])$")],
    category_id: uuid.UUID | None = None,
    viewer: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    owner = _owner(db, handle, viewer, request)
    y, m = map(int, month.split("-"))
    first, last = date(y, m, 1), date(y, m, cal.monthrange(y, m)[1])
    cover = func.array_agg(aggregate_order_by(Photo.thumb_key, Photo.created_at.desc()))[1]
    q = (
        select(Photo.taken_date, func.count(), cover)
        .where(*_shown(viewer, owner), Photo.taken_date.between(first, last))
        .group_by(Photo.taken_date)
        .order_by(Photo.taken_date)
    )
    if category_id is not None:
        q = q.where(
            exists().where(
                PhotoCategory.photo_id == Photo.id, PhotoCategory.category_id == category_id
            )
        )
    storage = request.app.state.storage
    days = [
        DayOut(date=d, count=n, cover_thumb_url=storage.presign(key)) for d, n, key in db.execute(q)
    ]
    return CalendarOut(month=month, days=days)


# ---------- 월말 모아보기 ----------

RECAP_LIMIT = 200  # 한 달 기준 넉넉한 상한


class RecapItem(BaseModel):
    id: uuid.UUID
    date: date
    label: str | None
    media_type: str
    image_url: str
    video_url: str | None
    duration_ms: int | None


class RecapOut(BaseModel):
    month: str
    days: int  # 기록한 날 수
    items: list[RecapItem]


@router.get("/{handle}/recap", response_model=RecapOut)
def month_recap(
    handle: str,
    request: Request,
    month: Annotated[str, Query(pattern=r"^\d{4}-(0[1-9]|1[0-2])$")],
    viewer: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """한 달 기록을 촬영일 → 올린 순서로. 보이는 범위는 달력과 같다."""
    owner = _owner(db, handle, viewer, request)
    y, m = map(int, month.split("-"))
    first, last = date(y, m, 1), date(y, m, cal.monthrange(y, m)[1])
    photos = db.scalars(
        select(Photo)
        .where(*_shown(viewer, owner), Photo.taken_date.between(first, last))
        .order_by(Photo.taken_date, Photo.created_at, Photo.id)
        .limit(RECAP_LIMIT)
    ).all()
    storage = request.app.state.storage
    items = [
        RecapItem(
            id=p.id,
            date=p.taken_date,
            label=p.label,
            media_type=p.media_type,
            image_url=storage.presign(p.storage_key),
            video_url=storage.presign(p.video_key) if p.video_key else None,
            duration_ms=p.duration_ms,
        )
        for p in photos
    ]
    return RecapOut(month=month, days=len({i.date for i in items}), items=items)


@router.get("/{handle}/days/{day}", response_model=DayDetailOut)
def day_detail(
    handle: str,
    day: date,
    request: Request,
    viewer: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    owner = _owner(db, handle, viewer, request)
    photos = list(
        db.scalars(
            select(Photo)
            .where(*_shown(viewer, owner), Photo.taken_date == day)
            .order_by(Photo.created_at)
        )
    )
    cats: dict[uuid.UUID, list[CategoryRef]] = {p.id: [] for p in photos}
    if photos:
        rows = db.execute(
            select(PhotoCategory.photo_id, Category.id, Category.name)
            .join(Category, Category.id == PhotoCategory.category_id)
            .where(PhotoCategory.photo_id.in_(cats))
            .order_by(Category.is_system, Category.created_at, Category.name)
        )
        for pid, cid, name in rows:
            cats[pid].append(CategoryRef(id=cid, name=name))
    ids = list(cats)
    likes = dict(
        db.execute(
            select(Like.photo_id, func.count())
            .where(Like.photo_id.in_(ids))
            .group_by(Like.photo_id)
        ).all()
    )
    comments = dict(
        db.execute(
            select(Comment.photo_id, func.count())
            .where(Comment.photo_id.in_(ids), Comment.deleted_at.is_(None))
            .group_by(Comment.photo_id)
        ).all()
    )
    mine = set(
        db.scalars(select(Like.photo_id).where(Like.photo_id.in_(ids), Like.user_id == viewer.id))
    )
    storage = request.app.state.storage
    return DayDetailOut(
        date=day,
        photos=[
            DayPhoto(
                id=p.id,
                label=p.label,
                memo=p.memo,
                visibility=p.visibility,
                hidden=p.visibility_before_hide is not None,
                categories=cats[p.id],
                image_url=storage.presign(p.storage_key),
                thumb_url=storage.presign(p.thumb_key),
                media_type=p.media_type,
                video_url=storage.presign(p.video_key) if p.video_key else None,
                duration_ms=p.duration_ms,
                like_count=likes.get(p.id, 0),
                comment_count=comments.get(p.id, 0),
                liked_by_me=p.id in mine,
            )
            for p in photos
        ],
    )
