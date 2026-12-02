"""photos.ai_category_ids: AI가 추천한 카테고리(검증 후 내 것만) (5단계)

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-02
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import ARRAY, UUID

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "photos",
        sa.Column(
            "ai_category_ids", ARRAY(UUID(as_uuid=True)), nullable=False, server_default="{}"
        ),
        schema="app",
    )
    op.create_check_constraint(
        "ck_photos_ai_category_ids_len",
        "photos",
        "cardinality(ai_category_ids) <= 3",
        schema="app",
    )


def downgrade() -> None:
    op.drop_constraint("ck_photos_ai_category_ids_len", "photos", schema="app")
    op.drop_column("photos", "ai_category_ids", schema="app")
