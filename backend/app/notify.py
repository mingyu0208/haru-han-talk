"""앱 내 알림 생성. 커밋은 호출한 쪽 트랜잭션에서 함께 한다."""

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.authz import blocked_between
from app.models import Notification


def notify(
    db: Session,
    recipient_id: uuid.UUID,
    actor_id: uuid.UUID,
    type_: str,
    photo_id: uuid.UUID | None = None,
    comment_id: uuid.UUID | None = None,
) -> None:
    if recipient_id == actor_id:  # 내 행동은 나에게 알리지 않는다
        return
    if db.scalar(select(blocked_between(recipient_id, actor_id))):  # 차단 관계면 만들지 않음
        return
    db.add(
        Notification(
            recipient_id=recipient_id,
            actor_id=actor_id,
            type=type_,
            photo_id=photo_id,
            comment_id=comment_id,
        )
    )
