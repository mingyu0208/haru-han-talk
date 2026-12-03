"""프로필: 소개 글, 비공개 계정, 프로필 사진

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-03
"""

import sqlalchemy as sa
from alembic import op

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None

SCHEMA = "app"


def upgrade() -> None:
    op.add_column(
        "users", sa.Column("bio", sa.Text(), nullable=False, server_default=""), schema=SCHEMA
    )
    # 비공개 계정: 수락한 팔로워만 기록을 본다(전체 공개 사진 포함). 판단은 app/authz.py
    op.add_column(
        "users",
        sa.Column("is_private", sa.Boolean(), nullable=False, server_default=sa.false()),
        schema=SCHEMA,
    )
    op.add_column("users", sa.Column("avatar_key", sa.String(64)), schema=SCHEMA)
    op.create_check_constraint(
        "ck_users_bio_len", "users", "char_length(bio) <= 150", schema=SCHEMA
    )


def downgrade() -> None:
    op.drop_constraint("ck_users_bio_len", "users", schema=SCHEMA)
    op.drop_column("users", "avatar_key", schema=SCHEMA)
    op.drop_column("users", "is_private", schema=SCHEMA)
    op.drop_column("users", "bio", schema=SCHEMA)
