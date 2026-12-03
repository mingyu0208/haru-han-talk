"""소셜 로그인(구글·카카오) API. 제공자 통신은 test_oauth_units.py에서 흉내 낸 HTTP로 확인."""

from urllib.parse import parse_qs, urlparse

import pytest
from sqlalchemy import text

from app.auth.oauth import Identity, OAuthError

HEADERS = {"X-Requested-With": "XMLHttpRequest"}


class FakeOAuth:
    def __init__(self) -> None:
        self.providers = ["google", "kakao"]
        self.identity = Identity(subject="g-123", name="민지")
        self.fail = False
        self.seen: list[tuple[str, str, str]] = []

    def enabled(self) -> list[str]:
        return self.providers

    def authorize_url(self, provider: str, state: str, verifier: str) -> str:
        return f"https://idp.example/{provider}?state={state}"

    def fetch_identity(self, provider: str, code: str, verifier: str) -> Identity:
        self.seen.append((provider, code, verifier))
        if self.fail:
            raise OAuthError("boom")
        return self.identity


@pytest.fixture
def oauth(auth_client) -> FakeOAuth:
    fake = FakeOAuth()
    auth_client.app.state.oauth = fake
    return fake


def _set_cookie(client, name: str, value: str) -> None:
    # TestClient(httpx) 쿠키 저장소는 점 없는 호스트에 .local을 붙여 저장한다
    client.cookies.set(name, value, domain="testserver.local", path="/api/v1/auth/oauth")


def _start(client, provider="google") -> str:
    r = client.get(f"/api/v1/auth/oauth/{provider}/start", follow_redirects=False)
    assert r.status_code == 302
    return parse_qs(urlparse(r.headers["location"]).query)["state"][0]


def _callback(client, state, provider="google", code="c1", **extra):
    params = {"state": state, "code": code, **extra}
    return client.get(
        f"/api/v1/auth/oauth/{provider}/callback", params=params, follow_redirects=False
    )


def _signup_via(client, handle="minji_s", name="민지"):
    state = _start(client)
    r = _callback(client, state)
    assert r.status_code == 303 and r.headers["location"] == "/signup/social"
    return client.post(
        "/api/v1/auth/oauth/signup", json={"handle": handle, "display_name": name}, headers=HEADERS
    )


def test_providers_lists_only_configured(auth_client, oauth):
    assert auth_client.get("/api/v1/auth/oauth/providers").json() == {
        "providers": ["google", "kakao"]
    }
    oauth.providers = []
    assert auth_client.get("/api/v1/auth/oauth/providers").json() == {"providers": []}


def test_real_client_without_keys_has_no_providers(auth_client):
    # 기본 설정(키 없음)이면 버튼도, 시작 주소도 없다
    assert auth_client.get("/api/v1/auth/oauth/providers").json() == {"providers": []}
    r = auth_client.get("/api/v1/auth/oauth/google/start", follow_redirects=False)
    assert r.status_code == 404


def test_start_unknown_or_disabled_provider_404(auth_client, oauth):
    assert (
        auth_client.get("/api/v1/auth/oauth/apple/start", follow_redirects=False).status_code == 404
    )
    oauth.providers = ["kakao"]
    assert (
        auth_client.get("/api/v1/auth/oauth/google/start", follow_redirects=False).status_code
        == 404
    )


def test_start_sets_lax_httponly_state_cookie(auth_client, oauth):
    r = auth_client.get("/api/v1/auth/oauth/google/start", follow_redirects=False)
    cookie = r.headers["set-cookie"]
    state = parse_qs(urlparse(r.headers["location"]).query)["state"][0]
    assert f"oauth_state={state}" in cookie
    for part in ("HttpOnly", "Secure", "SameSite=lax", "Path=/api/v1/auth/oauth"):
        assert part.lower() in cookie.lower()
    assert len(state) >= 40


