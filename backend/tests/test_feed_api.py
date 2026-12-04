"""전체 공개 피드 통합 테스트.

docs/04-plan.md 9단계 완료 기준: 차단 관계 사진 제외 / followers·private 사진 미포함
"""

import pytest

from tests.test_authz_matrix import accept_all, follow, publish
from tests.test_categories_api import cats
from tests.test_image_processing import jpeg_with_exif
from tests.test_photos_upload_api import upload, user

pytestmark = pytest.mark.db

FEED = "/api/v1/feed/public"


def feed_ids(c, h, **params) -> list[str]:
    r = c.get(FEED, params=params, headers=h)
    assert r.status_code == 200
    return [p["id"] for post in r.json()["posts"] for p in post["photos"]]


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
    post = auth_client.get(FEED, headers=fr).json()["posts"][0]
    assert post["owner"]["handle"] == "owner_01" and post["count"] == 1
    assert post["photos"][0]["thumb_url"].startswith("signed://")


def test_feed_items_carry_full_media_urls(auth_client):
    """피드를 화면 가득 넘겨 보려면 썸네일이 아니라 원본·영상 주소가 필요하다."""
    owner = user(auth_client, "owner_01")
    viewer = user(auth_client, "viewer_01")
    publish(auth_client, owner, "public")
    item = auth_client.get(FEED, headers=viewer).json()["posts"][0]["photos"][0]
    assert item["image_url"].startswith("signed://")
    assert item["video_url"] is None
    assert item["duration_ms"] is None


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


def publish_on(c, h, day: str, label="기록") -> str:
    pid = upload(c, h, jpeg_with_exif(taken=None)).json()["photos"][0]["id"]
    body = {
        "label": label,
        "category_ids": [cats(c, h)["햄버거"]["id"]],
        "taken_date": day,
        "visibility": "public",
    }
    assert c.post(f"/api/v1/photos/{pid}/confirm", json=body, headers=h).status_code == 200
    return pid


def posts(c, h, **params) -> list[dict]:
    return c.get(FEED, params=params, headers=h).json()["posts"]


def test_same_person_same_day_is_one_post_in_upload_order(auth_client):
    a = user(auth_client, "owner_01")
    b = user(auth_client, "owner_02")
    a1 = publish_on(auth_client, a, "2026-11-10", "아침")
    a2 = publish_on(auth_client, a, "2026-11-10", "점심")
    b1 = publish_on(auth_client, b, "2026-11-10")  # 같은 날이라도 다른 사람은 따로
    a3 = publish_on(auth_client, a, "2026-11-11")  # 같은 사람이라도 다른 날은 따로
    a4 = publish_on(auth_client, a, "2026-11-10", "저녁")  # 예전 날짜에 더 올리면 그 묶음이 위로

    got = [
        (p["owner"]["handle"], p["taken_date"], [x["id"] for x in p["photos"]], p["count"])
        for p in posts(auth_client, b)
    ]
    assert got == [
        ("owner_01", "2026-11-10", [a1, a2, a4], 3),
        ("owner_01", "2026-11-11", [a3], 1),
        ("owner_02", "2026-11-10", [b1], 1),
    ]


def test_post_only_contains_photos_viewer_may_see(auth_client):
    a = user(auth_client, "owner_01")
    v = user(auth_client, "viewer_01")
    keep = publish_on(auth_client, a, "2026-11-10")
    other = publish_on(auth_client, a, "2026-11-10")
    auth_client.patch(f"/api/v1/photos/{other}", json={"visibility": "followers"}, headers=a)
    (post,) = posts(auth_client, v)
    assert [x["id"] for x in post["photos"]] == [keep] and post["count"] == 1


def test_post_photo_cap(auth_client, monkeypatch):
    from app.api import feed

    monkeypatch.setattr(feed, "MAX_PER_POST", 2)
    a = user(auth_client, "owner_01")
    made = [publish_on(auth_client, a, "2026-11-10") for _ in range(3)]
    (post,) = posts(auth_client, a)
    assert [x["id"] for x in post["photos"]] == made[:2] and post["count"] == 3


def test_cursor_pagination_covers_all_groups_without_duplicates(auth_client):
    h = user(auth_client, "owner_01")
    days = [f"2026-10-{d:02d}" for d in range(1, 13)]
    for d in days:
        publish_on(auth_client, h, d)
        publish_on(auth_client, h, d)  # 하루 두 장: 페이지가 나뉘어도 묶음은 안 갈라져야 함
    seen, cursor = [], None
    for _ in range(5):
        params = {"limit": 5} | ({"cursor": cursor} if cursor else {})
        body = auth_client.get(FEED, params=params, headers=h).json()
        assert all(p["count"] == 2 and len(p["photos"]) == 2 for p in body["posts"])
        seen += [p["taken_date"] for p in body["posts"]]
        cursor = body["next_cursor"]
        if cursor is None:
            break
    assert seen == list(reversed(days))  # 최근 올린 순, 빠짐·중복 없음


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
