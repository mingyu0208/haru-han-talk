"""전체 공개 피드 통합 테스트.

docs/04-plan.md 9단계 완료 기준: 차단 관계 사진 제외 / followers·private 사진 미포함
"""

import pytest

from tests.test_authz_matrix import accept_all, follow, publish
from tests.test_image_processing import jpeg_with_exif
from tests.test_photos_upload_api import upload, user

pytestmark = pytest.mark.db

FEED = "/api/v1/feed/public"


def feed_ids(c, h, **params) -> list[str]:
    r = c.get(FEED, params=params, headers=h)
    assert r.status_code == 200
    return [p["id"] for p in r.json()["photos"]]


def test_only_public_published_photos(auth_client):
    owner = user(auth_client, "owner_01")
    fr = user(auth_client, "friend_01")
    follow(auth_client, fr, "owner_01")
    accept_all(auth_client, owner)  # 친구여도 피드에는 public만
    public = publish(auth_client, owner, "public")
    for v in ("followers", "private", "hidden"):
        publish(auth_client, owner, v)
    upload(auth_client, owner, jpeg_with_exif())  # draft
    deleted = publish(auth_client, owner, "public")
    auth_client.delete(f"/api/v1/photos/{deleted}", headers=owner)

    assert feed_ids(auth_client, fr) == [public]
    item = auth_client.get(FEED, headers=fr).json()["photos"][0]
    assert item["owner"]["handle"] == "owner_01" and item["thumb_url"].startswith("signed://")


@pytest.mark.parametrize("who_blocks", ["owner", "viewer"])
def test_blocked_relation_excluded(auth_client, who_blocks):
    owner = user(auth_client, "owner_01")
    viewer = user(auth_client, "viewer_01")
    other = user(auth_client, "other_01")
    publish(auth_client, owner, "public")
    keep = publish(auth_client, other, "public")
    if who_blocks == "owner":
        auth_client.post("/api/v1/users/viewer_01/block", headers=owner)
    else:
        auth_client.post("/api/v1/users/owner_01/block", headers=viewer)
    assert feed_ids(auth_client, viewer) == [keep]


def test_cursor_pagination_covers_all_without_duplicates(auth_client):
    h = user(auth_client, "owner_01")
    made = [publish(auth_client, h, "public") for _ in range(12)]
    seen, cursor = [], None
    for _ in range(5):
        params = {"limit": 5} | ({"cursor": cursor} if cursor else {})
        body = auth_client.get(FEED, params=params, headers=h).json()
        seen += [p["id"] for p in body["photos"]]
        cursor = body["next_cursor"]
        if cursor is None:
            break
    assert seen == list(reversed(made))  # 최신순, 빠짐·중복 없음


@pytest.mark.parametrize("cursor", ["garbage", "Zm9v", "!!!"])
def test_bad_cursor_400(auth_client, cursor):
    h = user(auth_client)
    r = auth_client.get(FEED, params={"cursor": cursor}, headers=h)
    assert r.status_code == 400 and r.json()["error"]["code"] == "INVALID_CURSOR"


@pytest.mark.parametrize("limit", [0, 51])
def test_limit_bounds_422(auth_client, limit):
    h = user(auth_client)
    assert auth_client.get(FEED, params={"limit": limit}, headers=h).status_code == 422


def test_feed_requires_login(auth_client):
    assert auth_client.get(FEED).status_code == 401
