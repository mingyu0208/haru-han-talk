"""사진 API.  docs/03-api.md 4절

4단계: 업로드(검증·정제·저장 → draft), 조회(지금은 주인만; 7단계에서 can_view로 확장).
"""

import logging
import uuid
from datetime import date
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, File, Request, UploadFile
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.runner import analyze_photo
from app.api.deps import enforce_rate_limit, get_current_user, get_db
from app.core.errors import AppError
from app.core.time import kst_today
from app.models import Photo, User
from app.photos.processing import InvalidImage, Processed, TooManyPixels, process_image

log = logging.getLogger(__name__)
router = APIRouter(prefix="/photos", tags=["photos"])

MAX_FILES = 5
MAX_FILE_BYTES = 10 * 1024 * 1024
UPLOADS_PER_HOUR = 30


class UploadedPhoto(BaseModel):
    id: uuid.UUID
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
    taken_date: date
    date_source: str
    label: str | None
    memo: str | None
    width: int
    height: int
    ai: AiOut
    image_url: str
    thumb_url: str


def _read_limited(f: UploadFile) -> bytes:
    data = f.file.read(MAX_FILE_BYTES + 1)
    if len(data) > MAX_FILE_BYTES:
        raise AppError(413, "FILE_TOO_LARGE", "사진은 한 장에 10MB까지 올릴 수 있습니다.")
    return data


def _process_all(files: list[UploadFile]) -> list[Processed]:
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
    processed = _process_all(files)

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


@router.get("/{photo_id}", response_model=PhotoOut)
def get_photo(
    photo_id: uuid.UUID,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ph = db.scalar(
        select(Photo).where(
            Photo.id == photo_id, Photo.owner_id == user.id, Photo.deleted_at.is_(None)
        )
    )
    if ph is None:  # 남의 사진·없는 사진 모두 같은 404
        raise AppError(404, "PHOTO_NOT_FOUND", "사진을 찾을 수 없습니다.")
    storage = request.app.state.storage
    return PhotoOut(
        id=ph.id,
        status=ph.status,
        visibility=ph.visibility,
        taken_date=ph.taken_date,
        date_source=ph.date_source,
        label=ph.label,
        memo=ph.memo,
        width=ph.width,
        height=ph.height,
        ai=AiOut(
            status=ph.ai_status,
            label=ph.ai_label,
            confidence=ph.ai_confidence,
            suggested_category_ids=ph.ai_category_ids or [],
        ),
        image_url=storage.presign(ph.storage_key),
        thumb_url=storage.presign(ph.thumb_key),
    )
