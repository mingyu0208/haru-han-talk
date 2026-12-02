import pytest
from fastapi.testclient import TestClient

from app.config import Settings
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
