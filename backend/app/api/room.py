"""내 방 꾸미기: 아이템 열림, 방 보기·저장, 내 캐릭터.

설계 docs/superpowers/specs/2026-12-04-room-design.md
"""

import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field, StrictBool
from sqlalchemy import exists, func, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_db
from app.api.users import _owner, _status
from app.authz import visible_photos
from app.core.errors import AppError
from app.core.time import kst_today
from app.models import Character, Friendship, Photo, Room, RoomUnlock, User
from app.room.catalog import (
    CATALOG,
    DEFAULT_LAYOUT,
    LAYOUT_V,
    MAX_ITEMS,
    clean_layout,
    meets,
    validate_layout,
)
from app.room.character import PARTS, validate_look
from app.streak import compute_streak, published_days

router = APIRouter(tags=["room"])


def progress(db: Session, user: User) -> tuple[int, int]:
    """(최고 연속 기록, 기록 수). 기록 수는 게시됐고 지우지 않은 내 사진."""
    today = kst_today()
    best = compute_streak(published_days(db, user.id, today), today).best
    posts = db.scalar(
        select(func.count()).where(
            Photo.owner_id == user.id, Photo.status == "published", Photo.deleted_at.is_(None)
        )
    )
    return best, posts or 0


def has_friend(db: Session, user: User) -> bool:
    """수락된 팔로우가 한 건이라도 있는가(내가 했든 상대가 했든). 보내기만 한 요청은 아님."""
    return bool(
        db.scalar(
            select(
                exists().where(
                    Friendship.status == "accepted",
                    or_(Friendship.follower_id == user.id, Friendship.followee_id == user.id),
                )
            )
        )
    )


# 열고 잠그는 것 전부(방 아이템 + 캐릭터 모양). id가 겹치지 않는다
UNLOCKABLE = {**CATALOG, **PARTS}


def unlocked_items(
    db: Session, user: User, best: int, posts: int, friend: bool, unlock_all: bool = False
) -> dict[str, datetime | None]:
    """열린 아이템 → 열린 시각(처음부터 아이템은 None).

    친구가 있으면 모두 열린다. 새로 조건을 채운 것은 room_unlocks에 남긴다(다시 잠기지 않게).
    unlock_all(개발자 아이디)이면 전부 열림. 표에는 남기지 않아 설정을 빼면 원래대로.
    """
    if unlock_all:
        return {i: None for i in UNLOCKABLE}
    reached = [
        i.id for i in UNLOCKABLE.values() if i.unlock and (friend or meets(i.unlock, best, posts))
    ]
    if reached:
        db.execute(
            insert(RoomUnlock)
            .values([{"user_id": user.id, "item_id": i} for i in reached])
            .on_conflict_do_nothing()
        )
        db.commit()
    saved = dict(
        db.execute(
            select(RoomUnlock.item_id, RoomUnlock.unlocked_at).where(RoomUnlock.user_id == user.id)
        ).all()
    )
    out: dict[str, datetime | None] = {i.id: None for i in UNLOCKABLE.values() if i.unlock is None}
    out.update({k: v for k, v in saved.items() if k in UNLOCKABLE})
    return out


def _is_dev(request: Request, me: User) -> bool:
    return me.handle in request.app.state.settings.room_unlock_all


class ItemOut(BaseModel):
    id: str
    kind: str
    name: str
    w: int
    h: int
    flat: bool
    unlock: dict[str, int] | None
    unlocked: bool
    unlocked_at: datetime | None


class PartOut(BaseModel):
    id: str
    slot: str
    name: str
    unlock: dict[str, int] | None
    unlocked: bool


class ItemsOut(BaseModel):
    best_streak: int
    posts: int
    friend: bool  # 친구가 있어 모두 열렸는가
    items: list[ItemOut]
    parts: list[PartOut]


