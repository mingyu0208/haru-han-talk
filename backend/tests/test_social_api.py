"""팔로우·차단·프로필·검색 통합 테스트."""

import pytest
from sqlalchemy import text

from tests.test_authz_matrix import accept_all, publish
from tests.test_photos_upload_api import user

pytestmark = pytest.mark.db

API = "/api/v1"


def follow(c, h, handle):
    return c.post(f"{API}/users/{handle}/follow", headers=h)


def requests_of(c, h) -> list[dict]:
    return c.get(f"{API}/me/follow-requests", headers=h).json()["requests"]


def handles(c, h, path) -> list[str]:
    return [u["handle"] for u in c.get(f"{API}{path}", headers=h).json()["users"]]


def relation(c, h, handle) -> dict:
    return c.get(f"{API}/users/{handle}", headers=h).json()["relation"]


# ---------- 팔로우 요청·수락 ----------


def test_follow_request_accept_flow(auth_client):
    a = user(auth_client, "user_aaaa")
    b = user(auth_client, "user_bbbb")
    r = follow(auth_client, a, "user_bbbb")
    assert r.status_code == 201 and r.json()["status"] == "pending"
    assert relation(auth_client, a, "user_bbbb") == {"i_follow": "pending", "follows_me": "none"}

    (req,) = requests_of(auth_client, b)
    assert req["handle"] == "user_aaaa"
    assert (
        auth_client.post(f"{API}/me/follow-requests/{req['id']}/accept", headers=b).status_code
        == 200
    )

    assert handles(auth_client, a, "/me/following") == ["user_bbbb"]
    assert handles(auth_client, b, "/me/followers") == ["user_aaaa"]
    assert relation(auth_client, b, "user_aaaa") == {"i_follow": "none", "follows_me": "accepted"}
    counts = auth_client.get(f"{API}/users/user_bbbb", headers=a).json()["counts"]
    assert counts == {"posts": 0, "followers": 1, "following": 0}


def test_follow_is_idempotent(auth_client, db):
    a = user(auth_client, "user_aaaa")
    user(auth_client, "user_bbbb")
    follow(auth_client, a, "user_bbbb")
    assert follow(auth_client, a, "user_bbbb").json()["status"] == "pending"
    assert db.execute(text("SELECT count(*) FROM app.friendships")).scalar_one() == 1


def test_cannot_follow_self(auth_client):
    a = user(auth_client, "user_aaaa")
    assert follow(auth_client, a, "user_aaaa").status_code == 400


def test_follow_unknown_user_404(auth_client):
    a = user(auth_client, "user_aaaa")
    assert follow(auth_client, a, "nobody_here").status_code == 404


def test_reject_removes_request(auth_client):
    a = user(auth_client, "user_aaaa")
    b = user(auth_client, "user_bbbb")
    follow(auth_client, a, "user_bbbb")
    (req,) = requests_of(auth_client, b)
    assert (
        auth_client.post(f"{API}/me/follow-requests/{req['id']}/reject", headers=b).status_code
        == 204
    )
    assert requests_of(auth_client, b) == []
    assert relation(auth_client, a, "user_bbbb")["i_follow"] == "none"


def test_only_recipient_can_accept(auth_client):
    a = user(auth_client, "user_aaaa")
    user(auth_client, "user_bbbb")
    c = user(auth_client, "user_cccc")
    follow(auth_client, a, "user_bbbb")
    rid = (
        auth_client.app.state.session_factory()
        .execute(text("SELECT id FROM app.friendships"))
        .scalar_one()
    )
    for h in (a, c):  # 요청한 사람·제3자 모두 수락 불가
        r = auth_client.post(f"{API}/me/follow-requests/{rid}/accept", headers=h)
        assert r.status_code == 404
    assert relation(auth_client, a, "user_bbbb")["i_follow"] == "pending"


