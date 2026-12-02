"""누가 무엇을 볼 수 있는가 — 권한 판단은 이 파일 한 곳에서만 한다.

- 주인: 자기 사진 전부(삭제된 것 제외)
- 차단 관계(어느 방향이든): 서로의 존재 자체가 보이지 않음
- 친구 = 주인이 수락한 팔로워: 게시된 public·followers
- 그 밖(모르는 사람, 요청 대기, 주인이 나를 팔로우할 뿐인 경우): 게시된 public
전수 검증: tests/test_authz_matrix.py
"""

import uuid

from sqlalchemy import ColumnElement, and_, exists, not_, or_, select

from app.models import Block, Friendship, Photo


def blocked_between(a: ColumnElement | uuid.UUID, b: ColumnElement | uuid.UUID):
    """a와 b 사이에 어느 방향으로든 차단이 있으면 참."""
    return exists().where(
        or_(
            and_(Block.blocker_id == a, Block.blocked_id == b),
            and_(Block.blocker_id == b, Block.blocked_id == a),
        )
    )


def is_friend_of_owner(viewer_id: uuid.UUID, owner_id: ColumnElement | uuid.UUID):
    """viewer가 owner의 수락된 팔로워인가."""
    return exists().where(
        Friendship.follower_id == viewer_id,
        Friendship.followee_id == owner_id,
        Friendship.status == "accepted",
    )


def visible_photos(viewer_id: uuid.UUID) -> ColumnElement[bool]:
    """viewer가 볼 수 있는 사진 조건(삭제된 사진은 항상 제외)."""
    others = and_(
        Photo.status == "published",
        not_(blocked_between(viewer_id, Photo.owner_id)),
        or_(
            Photo.visibility == "public",
            and_(Photo.visibility == "followers", is_friend_of_owner(viewer_id, Photo.owner_id)),
        ),
    )
    return and_(Photo.deleted_at.is_(None), or_(Photo.owner_id == viewer_id, others))


def can_interact(viewer_id: uuid.UUID, photo: Photo, db) -> bool:
    """좋아요·댓글: 본인 또는 친구(주인이 수락한 팔로워)만.

    호출 전에 visible_photos로 볼 수 있는 사진인지 먼저 확인해야 한다.
    """
    if photo.owner_id == viewer_id:
        return True
    return bool(db.scalar(select(is_friend_of_owner(viewer_id, photo.owner_id))))