def test_new_user_signup_flow_creates_passwordless_account(auth_client, oauth, db):
    state = _start(auth_client)
    r = _callback(auth_client, state)
    assert r.status_code == 303 and r.headers["location"] == "/signup/social"
    assert "oauth_signup=" in r.headers["set-cookie"]

    ticket = auth_client.cookies.get("oauth_signup")
    p = auth_client.get("/api/v1/auth/oauth/signup")
    assert p.json() == {"provider": "google", "suggested_name": "민지"}

    r = auth_client.post(
        "/api/v1/auth/oauth/signup",
        json={"handle": "minji_s", "display_name": "민지"},
        headers=HEADERS,
    )
    assert r.status_code == 200, r.text
    assert r.json()["access_token"]
    assert "refresh_token=" in r.headers["set-cookie"]
    me = auth_client.get(
        "/api/v1/me", headers={"Authorization": f"Bearer {r.json()['access_token']}"}
    )
    assert me.json()["handle"] == "minji_s"

    row = db.execute(
        text(
            "SELECT u.password_hash, s.provider, s.subject FROM app.users u "
            "JOIN app.social_accounts s ON s.user_id = u.id WHERE u.handle = 'minji_s'"
        )
    ).one()
    assert row == (None, "google", "g-123")
    cats = db.execute(
        text(
            "SELECT count(*) FROM app.categories c JOIN app.users u ON u.id = c.owner_id "
            "WHERE u.handle = 'minji_s'"
        )
    ).scalar()
    assert cats > 0  # 기본 카테고리도 함께 생김

    # 표는 한 번만 쓴다(응답이 쿠키를 지워도, 같은 표를 다시 보내면 거부)
    _set_cookie(auth_client, "oauth_signup", ticket)
    again = auth_client.post(
        "/api/v1/auth/oauth/signup",
        json={"handle": "minji_t", "display_name": "x"},
        headers=HEADERS,
    )
    assert again.status_code == 401


def test_passwordless_account_cannot_password_login(auth_client, oauth):
    assert _signup_via(auth_client).status_code == 200
    for pw in ("", "anything-long-enough", "None"):
        r = auth_client.post(
            "/api/v1/auth/login", json={"handle": "minji_s", "password": pw or "x"}
        )
        assert r.status_code == 401
        assert r.json()["error"]["code"] == "INVALID_CREDENTIALS"


def test_returning_user_logs_in_with_refresh_cookie(auth_client, oauth):
    assert _signup_via(auth_client).status_code == 200
    auth_client.cookies.clear()

    state = _start(auth_client)
    r = _callback(auth_client, state)
    assert r.status_code == 303 and r.headers["location"] == "/"
    assert "refresh_token=" in r.headers["set-cookie"]
    tok = auth_client.post("/api/v1/auth/refresh", headers=HEADERS)
    assert tok.status_code == 200 and tok.json()["access_token"]


def test_same_subject_other_provider_is_different_account(auth_client, oauth):
    assert _signup_via(auth_client).status_code == 200
    auth_client.cookies.clear()
    state = _start(auth_client, "kakao")
    r = _callback(auth_client, state, provider="kakao")
    assert r.headers["location"] == "/signup/social"  # 카카오 g-123은 새 사람


def test_callback_requires_matching_state_cookie(auth_client, oauth):
    state = _start(auth_client)
    auth_client.cookies.clear()  # 다른 브라우저(공격자가 보낸 링크)라고 가정
    r = _callback(auth_client, state)
    assert r.headers["location"] == "/login?oauth_error=state"
    assert oauth.seen == []  # 제공자와 통신조차 하지 않음


def test_callback_rejects_forged_state(auth_client, oauth):
    _start(auth_client)
    _set_cookie(auth_client, "oauth_state", "forged")
    r = _callback(auth_client, "forged")
    assert r.headers["location"] == "/login?oauth_error=state"
    assert oauth.seen == []


def test_state_is_single_use(auth_client, oauth):
    state = _start(auth_client)
    assert _callback(auth_client, state).status_code == 303
    _set_cookie(auth_client, "oauth_state", state)
    r = _callback(auth_client, state)
    assert r.headers["location"] == "/login?oauth_error=state"
    assert len(oauth.seen) == 1


def test_state_bound_to_provider(auth_client, oauth):
    state = _start(auth_client, "google")
    r = _callback(auth_client, state, provider="kakao")
    assert r.headers["location"] == "/login?oauth_error=state"


def test_pkce_verifier_passed_to_exchange(auth_client, oauth):
    state = _start(auth_client)
    _callback(auth_client, state, code="the-code")
    provider, code, verifier = oauth.seen[0]
    assert (provider, code) == ("google", "the-code")
    assert 43 <= len(verifier) <= 128


