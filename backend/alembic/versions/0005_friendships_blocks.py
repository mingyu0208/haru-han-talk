"""friendships, blocks (7단계 팔로우·차단)

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-02
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import UUID

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None

SCHEMA = "app"


def _user_fk(name: str) -> sa.Column:
    return sa.Column(
        name,
        UUID(as_uuid=True),
        sa.ForeignKey(f"{SCHEMA}.users.id", ondelete="CASCADE"),
        nullable=False,
    )


def upgrade() -> None:
    op.create_table(
        "friendships",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        _user_fk("follower_id"),
        _user_fk("followee_id"),
        sa.Column("status", sa.String(10), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column("accepted_at", sa.DateTime(timezone=True)),
        sa.UniqueConstraint("follower_id", "followee_id", name="uq_friendships_pair"),
        sa.CheckConstraint("follower_id <> followee_id", name="ck_friendships_not_self"),
        sa.CheckConstraint("status IN ('pending','accepted')", name="ck_friendships_status"),
        sa.CheckConstraint(
            "(status = 'accepted') = (accepted_at IS NOT NULL)", name="ck_friendships_accepted_at"
        ),
        schema=SCHEMA,
    )
    op.create_index(
        "ix_friendships_followee_status", "friendships", ["followee_id", "status"], schema=SCHEMA
    )
    op.create_table(
        "blocks",
        _user_fk("blocker_id"),
        _user_fk("blocked_id"),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.PrimaryKeyConstraint("blocker_id", "blocked_id", name="pk_blocks"),
        sa.CheckConstraint("blocker_id <> blocked_id", name="ck_blocks_not_self"),
        schema=SCHEMA,
    )
    op.create_index("ix_blocks_blocked_id", "blocks", ["blocked_id"], schema=SCHEMA)


def downgrade() -> None:
    op.drop_table("blocks", schema=SCHEMA)
    op.drop_table("friendships", schema=SCHEMA)
