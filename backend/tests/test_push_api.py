"""웹 푸시: 공개키·구독 등록/삭제 API와 전송 함수."""

import base64
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from pywebpush import WebPushException
from sqlalchemy import text

from app.factory import create_app
from app.push import send_push
from app.vapid_keygen import generate
from tests.conftest import FakeStorage, make_settings
from tests.test_photos_upload_api import user

FCM = "https://fcm.googleapis.com/fcm/send/abc"
APPLE = "https://web.push.apple.com/QGx"
KEYS = {
    "p256dh": "BNcRdreALRFXTkOOUHK1EtK2wtaz5Ry4YfYCA_0QTpQtUbVlUls0VJXg7A8u-Ts1XbjhazAkj7I99e8QcYP7DkM",  # noqa: E501
    "auth": "tBHItJI5svbpez7KI4CCXg",
}
SUB = "/api/v1/me/push-subscriptions"


def b64d(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


@pytest.fixture
def vapid():
    priv, pub = generate()
    return {"vapid_private_key": priv, "vapid_public_key": pub}


@pytest.fixture
def push_client(db, migrated_db, fake_redis, vapid) -> TestClient:
    app = create_app(make_settings(database_url=migrated_db, **vapid))
    app.state.redis = fake_redis
    app.state.storage = FakeStorage()
    return TestClient(app, base_url="https://testserver", raise_server_exceptions=False)


def sub(c, h, endpoint=FCM, keys=KEYS):
    return c.post(SUB, json={"endpoint": endpoint, "keys": keys}, headers=h)


def endpoints(db) -> list[str]:
    return list(db.scalars(text("SELECT endpoint FROM app.push_subscriptions ORDER BY created_at")))


def test_keygen_formats():
    priv, pub = generate()
    assert len(b64d(priv)) == 32 and len(b64d(pub)) == 65 and b64d(pub)[0] == 4
    assert "=" not in priv + pub


@pytest.mark.db
def test_key_404_when_disabled(auth_client):
    h = user(auth_client)
    r = auth_client.get("/api/v1/push/key", headers=h)
    assert r.status_code == 404 and r.json()["error"]["code"] == "PUSH_DISABLED"


@pytest.mark.db
def test_key_returned_when_enabled(push_client, vapid):
    h = user(push_client)
    assert push_client.get("/api/v1/push/key").status_code == 401
    r = push_client.get("/api/v1/push/key", headers=h)
    assert r.status_code == 200 and r.json() == {"public_key": vapid["vapid_public_key"]}


@pytest.mark.db
def test_subscribe_requires_login(push_client):
    assert push_client.post(SUB, json={"endpoint": FCM, "keys": KEYS}).status_code == 401


@pytest.mark.db
@pytest.mark.parametrize(
    "endpoint",
    [
        "http://fcm.googleapis.com/fcm/send/abc",  # https 아님
        "https://evil.example/x",  # 허용 목록 밖
        "https://fcm.googleapis.com.evil.example/x",
        "https://fcm.googleapis.com:8443/x",  # 다른 포트
        "https://user@fcm.googleapis.com/x",
        "https://notify.windows.com.evil/x",
        "https://" + "a" * 1000 + ".notify.windows.com/x",  # 너무 김
    ],
)
def test_subscribe_rejects_bad_endpoint(push_client, db, endpoint):
    h = user(push_client)
    assert sub(push_client, h, endpoint).status_code == 422
    assert endpoints(db) == []


@pytest.mark.db
def test_subscribe_rejects_bad_keys(push_client):
    h = user(push_client)
    assert sub(push_client, h, keys={"p256dh": "x" * 201, "auth": "a"}).status_code == 422
    assert sub(push_client, h, keys={"p256dh": "a b", "auth": "a"}).status_code == 422


@pytest.mark.db
def test_subscribe_accepts_known_services(push_client, db):
    h = user(push_client)
    for e in (
        FCM,
        APPLE,
        "https://wns2-par02p.notify.windows.com/w/?token=x",
        "https://updates.push.services.mozilla.com/wpush/v2/x",
    ):
        assert sub(push_client, h, e).status_code == 204
    assert len(endpoints(db)) == 4


@pytest.mark.db
def test_subscribe_limit_5_drops_oldest(push_client, db):
    h = user(push_client)
    for i in range(6):
        assert sub(push_client, h, f"{FCM}{i}").status_code == 204
    assert endpoints(db) == [f"{FCM}{i}" for i in range(1, 6)]


@pytest.mark.db
def test_resubscribe_same_endpoint_moves_owner(push_client, db):
    a = user(push_client, "mingyu_01")
    b = user(push_client, "other_02")
    sub(push_client, a)
    assert sub(push_client, b).status_code == 204
    owner = db.scalar(
        text("SELECT u.handle FROM app.push_subscriptions s JOIN app.users u ON u.id = s.user_id")
    )
    assert owner == "other_02" and len(endpoints(db)) == 1


@pytest.mark.db
def test_delete_only_own(push_client, db):
    a = user(push_client, "mingyu_01")
    b = user(push_client, "other_02")
    sub(push_client, a)
    r = push_client.request("DELETE", SUB, json={"endpoint": FCM}, headers=b)
    assert r.status_code == 204 and endpoints(db) == [FCM]
    r = push_client.request("DELETE", SUB, json={"endpoint": FCM}, headers=a)
    assert r.status_code == 204 and endpoints(db) == []


# ---------- 전송 함수 ----------


def fake_sub(endpoint=FCM):
    return SimpleNamespace(endpoint=endpoint, p256dh=KEYS["p256dh"], auth=KEYS["auth"])


def push_settings():
    priv, pub = generate()
    return make_settings(vapid_private_key=priv, vapid_public_key=pub)


def raise_status(code):
    def fn(**kw):
        raise WebPushException("x", response=SimpleNamespace(status_code=code))

    return fn


@pytest.mark.parametrize("code", [404, 410])
def test_send_push_gone(monkeypatch, code):
    monkeypatch.setattr("app.push.webpush", raise_status(code))
    assert send_push(push_settings(), fake_sub(), {"title": "t"}) == "gone"


def test_send_push_error_does_not_raise(monkeypatch):
    monkeypatch.setattr("app.push.webpush", raise_status(500))
    assert send_push(push_settings(), fake_sub(), {"title": "t"}) == "error"

    def boom(**kw):
        raise ConnectionError("down")

    monkeypatch.setattr("app.push.webpush", boom)
    assert send_push(push_settings(), fake_sub(), {"title": "t"}) == "error"


def test_send_push_ok_passes_claims_and_timeout(monkeypatch):
    seen = {}

    def ok(**kw):
        seen.update(kw)

    monkeypatch.setattr("app.push.webpush", ok)
    assert send_push(push_settings(), fake_sub(), {"title": "t"}) == "ok"
    assert seen["subscription_info"]["endpoint"] == FCM
    assert seen["vapid_claims"]["sub"].startswith("mailto:")
    assert seen["timeout"] == 10 and seen["ttl"] > 0
    assert '"title": "t"' in seen["data"] or '"title":"t"' in seen["data"]
