"""좋아요·댓글.  docs/03-api.md 6절

- 볼 수 없는 사진: 404 (존재 여부 숨김)
- 볼 수 있지만 친구가 아님: 403 FRIENDS_ONLY (요구사항 Q3-a: 보기만 가능)
- 댓글 원문은 그대로 저장·반환한다. 화면에서 글자로 출력(이스케이프)하는 것은 프론트엔드 몫.
"""

import unicodedata
import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Query, Request, Response
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, select, tuple_
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.api.deps import enforce_rate_limit, get_current_user, get_db
from app.api.users import avatar_url
from app.authz import blocked_between, can_interact, visible_photos
from app.core.cursor import decode_cursor, encode_cursor
from app.core.errors import AppError
from app.models import Comment, Like, Notification, Photo, User
from app.notify import notify

router = APIRouter(tags=["interactions"])

COMMENTS_PER_MINUTE = 10
LIKES_PER_MINUTE = 30


def _visible_photo(db: Session, viewer: User, photo_id: uuid.UUID) -> Photo:
    ph = db.scalar(
        select(Photo).where(
            Photo.id == photo_id, Photo.status == "published", visible_photos(viewer.id)
        )
    )
    if ph is None:
        raise AppError(404, "PHOTO_NOT_FOUND", "사진을 찾을 수 없습니다.")
    return ph


def _interactable(db: Session, viewer: User, photo_id: uuid.UUID) -> Photo:
    ph = _visible_photo(db, viewer, photo_id)
    if not can_interact(viewer.id, ph, db):
        raise AppError(403, "FRIENDS_ONLY", "친구만 좋아요·댓글을 남길 수 있습니다.")
    return ph


# ---------- 좋아요 ----------


class LikeOut(BaseModel):
    liked: bool
    like_count: int


def _like_out(db: Session, photo_id: uuid.UUID, liked: bool) -> LikeOut:
    n = db.scalar(select(func.count()).select_from(Like).where(Like.photo_id == photo_id))
    return LikeOut(liked=liked, like_count=n)


@router.put("/photos/{photo_id}/like", response_model=LikeOut)
def like(
    photo_id: uuid.UUID,
    request: Request,
    viewer: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ph = _interactable(db, viewer, photo_id)
    enforce_rate_limit(request, [(f"like:{viewer.id}", LIKES_PER_MINUTE, 60)])
    # 멱등: 이미 눌렀으면 아무것도 바뀌지 않는다
    inserted = db.execute(
        insert(Like)
        .values(user_id=viewer.id, photo_id=ph.id)
        .on_conflict_do_nothing()
        .returning(Like.user_id)
    ).first()
    # 좋아요 알림은 (사람, 사진)당 한 번만: 눌렀다 취소를 반복해도 알림이 쌓이지 않는다
    already = db.scalar(
        select(Notification.id).where(
            Notification.actor_id == viewer.id,
            Notification.photo_id == ph.id,
            Notification.type == "like",
        )
    )
    if inserted and already is None:
        notify(db, ph.owner_id, viewer.id, "like", photo_id=ph.id)
    db.commit()
    return _like_out(db, ph.id, True)


@router.delete("/photos/{photo_id}/like", response_model=LikeOut)
def unlike(
    photo_id: uuid.UUID,
    request: Request,
    viewer: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ph = _interactable(db, viewer, photo_id)
    enforce_rate_limit(request, [(f"like:{viewer.id}", LIKES_PER_MINUTE, 60)])
    db.query(Like).filter(Like.user_id == viewer.id, Like.photo_id == ph.id).delete()
    db.commit()
    return _like_out(db, ph.id, False)


# ---------- 댓글 ----------


class CommentIn(BaseModel):
    body: str = Field(max_length=1000)

    @field_validator("body")
    @classmethod
    def _clean(cls, v: str) -> str:
        v = unicodedata.normalize("NFC", v).strip()
        if not 1 <= len(v) <= 300:
            raise ValueError("1~300자")
        if any(unicodedata.category(c).startswith("C") and c != "\n" for c in v):
            raise ValueError("허용되지 않는 문자")
        return v


class Author(BaseModel):
    handle: str
    display_name: str
    avatar_url: str | None


class CommentOut(BaseModel):
    id: uuid.UUID
    author: Author
    body: str | None  # 삭제된 댓글은 null ("삭제된 댓글입니다" 표시는 화면에서)
    deleted: bool
    created_at: datetime


class CommentPage(BaseModel):
    comments: list[CommentOut]
    next_cursor: str | None


def _comment_out(request: Request, c: Comment, u: User) -> CommentOut:
    return CommentOut(
        id=c.id,
        author=Author(
            handle=u.handle, display_name=u.display_name, avatar_url=avatar_url(request, u)
        ),
        body=None if c.deleted_at else c.body,
        deleted=c.deleted_at is not None,
        created_at=c.created_at,
    )


@router.get("/photos/{photo_id}/comments", response_model=CommentPage)
def list_comments(
    photo_id: uuid.UUID,
    request: Request,
    cursor: str | None = Query(default=None, max_length=200),
    limit: int = Query(default=20, ge=1, le=50),
    viewer: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ph = _visible_photo(db, viewer, photo_id)
    q = (
        select(Comment, User)
        .join(User, User.id == Comment.author_id)
        # 나와 차단 관계인 사람의 댓글은 보이지 않는다
        .where(Comment.photo_id == ph.id, ~blocked_between(viewer.id, Comment.author_id))
    )
    if cursor:
        q = q.where(tuple_(Comment.created_at, Comment.id) > tuple_(*decode_cursor(cursor)))
    rows = db.execute(q.order_by(Comment.created_at, Comment.id).limit(limit + 1)).all()
    page = rows[:limit]
    nxt = encode_cursor(page[-1][0].created_at, page[-1][0].id) if len(rows) > limit else None
    return CommentPage(comments=[_comment_out(request, c, u) for c, u in page], next_cursor=nxt)


@router.post("/photos/{photo_id}/comments", status_code=201, response_model=CommentOut)
def add_comment(
    photo_id: uuid.UUID,
    body: CommentIn,
    request: Request,
    viewer: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ph = _interactable(db, viewer, photo_id)
    enforce_rate_limit(request, [(f"comment:{viewer.id}", COMMENTS_PER_MINUTE, 60)])
    c = Comment(photo_id=ph.id, author_id=viewer.id, body=body.body)
    db.add(c)
    db.flush()
    notify(db, ph.owner_id, viewer.id, "comment", photo_id=ph.id, comment_id=c.id)
    db.commit()
    return _comment_out(request, c, viewer)


@router.delete("/comments/{comment_id}", status_code=204)
def delete_comment(
    comment_id: uuid.UUID, viewer: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    row = db.execute(
        select(Comment, Photo.owner_id)
        .join(Photo, Photo.id == Comment.photo_id)
        .where(Comment.id == comment_id, Comment.deleted_at.is_(None))
        .with_for_update(of=Comment)
    ).first()
    # 작성자와 사진 주인만. 그 밖은 존재 여부도 숨기고 404
    if row is None or viewer.id not in (row[0].author_id, row[1]):
        raise AppError(404, "COMMENT_NOT_FOUND", "댓글을 찾을 수 없습니다.")
    row[0].deleted_at = datetime.now(UTC)
    db.commit()
    return Response(status_code=204)