@router.get("/me/room/items", response_model=ItemsOut)
def room_items(
    request: Request, me: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    best, posts = progress(db, me)
    friend = has_friend(db, me)
    opened = unlocked_items(db, me, best, posts, friend, _is_dev(request, me))
    return ItemsOut(
        friend=friend,
        parts=[
            PartOut(id=p.id, slot=p.slot, name=p.name, unlock=p.unlock, unlocked=p.id in opened)
            for p in PARTS.values()
        ],
        best_streak=best,
        posts=posts,
        items=[
            ItemOut(
                id=i.id,
                kind=i.kind,
                name=i.name,
                w=i.w,
                h=i.h,
                flat=i.flat,
                unlock=i.unlock,
                unlocked=i.id in opened,
                unlocked_at=opened.get(i.id),
            )
            for i in CATALOG.values()
        ],
    )


# ---------- 방 보기·저장 ----------


class PlacedIn(BaseModel):
    id: Annotated[str, Field(max_length=32)]
    x: int
    y: int
    flip: StrictBool = False
    photo_id: uuid.UUID | None = None


class RoomIn(BaseModel):
    wallpaper: Annotated[str, Field(max_length=32)]
    floor: Annotated[str, Field(max_length=32)]
    items: Annotated[list[PlacedIn], Field(max_length=MAX_ITEMS)]


class PlacedOut(BaseModel):
    id: str
    x: int
    y: int
    flip: bool
    photo_id: uuid.UUID | None


class LayoutOut(BaseModel):
    wallpaper: str
    floor: str
    items: list[PlacedOut]


PartId = Annotated[str, Field(max_length=32)]


class Look(BaseModel):
    skin: PartId
    hair: PartId
    hair_color: PartId
    face: PartId
    top: PartId
    top_color: PartId
    bottom: PartId
    bottom_color: PartId
    shoes: PartId
    shoes_color: PartId
    hat: PartId | None = None
    glasses: PartId | None = None


class RoomOut(BaseModel):
    character: Look | None  # 아직 만들지 않았으면 None
    layout: LayoutOut
    photos: dict[str, str]  # 액자 사진 id → 썸네일 URL (보는 사람이 볼 수 있는 것만)


def _room_out(request: Request, db: Session, viewer: User, owner: User) -> RoomOut:
    row = db.get(Room, owner.id)
    layout = clean_layout(row.layout) if row else DEFAULT_LAYOUT
    ids = set()
    for p in layout["items"]:
        try:
            ids.add(uuid.UUID(str(p["photo_id"])))
        except ValueError:
            continue  # None 또는 깨진 값
    photos: dict[str, str] = {}
    if ids:
        rows = db.execute(
            select(Photo.id, Photo.thumb_key).where(
                Photo.id.in_(ids),
                Photo.owner_id == owner.id,
                Photo.status == "published",
                visible_photos(viewer.id),
            )
        ).all()
        storage = request.app.state.storage
        photos = {str(pid): storage.presign(key) for pid, key in rows}
    character = db.get(Character, owner.id)
    look = character.look if character else None
    if look and validate_look(look, set(PARTS)):
        look = None  # 목록에서 빠진 모양이 들어 있으면 다시 만들게 한다
    return RoomOut(character=look, layout=LayoutOut(**layout), photos=photos)


@router.get("/users/{handle}/room", response_model=RoomOut)
def view_room(
    handle: str,
    request: Request,
    viewer: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    owner = _owner(db, handle, viewer, request)
    # 방을 볼 수 있는 사람 = 그 사람의 기록을 볼 수 있는 사람(프로필의 can_view_posts와 같은 규칙)
    allowed = (
        viewer.id == owner.id
        or not owner.is_private
        or _status(db, viewer.id, owner.id) == "accepted"
    )
    if not allowed:
        raise AppError(404, "USER_NOT_FOUND", "사용자를 찾을 수 없습니다.")
    return _room_out(request, db, viewer, owner)


@router.put("/me/room", response_model=RoomOut)
def save_room(
    body: RoomIn,
    request: Request,
    me: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    layout = body.model_dump(mode="json")
    wanted = {p.photo_id for p in body.items if p.photo_id is not None}
    own = set()
    if wanted:
        own = {
            str(i)
            for i in db.scalars(
                select(Photo.id).where(
                    Photo.id.in_(wanted),
                    Photo.owner_id == me.id,
                    Photo.status == "published",
                    Photo.deleted_at.is_(None),
                )
            )
        }
    best, posts = progress(db, me)
    opened = unlocked_items(db, me, best, posts, has_friend(db, me), _is_dev(request, me))
    errors = validate_layout(layout, set(opened), own)
    if errors:
        msg = "방 배치를 저장할 수 없습니다: " + ", ".join(errors[:5])
        raise AppError(422, "ROOM_INVALID", msg)
    layout["v"] = LAYOUT_V
    row = db.get(Room, me.id)
    if row is None:
        db.add(Room(user_id=me.id, layout=layout))
    else:
        row.layout = layout
    db.commit()
    return _room_out(request, db, me, me)


@router.put("/me/character", response_model=Look)
def save_character(
    body: Look,
    request: Request,
    me: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    look = body.model_dump()
    best, posts = progress(db, me)
    opened = unlocked_items(db, me, best, posts, has_friend(db, me), _is_dev(request, me))
    errors = validate_look(look, set(opened))
    if errors:
        msg = "캐릭터를 저장할 수 없습니다: " + ", ".join(errors[:5])
        raise AppError(422, "CHARACTER_INVALID", msg)
    row = db.get(Character, me.id)
    if row is None:
        db.add(Character(user_id=me.id, look=look))
    else:
        row.look = look
    db.commit()
    return look
