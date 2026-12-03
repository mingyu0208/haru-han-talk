"""연속 기록·기록 알림: 게시 시각, 알림 켜기, 푸시 구독, 알림 보낸 기록

- photos.published_at: 연속 기록은 촬영일이 아니라 '게시한 순간(KST 날짜)'으로 센다
- reminder_log: (사용자, 날짜, 시각) 하나에 알림 1번만 — 작업이 재시작돼도 중복 전송 없음

Revision ID: 0011
Revises: 0010
Create Date: 2026-12-03
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import UUID

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None

SCHEMA = "app"


def upgrade() -> None:
    op.add_column("photos", sa.Column("published_at", sa.DateTime(timezone=True)), schema=SCHEMA)
    op.execute("UPDATE app.photos SET published_at = created_at WHERE status <> 'draft'")
    op.create_index(
        "ix_photos_owner_published", "photos", ["owner_id", "published_at"], schema=SCHEMA
    )
    op.add_column(
        "users",
        sa.Column("reminders_enabled", sa.Boolean(), nullable=False, server_default="true"),
        schema=SCHEMA,
    )
    op.create_table(
        "push_subscriptions",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "user_id",
            UUID(as_uuid=True),
            sa.ForeignKey(f"{SCHEMA}.users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("endpoint", sa.String(1000), nullable=False, unique=True),
        sa.Column("p256dh", sa.String(200), nullable=False),
        sa.Column("auth", sa.String(100), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column("last_success_at", sa.DateTime(timezone=True)),
        schema=SCHEMA,
    )
    op.create_index("ix_push_subscriptions_user", "push_subscriptions", ["user_id"], schema=SCHEMA)
    op.create_table(
        "reminder_log",
        sa.Column(
            "user_id",
            UUID(as_uuid=True),
            sa.ForeignKey(f"{SCHEMA}.users.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("day", sa.Date(), primary_key=True),
        sa.Column("slot", sa.SmallInteger(), primary_key=True),
        sa.Column(
            "sent_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.CheckConstraint("slot IN (21, 23)", name="ck_reminder_log_slot"),
        schema=SCHEMA,
    )


def downgrade() -> None:
    op.drop_table("reminder_log", schema=SCHEMA)
    op.drop_index("ix_push_subscriptions_user", "push_subscriptions", schema=SCHEMA)
    op.drop_table("push_subscriptions", schema=SCHEMA)
    op.drop_column("users", "reminders_enabled", schema=SCHEMA)
    op.drop_index("ix_photos_owner_published", "photos", schema=SCHEMA)
    op.drop_column("photos", "published_at", schema=SCHEMA)
