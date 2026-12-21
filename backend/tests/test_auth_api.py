"""인증 API 통합 테스트. 실제 PostgreSQL이 필요하다(tests/conftest.py의 db 픽스처 참고).

docs/04-plan.md 2단계 완료 기준:
  1) DB에 평문 비밀번호 없음  2) 만료 토큰 401  3) 이미 쓴 리프레시 재사용 시 같은 가족 전부 폐기
  4) 6번째 로그인 시도 429     5) 없는 아이디와 틀린 비밀번호의 응답이 동일
  + X-Forwarded-For 위조로 rate limit 우회 불가
"""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import text

from app.auth.tokens import create_access_token, hash_refresh_token

pytestmark = pytest.mark.db

PW = "탄산이-톡-터지는-하루"
XRW = {"X-Requested-With": "XMLHttpRequest"}


def signup(c, handle="mingyu_01", password=PW, display_name="민규"):
    return c.post(
        "/api/v1/auth/signup",
        json={"handle": handle, "display_name": display_name, "password": password},
    )


def login(c, handle="mingyu_01", password=PW, headers=None):
    return c.post(
        "/api/v1/auth/login", json={"handle": handle, "password": password}, headers=headers
    )


def refresh(c, token: str | None = None, headers=XRW):
    """지정한 리프레시 토큰 하나만 쿠키로 보낸다(클라이언트 쿠키 저장소는 비움)."""
    c.cookies.clear()
    h = dict(headers)
    if token is not None:
        h["Cookie"] = f"refresh_token={token}"
    return c.post("/api/v1/auth/refresh", headers=h)


def without_request_id(body: dict) -> dict:
    body["error"].pop("request_id", None)
    return body


# ---------- 회원가입 ----------


def test_signup_creates_user(auth_client):
    r = signup(auth_client)
    assert r.status_code == 201
    user = r.json()["user"]
    assert user["handle"] == "mingyu_01"
    assert user["display_name"] == "민규"
    assert "password" not in r.text and "hash" not in r.text


def test_no_plaintext_password_in_db(auth_client, db):
    """완료 기준 1"""
    signup(auth_client)
    stored = db.execute(text("SELECT password_hash FROM app.users")).scalar_one()
    assert stored.startswith("$argon2id$")
    assert PW not in stored
    dump = db.execute(text("SELECT row_to_json(u)::text FROM app.users u")).scalar_one()
    assert PW not in dump


def test_signup_duplicate_handle_409(auth_client):
    signup(auth_client)
    r = signup(auth_client)
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "HANDLE_TAKEN"


@pytest.mark.parametrize("handle", ["abc", "a" * 21, "Mingyu", "min gyu", "민규민규", "mg;--"])
def test_signup_invalid_handle_422(auth_client, handle):
    assert signup(auth_client, handle=handle).status_code == 422


def test_signup_weak_password_422_with_reason(auth_client):
    r = signup(auth_client, password="1234567890")
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "WEAK_PASSWORD"
    assert r.json()["error"]["reason"] == "TOO_COMMON"
    assert "1234567890" not in r.text  # 입력한 비밀번호를 되돌려주지 않음


def test_signup_rate_limited_per_ip(auth_client):
    codes = [signup(auth_client, handle=f"user_{i:02d}").status_code for i in range(6)]
    assert codes == [201] * 5 + [429]
    assert signup(auth_client, handle="user_99").json()["error"]["code"] == "TOO_MANY_REQUESTS"


# ---------- 로그인 ----------


def test_login_sets_secure_refresh_cookie(auth_client, db):
    signup(auth_client)
    r = login(auth_client)
    assert r.status_code == 200
    body = r.json()
    assert body["expires_in"] == 900
    assert body["access_token"]
    assert "refresh_token" not in body  # 리프레시 토큰은 JS가 읽을 수 없는 쿠키로만 준다

    cookie = r.headers["set-cookie"]
    raw = cookie.split(";")[0].split("=", 1)[1]
    lowered = cookie.lower()
    assert "httponly" in lowered
    assert "secure" in lowered
    assert "samesite=strict" in lowered
    assert "path=/api/v1/auth" in lowered

    stored = db.execute(text("SELECT token_hash FROM app.refresh_tokens")).scalar_one()
    assert stored == hash_refresh_token(raw)
    assert raw not in stored


def test_unknown_handle_and_wrong_password_look_identical(auth_client):
    """완료 기준 5"""
    signup(auth_client)
    wrong_pw = login(auth_client, password="wrong-password-123")
    no_user = login(auth_client, handle="nobody_here", password="wrong-password-123")
    assert wrong_pw.status_code == no_user.status_code == 401
    assert without_request_id(wrong_pw.json()) == without_request_id(no_user.json())
    assert wrong_pw.json()["error"]["code"] == "INVALID_CREDENTIALS"
    assert "set-cookie" not in wrong_pw.headers


