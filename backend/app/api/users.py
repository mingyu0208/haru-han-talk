"""사용자 달력·날짜 상세.  docs/03-api.md 5절

handle이 누구든 결과는 항상 "토큰의 사용자가 볼 수 있는 사진"(app.authz)만이다.
"""

import calendar as cal
import uuid
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel
from sqlalchemy import exists, func, select
from sqlalchemy.dialects.postgresql import aggregate_order_by
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_db
from app.authz import visible_photos
from app.core.errors import AppError
from app.models import Category, Photo, PhotoCategory, User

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
    categories: list[CategoryRef]
    image_url: str
    thumb_url: str


class DayDetailOut(BaseModel):
    date: date
    photos: list[DayPhoto]


def _owner(db: Session, handle: str) -> User:
    u = db.scalar(select(User).where(User.handle == handle, User.deleted_at.is_(None)))
    if u is None:
        raise AppError(404, "USER_NOT_FOUND", "사용자를 찾을 수 없습니다.")
    return u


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
    owner = _owner(db, handle)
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


@router.get("/{handle}/days/{day}", response_model=DayDetailOut)
def day_detail(
    handle: str,
    day: date,
    request: Request,
    viewer: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    owner = _owner(db, handle)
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
    storage = request.app.state.storage
    return DayDetailOut(
        date=day,
        photos=[
            DayPhoto(
                id=p.id,
                label=p.label,
                memo=p.memo,
                visibility=p.visibility,
                categories=cats[p.id],
                image_url=storage.presign(p.storage_key),
                thumb_url=storage.presign(p.thumb_key),
            )
            for p in photos
        ],
    )
