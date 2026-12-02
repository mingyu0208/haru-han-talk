"""누가 어떤 사진을 볼 수 있는가 — 권한 판단은 이 파일 한 곳에서만 한다.

6단계: 주인은 자기 사진 전부, 다른 사람은 게시된 전체 공개 사진만.
7단계(팔로우·차단)에서 친구 공개·차단 규칙을 여기에 더한다.
"""

import uuid

from sqlalchemy import ColumnElement, and_, or_

from app.models import Photo


def visible_photos(viewer_id: uuid.UUID) -> ColumnElement[bool]:
    """viewer가 볼 수 있는 사진 조건(삭제된 사진은 항상 제외)."""
    others = and_(Photo.status == "published", Photo.visibility == "public")
    return and_(Photo.deleted_at.is_(None), or_(Photo.owner_id == viewer_id, others))
