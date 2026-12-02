"""업로드 직후 백그라운드에서 AI 분석을 실행하고 결과를 검증해 저장한다."""

import logging
import uuid

from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from app.ai.base import LOW_CONFIDENCE, AiOutputError, AiProvider, parse_ai_output
from app.config import Settings
from app.models import Category, Photo

log = logging.getLogger(__name__)


def make_provider(settings: Settings) -> AiProvider | None:
    if settings.ai_provider == "gemini":
        from app.ai.gemini import GeminiProvider

        return GeminiProvider(settings.gemini_api_key.get_secret_value(), settings.gemini_model)
    return None


def analyze_photo(
    session_factory: sessionmaker, provider: AiProvider, photo_id: uuid.UUID, image: bytes
) -> None:
    """image는 EXIF를 지운 저장본이다(GPS가 외부 AI로 나가지 않게)."""
    with session_factory() as db:
        photo = db.get(Photo, photo_id)
        if photo is None:
            return
        mine = {
            str(c.id): c.name
            for c in db.scalars(select(Category).where(Category.owner_id == photo.owner_id))
        }
        db.rollback()  # AI 호출(수 초) 동안 트랜잭션을 열어 두지 않는다

        try:
            result = parse_ai_output(provider.analyze(image, list(mine.items())))
        except AiOutputError:
            log.warning("AI 응답 형식 오류 photo=%s", photo_id)
            result = None
        except Exception:  # 타임아웃·네트워크·공급자 오류 모두 실패로 처리(사용자가 직접 입력)
            log.exception("AI 호출 실패 photo=%s", photo_id)
            result = None

        photo = db.scalar(select(Photo).where(Photo.id == photo_id).with_for_update())
        if photo is None or photo.status != "draft" or photo.ai_status != "pending":
            return  # 그 사이 확정·삭제됐으면 덮어쓰지 않는다
        if result is None:
            photo.ai_status = "failed"
        else:
            photo.ai_label = result.label
            photo.ai_confidence = result.confidence
            # 남의 카테고리(또는 없는 id) 추천은 버린다
            photo.ai_category_ids = [uuid.UUID(i) for i in result.category_ids if i in mine]
            photo.ai_status = "done" if result.confidence >= LOW_CONFIDENCE else "low_confidence"
        db.commit()
