"""친구 메신저: 서로 팔로우한 사람끼리 1:1 글·사진

- 대화방 표는 따로 두지 않고 (보낸 사람, 받는 사람) 쌍으로 묶는다
- 글과 사진 중 하나는 꼭 있어야 한다(CHECK)
- 사용자가 지워지면(탈퇴) 보낸 것·받은 것 모두 CASCADE로 지워진다(파일은 탈퇴 처리에서 지움)

Revision ID: 0016
Revises: 0015
Create Date: 2026-12-04
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import UUID

revision = "0016"
down_revision = "0015"
branch_labels = None
depends_on = None

SCHEMA = "app"


def upgrade() -> None:
    op.create_table(
        "chat_messages",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "sender_id",
            UUID(as_uuid=True),
            sa.ForeignKey(f"{SCHEMA}.users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "recipient_id",
            UUID(as_uuid=True),
            sa.ForeignKey(f"{SCHEMA}.users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("body", sa.String(1000)),
        sa.Column("photo_key", sa.String(64)),
        sa.Column("thumb_key", sa.String(64)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("read_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint("body IS NOT NULL OR photo_key IS NOT NULL", name="chat_has_content"),
        schema=SCHEMA,
    )
    op.create_index(
        "ix_chat_pair_time",
        "chat_messages",
        ["sender_id", "recipient_id", "created_at"],
        schema=SCHEMA,
    )
    op.create_index("ix_chat_unread", "chat_messages", ["recipient_id", "read_at"], schema=SCHEMA)


def downgrade() -> None:
    op.drop_table("chat_messages", schema=SCHEMA)
