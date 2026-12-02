"""내 정보·받은 팔로우 요청·친구 목록·팔로워·차단 목록.  docs/03-api.md 2·7절"""

import unicodedata
import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, field_validator
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_db
from app.core.errors import AppError
from app.models import Block, Friendship, User

router = APIRouter(prefix="/me", tags=["me"])

LIST_LIMIT = 500  # shortcut: 목록은 최대 500명까지 한 번에, 친구가 많아지면 커서 페이지네이션


class MeOut(BaseModel):
    id: uuid.UUID
    handle: str
    display_name: str


class MeIn(BaseModel):
    display_name: str

    @field_validator("display_name")
    @classmethod
    def _clean(cls, v: str) -> str:
        v = unicodedata.normalize("NFC", v).strip()
        if not 1 <= len(v) <= 20 or any(unicodedata.category(c).startswith("C") for c in v):
            raise ValueError("1~20자, 제어문자 금지")
        return v


class UserRef(BaseModel):
    handle: str
    display_name: str


class UserList(BaseModel):
    users: list[UserRef]


class RequestOut(BaseModel):
    id: uuid.UUID
    handle: str
    display_name: str
    created_at: datetime


class RequestList(BaseModel):
    requests: list[RequestOut]


def _me_out(u: User) -> MeOut:
    return MeOut(id=u.id, handle=u.handle, display_name=u.display_name)


@router.get("", response_model=MeOut)
def get_me(me: User = Depends(get_current_user)):
    return _me_out(me)


@router.patch("", response_model=MeOut)
def update_me(body: MeIn, me: User = Depends(get_current_user), db: Session = Depends(get_db)):
    me.display_name = body.display_name
    db.add(me)
    db.commit()
    return _me_out(me)


@router.get("/follow-requests", response_model=RequestList)
def follow_requests(me: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.execute(
        select(Friendship.id, User.handle, User.display_name, Friendship.created_at)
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
        requests=[RequestOut(id=i, handle=h, display_name=d, created_at=c) for i, h, d, c in rows]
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
    request_id: uuid.UUID, me: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    f = _my_request(db, me, request_id)
    f.status = "accepted"
    f.accepted_at = datetime.now(UTC)
    follower = db.get(User, f.follower_id)
    db.commit()
    return UserRef(handle=follower.handle, display_name=follower.display_name)


@router.post("/follow-requests/{request_id}/reject", status_code=204)
def reject(
    request_id: uuid.UUID, me: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    db.delete(_my_request(db, me, request_id))
    db.commit()
    return Response(status_code=204)


def _users(db: Session, join_col, where_col, me: User) -> UserList:
    rows = db.execute(
        select(User.handle, User.display_name)
        .join(Friendship, join_col == User.id)
        .where(where_col == me.id, Friendship.status == "accepted", User.deleted_at.is_(None))
        .order_by(User.handle)
        .limit(LIST_LIMIT)
    )
    return UserList(users=[UserRef(handle=h, display_name=d) for h, d in rows])


@router.get("/following", response_model=UserList)
def following(me: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _users(db, Friendship.followee_id, Friendship.follower_id, me)


@router.get("/followers", response_model=UserList)
def followers(me: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _users(db, Friendship.follower_id, Friendship.followee_id, me)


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
def blocks(me: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.execute(
        select(User.handle, User.display_name)
        .join(Block, Block.blocked_id == User.id)
        .where(Block.blocker_id == me.id)
        .order_by(User.handle)
        .limit(LIST_LIMIT)
    )
    return UserList(users=[UserRef(handle=h, display_name=d) for h, d in rows])