def test_user_cancel_and_provider_failure(auth_client, oauth):
    state = _start(auth_client)
    r = _callback(auth_client, state, code="", error="access_denied")
    assert r.headers["location"] == "/login?oauth_error=cancelled"

    oauth.fail = True
    state = _start(auth_client)
    r = _callback(auth_client, state)
    assert r.headers["location"] == "/login?oauth_error=failed"


def test_redirects_never_use_input(auth_client, oauth):
    # 콜백에 이상한 값을 넣어도 정해진 내부 주소로만 보낸다(오픈 리다이렉트 없음)
    state = _start(auth_client)
    r = _callback(
        auth_client, state, next="https://evil.example", redirect_uri="https://evil.example"
    )
    assert r.headers["location"] in ("/", "/signup/social")


def test_deleted_user_cannot_social_login(auth_client, oauth, db):
    assert _signup_via(auth_client).status_code == 200
    db.execute(text("UPDATE app.users SET deleted_at = now() WHERE handle = 'minji_s'"))
    db.commit()
    auth_client.cookies.clear()
    state = _start(auth_client)
    r = _callback(auth_client, state)
    assert r.headers["location"] == "/login?oauth_error=failed"
    assert "refresh_token=" not in r.headers.get("set-cookie", "")


def test_social_signup_requires_csrf_header_and_ticket(auth_client, oauth):
    body = {"handle": "minji_s", "display_name": "민지"}
    assert (
        auth_client.post("/api/v1/auth/oauth/signup", json=body, headers=HEADERS).status_code == 401
    )
    assert auth_client.get("/api/v1/auth/oauth/signup").status_code == 401
    state = _start(auth_client)
    _callback(auth_client, state)
    assert auth_client.post("/api/v1/auth/oauth/signup", json=body).status_code == 403


def test_handle_taken_keeps_ticket_for_retry(auth_client, oauth):
    auth_client.post(
        "/api/v1/auth/signup",
        json={"handle": "taken_one", "display_name": "a", "password": "correct-horse-battery"},
    )
    state = _start(auth_client)
    _callback(auth_client, state)
    r = auth_client.post(
        "/api/v1/auth/oauth/signup",
        json={"handle": "taken_one", "display_name": "b"},
        headers=HEADERS,
    )
    assert r.status_code == 409 and r.json()["error"]["code"] == "HANDLE_TAKEN"
    r = auth_client.post(
        "/api/v1/auth/oauth/signup",
        json={"handle": "fresh_one", "display_name": "b"},
        headers=HEADERS,
    )
    assert r.status_code == 200


def test_social_signup_validates_handle(auth_client, oauth):
    state = _start(auth_client)
    _callback(auth_client, state)
    for bad in ("ab", "Upper", "한글아이디", "a" * 21):
        r = auth_client.post(
            "/api/v1/auth/oauth/signup", json={"handle": bad, "display_name": "b"}, headers=HEADERS
        )
        assert r.status_code == 422


def test_two_tabs_same_identity_only_one_account(auth_client, oauth, db):
    # 같은 사람이 두 번 콜백을 거쳐 표가 두 장 생겨도 계정은 하나
    _callback(auth_client, _start(auth_client))
    first = auth_client.cookies.get("oauth_signup")
    _callback(auth_client, _start(auth_client))
    r = auth_client.post(
        "/api/v1/auth/oauth/signup",
        json={"handle": "tab_two", "display_name": "b"},
        headers=HEADERS,
    )
    assert r.status_code == 200
    _set_cookie(auth_client, "oauth_signup", first)
    r = auth_client.post(
        "/api/v1/auth/oauth/signup",
        json={"handle": "tab_one", "display_name": "a"},
        headers=HEADERS,
    )
    assert r.status_code == 409 and r.json()["error"]["code"] == "ALREADY_SIGNED_UP"
    n = db.execute(text("SELECT count(*) FROM app.social_accounts")).scalar()
    assert n == 1


def test_start_is_rate_limited(auth_client, oauth):
    codes = [
        auth_client.get("/api/v1/auth/oauth/google/start", follow_redirects=False).status_code
        for _ in range(31)
    ]
    assert codes[:30] == [302] * 30 and codes[30] == 429
