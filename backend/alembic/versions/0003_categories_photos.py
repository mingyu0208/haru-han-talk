"""categories, photos, photo_categories (3단계 카테고리)

photos는 4단계(업로드)에서 쓰지만, 카테고리 삭제 시 사진을 미분류로 옮기는 규칙을
지금 검증하려면 필요해서 ERD 그대로 함께 만든다.

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-02
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import UUID

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None

SCHEMA = "app"
DEFAULT_CATEGORIES = ["햄버거", "피자", "치킨", "여행/나들이", "등산", "러닝"]
SYSTEM_CATEGORY = "미분류"


def _owner_fk() -> sa.Column:
    return sa.Column(
        "owner_id",
        UUID(as_uuid=True),
        sa.ForeignKey(f"{SCHEMA}.users.id", ondelete="CASCADE"),
        nullable=False,
    )


def upgrade() -> None:
    op.create_table(
        "categories",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        _owner_fk(),
        sa.Column("name", sa.String(20), nullable=False),
        sa.Column("is_system", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.UniqueConstraint("owner_id", "name", name="uq_categories_owner_name"),
        sa.UniqueConstraint("id", "owner_id", name="uq_categories_id_owner"),  # 복합 FK 대상
        # 줄바꿈·널 등 제어문자 금지 + 길이 (입력 검증 이중화)
        sa.CheckConstraint(
            "char_length(name) BETWEEN 1 AND 20 AND name !~ '[[:cntrl:]]'",
            name="ck_categories_name",
        ),
        schema=SCHEMA,
    )
    # 사용자마다 시스템 카테고리(미분류)는 정확히 하나
    op.create_index(
        "uq_categories_one_system_per_owner",
        "categories",
        ["owner_id"],
        unique=True,
        postgresql_where=sa.text("is_system"),
        schema=SCHEMA,
    )

    op.create_table(
        "photos",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        _owner_fk(),
        sa.Column("storage_key", sa.String(64), nullable=False),
        sa.Column("thumb_key", sa.String(64), nullable=False),
        sa.Column("width", sa.Integer, nullable=False),
        sa.Column("height", sa.Integer, nullable=False),
        sa.Column("taken_date", sa.Date, nullable=False),
        sa.Column("date_source", sa.String(10), nullable=False),
        sa.Column("label", sa.String(50)),
        sa.Column("memo", sa.String(500)),
        sa.Column("ai_status", sa.String(20), nullable=False, server_default="pending"),
        sa.Column("ai_label", sa.String(50)),
        sa.Column("ai_confidence", sa.REAL),
        sa.Column("visibility", sa.String(10), nullable=False, server_default="private"),
        sa.Column("visibility_before_hide", sa.String(10)),
        sa.Column("status", sa.String(10), nullable=False, server_default="draft"),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column("deleted_at", sa.DateTime(timezone=True)),
        sa.UniqueConstraint("storage_key", name="uq_photos_storage_key"),
        sa.UniqueConstraint("id", "owner_id", name="uq_photos_id_owner"),
        sa.CheckConstraint("width > 0 AND height > 0", name="ck_photos_size"),
        sa.CheckConstraint(
            "date_source IN ('exif','upload','manual')", name="ck_photos_date_source"
        ),
        sa.CheckConstraint(
            "ai_status IN ('pending','done','low_confidence','failed','disabled')",
            name="ck_photos_ai_status",
        ),
        sa.CheckConstraint(
            "ai_confidence IS NULL OR ai_confidence BETWEEN 0 AND 1", name="ck_photos_ai_conf"
        ),
        sa.CheckConstraint(
            "visibility IN ('public','followers','private')", name="ck_photos_visibility"
        ),
        sa.CheckConstraint(
            "visibility_before_hide IS NULL OR visibility_before_hide IN ('public','followers')",
            name="ck_photos_visibility_before_hide",
        ),
        sa.CheckConstraint("status IN ('draft','published')", name="ck_photos_status"),
        sa.CheckConstraint("memo IS NULL OR char_length(memo) <= 500", name="ck_photos_memo"),
        schema=SCHEMA,
    )
    op.create_index(
        "ix_photos_calendar",
        "photos",
        ["owner_id", "taken_date"],
        postgresql_where=sa.text("deleted_at IS NULL AND status = 'published'"),
        schema=SCHEMA,
    )

    op.create_table(
        "photo_categories",
        sa.Column("photo_id", UUID(as_uuid=True), primary_key=True),
        sa.Column("category_id", UUID(as_uuid=True), primary_key=True),
        sa.Column("owner_id", UUID(as_uuid=True), nullable=False),
        # 사진과 카테고리의 주인이 같아야 한다: 남의 카테고리를 내 사진에 붙이는 IDOR를 DB가 거부
        sa.ForeignKeyConstraint(
            ["photo_id", "owner_id"],
            [f"{SCHEMA}.photos.id", f"{SCHEMA}.photos.owner_id"],
            ondelete="CASCADE",
            name="fk_photo_categories_photo_owner",
        ),
        sa.ForeignKeyConstraint(
            ["category_id", "owner_id"],
            [f"{SCHEMA}.categories.id", f"{SCHEMA}.categories.owner_id"],
            ondelete="CASCADE",
            name="fk_photo_categories_category_owner",
        ),
        schema=SCHEMA,
    )
    op.create_index(
        "ix_photo_categories_category_id", "photo_categories", ["category_id"], schema=SCHEMA
    )

    # 2단계에서 이미 가입한 사용자에게도 기본 카테고리를 만든다.
    insert = sa.text(
        "INSERT INTO app.categories (id, owner_id, name, is_system)"
        " SELECT gen_random_uuid(), id, :name, :is_system FROM app.users"
    )
    bind = op.get_bind()
    for name in DEFAULT_CATEGORIES:
        bind.execute(insert, {"name": name, "is_system": False})
    bind.execute(insert, {"name": SYSTEM_CATEGORY, "is_system": True})


def downgrade() -> None:
    op.drop_table("photo_categories", schema=SCHEMA)
    op.drop_table("photos", schema=SCHEMA)
    op.drop_table("categories", schema=SCHEMA)
