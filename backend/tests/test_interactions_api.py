"""좋아요·댓글·알림 통합 테스트.

docs/04-plan.md 8단계 완료 기준:
  친구 아닌 사용자의 공개 사진 댓글 403 / 댓글 삭제 권한(작성자·사진 주인만)
  / `<script>` 댓글이 글자로 저장·반환 / 차단한 사람 알림 안 옴
"""

import pytest

from tests.test_authz_matrix import accept_all, follow, publish
from tests.test_photos_upload_api import user

pytestmark = pytest.mark.db

API = "/api/v1"


def friends(c) -> tuple[dict, dict]:
    owner = user(c, "owner_01")
    fr = user(c, "friend_01")
    follow(c, fr, "owner_01")
    accept_all(c, owner)
    return owner, fr


def comment(c, h, pid, body="맛있겠다"):
    return c.post(f"{API}/photos/{pid}/comments", json={"body": body}, headers=h)


def comments(c, h, pid) -> list[dict]:
    return c.get(f"{API}/photos/{pid}/comments", headers=h).json()["comments"]


def notifications(c, h) -> list[dict]:
    return c.get(f"{API}/me/notifications", headers=h).json()["notifications"]


# ---------- 좋아요 ----------


def test_like_is_idempotent_and_unlike(auth_client):
    owner, fr = friends(auth_client)
    pid = publish(auth_client, owner, "followers")
    for _ in range(2):
        r = auth_client.put(f"{API}/photos/{pid}/like", headers=fr)
        assert r.status_code == 200 and r.json() == {"liked": True, "like_count": 1}
    r = auth_client.delete(f"{API}/photos/{pid}/like", headers=fr)
    assert r.json() == {"liked": False, "like_count": 0}


def test_stranger_like_on_public_photo_403(auth_client):
    owner = user(auth_client, "owner_01")
    stranger = user(auth_client, "stranger_01")
    pid = publish(auth_client, owner, "public")
    r = auth_client.put(f"{API}/photos/{pid}/like", headers=stranger)
    assert r.status_code == 403 and r.json()["error"]["code"] == "FRIENDS_ONLY"


# ---------- 댓글 ----------


def test_friend_comments_and_everyone_who_can_see_reads(auth_client):
    owner, fr = friends(auth_client)
    stranger = user(auth_client, "stranger_01")
    pid = publish(auth_client, owner, "public")
    assert comment(auth_client, fr, pid).status_code == 201
    (cm,) = comments(auth_client, stranger, pid)  # 볼 수 있으면 댓글도 읽을 수 있음
    assert cm["author"]["handle"] == "friend_01" and cm["body"] == "맛있겠다"


def test_stranger_comment_on_public_photo_403(auth_client):
    """완료 기준: 친구 아닌 사용자의 공개 사진 댓글 403"""
    owner = user(auth_client, "owner_01")
    stranger = user(auth_client, "stranger_01")
    pid = publish(auth_client, owner, "public")
    r = comment(auth_client, stranger, pid)
    assert r.status_code == 403 and r.json()["error"]["code"] == "FRIENDS_ONLY"
    assert comments(auth_client, owner, pid) == []


def test_comment_on_invisible_photo_404(auth_client):
    owner = user(auth_client, "owner_01")
    stranger = user(auth_client, "stranger_01")
    pid = publish(auth_client, owner, "followers")
    assert comment(auth_client, stranger, pid).status_code == 404
    assert auth_client.get(f"{API}/photos/{pid}/comments", headers=stranger).status_code == 404


def test_script_comment_stored_and_returned_as_text(auth_client):
    """완료 기준: `<script>` 댓글은 원문 그대로 글자로 저장·반환(실행은 화면이 막음, 10단계 E2E)."""
    owner, fr = friends(auth_client)
    pid = publish(auth_client, owner, "followers")
    evil = "<script>alert(document.cookie)</script><img src=x onerror=alert(1)>"
    assert comment(auth_client, fr, pid, evil).status_code == 201
    r = auth_client.get(f"{API}/photos/{pid}/comments", headers=owner)
    assert r.headers["content-type"].startswith("application/json")
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.json()["comments"][0]["body"] == evil


@pytest.mark.parametrize("body", ["", "   ", "가" * 301, "널\x00문자"])
def test_comment_validation_422(auth_client, body):
    owner, fr = friends(auth_client)
    pid = publish(auth_client, owner, "followers")
    assert comment(auth_client, fr, pid, body).status_code == 422


def test_comment_rate_limit_10_per_minute(auth_client):
    owner, fr = friends(auth_client)
    pid = publish(auth_client, owner, "followers")
    codes = [comment(auth_client, fr, pid, f"댓글 {i}").status_code for i in range(11)]
    assert codes == [201] * 10 + [429]


# ---------- 댓글 삭제 권한 ----------


def test_author_and_photo_owner_can_delete_comment(auth_client):
    """완료 기준: 댓글 삭제는 작성자·사진 주인만"""
    owner, fr = friends(auth_client)
    other = user(auth_client, "other_01")
    follow(auth_client, other, "owner_01")
    accept_all(auth_client, owner)  # other도 친구
    pid = publish(auth_client, owner, "followers")
    c1 = comment(auth_client, fr, pid, "하나").json()["id"]
    c2 = comment(auth_client, fr, pid, "둘").json()["id"]

    assert auth_client.delete(f"{API}/comments/{c1}", headers=other).status_code == 404  # 제3자
    assert auth_client.delete(f"{API}/comments/{c1}", headers=fr).status_code == 204  # 작성자
    assert auth_client.delete(f"{API}/comments/{c2}", headers=owner).status_code == 204  # 사진 주인
    shown = comments(auth_client, owner, pid)
    assert [c["deleted"] for c in shown] == [True, True]
    assert all(c["body"] is None for c in shown)  # 삭제된 댓글의 원문은 내려주지 않음