def test_sixth_login_attempt_in_a_minute_is_429(auth_client):
    """완료 기준 4: 6번째는 비밀번호가 맞아도 429"""
    signup(auth_client)
    codes = [login(auth_client, password="wrong-password-123").status_code for _ in range(5)]
    assert codes == [401] * 5
    r = login(auth_client)
    assert r.status_code == 429
    assert r.json()["error"]["code"] == "TOO_MANY_REQUESTS"


def test_login_limit_is_per_handle(auth_client):
    signup(auth_client, handle="victim_01")
    signup(auth_client, handle="other_01")
    for _ in range(5):
        login(auth_client, handle="victim_01", password="wrong-password-123")
    assert login(auth_client, handle="victim_01").status_code == 429
    assert login(auth_client, handle="other_01").status_code == 200


def test_login_handle_case_does_not_bypass_limit(auth_client):
    signup(auth_client)
    for _ in range(5):
        login(auth_client, password="wrong-password-123")
    assert login(auth_client, handle="MINGYU_01").status_code == 429


def test_login_hourly_limit_20(auth_client, fake_redis):
    signup(auth_client)
    for _ in range(4):
        for _ in range(5):
            login(auth_client, password="wrong-password-123")
        for k in fake_redis.scan_iter("rl:login:m:*"):  # 1분이 지난 상황을 흉내
            fake_redis.delete(k)
    assert login(auth_client).status_code == 429


def test_one_ip_spraying_many_handles_is_limited(auth_client):
    """아이디를 바꿔 가며 같은 비밀번호를 대입(password spraying): IP 기준 분당 30회"""
    codes = [login(auth_client, handle=f"spray_{i:03d}").status_code for i in range(31)]
    assert codes == [401] * 30 + [429]


def test_ip_hourly_limit_100(auth_client, fake_redis):
    for round_ in range(4):
        for i in range(25):
            login(auth_client, handle=f"spray_{round_}_{i:02d}")
        for k in fake_redis.scan_iter("rl:login:ip:m:*"):  # 1분이 지난 상황을 흉내
            fake_redis.delete(k)
    assert login(auth_client, handle="spray_last").status_code == 429


def test_forged_x_forwarded_for_does_not_bypass_limit(auth_client):
    """X-Forwarded-For를 매번 바꿔 보내도 같은 클라이언트로 센다."""
    signup(auth_client)
    for i in range(5):
        login(
            auth_client, password="wrong-password-123", headers={"X-Forwarded-For": f"10.0.0.{i}"}
        )
    r = login(auth_client, headers={"X-Forwarded-For": "203.0.113.77", "X-Real-IP": "203.0.113.77"})
    assert r.status_code == 429


def test_login_fails_closed_when_redis_down(auth_client_redis_down):
    r = login(auth_client_redis_down)
    assert r.status_code == 503
    assert r.json()["error"]["code"] == "SERVICE_UNAVAILABLE"


# ---------- 재발급 (리프레시 교체 + 재사용 탐지) ----------


def logged_in(c, handle="mingyu_01") -> str:
    signup(c, handle=handle)
    return login(c, handle=handle).cookies["refresh_token"]


def test_refresh_requires_x_requested_with(auth_client):
    token = logged_in(auth_client)
    r = refresh(auth_client, token, headers={})
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "CSRF_HEADER_REQUIRED"


def test_refresh_without_cookie_401(auth_client):
    r = auth_client.post("/api/v1/auth/refresh", headers=XRW)
    assert r.status_code == 401


def test_refresh_rotates_token(auth_client, db):
    old = logged_in(auth_client)
    r = refresh(auth_client, old)
    assert r.status_code == 200
    assert r.json()["access_token"]
    new = r.cookies["refresh_token"]
    assert new != old
    revoked = db.execute(
        text("SELECT revoked_at FROM app.refresh_tokens WHERE token_hash = :h"),
        {"h": hash_refresh_token(old)},
    ).scalar_one()
    assert revoked is not None


def age_revoked(db, seconds: int = 11):
    """교체된 지 seconds초가 지난 것으로 만든다(기다리지 않으려고)."""
    db.execute(
        text(
            "UPDATE app.refresh_tokens SET revoked_at = revoked_at - make_interval(secs => :s)"
            " WHERE revoked_at IS NOT NULL"
        ),
        {"s": seconds},
    )
    db.commit()


def alive_tokens(db) -> int:
    q = "SELECT count(*) FROM app.refresh_tokens WHERE revoked_at IS NULL"
    n = db.execute(text(q)).scalar_one()
    db.rollback()
    return n


def test_lost_refresh_response_can_be_retried(auth_client, db):
    """새로고침으로 재발급 응답을 못 받아 옛 쿠키로 바로 다시 와도 로그인이 유지된다."""
    old = logged_in(auth_client)
    assert refresh(auth_client, old).status_code == 200  # 이 응답(새 쿠키)을 못 받았다고 친다
    retry = refresh(auth_client, old)
    assert retry.status_code == 200
    assert alive_tokens(db) == 1  # 유효한 토큰은 여전히 하나
    assert refresh(auth_client, retry.cookies["refresh_token"]).status_code == 200


