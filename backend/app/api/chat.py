"""친구 메신저(1:1, 글·사진). 설계: docs/superpowers/specs/2026-12-04-nav-messenger-design.md 2단계

- 보내기는 서로 팔로우(양쪽 수락)이고 차단이 없을 때만(authz.chat_allowed). 아니면 403
- 차단 관계면 대화가 있는지도 알리지 않는다(404)
- 맞팔이 풀려도 예전 대화는 읽을 수 있다(can_send=false)
- 새 메시지는 화면이 3초마다 after=마지막 id 로 확인(실시간 연결 없음, 사용자 결정 A)
"""

import uuid
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, File, Query, Request, Response, UploadFile
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import and_, case, func, not_, or_, select, tuple_, update
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.orm import Session

from app.api.deps import enforce_rate_limit, get_current_user, get_db
from app.api.photos import process_uploads
from app.authz import blocked_between, chat_allowed, mutual_friend_ids
from app.core.errors import AppError
from app.models import ChatMessage, User

router = APIRouter(prefix="/chats", tags=["chats"])

PAGE = 50
SEND_PER_MIN = 30


class LastMessage(BaseModel):
    body: str | None
    has_photo: bool
    at: datetime
    mine: bool


class ChatSummary(BaseModel):
    handle: str
    display_name: str
    avatar_url: str | None
    last: LastMessage | None
    unread: int
    can_send: bool


class ChatList(BaseModel):
    chats: list[ChatSummary]


class MessageOut(BaseModel):
    id: uuid.UUID
    mine: bool
    body: str | None
    image_url: str | None
    thumb_url: str | None
    at: datetime
    read: bool


class MessagePage(BaseModel):
    messages: list[MessageOut]
    can_send: bool


