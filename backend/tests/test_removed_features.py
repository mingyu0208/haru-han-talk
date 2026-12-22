"""2026-12-22 기능 축소: 없앤 기능의 주소가 실제로 닫혔는지, 예전에 올린 영상은 계속 보이는지."""

import pytest
from sqlalchemy import text

from tests.test_authz_matrix import publish
from tests.test_photos_upload_api import user

API = "/api/v1"
GONE = [
    ("GET", "/feed/public"),
    ("GET", "/feed/stories"),
    ("POST", "/feed/stories/seen"),
    ("GET", "/chats"),
    ("GET", "/chats/unread-count"),
    ("POST", "/chats/someone/messages"),
    ("GET", "/admin/summary"),
    ("GET", "/admin/users"),
    ("GET", "/push/key"),
    ("POST", "/me/push-subscriptions"),
    ("GET", "/me/streak"),
    ("GET", "/users/someone/recap?month=2026-12"),
    ("GET", "/auth/oauth/providers"),
    ("GET", "/auth/oauth/google/start"),
    ("GET", "/auth/oauth/google/callback"),
    ("POST", "/auth/oauth/signup"),
]


@pytest.mark.parametrize("method,path", GONE)
def test_removed_routes_do_not_exist(client, method, path):
    # 401(로그인 필요)이면 주소가 살아 있다는 뜻이다
    assert client.request(method, API + path).status_code == 404


def test_only_expected_route_groups(client):
    paths = client.get(f"{API}/openapi.json").json()["paths"]
    groups = {p.removeprefix(API + "/").split("/")[0] for p in paths}
    assert groups == {"auth", "comments", "health", "me", "photos", "users"}


@pytest.mark.db
def test_video_upload_is_gone(auth_client):
    h = user(auth_client)
    files = {"file": ("a.mp4", b"\x00\x00\x00\x18ftypmp42", "video/mp4")}
    assert auth_client.post(f"{API}/photos/video", files=files, headers=h).status_code in (404, 405)
    r = auth_client.post(
        f"{API}/photos", files={"files": ("a.mp4", b"\x00\x00\x00\x18ftypmp42")}, headers=h
    )
    assert r.status_code == 400  # 사진 올리기로 우회해도 거부


@pytest.mark.db
def test_old_video_still_plays_and_is_deleted_with_its_file(auth_client, db, fake_storage):
    h = user(auth_client)
    pid = publish(auth_client, h, "private")
    db.execute(
        text(
            "UPDATE app.photos SET media_type = 'video', video_key = 'old_video', "
            "duration_ms = 3000 WHERE id = :i"
        ),
        {"i": pid},
    )
    db.commit()
    fake_storage.objects["old_video"] = b"mp4"
    got = auth_client.get(f"{API}/photos/{pid}", headers=h).json()
    day = auth_client.get(f"{API}/users/mingyu_01/days/{got['taken_date']}", headers=h).json()
    assert "old_video" in day["photos"][0]["video_url"]
    assert auth_client.delete(f"{API}/photos/{pid}", headers=h).status_code == 204
    assert "old_video" not in fake_storage.objects
