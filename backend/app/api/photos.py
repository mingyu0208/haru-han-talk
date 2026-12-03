"""사진 API.  docs/03-api.md 4절

업로드(4단계) → draft, 확정·수정·숨김·삭제(6단계). 볼 수 있는지는 app.authz 가 판단한다.
"""

import logging
import unicodedata
import uuid
from datetime import UTC, date, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, BackgroundTasks, Depends, File, Request, Response, UploadFile
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.ai.runner import analyze_photo
from app.api.deps import enforce_rate_limit, get_current_user, get_db
from app.authz import visible_photos
from app.core.errors import AppError
from app.core.time import kst_today
from app.models import Category, Photo, PhotoCategory, User
from app.photos.processing import InvalidImage, Processed, TooManyPixels, process_image
from app.photos.video import InvalidVideo, VideoTooLarge, VideoTooLong, process_video

log = logging.getLogger(__name__)
router = APIRouter(prefix="/photos", tags=["photos"])

MAX_FILES = 5
MAX_FILE_BYTES = 10 * 1024 * 1024
UPLOADS_PER_HOUR = 30
VIDEOS_PER_HOUR = 10  # 영상은 변환에 CPU를 많이 쓴다
MIN_DATE = date(1900, 1, 1)
Visibility = Literal["public", "followers", "private"]


class UploadedPhoto(BaseModel):
    id: uuid.UUID
    media_type: str = "image"
    status: str
    ai_status: str
    taken_date: date
    date_source: str
    thumb_url: str


class UploadOut(BaseModel):
    photos: list[UploadedPhoto]


class AiOut(BaseModel):
    status: str
    label: str | None
    confidence: float | None
    suggested_category_ids: list[uuid.UUID] = []


class PhotoOut(BaseModel):
    id: uuid.UUID
    status: str
    visibility: str
    hidden: bool  # 숨김 버튼으로 '나만 보기'가 된 상태(원래 나만 보기와 구분). 주인만 이 사진을 봄
    taken_date: date
    date_source: str
    label: str | None
    memo: str | None
    width: int
    height: int
    category_ids: list[uuid.UUID]
    ai: AiOut | None
    image_url: str  # 영상이면 첫 화면(포스터)
    thumb_url: str
    media_type: str
    video_url: str | None
    duration_ms: int | None


def _read_limited(f: UploadFile) -> bytes:
    data = f.file.read(MAX_FILE_BYTES + 1)
    if len(data) > MAX_FILE_BYTES:
        raise AppError(413, "FILE_TOO_LARGE", "사진은 한 장에 10MB까지 올릴 수 있습니다.")
    return data


def process_uploads(files: list[UploadFile]) -> list[Processed]:
    """전부 검증한 뒤에야 저장한다(하나라도 거부되면 아무것도 저장하지 않음)."""
    out = []
    for f in files:
        try:
            out.append(process_image(_read_limited(f)))
        except InvalidImage:
            raise AppError(
                400, "INVALID_IMAGE_TYPE", "JPEG·PNG·WEBP·HEIC 사진만 올릴 수 있습니다."
            ) from None
        except TooManyPixels:
            raise AppError(400, "IMAGE_TOO_MANY_PIXELS", "사진 해상도가 너무 큽니다.") from None
    return out


