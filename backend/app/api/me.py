"""내 정보·받은 팔로우 요청·친구 목록·팔로워·차단 목록.  docs/03-api.md 2·7절"""

import base64
import logging
import unicodedata
import uuid
from datetime import UTC, date, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, File, Query, Request, Response, UploadFile
from pydantic import BaseModel, Field, StrictBool, field_validator
from sqlalchemy import delete, func, or_, select, tuple_, update
from sqlalchemy.orm import Session

from app.api.deps import enforce_rate_limit, get_current_user, get_db
from app.api.photos import process_uploads
from app.auth.passwords import verify_password
from app.authz import blocked_between, visible_photos
from app.core.errors import AppError
from app.models import Block, ChatMessage, Friendship, Notification, Photo, User
from app.notify import notify

log = logging.getLogger(__name__)
router = APIRouter(prefix="/me", tags=["me"])

LIST_LIMIT = 500  # shortcut: 목록은 최대 500명까지 한 번에, 친구가 많아지면 커서 페이지네이션


class MeOut(BaseModel):
    id: uuid.UUID
    handle: str
    display_name: str
    bio: str
    is_private: bool
    avatar_url: str | None


class MeIn(BaseModel):
    """보낸 값만 바꾼다."""

    display_name: str | None = None
    bio: str | None = Field(default=None, max_length=300)  # 최종 길이(150)는 정리 후 검사
    is_private: StrictBool | None = None  # "yes" 같은 값을 참으로 바꿔 받지 않음

    @field_validator("display_name")
    @classmethod
    def _clean(cls, v: str | None) -> str | None:
        if v is None:
            raise ValueError("이름은 비울 수 없음")
        v = unicodedata.normalize("NFC", v).strip()
        if not 1 <= len(v) <= 20 or any(unicodedata.category(c).startswith("C") for c in v):
            raise ValueError("1~20자, 제어문자 금지")
        return v

    @field_validator("bio")
    @classmethod
    def _bio(cls, v: str | None) -> str | None:
        if v is None:
            raise ValueError("소개는 빈 문자열로 지운다")
        v = unicodedata.normalize("NFC", v).strip().replace("\r\n", "\n")
        # 줄바꿈만 허용(최대 4줄), 그 밖의 제어문자·보이지 않는 서식 문자 금지
        bad = any(c != "\n" and unicodedata.category(c).startswith("C") for c in v)
        if len(v) > 150 or bad or v.count("\n") > 4:
            raise ValueError("150자, 4줄까지, 제어문자 금지")
        return v

    @field_validator("is_private")
    @classmethod
    def _priv(cls, v: bool | None) -> bool:
        if v is None:
            raise ValueError("null 불가")
        return v


class UserRef(BaseModel):
    handle: str
    display_name: str
    avatar_url: str | None


class UserList(BaseModel):
    users: list[UserRef]


class RequestOut(BaseModel):
    id: uuid.UUID
    handle: str
    display_name: str
    avatar_url: str | None
    created_at: datetime


class RequestList(BaseModel):
    requests: list[RequestOut]


def _avatar(request: Request, key: str | None) -> str | None:
    return request.app.state.storage.presign(key) if key else None


def _ref(request: Request, handle: str, name: str, avatar_key: str | None) -> UserRef:
    return UserRef(handle=handle, display_name=name, avatar_url=_avatar(request, avatar_key))


def _me_out(request: Request, u: User) -> MeOut:
    return MeOut(
        id=u.id,
        handle=u.handle,
        display_name=u.display_name,
        bio=u.bio,
        is_private=u.is_private,
        avatar_url=_avatar(request, u.avatar_key),
    )


@router.get("", response_model=MeOut)
def get_me(request: Request, me: User = Depends(get_current_user)):
    return _me_out(request, me)


class WithdrawIn(BaseModel):
    password: Annotated[str, Field(max_length=256)]  # 본인 확인


