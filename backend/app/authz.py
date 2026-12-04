"""누가 무엇을 볼 수 있는가 — 권한 판단은 이 파일 한 곳에서만 한다.

- 주인: 자기 사진 전부(삭제된 것 제외)
- 차단 관계(어느 방향이든): 서로의 존재 자체가 보이지 않음
- 친구 = 주인이 수락한 팔로워: 게시된 public·followers
- 그 밖(모르는 사람, 요청 대기, 주인이 나를 팔로우할 뿐인 경우): 게시된 public
  단, 주인이 비공개 계정이면 public도 친구에게만
전수 검증: tests/test_authz_matrix.py
"""

import uuid

from sqlalchemy import ColumnElement, and_, exists, not_, or_, select
from sqlalchemy.orm import aliased

from app.models import Block, Friendship, Photo, User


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


def owner_is_private(owner_id: ColumnElement | uuid.UUID):
    """사진 주인이 비공개 계정인가.

    별칭을 쓴다: 바깥 쿼리가 users를 조인하고 있으면(피드 등) SQLAlchemy가 자동으로
    바깥 users에 묶어(correlate) 엉뚱한 사람의 값을 볼 수 있기 때문.
    """
    owner = aliased(User)
    return exists().where(owner.id == owner_id, owner.is_private.is_(True))


def visible_photos(viewer_id: uuid.UUID) -> ColumnElement[bool]:
    """viewer가 볼 수 있는 사진 조건(삭제된 사진은 항상 제외)."""
    friend = is_friend_of_owner(viewer_id, Photo.owner_id)
    others = and_(
        Photo.status == "published",
        not_(blocked_between(viewer_id, Photo.owner_id)),
        or_(
            # 전체 공개라도 주인이 비공개 계정이면 친구만
            and_(Photo.visibility == "public", or_(not_(owner_is_private(Photo.owner_id)), friend)),
            and_(Photo.visibility == "followers", friend),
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


def chat_allowed(a: uuid.UUID, b: uuid.UUID):
    """메신저로 보낼 수 있는가: 서로 팔로우(양쪽 수락)이고 차단이 없을 때만."""
    return and_(
        a != b,
        is_friend_of_owner(a, b),
        is_friend_of_owner(b, a),
        not_(blocked_between(a, b)),
    )


def mutual_friend_ids(me_id: uuid.UUID):
    """나와 서로 팔로우(양쪽 수락)인 사람들의 id(차단 관계 제외)."""
    back = aliased(Friendship)
    return select(Friendship.followee_id).where(
        Friendship.follower_id == me_id,
        Friendship.status == "accepted",
        exists().where(
            back.follower_id == Friendship.followee_id,
            back.followee_id == me_id,
            back.status == "accepted",
        ),
        not_(blocked_between(me_id, Friendship.followee_id)),
    )
