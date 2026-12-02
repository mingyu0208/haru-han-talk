from app.api.health import build_checks
from tests.conftest import make_client, make_settings

OK = lambda: True  # noqa: E731
FAIL = lambda: False  # noqa: E731


def test_liveness_ok(client):
    r = client.get("/api/v1/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}


def test_ready_all_ok(client):
    r = client.get("/api/v1/health/ready")
    assert r.status_code == 200
    assert r.json()["checks"] == {"database": "ok", "redis": "ok", "storage": "ok"}


def test_ready_returns_503_when_any_dependency_fails():
    c = make_client(make_settings(), {"database": FAIL, "redis": OK, "storage": OK})
    r = c.get("/api/v1/health/ready")
    assert r.status_code == 503
    assert r.json()["status"] == "unavailable"
    assert r.json()["checks"]["database"] == "fail"


def test_ready_hides_component_detail_in_prod():
    prod = make_settings(app_env="prod")
    c = make_client(prod, {"database": FAIL, "redis": OK, "storage": OK})
    r = c.get("/api/v1/health/ready")
    assert r.status_code == 503
    assert r.json() == {"status": "unavailable"}


def test_real_checks_fail_closed_without_leaking_errors():
    # 실제 구현이 연결 실패 시 예외를 던지지 않고 False를 돌려주는지 (서비스가 없는 포트 사용)
    checks = build_checks(make_settings())
    assert {name: fn() for name, fn in checks.items()} == {
        "database": False,
        "redis": False,
        "storage": False,
    }
    c = make_client(make_settings(), checks)
    r = c.get("/api/v1/health/ready")
    assert r.status_code == 503
    body = r.text
    for leaked in ("127.0.0.1", "Traceback", "OperationalError", "password", "u:p@"):
        assert leaked not in body
