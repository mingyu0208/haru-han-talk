"""제공자 통신(OAuthClient)을 흉내 낸 HTTP로 확인한다. 실제 구글·카카오 호출은 키가 있어야 가능."""

import json
from urllib.parse import parse_qs, urlparse

import httpx
import pytest

from app.auth.oauth import OAuthClient, OAuthError, pkce_challenge
from tests.conftest import make_settings


def _settings(**kw):
    return make_settings(
        google_client_id="gid",
        google_client_secret="gsecret",
        kakao_rest_api_key="kkey",
        kakao_client_secret="ksecret",
        **kw,
    )


def _client(handler) -> OAuthClient:
    return OAuthClient(_settings(), httpx.Client(transport=httpx.MockTransport(handler)))


def test_pkce_challenge_is_s256_base64url_without_padding():
    import base64
    import hashlib

    v = "V" * 43
    expected = base64.b64encode(hashlib.sha256(v.encode()).digest()).decode()
    expected = expected.replace("+", "-").replace("/", "_").rstrip("=")
    assert pkce_challenge(v) == expected and len(expected) == 43


def test_google_authorize_url_has_state_pkce_and_exact_redirect():
    c = _client(lambda r: httpx.Response(500))
    q = parse_qs(urlparse(c.authorize_url("google", "S", "V" * 43)).query)
    assert q["state"] == ["S"] and q["client_id"] == ["gid"]
    assert q["code_challenge_method"] == ["S256"] and q["code_challenge"] == [
        pkce_challenge("V" * 43)
    ]
    assert q["redirect_uri"] == ["http://localhost:8080/api/v1/auth/oauth/google/callback"]
    assert q["scope"] == ["openid profile"]  # 이메일은 요청하지 않음


def test_kakao_authorize_url():
    c = _client(lambda r: httpx.Response(500))
    url = c.authorize_url("kakao", "S", "V")
    assert url.startswith("https://kauth.kakao.com/oauth/authorize?")
    q = parse_qs(urlparse(url).query)
    assert q["client_id"] == ["kkey"] and q["state"] == ["S"]


def test_google_exchange_sends_secret_and_verifier():
    calls = []

    def handler(req: httpx.Request):
        calls.append(req)
        if req.url.host == "oauth2.googleapis.com":
            return httpx.Response(200, json={"access_token": "AT", "id_token": "x"})
        assert req.headers["authorization"] == "Bearer AT"
        return httpx.Response(200, json={"sub": "1077", "name": "김민지\u0007"})

    ident = _client(handler).fetch_identity("google", "CODE", "VER")
    assert (ident.subject, ident.name) == ("1077", "김민지")  # 제어문자 제거
    form = parse_qs(calls[0].content.decode())
    assert form["code"] == ["CODE"] and form["code_verifier"] == ["VER"]
    assert form["client_secret"] == ["gsecret"]


def test_kakao_exchange_reads_numeric_id_and_nickname():
    def handler(req: httpx.Request):
        if req.url.host == "kauth.kakao.com":
            form = parse_qs(req.content.decode())
            assert form["client_secret"] == ["ksecret"]
            return httpx.Response(200, json={"access_token": "KT"})
        body = {"id": 4242, "kakao_account": {"profile": {"nickname": "민지" * 20}}}
        return httpx.Response(200, content=json.dumps(body))

    ident = _client(handler).fetch_identity("kakao", "C", "V")
    assert ident.subject == "4242" and len(ident.name) == 20


@pytest.mark.parametrize(
    "token_resp,user_resp",
    [
        (httpx.Response(400, json={"error": "invalid_grant"}), None),
        (httpx.Response(200, json={}), None),
        (httpx.Response(200, json={"access_token": "AT"}), httpx.Response(401)),
        (httpx.Response(200, json={"access_token": "AT"}), httpx.Response(200, json={"sub": ""})),
        (httpx.Response(200, json={"access_token": "AT"}), httpx.Response(200, json={"sub": 5})),
    ],
)
def test_google_failures_raise(token_resp, user_resp):
    def handler(req):
        return token_resp if req.url.host == "oauth2.googleapis.com" else user_resp

    with pytest.raises(OAuthError):
        _client(handler).fetch_identity("google", "C", "V")


@pytest.mark.parametrize("kid", [None, "123", 0, -1, True])
def test_kakao_bad_id_raises(kid):
    def handler(req):
        if req.url.host == "kauth.kakao.com":
            return httpx.Response(200, json={"access_token": "KT"})
        return httpx.Response(200, json={"id": kid})

    with pytest.raises(OAuthError):
        _client(handler).fetch_identity("kakao", "C", "V")


def test_network_error_becomes_oauth_error():
    def handler(req):
        raise httpx.ConnectError("down")

    with pytest.raises(OAuthError):
        _client(handler).fetch_identity("google", "C", "V")


def test_settings_require_pairs_and_https_in_prod():
    with pytest.raises(ValueError):
        make_settings(google_client_id="gid")
    with pytest.raises(ValueError):
        make_settings(kakao_rest_api_key="k")
    assert make_settings().oauth_providers == []
    assert _settings().oauth_providers == ["google", "kakao"]


def test_prod_with_social_login_requires_https_base_url():
    with pytest.raises(ValueError, match="https"):
        _settings(app_env="prod")
    assert _settings(app_env="prod", public_base_url="https://haru.example").oauth_providers