@router.delete("", status_code=204)
def withdraw(
    body: WithdrawIn,
    request: Request,
    me: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """회원 탈퇴: 사진·영상·프로필 사진 파일을 지우고 사용자 행을 지운다.

    사진·좋아요·댓글·알림·팔로우·차단·방·토큰, 없앤 기능이 남긴 기록(메시지 등)은
    DB의 ON DELETE CASCADE로 함께 지워진다. 아이디는 다시 쓸 수 있게 된다.
    """
    enforce_rate_limit(request, [(f"withdraw:{me.id}", 5, 3600)])
    if not verify_password(me.password_hash, body.password):
        raise AppError(401, "WITHDRAW_CONFIRM_FAILED", "본인 확인에 실패했어요.")

    keys = [me.avatar_key] if me.avatar_key else []
    for p in db.execute(
        select(Photo.storage_key, Photo.thumb_key, Photo.video_key).where(Photo.owner_id == me.id)
    ):
        keys += [k for k in p if k]
    # 없앤 메신저에 남은 사진: 내가 보낸 것도 받은 것도(대화가 통째로 사라지므로)
    for p in db.execute(
        select(ChatMessage.photo_key, ChatMessage.thumb_key).where(
            or_(ChatMessage.sender_id == me.id, ChatMessage.recipient_id == me.id)
        )
    ):
        keys += [k for k in p if k]
    db.delete(me)
    db.commit()
    storage = request.app.state.storage
    for key in keys:  # 개인정보: 파일까지 지운다. 실패해도 계정 삭제는 끝난 상태
        try:
            storage.delete(key)
        except Exception:
            log.exception("탈퇴 회원 파일 정리 실패 key=%s", key)
    return Response(status_code=204)


@router.patch("", response_model=MeOut)
def update_me(
    body: MeIn,
    request: Request,
    me: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(me, k, v)
    db.add(me)
    db.commit()
    return _me_out(request, me)


AVATAR_PER_HOUR = 20


@router.put("/avatar", response_model=MeOut)
def set_avatar(
    request: Request,
    file: Annotated[UploadFile, File()],
    me: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """프로필 사진. 사진 업로드와 같은 검사·재인코딩(메타데이터·GPS 제거)을 거친다.

    작은 쪽(썸네일)만 저장한다.
    """
    enforce_rate_limit(request, [(f"avatar:{me.id}", AVATAR_PER_HOUR, 3600)])
    processed = process_uploads([file])[0]
    storage = request.app.state.storage
    key = uuid.uuid4().hex
    storage.put(key, processed.thumb, "image/jpeg")
    old = me.avatar_key
    me.avatar_key = key
    try:
        db.commit()
    except Exception:
        storage.delete(key)
        raise
    if old:
        storage.delete(old)  # 예전 사진 파일은 바로 지운다
    return _me_out(request, me)


@router.delete("/avatar", response_model=MeOut)
def remove_avatar(
    request: Request, me: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    old = me.avatar_key
    me.avatar_key = None
    db.commit()
    if old:
        request.app.state.storage.delete(old)
    return _me_out(request, me)


@router.get("/follow-requests", response_model=RequestList)
def follow_requests(
    request: Request, me: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    rows = db.execute(
        select(
            Friendship.id, User.handle, User.display_name, User.avatar_key, Friendship.created_at
        )
        .join(User, User.id == Friendship.follower_id)
        .where(
            Friendship.followee_id == me.id,
            Friendship.status == "pending",
            User.deleted_at.is_(None),
        )
        .order_by(Friendship.created_at.desc())
        .limit(LIST_LIMIT)
    )
    return RequestList(
        requests=[
            RequestOut(id=i, handle=h, display_name=d, avatar_url=_avatar(request, a), created_at=c)
            for i, h, d, a, c in rows
        ]
    )


def _my_request(db: Session, me: User, request_id: uuid.UUID) -> Friendship:
    """나에게 온 대기 중 요청만. 남의 요청·없는 요청은 같은 404."""
    f = db.scalar(
        select(Friendship)
        .where(
            Friendship.id == request_id,
            Friendship.followee_id == me.id,
            Friendship.status == "pending",
        )
        .with_for_update()
    )
    if f is None:
        raise AppError(404, "REQUEST_NOT_FOUND", "요청을 찾을 수 없습니다.")
    return f


@router.post("/follow-requests/{request_id}/accept", response_model=UserRef)
def accept(
    request_id: uuid.UUID,
    request: Request,
    me: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    f = _my_request(db, me, request_id)
    f.status = "accepted"
    f.accepted_at = datetime.now(UTC)
    notify(db, f.follower_id, me.id, "follow_accepted")
    follower = db.get(User, f.follower_id)
    db.commit()
    return _ref(request, follower.handle, follower.display_name, follower.avatar_key)


@router.post("/follow-requests/{request_id}/reject", status_code=204)
def reject(
    request_id: uuid.UUID, me: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    db.delete(_my_request(db, me, request_id))
    db.commit()
    return Response(status_code=204)


class Latest(BaseModel):
    date: date
    at: datetime
    thumb_url: str


class FollowingRef(UserRef):
    latest: Latest | None  # 내가 볼 수 있는 것 중 가장 최근에 올린 기록


class FollowingList(BaseModel):
    users: list[FollowingRef]


@router.get("/following", response_model=FollowingList)
def following(
    request: Request, me: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    """팔로우하는 친구. 최근에 기록을 올린 사람부터, 기록이 없으면 아이디 순으로 뒤에."""
    at = func.coalesce(Photo.published_at, Photo.created_at).label("at")
    latest = (
        select(Photo.owner_id, Photo.taken_date, Photo.thumb_key, at)
        .distinct(Photo.owner_id)
        .where(
            Photo.owner_id.in_(
                select(Friendship.followee_id).where(
                    Friendship.follower_id == me.id, Friendship.status == "accepted"
                )
            ),
            Photo.status == "published",
            visible_photos(me.id),
        )
        .order_by(Photo.owner_id, at.desc(), Photo.id.desc())
        .subquery()
    )
    c = latest.c
    rows = db.execute(
        select(User.handle, User.display_name, User.avatar_key, c.taken_date, c.at, c.thumb_key)
        .join(Friendship, Friendship.followee_id == User.id)
        .outerjoin(latest, c.owner_id == User.id)
        .where(
            Friendship.follower_id == me.id,
            Friendship.status == "accepted",
            User.deleted_at.is_(None),
        )
        .order_by(c.at.desc().nulls_last(), User.handle)
        .limit(LIST_LIMIT)
    )
    presign = request.app.state.storage.presign
    return FollowingList(
        users=[
            FollowingRef(
                handle=h,
                display_name=n,
                avatar_url=_avatar(request, a),
                latest=Latest(date=d, at=t, thumb_url=presign(k)) if k else None,
            )
            for h, n, a, d, t, k in rows
        ]
    )


@router.get("/followers", response_model=UserList)
def followers(
    request: Request, me: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    rows = db.execute(
        select(User.handle, User.display_name, User.avatar_key)
        .join(Friendship, Friendship.follower_id == User.id)
        .where(
            Friendship.followee_id == me.id,
            Friendship.status == "accepted",
            User.deleted_at.is_(None),
        )
        .order_by(User.handle)
        .limit(LIST_LIMIT)
    )
    return UserList(users=[_ref(request, *r) for r in rows])


@router.delete("/followers/{handle}", status_code=204)
def remove_follower(
    handle: str, me: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    target = db.scalar(select(User.id).where(User.handle == handle))
    if target is not None:
        db.execute(
            delete(Friendship).where(
                Friendship.follower_id == target, Friendship.followee_id == me.id
            )
        )
        db.commit()
    return Response(status_code=204)


@router.get("/blocks", response_model=UserList)
def blocks(request: Request, me: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.execute(
        select(User.handle, User.display_name, User.avatar_key)
        .join(Block, Block.blocked_id == User.id)
        .where(Block.blocker_id == me.id, User.deleted_at.is_(None))
        .order_by(User.handle)
        .limit(LIST_LIMIT)
    )
    return UserList(users=[_ref(request, *r) for r in rows])


# ---------- 알림 ----------


class NotificationOut(BaseModel):
    id: uuid.UUID
    type: str
    actor: UserRef
    photo_id: uuid.UUID | None
    comment_id: uuid.UUID | None
    read: bool
    created_at: datetime


class NotificationPage(BaseModel):
    notifications: list[NotificationOut]
    next_cursor: str | None


class ReadIn(BaseModel):
    ids: list[uuid.UUID] | None = Field(default=None, max_length=200)


def _visible_notifications(me: User):
    """내 알림 중: 차단 관계가 된 사람의 것, 삭제된 사진에 대한 것은 숨긴다."""
    return (
        Notification.recipient_id == me.id,
        ~blocked_between(me.id, Notification.actor_id),
        (Notification.photo_id.is_(None))
        | select(Photo.id)
        .where(Photo.id == Notification.photo_id, Photo.deleted_at.is_(None))
        .exists(),
    )


@router.get("/notifications", response_model=NotificationPage)
def notifications(
    request: Request,
    cursor: str | None = Query(default=None, max_length=200),
    limit: int = Query(default=20, ge=1, le=50),
    me: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = (
        select(Notification, User)
        .join(User, User.id == Notification.actor_id)
        .where(*_visible_notifications(me), User.deleted_at.is_(None))
    )
    if cursor:
        try:
            ts, nid = base64.urlsafe_b64decode(cursor.encode()).decode().split("|")
            q = q.where(
                tuple_(Notification.created_at, Notification.id)
                < tuple_(datetime.fromisoformat(ts), uuid.UUID(nid))
            )
        except Exception:
            raise AppError(400, "INVALID_CURSOR", "잘못된 페이지 정보입니다.") from None
    rows = db.execute(
        q.order_by(Notification.created_at.desc(), Notification.id.desc()).limit(limit + 1)
    ).all()
    page = rows[:limit]
    nxt = None
    if len(rows) > limit:
        last = page[-1][0]
        nxt = base64.urlsafe_b64encode(f"{last.created_at.isoformat()}|{last.id}".encode()).decode()
    return NotificationPage(
        notifications=[
            NotificationOut(
                id=n.id,
                type=n.type,
                actor=_ref(request, u.handle, u.display_name, u.avatar_key),
                photo_id=n.photo_id,
                comment_id=n.comment_id,
                read=n.read_at is not None,
                created_at=n.created_at,
            )
            for n, u in page
        ],
        next_cursor=nxt,
    )


@router.get("/notifications/unread-count")
def unread_count(me: User = Depends(get_current_user), db: Session = Depends(get_db)):
    n = db.scalar(
        select(func.count())
        .select_from(Notification)
        .where(*_visible_notifications(me), Notification.read_at.is_(None))
    )
    return {"count": n}


@router.post("/notifications/read")
def mark_read(body: ReadIn, me: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """ids가 없으면 전부. 남의 알림 id를 섞어도 recipient 조건으로 내 것만 바뀐다."""
    q = update(Notification).where(
        Notification.recipient_id == me.id, Notification.read_at.is_(None)
    )
    if body.ids is not None:
        q = q.where(Notification.id.in_(body.ids))
    n = db.execute(q.values(read_at=datetime.now(UTC))).rowcount
    db.commit()
    return {"updated": n}
