"""내 방 꾸미기: 아이템 열림, 방 보기·저장.  설계 docs/superpowers/specs/2026-12-04-room-design.md"""

from datetime import datetime

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_db
from app.core.time import kst_today
from app.models import Photo, RoomUnlock, User
from app.room.catalog import CATALOG, meets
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


def unlocked_items(db: Session, user: User, best: int, posts: int) -> dict[str, datetime | None]:
    """열린 아이템 → 열린 시각(처음부터 아이템은 None). 새로 조건을 채운 것은 room_unlocks에 남긴다."""
    reached = [i.id for i in CATALOG.values() if i.unlock and meets(i.unlock, best, posts)]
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
    out: dict[str, datetime | None] = {i.id: None for i in CATALOG.values() if i.unlock is None}
    out.update({k: v for k, v in saved.items() if k in CATALOG})
    return out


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


class ItemsOut(BaseModel):
    best_streak: int
    posts: int
    items: list[ItemOut]


@router.get("/me/room/items", response_model=ItemsOut)
def room_items(me: User = Depends(get_current_user), db: Session = Depends(get_db)):
    best, posts = progress(db, me)
    opened = unlocked_items(db, me, best, posts)
    return ItemsOut(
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
