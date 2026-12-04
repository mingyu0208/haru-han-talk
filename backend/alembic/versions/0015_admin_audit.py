"""관리자 열람 기록: 관리자가 회원 상세(모든 기록)를 볼 때마다 남긴다

- 아이디를 글자로도 남겨, 회원이 탈퇴해 사용자 행이 지워져도 기록은 남는다(target_user_id는 NULL)

Revision ID: 0015
Revises: 0014
Create Date: 2026-12-04
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import UUID

revision = "0015"
down_revision = "0014"
branch_labels = None
depends_on = None

SCHEMA = "app"


def upgrade() -> None:
    op.create_table(
        "admin_audit",
        sa.Column("id", sa.BigInteger, sa.Identity(), primary_key=True),
        sa.Column(
            "admin_id",
            UUID(as_uuid=True),
            sa.ForeignKey(f"{SCHEMA}.users.id", ondelete="SET NULL"),
        ),
        sa.Column("admin_handle", sa.String(64), nullable=False),
        sa.Column("action", sa.String(20), nullable=False),
        sa.Column(
            "target_user_id",
            UUID(as_uuid=True),
            sa.ForeignKey(f"{SCHEMA}.users.id", ondelete="SET NULL"),
        ),
        sa.Column("target_handle", sa.String(64), nullable=False),
        sa.Column("at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        schema=SCHEMA,
    )
    op.create_index("ix_admin_audit_at", "admin_audit", ["at"], schema=SCHEMA)


def downgrade() -> None:
    op.drop_table("admin_audit", schema=SCHEMA)