def test_unfollow_and_remove_follower(auth_client):
    a = user(auth_client, "user_aaaa")
    b = user(auth_client, "user_bbbb")
    for h, other in ((a, "user_bbbb"), (b, "user_aaaa")):
        follow(auth_client, h, other)
    for h in (a, b):
        for req in requests_of(auth_client, h):
            auth_client.post(f"{API}/me/follow-requests/{req['id']}/accept", headers=h)

    assert auth_client.delete(f"{API}/users/user_bbbb/follow", headers=a).status_code == 204
    assert handles(auth_client, a, "/me/following") == []
    assert auth_client.delete(f"{API}/me/followers/user_bbbb", headers=a).status_code == 204
    assert handles(auth_client, a, "/me/followers") == []


def test_follow_rate_limit(auth_client):
    a = user(auth_client, "user_aaaa")
    user(auth_client, "user_bbbb")
    for _ in range(30):
        auth_client.delete(f"{API}/users/user_bbbb/follow", headers=a)
        assert follow(auth_client, a, "user_bbbb").status_code == 201
    assert follow(auth_client, a, "user_bbbb").status_code == 429


# ---------- 차단 ----------


def test_block_removes_both_directions_and_prevents_follow(auth_client, db):
    a = user(auth_client, "user_aaaa")
    b = user(auth_client, "user_bbbb")
    follow(auth_client, a, "user_bbbb")
    follow(auth_client, b, "user_aaaa")
    assert auth_client.post(f"{API}/users/user_bbbb/block", headers=a).status_code == 204
    assert db.execute(text("SELECT count(*) FROM app.friendships")).scalar_one() == 0
    assert handles(auth_client, a, "/me/blocks") == ["user_bbbb"]
    # 양쪽 모두 상대를 팔로우할 수 없고, 상대가 없는 것처럼 보인다
    assert follow(auth_client, b, "user_aaaa").status_code == 404
    assert follow(auth_client, a, "user_bbbb").status_code == 404


def test_unblock(auth_client):
    a = user(auth_client, "user_aaaa")
    user(auth_client, "user_bbbb")
    auth_client.post(f"{API}/users/user_bbbb/block", headers=a)
    assert auth_client.delete(f"{API}/users/user_bbbb/block", headers=a).status_code == 204
    assert handles(auth_client, a, "/me/blocks") == []
    assert follow(auth_client, a, "user_bbbb").status_code == 201


def test_blocked_user_cannot_unblock_themselves(auth_client):
    a = user(auth_client, "user_aaaa")
    b = user(auth_client, "user_bbbb")
    auth_client.post(f"{API}/users/user_bbbb/block", headers=a)
    auth_client.delete(f"{API}/users/user_aaaa/block", headers=b)  # 차단당한 쪽의 해제 시도
    assert handles(auth_client, a, "/me/blocks") == ["user_bbbb"]


def test_cannot_block_self(auth_client):
    a = user(auth_client, "user_aaaa")
    assert auth_client.post(f"{API}/users/user_aaaa/block", headers=a).status_code == 400


# ---------- 프로필·검색·내 정보 ----------


def test_search_exact_match_only(auth_client):
    a = user(auth_client, "user_aaaa")
    user(auth_client, "user_bbbb")
    assert auth_client.get(f"{API}/users/search?handle=user_bbbb", headers=a).status_code == 200
    for q in ("user_b", "user_%", "USER_BBBB_", "user_bbb"):
        assert (
            auth_client.get(f"{API}/users/search", params={"handle": q}, headers=a).status_code
            == 404
        )


def test_search_rate_limit(auth_client):
    a = user(auth_client, "user_aaaa")
    for i in range(30):
        auth_client.get(f"{API}/users/search", params={"handle": f"x_{i:04d}"}, headers=a)
    assert auth_client.get(f"{API}/users/search?handle=user_aaaa", headers=a).status_code == 429


def test_me_and_rename(auth_client):
    a = user(auth_client, "user_aaaa")
    assert auth_client.get(f"{API}/me", headers=a).json()["handle"] == "user_aaaa"
    r = auth_client.patch(f"{API}/me", json={"display_name": " 새이름 "}, headers=a)
    assert r.status_code == 200 and r.json()["display_name"] == "새이름"
    assert (
        auth_client.patch(f"{API}/me", json={"display_name": "줄\n바꿈"}, headers=a).status_code
        == 422
    )


