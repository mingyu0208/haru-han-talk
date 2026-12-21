"""비밀번호 바꾸기: 현재 비밀번호 확인, 정책, 다른 기기 로그아웃, 횟수 제한."""

import pytest
from sqlalchemy import text

from tests.test_auth_api import PW, bearer, login, refresh, signup

pytestmark = pytest.mark.db

URL = "/api/v1/auth/password"
NEW = "새로-정한-비밀번호-2026"


def change(c, access, current=PW, new=NEW):
    return c.post(URL, json={"current": current, "new": new}, headers=bearer(access))


def test_change_password_ends_other_sessions_and_keeps_this_one(auth_client):
    signup(auth_client)
    other = login(auth_client).cookies["refresh_token"]
    r = login(auth_client)
    mine_old = r.cookies["refresh_token"]

    changed = change(auth_client, r.json()["access_token"])
    assert changed.status_code == 200
    mine_new = changed.cookies["refresh_token"]

    assert refresh(auth_client, other).status_code == 401
    assert refresh(auth_client, mine_old).status_code == 401
    assert refresh(auth_client, mine_new).status_code == 200
    assert login(auth_client).status_code == 401  # 옛 비밀번호
    assert login(auth_client, password=NEW).status_code == 200


def test_other_users_sessions_untouched(auth_client):
    signup(auth_client)
    signup(auth_client, handle="friend_01")
    friend = login(auth_client, handle="friend_01").cookies["refresh_token"]
    assert change(auth_client, login(auth_client).json()["access_token"]).status_code == 200
    assert refresh(auth_client, friend).status_code == 200


def test_wrong_current_password_400_and_nothing_changes(auth_client):
    signup(auth_client)
    r = login(auth_client)
    bad = change(auth_client, r.json()["access_token"], current="틀린-비밀번호-입니다")
    assert (bad.status_code, bad.json()["error"]["code"]) == (400, "WRONG_PASSWORD")
    assert refresh(auth_client, r.cookies["refresh_token"]).status_code == 200
    assert login(auth_client).status_code == 200


def test_policy_applies(auth_client):
    signup(auth_client)
    access = login(auth_client).json()["access_token"]
    short = change(auth_client, access, new="짧음")
    assert (short.status_code, short.json()["error"]["reason"]) == (422, "TOO_SHORT")
    has_id = change(auth_client, access, new="xx-mingyu_01-xx")
    assert has_id.json()["error"]["reason"] == "CONTAINS_HANDLE"


def test_guessing_is_limited(auth_client):
    signup(auth_client)
    access = login(auth_client).json()["access_token"]
    codes = [change(auth_client, access, current=f"wrong-{i}").status_code for i in range(6)]
    assert codes == [400] * 5 + [429]


def test_social_only_account_has_no_password(auth_client, db):
    signup(auth_client)
    access = login(auth_client).json()["access_token"]
    db.execute(text("UPDATE app.users SET password_hash = NULL"))
    db.commit()
    assert change(auth_client, access).json()["error"]["code"] == "NO_PASSWORD"


def test_requires_login(auth_client):
    assert auth_client.post(URL, json={"current": PW, "new": NEW}).status_code == 401