@router.post("", status_code=201, response_model=UploadOut)
def upload_photos(
    request: Request,
    background: BackgroundTasks,
    files: Annotated[list[UploadFile], File()],
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if len(files) > MAX_FILES:
        raise AppError(400, "TOO_MANY_FILES", f"한 번에 {MAX_FILES}장까지 올릴 수 있습니다.")
    enforce_rate_limit(request, [(f"upload:{user.id}", UPLOADS_PER_HOUR, 3600)], cost=len(files))
    processed = process_uploads(files)

    storage = request.app.state.storage
    provider = request.app.state.ai_provider
    ai_status = "disabled" if provider is None else "pending"
    stored: list[str] = []
    photos: list[Photo] = []
    try:
        for p in processed:
            key, thumb = uuid.uuid4().hex, uuid.uuid4().hex  # 원본 파일명은 쓰지 않음
            storage.put(key, p.image, "image/jpeg")
            stored.append(key)
            storage.put(thumb, p.thumb, "image/jpeg")
            stored.append(thumb)
            photos.append(
                Photo(
                    owner_id=user.id,
                    storage_key=key,
                    thumb_key=thumb,
                    width=p.width,
                    height=p.height,
                    taken_date=p.taken_date or kst_today(),
                    date_source="exif" if p.taken_date else "upload",
                    ai_status=ai_status,
                )
            )
        db.add_all(photos)
        db.commit()
    except Exception:
        db.rollback()
        log.exception("사진 저장 실패: 올린 파일을 정리합니다")
        for key in stored:  # 고아 파일(DB에 없는 저장소 파일)을 남기지 않는다
            try:
                storage.delete(key)
            except Exception:
                log.exception("저장소 정리 실패 key=%s", key)
        raise AppError(503, "STORAGE_UNAVAILABLE", "잠시 후 다시 시도해 주세요.") from None

    if provider is not None:  # 응답을 보낸 뒤 분석한다(업로드는 AI를 기다리지 않음)
        factory = request.app.state.session_factory
        for ph, p in zip(photos, processed, strict=True):
            background.add_task(analyze_photo, factory, provider, ph.id, p.image)

    return UploadOut(
        photos=[
            UploadedPhoto(
                id=ph.id,
                status=ph.status,
                ai_status=ph.ai_status,
                taken_date=ph.taken_date,
                date_source=ph.date_source,
                thumb_url=storage.presign(ph.thumb_key),
            )
            for ph in photos
        ]
    )


# ---------- 조회·확정·수정·숨김·삭제 (6단계) ----------


@router.post("/video", status_code=201, response_model=UploadOut)
def upload_video(
    request: Request,
    background: BackgroundTasks,
    file: Annotated[UploadFile, File()],
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """영상 한 개 → draft. 이후 확정·수정·공개 범위·삭제는 사진과 같은 API를 쓴다.

    MP4로 다시 만들고(메타데이터 제거) 첫 화면을 포스터 사진으로 저장한다. 최대 60초·100MB.
    """
    enforce_rate_limit(
        request,
        [
            (f"upload:{user.id}", UPLOADS_PER_HOUR, 3600),
            (f"video:{user.id}", VIDEOS_PER_HOUR, 3600),
        ],
    )
    try:
        v = process_video(file.file)
    except VideoTooLarge:
        raise AppError(413, "FILE_TOO_LARGE", "영상은 100MB까지 올릴 수 있습니다.") from None
    except VideoTooLong:
        raise AppError(400, "VIDEO_TOO_LONG", "영상은 60초까지 올릴 수 있습니다.") from None
    except InvalidVideo:
        raise AppError(
            400, "INVALID_VIDEO", "MP4·MOV·WEBM 영상만 올릴 수 있습니다(재생할 수 없는 파일)."
        ) from None

    storage = request.app.state.storage
    provider = request.app.state.ai_provider
    stored: list[str] = []
    try:
        keys = {k: uuid.uuid4().hex for k in ("video", "image", "thumb")}
        storage.put(keys["video"], v.video, "video/mp4")
        stored.append(keys["video"])
        storage.put(keys["image"], v.poster.image, "image/jpeg")
        stored.append(keys["image"])
        storage.put(keys["thumb"], v.poster.thumb, "image/jpeg")
        stored.append(keys["thumb"])
        ph = Photo(
            owner_id=user.id,
            media_type="video",
            video_key=keys["video"],
            duration_ms=v.duration_ms,
            storage_key=keys["image"],
            thumb_key=keys["thumb"],
            width=v.poster.width,
            height=v.poster.height,
            taken_date=v.taken_date or kst_today(),
            date_source="exif" if v.taken_date else "upload",  # 영상 정보의 촬영 시각
            ai_status="disabled" if provider is None else "pending",
        )
        db.add(ph)
        db.commit()
    except Exception:
        db.rollback()
        log.exception("영상 저장 실패: 올린 파일을 정리합니다")
        for key in stored:
            try:
                storage.delete(key)
            except Exception:
                log.exception("저장소 정리 실패 key=%s", key)
        raise AppError(503, "STORAGE_UNAVAILABLE", "잠시 후 다시 시도해 주세요.") from None

    if provider is not None:  # AI는 첫 화면 사진으로 이름·카테고리를 추천한다
        factory = request.app.state.session_factory
        background.add_task(analyze_photo, factory, provider, ph.id, v.poster.image)

    return UploadOut(
        photos=[
            UploadedPhoto(
                id=ph.id,
                media_type="video",
                status=ph.status,
                ai_status=ph.ai_status,
                taken_date=ph.taken_date,
                date_source=ph.date_source,
                thumb_url=storage.presign(ph.thumb_key),
            )
        ]
    )


def _not_found() -> AppError:
    # 남의 사진·없는 사진·삭제된 사진 모두 같은 404(존재 여부 숨김)
    return AppError(404, "PHOTO_NOT_FOUND", "사진을 찾을 수 없습니다.")


def _own_photo(db: Session, user: User, photo_id: uuid.UUID) -> Photo:
    ph = db.scalar(
        select(Photo)
        .where(Photo.id == photo_id, Photo.owner_id == user.id, Photo.deleted_at.is_(None))
        .with_for_update()
    )
    if ph is None:
        raise _not_found()
    return ph


def _category_ids(db: Session, photo_id: uuid.UUID) -> list[uuid.UUID]:
    return list(
        db.scalars(
            select(PhotoCategory.category_id)
            .join(Category, Category.id == PhotoCategory.category_id)
            .where(PhotoCategory.photo_id == photo_id)
            .order_by(Category.is_system, Category.created_at, Category.name)
        )
    )


def _set_categories(db: Session, ph: Photo, category_ids: list[uuid.UUID]) -> None:
    wanted = set(category_ids)
    mine = set(
        db.scalars(
            select(Category.id).where(Category.id.in_(wanted), Category.owner_id == ph.owner_id)
        )
    )
    if mine != wanted:  # 남의 카테고리·없는 카테고리(어느 쪽인지는 알려주지 않음)
        raise AppError(400, "INVALID_CATEGORY", "선택할 수 없는 카테고리가 있습니다.")
    db.execute(delete(PhotoCategory).where(PhotoCategory.photo_id == ph.id))
    db.add_all(PhotoCategory(photo_id=ph.id, category_id=c, owner_id=ph.owner_id) for c in wanted)


def _out(request: Request, db: Session, ph: Photo, viewer: User) -> PhotoOut:
    storage = request.app.state.storage
    is_owner = ph.owner_id == viewer.id
    return PhotoOut(
        id=ph.id,
        status=ph.status,
        visibility=ph.visibility,
        hidden=ph.visibility_before_hide is not None,
        taken_date=ph.taken_date,
        date_source=ph.date_source,
        label=ph.label,
        memo=ph.memo,
        width=ph.width,
        height=ph.height,
        category_ids=_category_ids(db, ph.id),
        # AI 분석 결과(확정 전 추천값)는 주인에게만 보여준다
        ai=AiOut(
            status=ph.ai_status,
            label=ph.ai_label,
            confidence=ph.ai_confidence,
            suggested_category_ids=ph.ai_category_ids or [],
        )
        if is_owner
        else None,
        image_url=storage.presign(ph.storage_key),
        thumb_url=storage.presign(ph.thumb_key),
        media_type=ph.media_type,
        video_url=storage.presign(ph.video_key) if ph.video_key else None,
        duration_ms=ph.duration_ms,
    )


def _no_control(v: str, allow: str = "") -> bool:
    return not any(unicodedata.category(c).startswith("C") and c not in allow for c in v)


class EditIn(BaseModel):
    label: str | None = Field(default=None, max_length=50)
    memo: str | None = Field(default=None, max_length=500)
    taken_date: date | None = None
    visibility: Visibility | None = None
    category_ids: list[uuid.UUID] | None = Field(default=None, min_length=1, max_length=10)

    @field_validator("label")
    @classmethod
    def _label(cls, v: str | None) -> str | None:
        if v is None:
            return v
        v = unicodedata.normalize("NFC", v).strip()
        if not v or not _no_control(v):
            raise ValueError("라벨")
        return v

    @field_validator("memo")
    @classmethod
    def _memo(cls, v: str | None) -> str | None:
        if v is not None and not _no_control(v, allow="\n"):  # 메모는 줄바꿈만 허용
            raise ValueError("메모")
        return v

    @field_validator("taken_date")
    @classmethod
    def _date(cls, v: date | None) -> date | None:
        if v is not None and not MIN_DATE <= v <= kst_today():
            raise ValueError("날짜 범위")
        return v


class ConfirmIn(EditIn):
    label: str = Field(max_length=50)
    taken_date: date
    visibility: Visibility
    category_ids: list[uuid.UUID] = Field(min_length=1, max_length=10)


def _apply(db: Session, ph: Photo, body: EditIn) -> None:
    fields = body.model_dump(exclude_unset=True)
    if "category_ids" in fields:
        _set_categories(db, ph, body.category_ids)
    if "taken_date" in fields and body.taken_date != ph.taken_date:
        ph.date_source = "manual"
    for k in ("label", "memo", "taken_date"):
        if k in fields:
            setattr(ph, k, fields[k])
    if "visibility" in fields:
        ph.visibility = body.visibility
        ph.visibility_before_hide = None  # 직접 공개범위를 정하면 숨김 상태는 끝


@router.get("/{photo_id}", response_model=PhotoOut)
def get_photo(
    photo_id: uuid.UUID,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ph = db.scalar(select(Photo).where(Photo.id == photo_id, visible_photos(user.id)))
    if ph is None:
        raise _not_found()
    return _out(request, db, ph, user)


@router.post("/{photo_id}/confirm", response_model=PhotoOut)
def confirm_photo(
    photo_id: uuid.UUID,
    body: ConfirmIn,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ph = _own_photo(db, user, photo_id)
    if ph.status != "draft":
        raise AppError(409, "PHOTO_NOT_DRAFT", "이미 게시된 사진입니다.")
    _apply(db, ph, body)
    ph.status = "published"
    ph.published_at = func.now()  # 연속 기록은 게시한 순간(KST 날짜)으로 센다
    db.commit()
    return _out(request, db, ph, user)


@router.patch("/{photo_id}", response_model=PhotoOut)
def edit_photo(
    photo_id: uuid.UUID,
    body: EditIn,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ph = _own_photo(db, user, photo_id)
    _apply(db, ph, body)
    db.commit()
    return _out(request, db, ph, user)


@router.post("/{photo_id}/hide", response_model=PhotoOut)
def hide_photo(
    photo_id: uuid.UUID,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ph = _own_photo(db, user, photo_id)
    if ph.visibility != "private":  # 이미 숨겼거나 원래 나만 보기면 그대로(원래 값 보존)
        ph.visibility_before_hide = ph.visibility
        ph.visibility = "private"
        db.commit()
    return _out(request, db, ph, user)


@router.post("/{photo_id}/unhide", response_model=PhotoOut)
def unhide_photo(
    photo_id: uuid.UUID,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ph = _own_photo(db, user, photo_id)
    if ph.visibility_before_hide:
        ph.visibility = ph.visibility_before_hide
        ph.visibility_before_hide = None
        db.commit()
    return _out(request, db, ph, user)


@router.delete("/{photo_id}", status_code=204)
def delete_photo(
    photo_id: uuid.UUID,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ph = _own_photo(db, user, photo_id)
    ph.deleted_at = datetime.now(UTC)
    db.commit()
    storage = request.app.state.storage
    for key in (ph.storage_key, ph.thumb_key, ph.video_key):  # 개인정보: 파일은 즉시 지운다
        if key is None:
            continue
        try:
            storage.delete(key)
        except Exception:
            log.exception("삭제된 사진의 파일 정리 실패 key=%s", key)
    return Response(status_code=204)
