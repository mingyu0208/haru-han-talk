"""전체 공개 피드와 스토리.  docs/03-api.md 8절

전체 공개(public)·게시됨만. 친구 공개는 친구여도 피드에 넣지 않는다.
스토리(최근 24시간)는 [전체]면 같은 규칙, [팔로우만]이면 수락된 팔로우 대상의 친구 공개까지.
차단 관계(어느 방향이든)의 사진은 app.authz.visible_photos 가 제외한다.
"""

import uuid
from datetime import UTC, date, datetime, timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Request, Response
from pydantic import AwareDatetime, BaseModel, Field
from sqlalchemy import and_, case, func, select, tuple_
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_db
from app.api.users import _owner, avatar_url
from app.authz import is_friend_of_owner, visible_photos
from app.core.cursor import decode_cursor, encode_cursor
from app.core.time import KST
from app.models import Photo, StoryView, User

router = APIRouter(prefix="/feed", tags=["feed"])


class Owner(BaseModel):
    handle: str
    display_name: str


class FeedItem(BaseModel):
    id: uuid.UUID
    label: str | None
    thumb_url: str  # 영상이면 첫 화면
    image_url: str  # 화면 가득 볼 때(영상이면 포스터)
    video_url: str | None
    duration_ms: int | None
    media_type: str


class FeedPost(BaseModel):
    """한 사람의 같은 날 기록 묶음(옆으로 넘겨 본다)."""

    owner: Owner
    taken_date: date
    photos: list[FeedItem]  # 올린 순서, 최대 MAX_PER_POST장
    count: int  # 이 묶음에서 볼 수 있는 전체 장수


class FeedPage(BaseModel):
    posts: list[FeedPost]
    next_cursor: str | None


MAX_PER_POST = 20


def _shown(viewer_id: uuid.UUID):
    return (
        Photo.status == "published",
        Photo.visibility == "public",
        visible_photos(viewer_id),
        User.deleted_at.is_(None),
    )


