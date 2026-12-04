"""피드 스토리 API: 최근 24시간 게시, 전체/팔로우만, 본 사람 표시."""

import pytest
from sqlalchemy import text

from tests.conftest import run_alembic
from tests.test_authz_matrix import accept_all, follow, publish
from tests.test_photos_upload_api import user

pytestmark = pytest.mark.db

S = "/api/v1/feed/stories"


def people(c, h, scope="all") -> list[dict]:
    r = c.get(S, params={"scope": scope}, headers=h)
    assert r.status_code == 200, r.text
    return r.json()["people"]


def handles(c, h, scope="all") -> list[str]:
    return [p["handle"] for p in people(c, h, scope)]


def ago(db, pid: str, hours: float) -> None:
    db.execute(
        text(
            "UPDATE app.photos SET published_at = now() - make_interval(secs => :s) WHERE id = :i"
        ),
        {"s": hours * 3600, "i": pid},
    )
    db.commit()


def test_requires_login_and_valid_scope(auth_client):
    assert auth_client.get(S).status_code == 401
    h = user(auth_client)
    assert auth_client.get(S, params={"scope": "friends"}, headers=h).status_code == 422


def test_all_scope_only_public_of_others(auth_client):
    owner = user(auth_client, "owner_01")
    pub = publish(auth_client, owner, "public")
    for v in ("followers", "private", "hidden"):
        publish(auth_client, owner, v)
    gone = publish(auth_client, owner, "public")
    auth_client.delete(f"/api/v1/photos/{gone}", headers=owner)
    viewer = user(auth_client, "viewer_01")
    publish(auth_client, viewer, "public")  # 내 것은 안 나옴
    ps = people(auth_client, viewer)
    assert [p["handle"] for p in ps] == ["owner_01"]
    p = ps[0]
    assert [i["id"] for i in p["items"]] == [pub]
    assert p["seen"] is False and p["display_name"] and p["items"][0]["image_url"]


def test_private_account_public_photo_needs_friendship(auth_client):
    owner = user(auth_client, "owner_01")
    auth_client.patch("/api/v1/me", json={"is_private": True}, headers=owner)
    publish(auth_client, owner, "public")
    viewer = user(auth_client, "viewer_01")
    assert handles(auth_client, viewer) == []
    follow(auth_client, viewer, "owner_01")
    accept_all(auth_client, owner)
    assert handles(auth_client, viewer) == ["owner_01"]


def test_following_scope_includes_friends_only_posts(auth_client):
    owner = user(auth_client, "owner_01")
    pub = publish(auth_client, owner, "public")
    fol = publish(auth_client, owner, "followers")
    stranger = user(auth_client, "other_01")
    publish(auth_client, stranger, "public")
    viewer = user(auth_client, "viewer_01")
    follow(auth_client, viewer, "owner_01")
    assert handles(auth_client, viewer, "following") == []  # 아직 수락 전
    accept_all(auth_client, owner)
    ps = people(auth_client, viewer, "following")
    assert [p["handle"] for p in ps] == ["owner_01"]
    assert [i["id"] for i in ps[0]["items"]] == [pub, fol]
    # 전체에는 친구 공개가 안 나온다
    all_owner = next(p for p in people(auth_client, viewer) if p["handle"] == "owner_01")
    assert [i["id"] for i in all_owner["items"]] == [pub]


def test_24_hour_window(auth_client, db):
    owner = user(auth_client, "owner_01")
    old = publish(auth_client, owner, "public")
    recent = publish(auth_client, owner, "public")
    ago(db, old, 25)
    ago(db, recent, 23)
    viewer = user(auth_client, "viewer_01")
    assert [i["id"] for i in people(auth_client, viewer)[0]["items"]] == [recent]


def test_order_within_person_and_limit(auth_client, db, monkeypatch):
    monkeypatch.setattr("app.api.feed.MAX_PER_PERSON", 2)
    owner = user(auth_client, "owner_01")
    a, b, c = (publish(auth_client, owner, "public") for _ in range(3))
    ago(db, a, 3)
    ago(db, b, 2)
    ago(db, c, 1)
    viewer = user(auth_client, "viewer_01")
    assert [i["id"] for i in people(auth_client, viewer)[0]["items"]] == [
        b,
        c,
    ]  # 최근 2개, 오래된→최근


def test_seen_people_go_last(auth_client, db):
    first = user(auth_client, "owner_01")
    p1 = publish(auth_client, first, "public")
    second = user(auth_client, "other_01")
    p2 = publish(auth_client, second, "public")
    ago(db, p1, 1)
    ago(db, p2, 2)
    viewer = user(auth_client, "viewer_01")
    assert handles(auth_client, viewer) == ["owner_01", "other_01"]  # 최근 올린 순
    until = people(auth_client, viewer)[0]["latest_at"]
    r = auth_client.post(f"{S}/seen", json={"handle": "owner_01", "until": until}, headers=viewer)
    assert r.status_code == 204
    ps = people(auth_client, viewer)
    assert [(p["handle"], p["seen"]) for p in ps] == [("other_01", False), ("owner_01", True)]
    # 새로 올리면 다시 안 본 사람
    publish(auth_client, first, "public")
    assert people(auth_client, viewer)[0]["handle"] == "owner_01"


def test_seen_only_moves_forward_and_clamps_future(auth_client, db):
    owner = user(auth_client, "owner_01")
    publish(auth_client, owner, "public")
    viewer = user(auth_client, "viewer_01")
    seen = f"{S}/seen"
    body = {"handle": "owner_01", "until": "2999-01-01T00:00:00Z"}
    assert auth_client.post(seen, json=body, headers=viewer).status_code == 204
    q = "SELECT seen_until <= now() FROM app.story_views"
    assert db.execute(text(q)).scalar_one() is True
    old = {"handle": "owner_01", "until": "2000-01-01T00:00:00Z"}
    assert auth_client.post(seen, json=old, headers=viewer).status_code == 204
    assert people(auth_client, viewer)[0]["seen"] is True


def test_seen_unknown_or_blocked_404(auth_client):
    owner = user(auth_client, "owner_01")
    viewer = user(auth_client, "viewer_01")
    body = {"handle": "nobody_99", "until": "2026-12-04T00:00:00Z"}
    assert auth_client.post(f"{S}/seen", json=body, headers=viewer).status_code == 404
    auth_client.post("/api/v1/users/viewer_01/block", headers=owner)
    body["handle"] = "owner_01"
    assert auth_client.post(f"{S}/seen", json=body, headers=viewer).status_code == 404


def test_migration_0014_roundtrip(db):
    db.close()
    run_alembic("downgrade", "0013")
    run_alembic("upgrade", "head")
