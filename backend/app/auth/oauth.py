"""소셜 로그인 제공자(구글·카카오)와 주고받는 부분.

흐름(서버가 처리하는 authorization code 방식):
  1) 브라우저 → /auth/oauth/<p>/start → 제공자 로그인 화면(state 포함, 구글은 PKCE도)
  2) 제공자 → /auth/oauth/<p>/callback?code&state
  3) 서버가 code를 비밀값과 함께 토큰으로 바꾸고(서버↔제공자 TLS 직접 통신),
     그 토큰으로 사용자 정보 API를 불러 '제공자 안의 고유 번호(subject)'를 얻는다.
     ID 토큰 서명 검증 대신 사용자 정보 API를 쓰는 이유: 토큰을 브라우저를 거치지 않고
     제공자에게서 직접 받았으므로 출처가 보장되고, 키 목록(JWKS) 관리가 필요 없다.

이메일은 요청하지 않는다(가입에 필요 없고, 같은 이메일로 계정을 합치는 것은 탈취 위험이 있다).
"""

import base64
import hashlib
from dataclasses import dataclass
from urllib.parse import urlencode

import httpx

from app.config import Settings

TIMEOUT = httpx.Timeout(10.0, connect=5.0)


class OAuthError(Exception):
    """제공자 응답이 실패했거나 형식이 맞지 않음. 메시지는 로그용이고 사용자에게 보여주지 않는다."""


@dataclass(frozen=True)
class Identity:
    subject: str
    name: str | None


def pkce_challenge(verifier: str) -> str:
    digest = hashlib.sha256(verifier.encode()).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode()


def _clean_name(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    # 제어문자를 빼고 20자로 자른다(가입 화면의 추천 이름으로만 쓰고, 사용자가 고칠 수 있음).
    name = "".join(ch for ch in value if ch.isprintable()).strip()[:20]
    return name or None


class OAuthClient:
    def __init__(self, settings: Settings, client: httpx.Client | None = None) -> None:
        self._s = settings
        self._http = client or httpx.Client(timeout=TIMEOUT)

    def enabled(self) -> list[str]:
        return self._s.oauth_providers

    def redirect_uri(self, provider: str) -> str:
        return f"{self._s.public_base_url.rstrip('/')}/api/v1/auth/oauth/{provider}/callback"

    def authorize_url(self, provider: str, state: str, verifier: str) -> str:
        if provider == "google":
            q = {
                "client_id": self._s.google_client_id,
                "redirect_uri": self.redirect_uri(provider),
                "response_type": "code",
                "scope": "openid profile",
                "state": state,
                "code_challenge": pkce_challenge(verifier),
                "code_challenge_method": "S256",
                "prompt": "select_account",
            }
            return "https://accounts.google.com/o/oauth2/v2/auth?" + urlencode(q)
        if provider == "kakao":
            q = {
                "client_id": self._s.kakao_rest_api_key,
                "redirect_uri": self.redirect_uri(provider),
                "response_type": "code",
                "state": state,
            }
            return "https://kauth.kakao.com/oauth/authorize?" + urlencode(q)
        raise OAuthError(f"unknown provider {provider}")

    def fetch_identity(self, provider: str, code: str, verifier: str) -> Identity:
        try:
            if provider == "google":
                return self._google(code, verifier)
            if provider == "kakao":
                return self._kakao(code)
        except httpx.HTTPError as e:
            raise OAuthError(f"{provider} network: {type(e).__name__}") from None
        raise OAuthError(f"unknown provider {provider}")

    def _post_token(self, url: str, data: dict) -> str:
        r = self._http.post(url, data=data, headers={"Accept": "application/json"})
        if r.status_code != 200:
            raise OAuthError(f"token status {r.status_code}")
        token = r.json().get("access_token")
        if not isinstance(token, str) or not token:
            raise OAuthError("token missing")
        return token

    def _get_json(self, url: str, token: str) -> dict:
        r = self._http.get(url, headers={"Authorization": f"Bearer {token}"})
        if r.status_code != 200:
            raise OAuthError(f"userinfo status {r.status_code}")
        body = r.json()
        if not isinstance(body, dict):
            raise OAuthError("userinfo not object")
        return body

    def _google(self, code: str, verifier: str) -> Identity:
        secret = self._s.google_client_secret
        token = self._post_token(
            "https://oauth2.googleapis.com/token",
            {
                "grant_type": "authorization_code",
                "code": code,
                "client_id": self._s.google_client_id,
                "client_secret": secret.get_secret_value() if secret else "",
                "redirect_uri": self.redirect_uri("google"),
                "code_verifier": verifier,
            },
        )
        info = self._get_json("https://openidconnect.googleapis.com/v1/userinfo", token)
        sub = info.get("sub")
        if not isinstance(sub, str) or not sub or len(sub) > 255:
            raise OAuthError("google sub invalid")
        return Identity(subject=sub, name=_clean_name(info.get("name")))

    def _kakao(self, code: str) -> Identity:
        secret = self._s.kakao_client_secret
        token = self._post_token(
            "https://kauth.kakao.com/oauth/token",
            {
                "grant_type": "authorization_code",
                "code": code,
                "client_id": self._s.kakao_rest_api_key,
                "client_secret": secret.get_secret_value() if secret else "",
                "redirect_uri": self.redirect_uri("kakao"),
            },
        )
        info = self._get_json("https://kapi.kakao.com/v2/user/me", token)
        kid = info.get("id")
        # bool은 int의 하위형이라 따로 거른다
        if isinstance(kid, bool) or not isinstance(kid, int) or kid <= 0:
            raise OAuthError("kakao id invalid")
        account = info.get("kakao_account")
        profile = account.get("profile") if isinstance(account, dict) else None
        props = info.get("properties")
        name = (profile or {}).get("nickname") if isinstance(profile, dict) else None
        if name is None and isinstance(props, dict):
            name = props.get("nickname")
        return Identity(subject=str(kid), name=_clean_name(name))