@router.get("/public", response_model=FeedPage)
def public_feed(
    request: Request,
    cursor: str | None = Query(default=None, max_length=200),
    limit: int = Query(default=20, ge=1, le=50),
    viewer: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """limit·cursor는 묶음(사람+날짜) 단위. 묶음의 순서는 그 안에서 가장 최근에 올린 사진 기준.

    묶음을 서버에서 만드는 이유: 사진 단위로 자르면 같은 날 사진이 두 페이지로 갈라진다.
    """
    newest = func.row_number().over(
        partition_by=(Photo.owner_id, Photo.taken_date),
        order_by=(Photo.created_at.desc(), Photo.id.desc()),
    )
    ranked = (
        select(Photo.id, Photo.owner_id, Photo.taken_date, Photo.created_at, newest.label("rn"))
        .join(User, User.id == Photo.owner_id)
        .where(*_shown(viewer.id))
        .subquery()
    )
    heads = select(ranked.c.created_at, ranked.c.id, ranked.c.owner_id, ranked.c.taken_date).where(
        ranked.c.rn == 1
    )
    if cursor:
        after = tuple_(*decode_cursor(cursor))
        heads = heads.where(tuple_(ranked.c.created_at, ranked.c.id) < after)
    rows = db.execute(
        heads.order_by(ranked.c.created_at.desc(), ranked.c.id.desc()).limit(limit + 1)
    ).all()
    page = rows[:limit]
    keys = [(r.owner_id, r.taken_date) for r in page]

    groups: dict[tuple, list[tuple[Photo, User]]] = {k: [] for k in keys}
    if keys:
        q = (
            select(Photo, User)
            .join(User, User.id == Photo.owner_id)
            .where(*_shown(viewer.id), tuple_(Photo.owner_id, Photo.taken_date).in_(keys))
            .order_by(Photo.created_at, Photo.id)
        )
        for p, u in db.execute(q).all():
            groups[(p.owner_id, p.taken_date)].append((p, u))

    storage = request.app.state.storage
    posts = []
    for k in keys:
        items = groups[k]
        if not items:  # 두 쿼리 사이에 지워진 경우
            continue
        u = items[0][1]
        posts.append(
            FeedPost(
                owner=Owner(handle=u.handle, display_name=u.display_name),
                taken_date=k[1],
                photos=[
                    FeedItem(
                        id=p.id,
                        label=p.label,
                        thumb_url=storage.presign(p.thumb_key),
                        image_url=storage.presign(p.storage_key),
                        video_url=storage.presign(p.video_key) if p.video_key else None,
                        duration_ms=p.duration_ms,
                        media_type=p.media_type,
                    )
                    for p, _ in items[:MAX_PER_POST]
                ],
                count=len(items),
            )
        )
    last = page[-1] if page else None
    return FeedPage(
        posts=posts,
        next_cursor=encode_cursor(last.created_at, last.id) if last and len(rows) > limit else None,
    )


# ---------- 스토리: 최근 24시간 동안 올린 사람들을 한 사람씩 넘겨 본다 ----------

STORY_HOURS = 24
MAX_PEOPLE = 50
MAX_PER_PERSON = 20  # 사람마다 가장 최근 것부터


class StoryItem(BaseModel):
    id: uuid.UUID
    date: date
    label: str | None
    media_type: str
    image_url: str
    video_url: str | None
    duration_ms: int | None
    published_at: datetime


class StoryPerson(BaseModel):
    handle: str
    display_name: str
    avatar_url: str | None
    seen: bool  # 보는 사람 자신의 표시용(올린 사람에게 안 보임)
    latest_at: datetime
    items: list[StoryItem]  # 오래된 → 최근


class StoriesOut(BaseModel):
    people: list[StoryPerson]


def _story_conds(viewer: User, scope: str, since: datetime):
    conds = [
        Photo.published_at >= since,
        Photo.owner_id != viewer.id,
        Photo.status == "published",
        visible_photos(viewer.id),
        User.deleted_at.is_(None),
    ]
    if scope == "all":
        conds.append(Photo.visibility == "public")
    else:
        conds.append(is_friend_of_owner(viewer.id, Photo.owner_id))
    return conds


@router.get("/stories", response_model=StoriesOut)
def stories(
    request: Request,
    scope: Literal["all", "following"] = "all",
    viewer: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    since = datetime.now(UTC) - timedelta(hours=STORY_HOURS)
    conds = _story_conds(viewer, scope, since)
    latest = func.max(Photo.published_at)
    seen = case((latest <= func.max(StoryView.seen_until), True), else_=False)
    owners = db.execute(
        select(Photo.owner_id, latest, seen)
        .join(User, User.id == Photo.owner_id)
        .outerjoin(
            StoryView,
            and_(StoryView.viewer_id == viewer.id, StoryView.owner_id == Photo.owner_id),
        )
        .where(*conds)
        .group_by(Photo.owner_id)
        .order_by(seen, latest.desc())  # 안 본 사람 먼저, 최근 올린 순
        .limit(MAX_PEOPLE)
    ).all()
    if not owners:
        return StoriesOut(people=[])
    ids = [o[0] for o in owners]
    rn = func.row_number().over(
        partition_by=Photo.owner_id, order_by=(Photo.published_at.desc(), Photo.id.desc())
    )
    ranked = (
        select(Photo.id, rn.label("rn"))
        .join(User, User.id == Photo.owner_id)
        .where(*conds, Photo.owner_id.in_(ids))
        .subquery()
    )
    photos = db.scalars(
        select(Photo)
        .join(ranked, ranked.c.id == Photo.id)
        .where(ranked.c.rn <= MAX_PER_PERSON)
        .order_by(Photo.published_at, Photo.id)
    ).all()
    users = {u.id: u for u in db.scalars(select(User).where(User.id.in_(ids)))}
    storage = request.app.state.storage
    by_owner: dict[uuid.UUID, list[StoryItem]] = {i: [] for i in ids}
    for p in photos:
        by_owner[p.owner_id].append(
            StoryItem(
                id=p.id,
                date=p.taken_date,
                label=p.label,
                media_type=p.media_type,
                image_url=storage.presign(p.storage_key),
                video_url=storage.presign(p.video_key) if p.video_key else None,
                duration_ms=p.duration_ms,
                published_at=p.published_at.astimezone(KST),
            )
        )
    return StoriesOut(
        people=[
            StoryPerson(
                handle=users[oid].handle,
                display_name=users[oid].display_name,
                avatar_url=avatar_url(request, users[oid]),
                seen=bool(was_seen),
                latest_at=last,
                items=by_owner[oid],
            )
            for oid, last, was_seen in owners
            if by_owner[oid]
        ]
    )


class SeenIn(BaseModel):
    handle: Annotated[str, Field(max_length=64)]
    until: AwareDatetime  # 본 마지막 기록의 published_at


@router.post("/stories/seen", status_code=204)
def story_seen(
    body: SeenIn,
    request: Request,
    viewer: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    owner = _owner(db, body.handle, viewer, request)  # 없거나 차단 관계면 404
    until = min(body.until, datetime.now(UTC))  # 미래 시각으로 미리 '봤음' 처리 못 하게
    stmt = insert(StoryView).values(viewer_id=viewer.id, owner_id=owner.id, seen_until=until)
    db.execute(
        stmt.on_conflict_do_update(
            index_elements=[StoryView.viewer_id, StoryView.owner_id],
            set_={"seen_until": func.greatest(StoryView.seen_until, stmt.excluded.seen_until)},
        )
    )
    db.commit()
    return Response(status_code=204)