def test_theft_inside_grace_is_still_detected(auth_client, db):
    """10초 안에 훔친 토큰을 써도 진짜 사용자의 다음 재발급에서 드러나 둘 다 끊긴다."""
    stolen = logged_in(auth_client)
    victim = refresh(auth_client, stolen).cookies["refresh_token"]
    thief = refresh(auth_client, stolen).cookies["refresh_token"]
    age_revoked(db)
    assert refresh(auth_client, victim).json()["error"]["code"] == "REFRESH_TOKEN_REUSED"
    assert refresh(auth_client, thief).status_code == 401
    assert alive_tokens(db) == 0


def test_logged_out_session_is_not_revived_by_grace(auth_client, db):
    signup(auth_client)
    r = login(auth_client)
    old = r.cookies["refresh_token"]
    new = refresh(auth_client, old).cookies["refresh_token"]
    # 쿠키가 옛것으로 남은 채 로그아웃해도 새 토큰까지 끝난다
    auth_client.cookies.clear()
    out = auth_client.post(
        "/api/v1/auth/logout",
        headers={**bearer(r.json()["access_token"]), "Cookie": f"refresh_token={old}"},
    )
    assert out.status_code == 204
    assert alive_tokens(db) == 0
    assert refresh(auth_client, old).status_code == 401
    assert refresh(auth_client, new).status_code == 401


def test_reused_refresh_token_revokes_whole_family(auth_client, db):
    """완료 기준 3"""
    stolen = logged_in(auth_client)
    rotated = refresh(auth_client, stolen).cookies["refresh_token"]

    age_revoked(db)  # 끊긴 응답의 재시도로 봐 주는 10초가 지난 뒤
    # 공격자가 이미 쓰인(교체된) 토큰을 다시 쓴다
    r = refresh(auth_client, stolen)
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "REFRESH_TOKEN_REUSED"

    # 정상 사용자가 가진 최신 토큰도 같이 무효가 된다
    assert refresh(auth_client, rotated).status_code == 401
    alive = db.execute(
        text("SELECT count(*) FROM app.refresh_tokens WHERE revoked_at IS NULL")
    ).scalar_one()
    assert alive == 0


def test_reuse_detection_does_not_touch_other_sessions(auth_client, db):
    stolen = logged_in(auth_client)
    other_session = login(auth_client).cookies["refresh_token"]  # 다른 기기 로그인 = 다른 가족
    refresh(auth_client, stolen)
    age_revoked(db)
    assert refresh(auth_client, stolen).status_code == 401  # 재사용 → 첫 가족만 폐기
    assert refresh(auth_client, other_session).status_code == 200


def test_expired_refresh_token_401(auth_client, db):
    token = logged_in(auth_client)
    db.execute(text("UPDATE app.refresh_tokens SET expires_at = now() - interval '1 second'"))
    db.commit()
    assert refresh(auth_client, token).status_code == 401


def test_unknown_refresh_token_401(auth_client):
    logged_in(auth_client)
    assert refresh(auth_client, "made-up-token-value-0000000000000000000000").status_code == 401


# ---------- 로그아웃 / 액세스 토큰 ----------


def bearer(token: str) -> dict:
    return {"Authorization": f"Bearer {token}", **XRW}


def test_logout_revokes_refresh_token(auth_client):
    signup(auth_client)
    r = login(auth_client)
    access, rt = r.json()["access_token"], r.cookies["refresh_token"]
    out = auth_client.post("/api/v1/auth/logout", headers=bearer(access))
    assert out.status_code == 204
    assert "max-age=0" in out.headers["set-cookie"].lower()
    assert refresh(auth_client, rt).status_code == 401


def test_logout_requires_access_token(auth_client):
    assert auth_client.post("/api/v1/auth/logout").status_code == 401


def test_expired_access_token_401(auth_client, db):
    """완료 기준 2"""
    signup(auth_client)
    user_id = str(db.execute(text("SELECT id FROM app.users")).scalar_one())
    expired = create_access_token(
        user_id,
        auth_client.app.state.settings.jwt_secret.get_secret_value(),
        now=datetime.now(UTC) - timedelta(minutes=16),
    )
    r = auth_client.post("/api/v1/auth/logout", headers=bearer(expired))
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "UNAUTHORIZED"
    assert r.headers.get("www-authenticate", "").lower().startswith("bearer")


def test_access_token_of_deleted_user_401(auth_client, db):
    signup(auth_client)
    access = login(auth_client).json()["access_token"]
    db.execute(text("UPDATE app.users SET deleted_at = now()"))
    db.commit()
    assert auth_client.post("/api/v1/auth/logout", headers=bearer(access)).status_code == 401


def test_deleted_user_cannot_login(auth_client, db):
    signup(auth_client)
    db.execute(text("UPDATE app.users SET deleted_at = now()"))
    db.commit()
    assert login(auth_client).status_code == 401
