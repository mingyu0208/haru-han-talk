"""관리자 메뉴: ADMIN_USER_IDS에 있는 회원 고유번호만, 아니면 404. 회원 목록·상세·열람 기록."""

import pytest
from sqlalchemy import text

from tests.test_authz_matrix import publish
from tests.test_photos_upload_api import PW, user

pytestmark = pytest.mark.db

A = "/api/v1/admin"


def make_admin(c, *handles: str) -> None:
    """아이디로 회원 고유번호를 찾아 관리자로(앞뒤 공백·대문자도 받아들이는지 함께 확인)."""
    with c.app.state.session_factory() as db:
        ids = [
            str(db.execute(text("SELECT id FROM app.users WHERE handle = :h"), {"h": h}).scalar())
            for h in handles
        ]
    s = c.app.state.settings
    value = " , ".join(i.upper() for i in ids)
    c.app.state.settings = s.model_copy(update={"admin_user_ids": value})


def test_admin_off_by_default(settings):
    assert settings.admin_user_ids == ""


def test_non_admin_gets_404_everywhere(auth_client):
    h = user(auth_client, "plain_01")
    make_admin(auth_client, "boss_01")
    for path in ("/summary", "/users", "/users/plain_01", "/audit"):
        assert auth_client.get(A + path, headers=h).status_code == 404, path
    assert auth_client.get(A + "/users").status_code == 401  # 로그인 안 하면 401
    assert auth_client.get("/api/v1/me", headers=h).json()["is_admin"] is False


def test_admin_list_search_and_summary(auth_client):
    boss = user(auth_client, "boss_01")
    a = user(auth_client, "alice_01")
    user(auth_client, "bob_01")
    publish(auth_client, a, "private")
    make_admin(auth_client, "boss_01")
    assert auth_client.get("/api/v1/me", headers=boss).json()["is_admin"] is True

    s = auth_client.get(A + "/summary", headers=boss).json()
    assert s == {"users": 3, "joined_today": 3, "posted_today": 1}

    r = auth_client.get(A + "/users", headers=boss).json()
    assert [u["handle"] for u in r["users"]] == ["bob_01", "alice_01", "boss_01"]  # 최근 가입 순
    alice = r["users"][1]
    assert alice["posts"] == 1 and alice["last_active"] and alice["created_at"]
    assert alice["is_private"] is False and alice["display_name"]

    found = auth_client.get(A + "/users", params={"q": "AL"}, headers=boss).json()["users"]
    assert [u["handle"] for u in found] == ["alice_01"]


def test_admin_list_paginates(auth_client, monkeypatch):
    monkeypatch.setattr("app.api.admin.PAGE", 2)
    boss = user(auth_client, "boss_01")
    for i in range(3):
        user(auth_client, f"user_0{i}")
    make_admin(auth_client, "boss_01")
    seen, cursor = [], None
    while True:
        params = {"cursor": cursor} if cursor else {}
        r = auth_client.get(A + "/users", params=params, headers=boss).json()
        seen += [u["handle"] for u in r["users"]]
        cursor = r["next_cursor"]
        if not cursor:
            break
    assert sorted(seen) == ["boss_01", "user_00", "user_01", "user_02"]


def test_admin_detail_shows_every_record_and_is_audited(auth_client):
    boss = user(auth_client, "boss_01")
    a = user(auth_client, "alice_01")
    ids = {v: publish(auth_client, a, v) for v in ("public", "followers", "private", "hidden")}
    gone = publish(auth_client, a, "public")
    auth_client.delete(f"/api/v1/photos/{gone}", headers=a)
    make_admin(auth_client, "boss_01")

    r = auth_client.get(A + "/users/alice_01", headers=boss)
    assert r.status_code == 200
    body = r.json()
    assert body["user"]["handle"] == "alice_01"
    got = {p["id"]: p for p in body["photos"]}
    assert set(got) == set(ids.values())  # 나만 보기·친구 공개·숨김 포함, 삭제 제외
    assert got[ids["private"]]["visibility"] == "private"
    assert got[ids["private"]]["thumb_url"] and got[ids["private"]]["image_url"]
    assert auth_client.get(A + "/users/nobody_99", headers=boss).status_code == 404

    log = auth_client.get(A + "/audit", headers=boss).json()["items"]
    assert len(log) == 1
    assert log[0]["admin_handle"] == "boss_01" and log[0]["target_handle"] == "alice_01"
    assert log[0]["action"] == "view_user" and log[0]["at"]


def test_audit_survives_withdrawal(auth_client):
    boss = user(auth_client, "boss_01")
    a = user(auth_client, "alice_01")
    make_admin(auth_client, "boss_01")
    auth_client.get(A + "/users/alice_01", headers=boss)
    r = auth_client.request("DELETE", "/api/v1/me", json={"password": PW}, headers=a)
    assert r.status_code == 204, r.text
    log = auth_client.get(A + "/audit", headers=boss).json()["items"]
    assert [x["target_handle"] for x in log] == ["alice_01"]


def test_migration_0015_roundtrip(db):
    from tests.conftest import run_alembic

    db.close()
    run_alembic("downgrade", "0014")
    run_alembic("upgrade", "head")


def test_admin_handle_reused_after_withdrawal_is_not_admin(auth_client):
    """관리자가 탈퇴한 뒤 남이 같은 아이디로 가입해도 관리자가 아니다(고유번호 기준)."""
    boss = user(auth_client, "boss_01")
    make_admin(auth_client, "boss_01")
    r = auth_client.request("DELETE", "/api/v1/me", json={"password": PW}, headers=boss)
    assert r.status_code == 204
    imposter = user(auth_client, "boss_01")
    assert auth_client.get("/api/v1/me", headers=imposter).json()["is_admin"] is False
    assert auth_client.get(A + "/users", headers=imposter).status_code == 404