# ---------- 존재 여부 탐지 방지 (자동 보안 검토 지적, 2026-12-02) ----------


def test_block_and_unblock_do_not_reveal_existence(auth_client):
    """차단당한 사람이 차단/해제 응답 차이로 상대 계정의 존재를 확인할 수 없다."""
    a = user(auth_client, "user_aaaa")
    b = user(auth_client, "user_bbbb")
    auth_client.post(f"{API}/users/user_bbbb/block", headers=a)
    for path in ("/users/user_aaaa/block", "/users/nobody_here/block"):
        assert auth_client.post(API + path, headers=b).status_code == 204
        assert auth_client.delete(API + path, headers=b).status_code == 204
    # 차단당한 쪽이 맞차단해도 원래 차단은 그대로, 서로 계속 안 보임
    assert handles(auth_client, a, "/me/blocks") == ["user_bbbb"]
    assert auth_client.get(f"{API}/users/user_aaaa", headers=b).status_code == 404


def test_handle_lookups_are_rate_limited(auth_client):
    a = user(auth_client, "user_aaaa")
    for i in range(60):
        auth_client.get(f"{API}/users/x_{i:04d}", headers=a)
    assert auth_client.get(f"{API}/users/user_aaaa", headers=a).status_code == 200  # 내 것은 제외
    r = auth_client.get(f"{API}/users/x_9999/calendar?month=2026-11", headers=a)
    assert r.status_code == 429


def test_counter_block_by_blocked_user_reveals_nothing(auth_client):
    """차단당한 사람이 맞차단해도 자기 차단 목록에 상대가 나타나지 않는다(존재 확인 불가)."""
    a = user(auth_client, "user_aaaa")
    b = user(auth_client, "user_bbbb")
    auth_client.post(f"{API}/users/user_bbbb/block", headers=a)
    assert auth_client.post(f"{API}/users/user_aaaa/block", headers=b).status_code == 204
    assert handles(auth_client, b, "/me/blocks") == []


def test_deleted_users_not_in_block_list(auth_client, db):
    a = user(auth_client, "user_aaaa")
    user(auth_client, "user_bbbb")
    auth_client.post(f"{API}/users/user_bbbb/block", headers=a)
    db.execute(text("UPDATE app.users SET deleted_at = now() WHERE handle = 'user_bbbb'"))
    db.commit()
    assert handles(auth_client, a, "/me/blocks") == []


# ---------- 친구 목록의 최근 기록 ----------


def test_following_shows_latest_visible_record_newest_friend_first(auth_client, db):
    me = user(auth_client, "user_aaaa")
    friends = {h: user(auth_client, h) for h in ("user_bbbb", "user_cccc", "user_dddd")}
    for h, token in friends.items():
        follow(auth_client, me, h)
        accept_all(auth_client, token)
    old = publish(auth_client, friends["user_cccc"], "followers")
    new = publish(auth_client, friends["user_dddd"], "public")
    secret = publish(auth_client, friends["user_cccc"], "private")  # 더 최근이지만 나만 보기
    for pid, t in ((old, "2026-12-01"), (new, "2026-12-02"), (secret, "2026-12-03")):
        db.execute(
            text("UPDATE app.photos SET published_at = :t WHERE id = :i"), {"t": t, "i": pid}
        )
    db.commit()
    key = db.execute(
        text("SELECT thumb_key FROM app.photos WHERE id = :i"), {"i": old}
    ).scalar_one()

    users = auth_client.get("/api/v1/me/following", headers=me).json()["users"]
    assert [u["handle"] for u in users] == ["user_dddd", "user_cccc", "user_bbbb"]
    assert key in users[1]["latest"]["thumb_url"]  # 나만 보기 사진은 새지 않는다
    assert users[2]["latest"] is None
    # 지우면 바로 빠진다
    auth_client.delete(f"/api/v1/photos/{old}", headers=friends["user_cccc"])
    users = auth_client.get("/api/v1/me/following", headers=me).json()["users"]
    assert {u["handle"]: u["latest"] is None for u in users}["user_cccc"]
