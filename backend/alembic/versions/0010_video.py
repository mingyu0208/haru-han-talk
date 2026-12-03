"""영상 기록: 사진 표에 종류·영상 파일·길이 추가

영상도 '기록'이라 공개 범위·달력·피드·좋아요·댓글·삭제 규칙을 사진과 그대로 같이 쓴다.
storage_key/thumb_key 는 영상의 첫 화면(포스터) 사진이다.

Revision ID: 0010
Revises: 0009
Create Date: 2026-12-03
"""

import sqlalchemy as sa
from alembic import op

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None

SCHEMA = "app"


def upgrade() -> None:
    op.add_column(
        "photos",
        sa.Column("media_type", sa.String(5), nullable=False, server_default="image"),
        schema=SCHEMA,
    )
    op.add_column("photos", sa.Column("video_key", sa.String(64)), schema=SCHEMA)
    op.add_column("photos", sa.Column("duration_ms", sa.Integer()), schema=SCHEMA)
    op.create_check_constraint(
        "ck_photos_media_type", "photos", "media_type IN ('image','video')", schema=SCHEMA
    )
    # 영상이면 영상 파일과 길이가 반드시 있고, 사진이면 둘 다 없다
    op.create_check_constraint(
        "ck_photos_video_fields",
        "photos",
        "(media_type = 'video') = (video_key IS NOT NULL AND duration_ms IS NOT NULL)"
        " AND (media_type = 'video' OR (video_key IS NULL AND duration_ms IS NULL))",
        schema=SCHEMA,
    )
    op.create_check_constraint(
        "ck_photos_duration", "photos", "duration_ms IS NULL OR duration_ms > 0", schema=SCHEMA
    )


def downgrade() -> None:
    op.drop_constraint("ck_photos_duration", "photos", schema=SCHEMA)
    op.drop_constraint("ck_photos_video_fields", "photos", schema=SCHEMA)
    op.drop_constraint("ck_photos_media_type", "photos", schema=SCHEMA)
    op.drop_column("photos", "duration_ms", schema=SCHEMA)
    op.drop_column("photos", "video_key", schema=SCHEMA)
    op.drop_column("photos", "media_type", schema=SCHEMA)
