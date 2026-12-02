"""전체 공개 피드.  docs/03-api.md 8절

전체 공개(public)·게시됨만. 친구 공개는 친구여도 피드에 넣지 않는다.
차단 관계(어느 방향이든)의 사진은 app.authz.visible_photos 가 제외한다.
"""

import uuid
from datetime import date

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel
from sqlalchemy import select, tuple_
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_db
from app.authz import visible_photos
from app.core.cursor import decode_cursor, encode_cursor
from app.models import Photo, User

router = APIRouter(prefix="/feed", tags=["feed"])


class Owner(BaseModel):
    handle: str
    display_name: str


class FeedPhoto(BaseModel):
    id: uuid.UUID
    owner: Owner
    label: str | None
    taken_date: date
    thumb_url: str


class FeedPage(BaseModel):
    photos: list[FeedPhoto]
    next_cursor: str | None


@router.get("/public", response_model=FeedPage)
def public_feed(
    request: Request,
    cursor: str | None = Query(default=None, max_length=200),
    limit: int = Query(default=20, ge=1, le=50),
    viewer: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = (
        select(Photo, User)
        .join(User, User.id == Photo.owner_id)
        .where(
            Photo.status == "published",
            Photo.visibility == "public",
            visible_photos(viewer.id),
            User.deleted_at.is_(None),
        )
    )
    if cursor:
        q = q.where(tuple_(Photo.created_at, Photo.id) < tuple_(*decode_cursor(cursor)))
    rows = db.execute(q.order_by(Photo.created_at.desc(), Photo.id.desc()).limit(limit + 1)).all()
    page = rows[:limit]
    storage = request.app.state.storage
    return FeedPage(
        photos=[
            FeedPhoto(
                id=p.id,
                owner=Owner(handle=u.handle, display_name=u.display_name),
                label=p.label,
                taken_date=p.taken_date,
                thumb_url=storage.presign(p.thumb_key),
            )
            for p, u in page
        ],
        next_cursor=encode_cursor(page[-1][0].created_at, page[-1][0].id)
        if len(rows) > limit
        else None,
    )
