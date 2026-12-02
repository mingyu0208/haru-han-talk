"""likes, comments, notifications (8단계)

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-02
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import UUID

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None

S = "app"


def _fk(name: str, table: str, nullable: bool = False) -> sa.Column:
    return sa.Column(
        name,
        UUID(as_uuid=True),
        sa.ForeignKey(f"{S}.{table}.id", ondelete="CASCADE"),
        nullable=nullable,
    )


def _created() -> sa.Column:
    return sa.Column(
        "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
    )


def upgrade() -> None:
    op.create_table(
        "likes",
        _fk("user_id", "users"),
        _fk("photo_id", "photos"),
        _created(),
        sa.PrimaryKeyConstraint("user_id", "photo_id", name="pk_likes"),  # 중복 좋아요 불가
        schema=S,
    )
    op.create_index("ix_likes_photo_id", "likes", ["photo_id"], schema=S)

    op.create_table(
        "comments",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        _fk("photo_id", "photos"),
        _fk("author_id", "users"),
        sa.Column("body", sa.String(300), nullable=False),
        _created(),
        sa.Column("deleted_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint("char_length(body) BETWEEN 1 AND 300", name="ck_comments_body_len"),
        schema=S,
    )
    op.create_index("ix_comments_photo_created", "comments", ["photo_id", "created_at"], schema=S)

    op.create_table(
        "notifications",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        _fk("recipient_id", "users"),
        _fk("actor_id", "users"),
        sa.Column("type", sa.String(20), nullable=False),
        _fk("photo_id", "photos", nullable=True),
        _fk("comment_id", "comments", nullable=True),
        sa.Column("read_at", sa.DateTime(timezone=True)),
        _created(),
        sa.CheckConstraint(
            "type IN ('follow_request','follow_accepted','like','comment')",
            name="ck_notifications_type",
        ),
        sa.CheckConstraint("recipient_id <> actor_id", name="ck_notifications_not_self"),
        schema=S,
    )
    op.create_index(
        "ix_notifications_recipient_created",
        "notifications",
        ["recipient_id", sa.text("created_at DESC")],
        schema=S,
    )


def downgrade() -> None:
    op.drop_table("notifications", schema=S)
    op.drop_table("comments", schema=S)
    op.drop_table("likes", schema=S)
