"""프로필(소개·프로필 사진·비공개 계정) 테스트.

비공개 계정은 권한 매트릭스를 다시 돌린다.
수락한 팔로워가 아니면 전체 공개 사진도 보이지 않는다.
"""

import pytest

from tests.test_authz_matrix import accept_all, follow, make_relation, publish, seen_by_action
from tests.test_image_processing import jpeg_with_exif
from tests.test_photos_upload_api import user

pytestmark = pytest.mark.db

API = "/api/v1"

# 비공개 계정 주인의 사진을 볼 수 있는 공개범위
EXPECTED_PRIVATE = {
    "self": {"public", "followers", "private", "hidden"},
    "friend": {"public", "followers"},
    "stranger": set(),
    "pending": set(),
    "reverse": set(),
    "owner_blocked_viewer": set(),
    "viewer_blocked_owner": set(),
}


def set_private(c, h, value=True):
    r = c.patch(f"{API}/me", json={"is_private": value}, headers=h)
    assert r.status_code == 200 and r.json()["is_private"] is value


@pytest.mark.parametrize("visibility", ["public", "followers", "private", "hidden"])
@pytest.mark.parametrize("relation", list(EXPECTED_PRIVATE))
def test_private_account_matrix(auth_client, relation, visibility):
    owner, viewer = make_relation(auth_client, relation)
    pid = publish(auth_client, owner, visibility)
    set_private(auth_client, owner)
    expected = visibility in EXPECTED_PRIVATE[relation]
    assert seen_by_action(auth_client, viewer, pid) == {
        "photo": expected,
        "calendar": expected,
        "day": expected,
        "list": expected,
    }


def test_private_account_hidden_from_public_feed_but_not_friends(auth_client):
    owner, friend = make_relation(auth_client, "friend")
    stranger = user(auth_client, "stranger_1")
    pid = publish(auth_client, owner, "public")
    set_private(auth_client, owner)

    def feed(h):
        body = auth_client.get(f"{API}/feed/public", headers=h).json()
        return [p["id"] for post in body["posts"] for p in post["photos"]]

    assert pid not in feed(stranger)
    assert pid in feed(friend)
    # 다시 공개 계정으로 바꾸면 모두에게 보인다
    set_private(auth_client, owner, False)
    assert pid in feed(stranger)


def test_stranger_cannot_like_or_comment_private_accounts_public_photo(auth_client):
    owner, stranger = make_relation(auth_client, "stranger")
    pid = publish(auth_client, owner, "public")
    set_private(auth_client, owner)
    assert auth_client.put(f"{API}/photos/{pid}/like", headers=stranger).status_code == 404
    r = auth_client.post(f"{API}/photos/{pid}/comments", json={"body": "안녕"}, headers=stranger)
    assert r.status_code == 404


def test_profile_shows_header_but_not_posts_for_private(auth_client):
    owner, stranger = make_relation(auth_client, "stranger")
    publish(auth_client, owner, "public")
    body = {"bio": "치즈버거 좋아함", "is_private": True}
    auth_client.patch(f"{API}/me", json=body, headers=owner)
    p = auth_client.get(f"{API}/users/owner_01", headers=stranger).json()
    assert p["bio"] == "치즈버거 좋아함" and p["is_private"] is True
    assert p["can_view_posts"] is False
    assert p["counts"]["posts"] == 0  # 볼 수 없는 기록은 세지도 않는다

    mine = auth_client.get(f"{API}/users/owner_01", headers=owner).json()
    assert mine["can_view_posts"] is True and mine["counts"]["posts"] == 1


def test_profile_post_count_follows_visibility(auth_client):
    owner, stranger = make_relation(auth_client, "stranger")
    for v in ("public", "public", "followers", "private"):
        publish(auth_client, owner, v)
    p = auth_client.get(f"{API}/users/owner_01", headers=stranger).json()
    assert p["counts"]["posts"] == 2 and p["can_view_posts"] is True


# ---------- 내 정보 수정 ----------


def test_patch_me_only_changes_sent_fields(auth_client):
    h = user(auth_client, "me_user_1")
    r = auth_client.patch(f"{API}/me", json={"bio": "첫 줄\n둘째 줄"}, headers=h).json()
    assert r["bio"] == "첫 줄\n둘째 줄" and r["display_name"] == "민규" and r["is_private"] is False
    r = auth_client.patch(f"{API}/me", json={"display_name": " 새 이름 "}, headers=h).json()
    assert r["display_name"] == "새 이름" and r["bio"] == "첫 줄\n둘째 줄"
    r = auth_client.patch(f"{API}/me", json={"bio": ""}, headers=h).json()
    assert r["bio"] == ""


