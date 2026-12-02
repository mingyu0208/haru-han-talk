"""전체 공개 피드용 부분 인덱스 (9단계)

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-02
"""

import sqlalchemy as sa
from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_index(
        "ix_photos_public_feed",
        "photos",
        [sa.text("created_at DESC"), sa.text("id DESC")],
        postgresql_where=sa.text(
            "visibility = 'public' AND status = 'published' AND deleted_at IS NULL"
        ),
        schema="app",
    )


def downgrade() -> None:
    op.drop_index("ix_photos_public_feed", "photos", schema="app")
