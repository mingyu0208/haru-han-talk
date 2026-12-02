"""baseline: 스키마 기준점 (테이블은 2단계부터 추가)

Revision ID: 0001
Revises:
Create Date: 2026-12-02
"""

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    # 1단계는 마이그레이션 파이프라인(소유자 계정 → app 스키마)이 동작하는지만 확인한다.
    pass


def downgrade() -> None:
    pass
