"""소셜 로그인(구글·카카오) 연결 + 비밀번호 없는 계정 허용

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-03
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import UUID

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None

SCHEMA = "app"


def upgrade() -> None:
    # 소셜 로그인으로만 가입한 사람은 비밀번호가 없다.
    # 비밀번호 로그인은 늘 실패한다(verify_password가 None 처리).
    op.alter_column("users", "password_hash", nullable=True, schema=SCHEMA)
    op.create_table(
        "social_accounts",
        sa.Column("provider", sa.String(10), nullable=False),
        # 제공자가 주는 사용자 고유 번호(구글 sub, 카카오 id). 이메일은 받지 않는다.
        sa.Column("subject", sa.String(255), nullable=False),
        sa.Column(
            "user_id",
            UUID(as_uuid=True),
            sa.ForeignKey(f"{SCHEMA}.users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.PrimaryKeyConstraint("provider", "subject", name="pk_social_accounts"),
        sa.UniqueConstraint("user_id", "provider", name="uq_social_accounts_user_provider"),
        sa.CheckConstraint("provider IN ('google','kakao')", name="ck_social_accounts_provider"),
        sa.CheckConstraint("length(subject) > 0", name="ck_social_accounts_subject"),
        schema=SCHEMA,
    )


def downgrade() -> None:
    op.drop_table("social_accounts", schema=SCHEMA)
    # 비밀번호 없는 계정이 있으면 되돌릴 수 없다(NOT NULL 위반) → 일부러 실패하게 둔다.
    op.alter_column("users", "password_hash", nullable=False, schema=SCHEMA)
