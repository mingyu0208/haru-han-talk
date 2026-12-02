from pydantic import BaseModel

from tests.conftest import make_client, make_settings


def test_security_headers_on_every_response(client):
    for path in ("/api/v1/health", "/api/v1/does-not-exist"):
        r = client.get(path)
        assert r.headers["X-Content-Type-Options"] == "nosniff"
        assert r.headers["X-Frame-Options"] == "DENY"
        assert r.headers["Cache-Control"] == "no-store"
        assert "default-src 'none'" in r.headers["Content-Security-Policy"]
        assert r.headers["X-Request-ID"]


def test_forged_request_id_is_replaced(client):
    r = client.get("/api/v1/health", headers={"X-Request-ID": "bad id\r\nX-Evil: 1"})
    assert r.headers["X-Request-ID"] != "bad id\r\nX-Evil: 1"
    assert len(r.headers["X-Request-ID"]) == 32


def test_404_uses_common_error_format(client):
    r = client.get("/api/v1/nope")
    assert r.status_code == 404
    assert r.json()["error"]["code"] == "NOT_FOUND"


def test_unhandled_exception_hides_internal_detail():
    c = make_client(make_settings())

    @c.app.get("/api/v1/_boom")
    def boom():
        raise RuntimeError("db password=hunter2 at 10.0.0.5")

    r = c.get("/api/v1/_boom")
    assert r.status_code == 500
    assert r.json()["error"]["code"] == "INTERNAL_ERROR"
    assert "hunter2" not in r.text
    assert "10.0.0.5" not in r.text
    assert r.json()["error"]["request_id"] == r.headers["X-Request-ID"]


def test_validation_error_does_not_echo_user_input():
    c = make_client(make_settings())

    class Body(BaseModel):
        age: int

    @c.app.post("/api/v1/_echo")
    def echo(body: Body):
        return body

    r = c.post("/api/v1/_echo", json={"age": "<script>alert(1)</script>"})
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "VALIDATION_ERROR"
    assert "<script>" not in r.text


def test_api_docs_disabled_in_prod():
    dev = make_client(make_settings(app_env="dev"))
    prod = make_client(make_settings(app_env="prod"))
    assert dev.get("/api/v1/openapi.json").status_code == 200
    assert prod.get("/api/v1/openapi.json").status_code == 404
    assert prod.get("/api/v1/docs").status_code == 404


def test_cors_allows_only_configured_origin(client):
    ok = client.options(
        "/api/v1/health",
        headers={"Origin": "http://localhost:8080", "Access-Control-Request-Method": "GET"},
    )
    bad = client.options(
        "/api/v1/health",
        headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "GET"},
    )
    assert ok.headers.get("access-control-allow-origin") == "http://localhost:8080"
    assert "access-control-allow-origin" not in bad.headers
