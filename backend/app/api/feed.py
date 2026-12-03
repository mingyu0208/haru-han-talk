"""전체 공개 피드.  docs/03-api.md 8절

전체 공개(public)·게시됨만. 친구 공개는 친구여도 피드에 넣지 않는다.
차단 관계(어느 방향이든)의 사진은 app.authz.visible_photos 가 제외한다.
"""

import uuid
from datetime import date

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel
from sqlalchemy import func, select, tuple_
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_db
from app.authz import visible_photos
from app.core.cursor import decode_cursor, encode_cursor
from app.models import Photo, User

router = APIRouter(prefix="/feed", tags=["feed"])


class Owner(BaseModel):
    handle: str
    display_name: str


class FeedItem(BaseModel):
    id: uuid.UUID
    label: str | None
    thumb_url: str  # 영상이면 첫 화면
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
