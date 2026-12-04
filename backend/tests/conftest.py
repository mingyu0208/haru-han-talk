import os
from collections.abc import Iterator
from pathlib import Path

import fakeredis
import pytest
import redis
from alembic import command as alembic_command
from alembic.config import Config as AlembicConfig
from fastapi.testclient import TestClient
from sqlalchemy import make_url, text
from sqlalchemy.orm import Session

from app.config import Settings
from app.db import make_session_factory
from app.factory import create_app

# 아무것도 떠 있지 않은 포트(1)를 가리킨다 → 실제 연결 시도는 즉시 실패한다.
BASE = dict(
    database_url="postgresql+psycopg://u:p@127.0.0.1:1/x",
    redis_url="redis://127.0.0.1:1/0",
    s3_endpoint="http://127.0.0.1:1",
    s3_access_key="test-access",
    s3_secret_key="test-secret",
    jwt_secret="t" * 40,
)


def make_settings(**overrides) -> Settings:
    return Settings(**{"app_env": "test", **BASE, **overrides})


def make_client(settings: Settings, checks: dict | None = None) -> TestClient:
    app = create_app(settings)
    if checks is not None:
        app.state.readiness_checks = checks
    return TestClient(app, raise_server_exceptions=False)


@pytest.fixture
def settings() -> Settings:
    return make_settings()


@pytest.fixture
def client(settings) -> TestClient:
    ok = lambda: True  # noqa: E731
    return make_client(settings, {"database": ok, "redis": ok, "storage": ok})


# ---------- DB 통합 테스트 ----------
# 실제 PostgreSQL이 필요하다. 운영과 같은 계정 분리를 쓴다.
#   TEST_MIGRATION_DATABASE_URL : haru_owner (마이그레이션 실행)
#   TEST_DATABASE_URL           : haru_app   (앱 실행, DML만 가능)
# 둘 중 하나라도 없으면 db 표시 테스트는 건너뛴다(skip 사유가 출력된다).
# Redis는 fakeredis로 대체한다(실제 Redis 동작은 smoke 스크립트에서 확인).

DB_URL = os.environ.get("TEST_DATABASE_URL")
MIGRATION_URL = os.environ.get("TEST_MIGRATION_DATABASE_URL")
BACKEND_DIR = Path(__file__).resolve().parent.parent


def run_alembic(action: str, revision: str) -> None:
    """haru_owner 계정으로 alembic upgrade/downgrade 실행."""
    cfg = AlembicConfig(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    old = os.environ.get("MIGRATION_DATABASE_URL")
    os.environ["MIGRATION_DATABASE_URL"] = MIGRATION_URL
    try:
        getattr(alembic_command, action)(cfg, revision)
    finally:
        if old is None:
            os.environ.pop("MIGRATION_DATABASE_URL", None)
        else:
            os.environ["MIGRATION_DATABASE_URL"] = old


@pytest.fixture(scope="session")
def migrated_db() -> str:
    if not (DB_URL and MIGRATION_URL):
        pytest.skip("TEST_DATABASE_URL / TEST_MIGRATION_DATABASE_URL 미설정: DB 테스트 건너뜀")
    # 테스트는 모든 데이터를 지운다 → 개발·운영 DB를 가리키면 실행 자체를 거부한다.
    for url in (DB_URL, MIGRATION_URL):
        if not make_url(url).database.endswith("_test"):
            pytest.exit(f"테스트 DB 이름은 _test로 끝나야 합니다: {make_url(url).database}", 2)
    run_alembic("upgrade", "head")
    return DB_URL


@pytest.fixture
def db(migrated_db) -> Iterator[Session]:
    """앱과 같은 haru_app 계정 세션. 테스트 전후로 데이터를 비운다.

    haru_app에는 TRUNCATE 권한이 없으므로 DELETE를 쓴다.
    """
    session = make_session_factory(migrated_db)()

    def wipe() -> None:
        session.rollback()
        # 사용자를 지우면 FK CASCADE로 카테고리·사진·토큰도 함께 지워진다.
        session.execute(text("DELETE FROM app.users"))
        # 관리자 열람 기록은 탈퇴 뒤에도 남게(SET NULL) 만들어서 따로 지운다
        session.execute(text("DELETE FROM app.admin_audit"))
        session.commit()

    wipe()
    yield session
    wipe()
    session.close()


@pytest.fixture
def fake_redis() -> fakeredis.FakeRedis:
    return fakeredis.FakeRedis()


class FakeStorage:
    """메모리 저장소. 실제 SeaweedFS 동작(서명 URL, 무단 접근 403)은 smoke-stage4.sh 에서 확인."""

    def __init__(self) -> None:
        self.objects: dict[str, bytes] = {}
        self.fail_after: int | None = None  # n번 저장한 뒤부터 실패(장애 흉내)
        self._puts = 0

    def put(self, key: str, data: bytes, content_type: str) -> None:
        if self.fail_after is not None and self._puts >= self.fail_after:
            raise RuntimeError("storage down")
        self._puts += 1
        self.objects[key] = data

    def delete(self, key: str) -> None:
        self.objects.pop(key, None)

    def presign(self, key: str, seconds: int = 300) -> str:
        return f"signed://{key}?expires={seconds}"


@pytest.fixture
def fake_storage() -> FakeStorage:
    return FakeStorage()


def _auth_client(db_url: str, redis_client, storage=None) -> TestClient:
    app = create_app(make_settings(database_url=db_url))
    app.state.redis = redis_client
    app.state.storage = storage or FakeStorage()
    # Secure 쿠키를 주고받으려면 https 주소여야 한다.
    return TestClient(app, base_url="https://testserver", raise_server_exceptions=False)


@pytest.fixture
def auth_client(db, migrated_db, fake_redis, fake_storage) -> TestClient:
    return _auth_client(migrated_db, fake_redis, fake_storage)


@pytest.fixture
def auth_client_redis_down(db, migrated_db) -> TestClient:
    down = redis.Redis(host="127.0.0.1", port=1, socket_connect_timeout=0.2)
    return _auth_client(migrated_db, down)