# ---------- 알림 ----------


def test_notifications_for_follow_like_comment(auth_client):
    owner = user(auth_client, "owner_01")
    fr = user(auth_client, "friend_01")
    follow(auth_client, fr, "owner_01")
    assert [n["type"] for n in notifications(auth_client, owner)] == ["follow_request"]
    accept_all(auth_client, owner)
    assert [n["type"] for n in notifications(auth_client, fr)] == ["follow_accepted"]

    pid = publish(auth_client, owner, "followers")
    auth_client.put(f"{API}/photos/{pid}/like", headers=fr)
    auth_client.put(f"{API}/photos/{pid}/like", headers=fr)  # 멱등: 알림도 한 번
    comment(auth_client, fr, pid)
    got = notifications(auth_client, owner)
    assert [n["type"] for n in got] == ["comment", "like", "follow_request"]  # 최신순
    assert got[0]["actor"]["handle"] == "friend_01" and got[0]["photo_id"] == pid


def test_no_notification_for_own_actions(auth_client):
    owner = user(auth_client, "owner_01")
    pid = publish(auth_client, owner, "public")
    auth_client.put(f"{API}/photos/{pid}/like", headers=owner)
    comment(auth_client, owner, pid)
    assert notifications(auth_client, owner) == []


def test_blocked_user_notifications_hidden_and_not_created(auth_client):
    """완료 기준: 차단한 사람의 알림은 오지 않는다(이미 온 것도 목록에서 사라짐)."""
    owner, fr = friends(auth_client)
    pid = publish(auth_client, owner, "followers")
    auth_client.put(f"{API}/photos/{pid}/like", headers=fr)
    auth_client.post(f"{API}/users/friend_01/block", headers=owner)
    assert notifications(auth_client, owner) == []
    assert auth_client.get(f"{API}/me/notifications/unread-count", headers=owner).json() == {
        "count": 0
    }


def test_read_marks_only_my_notifications(auth_client):
    owner, fr = friends(auth_client)
    pid = publish(auth_client, owner, "followers")
    comment(auth_client, fr, pid)
    mine = notifications(auth_client, owner)
    theirs = notifications(auth_client, fr)  # follow_accepted
    unread = auth_client.get(f"{API}/me/notifications/unread-count", headers=owner).json()
    assert unread == {"count": 2}

    # 남의 알림 id를 섞어 읽음 처리해도 남의 것은 바뀌지 않는다
    ids = [mine[0]["id"], theirs[0]["id"]]
    r = auth_client.post(f"{API}/me/notifications/read", json={"ids": ids}, headers=owner)
    assert r.json() == {"updated": 1}
    assert notifications(auth_client, fr)[0]["read"] is False
    auth_client.post(f"{API}/me/notifications/read", json={}, headers=owner)  # 전체
    assert auth_client.get(f"{API}/me/notifications/unread-count", headers=owner).json() == {
        "count": 0
    }


# ---------- 날짜 상세의 좋아요·댓글 수 ----------


def test_day_detail_counts(auth_client):
    owner, fr = friends(auth_client)
    pid = publish(auth_client, owner, "followers")
    auth_client.put(f"{API}/photos/{pid}/like", headers=fr)
    comment(auth_client, fr, pid)
    c2 = comment(auth_client, fr, pid, "지울 것").json()["id"]
    auth_client.delete(f"{API}/comments/{c2}", headers=fr)
    (p,) = auth_client.get(f"{API}/users/owner_01/days/2026-11-10", headers=fr).json()["photos"]
    assert (p["like_count"], p["comment_count"], p["liked_by_me"]) == (1, 1, True)


def test_notify_skips_blocked_pair_at_creation(auth_client, db):
    """2차 방어: API가 막기 전에 호출돼도 차단 관계면 알림 행 자체를 만들지 않는다."""
    from sqlalchemy import text

    from app.notify import notify

    a = user(auth_client, "user_aaaa")
    user(auth_client, "user_bbbb")
    auth_client.post(f"{API}/users/user_bbbb/block", headers=a)
    ids = dict(db.execute(text("SELECT handle, id FROM app.users")).all())
    notify(db, ids["user_aaaa"], ids["user_bbbb"], "like")
    notify(db, ids["user_bbbb"], ids["user_aaaa"], "like")
    db.commit()
    assert db.execute(text("SELECT count(*) FROM app.notifications")).scalar_one() == 0


def test_like_toggle_does_not_spam_notifications(auth_client):
    owner, fr = friends(auth_client)
    pid = publish(auth_client, owner, "followers")
    for _ in range(3):
        auth_client.put(f"{API}/photos/{pid}/like", headers=fr)
        auth_client.delete(f"{API}/photos/{pid}/like", headers=fr)
    auth_client.put(f"{API}/photos/{pid}/like", headers=fr)
    likes = [n for n in notifications(auth_client, owner) if n["type"] == "like"]
    assert len(likes) == 1


def test_like_rate_limit(auth_client):
    owner, fr = friends(auth_client)
    pid = publish(auth_client, owner, "followers")
    codes = [auth_client.put(f"{API}/photos/{pid}/like", headers=fr).status_code for _ in range(31)]
    assert codes == [200] * 30 + [429]