@pytest.mark.parametrize(
    "body",
    [
        {"bio": "가" * 151},
        {"bio": "a‮b"},  # 글자 방향을 뒤집는 보이지 않는 문자
        {"bio": "a\u0000b"},
        {"bio": "1\n2\n3\n4\n5\n6"},
        {"bio": None},
        {"display_name": None},
        {"display_name": ""},
        {"is_private": None},
        {"is_private": "yes"},
    ],
)
def test_patch_me_rejects_bad_values(auth_client, body):
    h = user(auth_client, "me_user_1")
    assert auth_client.patch(f"{API}/me", json=body, headers=h).status_code == 422


def test_cannot_change_handle_or_others_profile(auth_client):
    a = user(auth_client, "me_user_1")
    user(auth_client, "me_user_2")
    r = auth_client.patch(f"{API}/me", json={"handle": "me_user_2", "bio": "x"}, headers=a).json()
    assert r["handle"] == "me_user_1"  # 모르는 필드는 무시
    b_view = auth_client.get(f"{API}/users/me_user_2", headers=a).json()
    assert b_view["bio"] == ""


# ---------- 프로필 사진 ----------


def put_avatar(c, h, data: bytes, ctype="image/jpeg"):
    return c.put(f"{API}/me/avatar", files={"file": ("a.jpg", data, ctype)}, headers=h)


def test_avatar_upload_replace_delete(auth_client, fake_storage):
    h = user(auth_client, "me_user_1")
    other = user(auth_client, "me_user_2")
    r = put_avatar(auth_client, h, jpeg_with_exif(taken=None))
    assert r.status_code == 200
    first = r.json()["avatar_url"]
    assert first and first.startswith("signed://")
    key1 = first.removeprefix("signed://").split("?")[0]
    assert key1 in fake_storage.objects
    # 다른 사람도 프로필에서 볼 수 있다(서명 URL)
    assert auth_client.get(f"{API}/users/me_user_1", headers=other).json()["avatar_url"]

    r = put_avatar(auth_client, h, jpeg_with_exif(taken=None))
    key2 = r.json()["avatar_url"].removeprefix("signed://").split("?")[0]
    assert key2 != key1 and key1 not in fake_storage.objects  # 예전 파일은 지움

    r = auth_client.delete(f"{API}/me/avatar", headers=h)
    assert r.status_code == 200 and r.json()["avatar_url"] is None
    assert key2 not in fake_storage.objects


def test_avatar_is_reencoded_without_metadata(auth_client, fake_storage):
    h = user(auth_client, "me_user_1")
    blob = jpeg_with_exif(gps=True)  # GPS·촬영일이 든 사진
    r = put_avatar(auth_client, h, blob)
    key = r.json()["avatar_url"].removeprefix("signed://").split("?")[0]
    stored = fake_storage.objects[key]
    assert b"Exif" not in stored and stored != blob


@pytest.mark.parametrize(
    "data,ctype",
    [(b"<?php echo 1; ?>", "image/jpeg"), (b"GIF89a....", "image/gif"), (b"", "image/jpeg")],
)
def test_avatar_rejects_non_images(auth_client, fake_storage, data, ctype):
    h = user(auth_client, "me_user_1")
    assert put_avatar(auth_client, h, data, ctype).status_code == 400
    assert fake_storage.objects == {}


def test_avatar_requires_login(auth_client):
    assert put_avatar(auth_client, {}, jpeg_with_exif(taken=None)).status_code == 401
    assert auth_client.delete(f"{API}/me/avatar").status_code == 401


def test_avatar_rate_limited(auth_client):
    h = user(auth_client, "me_user_1")
    codes = [put_avatar(auth_client, h, jpeg_with_exif(taken=None)).status_code for _ in range(21)]
    assert codes[:20] == [200] * 20 and codes[20] == 429


def test_avatar_url_in_people_lists_comments_and_notifications(auth_client):
    """친구 목록·받은 요청·알림·댓글에도 프로필 사진 주소가 같이 온다(없으면 null)."""
    a, b = user(auth_client, "alice_01"), user(auth_client, "bob_01")
    assert put_avatar(auth_client, a, jpeg_with_exif(taken=None)).status_code == 200
    pic = publish(auth_client, b, "public")

    follow(auth_client, a, "bob_01")
    req = auth_client.get(f"{API}/me/follow-requests", headers=b).json()["requests"][0]
    assert req["avatar_url"].startswith("signed://")
    accept_all(auth_client, b)
    c = auth_client.post(f"{API}/photos/{pic}/comments", json={"body": "안녕"}, headers=a).json()
    assert c["author"]["avatar_url"].startswith("signed://")

    def first(path, key, h):
        return auth_client.get(f"{API}{path}", headers=h).json()[key][0]

    assert first(f"/photos/{pic}/comments", "comments", b)["author"]["avatar_url"]
    assert first("/me/followers", "users", b)["avatar_url"].startswith("signed://")
    assert first("/me/following", "users", a)["avatar_url"] is None  # bob은 사진 없음
    assert first("/me/notifications", "notifications", b)["actor"]["avatar_url"]
