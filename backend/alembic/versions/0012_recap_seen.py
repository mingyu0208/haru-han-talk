"""월말 모아보기: 새 달 카드를 이미 본 달(계정에 저장해 기기끼리 공유)

- users.recap_seen_month: 'YYYY-MM'. 이 달까지의 모아보기 카드는 다시 띄우지 않는다

Revision ID: 0012
Revises: 0011
Create Date: 2026-12-04
"""

import sqlalchemy as sa
from alembic import op

revision = "0012"
down_revision = "0011"
branch_labels = None
depends_on = None

SCHEMA = "app"


def upgrade() -> None:
    op.add_column("users", sa.Column("recap_seen_month", sa.String(7)), schema=SCHEMA)
    op.create_check_constraint(
        "ck_users_recap_seen_month",
        "users",
        "recap_seen_month ~ '^[0-9]{4}-(0[1-9]|1[0-2])$'",
        schema=SCHEMA,
    )


def downgrade() -> None:
    op.drop_constraint("ck_users_recap_seen_month", "users", schema=SCHEMA)
    op.drop_column("users", "recap_seen_month", schema=SCHEMA)
