"""관리자 메뉴: 회원 목록·검색·상세(모든 기록)·열람 기록.  docs/03-api.md 관리자 절

관리자는 서버 환경변수 ADMIN_USER_IDS 에 적은 회원 고유번호(UUID)만. 아니면 모든 경로가 404
(관리 기능이 있다는 것도 알리지 않는다). 회원 상세를 볼 때마다 admin_audit 에 남긴다.
"""

import uuid
from datetime import date, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel
from sqlalchemy import func, or_, select, tuple_
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_db
from app.core.cursor import decode_cursor, encode_cursor
from app.core.errors import AppError
from app.core.time import KST, kst_today
from app.models import AdminAudit, Photo, RefreshToken, User

router = APIRouter(prefix="/admin", tags=["admin"])

PAGE = 20


def is_admin(request: Request, u: User) -> bool:
    # 아이디가 아니라 고유번호로: 관리자가 탈퇴한 뒤 같은 아이디로 가입해도 권한을 못 얻게
    return str(u.id) in request.app.state.settings.admin_set


def require_admin(request: Request, me: User = Depends(get_current_user)) -> User:
    if not is_admin(request, me):
        raise AppError(404, "NOT_FOUND", "Not Found")
    return me


def _kst_day_start(d: date) -> datetime:
    return datetime(d.year, d.month, d.day, tzinfo=KST)


class SummaryOut(BaseModel):
    users: int
    joined_today: int
    posted_today: int


@router.get("/summary", response_model=SummaryOut)
def summary(_: User = Depends(require_admin), db: Session = Depends(get_db)):
    start = _kst_day_start(kst_today())
    live = User.deleted_at.is_(None)
    return SummaryOut(
        users=db.scalar(select(func.count()).select_from(User).where(live)) or 0,
        joined_today=db.scalar(
            select(func.count()).select_from(User).where(live, User.created_at >= start)
        )
        or 0,
        posted_today=db.scalar(
            select(func.count(func.distinct(Photo.owner_id))).where(
                Photo.status == "published",
                Photo.deleted_at.is_(None),
                Photo.published_at >= start,
            )
        )
        or 0,
    )


class AdminUser(BaseModel):
    handle: str
    display_name: str
    created_at: datetime
    posts: int
    last_active: datetime | None  # 가장 최근 로그인·토큰 갱신
    is_private: bool


class UsersPage(BaseModel):
    users: list[AdminUser]
    next_cursor: str | None


def _rows(db: Session, users: list[User]) -> list[AdminUser]:
    ids = [u.id for u in users]
    posts = dict(
        db.execute(
            select(Photo.owner_id, func.count())
            .where(Photo.owner_id.in_(ids), Photo.status == "published", Photo.deleted_at.is_(None))
            .group_by(Photo.owner_id)
        ).all()
    )
    last = dict(
        db.execute(
            select(RefreshToken.user_id, func.max(RefreshToken.created_at))
            .where(RefreshToken.user_id.in_(ids))
            .group_by(RefreshToken.user_id)
        ).all()
    )
    return [
        AdminUser(
            handle=u.handle,
            display_name=u.display_name,
            created_at=u.created_at,
            posts=posts.get(u.id, 0),
            last_active=last.get(u.id),
            is_private=u.is_private,
        )
        for u in users
    ]


@router.get("/users", response_model=UsersPage)
def users(
    q: Annotated[str | None, Query(max_length=20)] = None,
    cursor: Annotated[str | None, Query(max_length=200)] = None,
    _: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    stmt = select(User).where(User.deleted_at.is_(None))
    if q and q.strip():
        like = q.strip().lower().replace("\\", "\\\\").replace("%", "\%").replace("_", "\_")
        stmt = stmt.where(
            or_(
                User.handle.like(f"{like}%", escape="\\"),
                func.lower(User.display_name).like(f"{like}%", escape="\\"),
            )
        )
    if cursor:
        ts, uid = decode_cursor(cursor)
        stmt = stmt.where(tuple_(User.created_at, User.id) < (ts, uid))
    found = db.scalars(stmt.order_by(User.created_at.desc(), User.id.desc()).limit(PAGE + 1)).all()
    more = len(found) > PAGE
    found = found[:PAGE]
    nxt = encode_cursor(found[-1].created_at, found[-1].id) if more else None
    return UsersPage(users=_rows(db, list(found)), next_cursor=nxt)


class AdminPhoto(BaseModel):
    id: uuid.UUID
    date: date
    label: str | None
    visibility: str
    media_type: str
    thumb_url: str
    image_url: str
    video_url: str | None


class UserDetail(BaseModel):
    user: AdminUser
    photos: list[AdminPhoto]  # 나만 보기·친구 공개·숨김 포함, 삭제 제외, 최근 날짜 먼저


@router.get("/users/{handle}", response_model=UserDetail)
def user_detail(
    handle: str,
    request: Request,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    u = db.scalar(select(User).where(User.handle == handle, User.deleted_at.is_(None)))
    if u is None:
        raise AppError(404, "NOT_FOUND", "사용자를 찾을 수 없습니다.")
    db.add(
        AdminAudit(
            admin_id=admin.id,
            admin_handle=admin.handle,
            action="view_user",
            target_user_id=u.id,
            target_handle=u.handle,
        )
    )
    db.commit()
    photos = db.scalars(
        select(Photo)
        .where(Photo.owner_id == u.id, Photo.status == "published", Photo.deleted_at.is_(None))
        .order_by(Photo.taken_date.desc(), Photo.created_at.desc())
        .limit(500)
    ).all()
    storage = request.app.state.storage
    return UserDetail(
        user=_rows(db, [u])[0],
        photos=[
            AdminPhoto(
                id=p.id,
                date=p.taken_date,
                label=p.label,
                visibility=p.visibility,
                media_type=p.media_type,
                thumb_url=storage.presign(p.thumb_key),
                image_url=storage.presign(p.storage_key),
                video_url=storage.presign(p.video_key) if p.video_key else None,
            )
            for p in photos
        ],
    )


class AuditItem(BaseModel):
    at: datetime
    admin_handle: str
    action: str
    target_handle: str


class AuditPage(BaseModel):
    items: list[AuditItem]


@router.get("/audit", response_model=AuditPage)
def audit(_: User = Depends(require_admin), db: Session = Depends(get_db)):
    since = datetime.now(KST) - timedelta(days=90)
    rows = db.scalars(
        select(AdminAudit).where(AdminAudit.at >= since).order_by(AdminAudit.at.desc()).limit(200)
    ).all()
    return AuditPage(
        items=[
            AuditItem(
                at=r.at, admin_handle=r.admin_handle, action=r.action, target_handle=r.target_handle
            )
            for r in rows
        ]
    )