class SendIn(BaseModel):
    body: str = Field(max_length=1000)

    @field_validator("body")
    @classmethod
    def _strip(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("빈 메시지는 보낼 수 없어요")
        return v


def _not_found() -> AppError:
    return AppError(404, "USER_NOT_FOUND", "찾을 수 없는 사용자예요.")


def _partner(db: Session, me: User, handle: str) -> User:
    """대화 상대. 없거나 나 자신이거나 차단 관계면 404."""
    other = db.scalar(select(User).where(User.handle == handle))
    if not other or other.id == me.id or db.scalar(select(blocked_between(me.id, other.id))):
        raise _not_found()
    return other


def _can_send(db: Session, me: User, other: User) -> bool:
    return bool(db.scalar(select(chat_allowed(me.id, other.id))))


def _pair(a: uuid.UUID, b: uuid.UUID):
    return or_(
        and_(ChatMessage.sender_id == a, ChatMessage.recipient_id == b),
        and_(ChatMessage.sender_id == b, ChatMessage.recipient_id == a),
    )


def _out(request: Request, me: User, m: ChatMessage) -> MessageOut:
    storage = request.app.state.storage
    return MessageOut(
        id=m.id,
        mine=m.sender_id == me.id,
        body=m.body,
        image_url=storage.presign(m.photo_key) if m.photo_key else None,
        thumb_url=storage.presign(m.thumb_key) if m.thumb_key else None,
        at=m.created_at,
        read=m.read_at is not None,
    )


@router.get("", response_model=ChatList)
def list_chats(
    request: Request, me: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    """대화한 사람(최근 순) + 아직 대화 안 한 맞팔 친구(이름 순). 차단 관계는 빠진다."""
    partner = case(
        (ChatMessage.sender_id == me.id, ChatMessage.recipient_id), else_=ChatMessage.sender_id
    )
    mine = or_(ChatMessage.sender_id == me.id, ChatMessage.recipient_id == me.id)
    lasts = db.execute(
        select(ChatMessage, partner.label("partner"))
        .where(mine)
        .order_by(partner, ChatMessage.created_at.desc(), ChatMessage.id.desc())
        .ext(distinct_on(partner))
    ).all()
    last_by = {p: m for m, p in lasts}
    unread = dict(
        db.execute(
            select(ChatMessage.sender_id, func.count())
            .where(ChatMessage.recipient_id == me.id, ChatMessage.read_at.is_(None))
            .group_by(ChatMessage.sender_id)
        ).all()
    )
    mutual = set(db.scalars(mutual_friend_ids(me.id)))
    ids = set(last_by) | mutual
    users = (
        db.scalars(
            select(User).where(User.id.in_(ids), not_(blocked_between(me.id, User.id)))
        ).all()
        if ids
        else []
    )
    storage = request.app.state.storage
    out = []
    for u in users:
        m = last_by.get(u.id)
        out.append(
            ChatSummary(
                handle=u.handle,
                display_name=u.display_name,
                avatar_url=storage.presign(u.avatar_key) if u.avatar_key else None,
                last=LastMessage(
                    body=m.body,
                    has_photo=m.photo_key is not None,
                    at=m.created_at,
                    mine=m.sender_id == me.id,
                )
                if m
                else None,
                unread=unread.get(u.id, 0),
                can_send=u.id in mutual,
            )
        )
    talked = sorted((c for c in out if c.last), key=lambda c: c.last.at, reverse=True)
    rest = sorted((c for c in out if not c.last), key=lambda c: c.display_name)
    return ChatList(chats=talked + rest)


@router.get("/unread-count")
def unread_count(me: User = Depends(get_current_user), db: Session = Depends(get_db)):
    n = db.scalar(
        select(func.count())
        .select_from(ChatMessage)
        .where(
            ChatMessage.recipient_id == me.id,
            ChatMessage.read_at.is_(None),
            not_(blocked_between(me.id, ChatMessage.sender_id)),
        )
    )
    return {"count": n or 0}


def _anchor(db: Session, me: User, other: User, msg_id: uuid.UUID):
    """before/after 기준 메시지(이 대화 안의 것만)."""
    row = db.execute(
        select(ChatMessage.created_at, ChatMessage.id).where(
            ChatMessage.id == msg_id, _pair(me.id, other.id)
        )
    ).one_or_none()
    if row is None:
        raise AppError(422, "INVALID_CURSOR", "잘못된 위치예요.")
    return tuple(row)


@router.get("/{handle}/messages", response_model=MessagePage)
def messages(
    request: Request,
    handle: str,
    before: Annotated[uuid.UUID | None, Query()] = None,
    after: Annotated[uuid.UUID | None, Query()] = None,
    me: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """오래된 것부터. 기본은 최근 50개, before는 그 앞 50개, after는 그 뒤 새 메시지(최대 50)."""
    other = _partner(db, me, handle)
    key = tuple_(ChatMessage.created_at, ChatMessage.id)
    q = select(ChatMessage).where(_pair(me.id, other.id))
    if after is not None:
        rows = db.scalars(
            q.where(key > _anchor(db, me, other, after))
            .order_by(ChatMessage.created_at, ChatMessage.id)
            .limit(PAGE)
        ).all()
    else:
        if before is not None:
            q = q.where(key < _anchor(db, me, other, before))
        rows = list(
            reversed(
                db.scalars(
                    q.order_by(ChatMessage.created_at.desc(), ChatMessage.id.desc()).limit(PAGE)
                ).all()
            )
        )
    return MessagePage(
        messages=[_out(request, me, m) for m in rows], can_send=_can_send(db, me, other)
    )


def _check_send(request: Request, db: Session, me: User, handle: str) -> User:
    other = _partner(db, me, handle)
    if not _can_send(db, me, other):
        raise AppError(403, "CHAT_NOT_ALLOWED", "서로 팔로우해야 메시지를 보낼 수 있어요.")
    enforce_rate_limit(request, [(f"chat:{me.id}", SEND_PER_MIN, 60)])
    return other


@router.post("/{handle}/messages", status_code=201, response_model=MessageOut)
def send(
    request: Request,
    handle: str,
    body: SendIn,
    me: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    other = _check_send(request, db, me, handle)
    m = ChatMessage(
        sender_id=me.id, recipient_id=other.id, body=body.body, created_at=datetime.now(UTC)
    )
    db.add(m)
    db.commit()
    return _out(request, me, m)


@router.post("/{handle}/photo", status_code=201, response_model=MessageOut)
def send_photo(
    request: Request,
    handle: str,
    file: Annotated[UploadFile, File()],
    me: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """사진: 사진 기록과 같은 검사·재인코딩(EXIF·GPS 제거). 파일 이름은 무작위."""
    other = _check_send(request, db, me, handle)
    processed = process_uploads([file])[0]
    storage = request.app.state.storage
    photo_key, thumb_key = f"chat/{uuid.uuid4().hex}", f"chat/{uuid.uuid4().hex}"
    storage.put(photo_key, processed.image, "image/jpeg")
    storage.put(thumb_key, processed.thumb, "image/jpeg")
    m = ChatMessage(
        sender_id=me.id,
        recipient_id=other.id,
        photo_key=photo_key,
        thumb_key=thumb_key,
        created_at=datetime.now(UTC),
    )
    db.add(m)
    try:
        db.commit()
    except Exception:
        storage.delete(photo_key)
        storage.delete(thumb_key)
        raise
    return _out(request, me, m)


@router.post("/{handle}/read", status_code=204)
def mark_read(handle: str, me: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """상대가 보낸 메시지를 모두 읽음으로."""
    other = _partner(db, me, handle)
    db.execute(
        update(ChatMessage)
        .where(
            ChatMessage.sender_id == other.id,
            ChatMessage.recipient_id == me.id,
            ChatMessage.read_at.is_(None),
        )
        .values(read_at=datetime.now(UTC))
    )
    db.commit()
    return Response(status_code=204)
