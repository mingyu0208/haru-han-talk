"""커서 페이지네이션: (created_at, id) 를 불투명 문자열로 주고받는다."""

import base64
import uuid
from datetime import UTC, datetime

from app.core.errors import AppError


def encode_cursor(created_at: datetime, row_id: uuid.UUID) -> str:
    return base64.urlsafe_b64encode(f"{created_at.isoformat()}|{row_id}".encode()).decode()


def decode_cursor(cursor: str) -> tuple[datetime, uuid.UUID]:
    try:
        ts, row_id = base64.urlsafe_b64decode(cursor.encode()).decode().split("|")
        dt = datetime.fromisoformat(ts)
        return (dt if dt.tzinfo else dt.replace(tzinfo=UTC)), uuid.UUID(row_id)
    except Exception:  # 형식이 틀린 커서는 모두 같은 400
        raise AppError(400, "INVALID_CURSOR", "잘못된 페이지 정보입니다.") from None
