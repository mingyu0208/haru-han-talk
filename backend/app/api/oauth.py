"""소셜 로그인 API(구글·카카오).  docs/03-api.md 1절 '소셜 로그인'

위협과 대응
- 로그인 CSRF(공격자 계정으로 피해자를 로그인시킴): state를 브라우저 쿠키와 Redis 둘 다에 두고
  콜백에서 일치 + 한 번만 사용. 구글은 PKCE로 가로챈 code 재사용도 막는다.
- 오픈 리다이렉트: 돌아갈 주소를 입력으로 받지 않는다(/, /login, /signup/social 고정).
- 계정 탈취: 이메일로 기존 계정과 합치지 않는다. (제공자, 고유 번호)만으로 찾는다.
- 오류 노출: 제공자 오류 내용은 로그에만, 화면에는 정해진 코드만 넘긴다.
"""

import hashlib
import hmac
import json
import logging
import secrets
import uuid

from fastapi import APIRouter, Depends, Request
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.auth import (
    HOUR,
    MINUTE,
    TokenOut,
    _issue_tokens,
    _key_part,
    set_refresh_cookie,
    store_refresh_token,
)
from app.api.categories import create_default_categories
from app.api.deps import client_ip, enforce_rate_limit, get_db
from app.auth.oauth import OAuthError
from app.core.errors import AppError
from app.models import SocialAccount, User

log = logging.getLogger(__name__)
router = APIRouter(prefix="/auth/oauth", tags=["auth"])

COOKIE_PATH = "/api/v1/auth/oauth"
STATE_COOKIE = "oauth_state"
TICKET_COOKIE = "oauth_signup"
STATE_TTL = 600  # 제공자 로그인 화면에서 머무를 수 있는 시간
TICKET_TTL = 900  # 아이디를 정하는 데 주는 시간

PROVIDERS = ("google", "kakao")


def _digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def _oauth(request: Request):
    return request.app.state.oauth


def _go(path: str) -> RedirectResponse:
    # 303: 콜백(GET) 뒤 화면으로 보낸다. 주소는 이 파일 안의 고정값만 쓴다.
    return RedirectResponse(path, status_code=303)


def _drop(resp, name: str, samesite: str) -> None:
    resp.delete_cookie(name, path=COOKIE_PATH, httponly=True, secure=True, samesite=samesite)


def _fail(code: str) -> RedirectResponse:
    resp = _go(f"/login?oauth_error={code}")
    _drop(resp, STATE_COOKIE, "lax")
    return resp


def _check_provider(request: Request, provider: str) -> None:
    if provider not in PROVIDERS or provider not in _oauth(request).enabled():
        raise AppError(404, "NOT_FOUND", "찾을 수 없습니다.")


class ProvidersOut(BaseModel):
    providers: list[str]


@router.get("/providers", response_model=ProvidersOut)
def providers(request: Request):
    return ProvidersOut(providers=_oauth(request).enabled())


@router.get("/{provider}/start")
def start(provider: str, request: Request):
    _check_provider(request, provider)
    enforce_rate_limit(request, [(f"oauth:start:{_key_part(client_ip(request))}", 30, MINUTE)])
    state = secrets.token_urlsafe(32)
    verifier = secrets.token_urlsafe(48)  # PKCE: 43~128자
    request.app.state.redis.set(
        f"oauth:state:{_digest(state)}",
        json.dumps({"provider": provider, "verifier": verifier}),
        ex=STATE_TTL,
    )
    url = _oauth(request).authorize_url(provider, state, verifier)
    resp = RedirectResponse(url, status_code=302)
    # 제공자에서 돌아오는 요청은 다른 사이트에서 시작된 이동이라 Strict 쿠키가 실리지 않는다 → Lax.
    resp.set_cookie(
        STATE_COOKIE,
        state,
        max_age=STATE_TTL,
        path=COOKIE_PATH,
        httponly=True,
        secure=True,
        samesite="lax",
    )
    return resp


@router.get("/{provider}/callback")
def callback(
    provider: str,
    request: Request,
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
    db: Session = Depends(get_db),
):
    if provider not in PROVIDERS or provider not in _oauth(request).enabled():
        return _fail("failed")
    try:
        enforce_rate_limit(request, [(f"oauth:cb:{_key_part(client_ip(request))}", 30, MINUTE)])
    except AppError:
        return _fail("busy")

    cookie_state = request.cookies.get(STATE_COOKIE)
    if not state or not cookie_state or not hmac.compare_digest(state, cookie_state):
        return _fail("state")
    try:
        raw = request.app.state.redis.getdel(f"oauth:state:{_digest(state)}")  # 한 번만 사용
    except Exception:
        log.exception("oauth state lookup failed")
        return _fail("failed")
    if raw is None:
        return _fail("state")
    saved = json.loads(raw)
    if saved.get("provider") != provider:
        return _fail("state")
    if error or not code:
        # 사용자가 제공자 화면에서 '취소'를 누른 경우 등
        return _fail("cancelled")
    if len(code) > 2048:
        return _fail("failed")

    try:
        ident = _oauth(request).fetch_identity(provider, code, saved["verifier"])
    except OAuthError as e:
        log.warning("oauth %s failed: %s", provider, e)
        return _fail("failed")

    acct = db.get(SocialAccount, (provider, ident.subject))
    if acct is not None:
        user = db.get(User, acct.user_id)
        if user is None or user.deleted_at is not None:
            return _fail("failed")

        resp = _go("/")
        set_refresh_cookie(resp, store_refresh_token(db, user, uuid.uuid4()))
        _drop(resp, STATE_COOKIE, "lax")
        return resp

    # 처음 온 사람: 아이디를 정하는 화면으로.
    # 제공자 정보는 서버(Redis)에만 두고 브라우저엔 표(ticket)만 준다.
    ticket = secrets.token_urlsafe(32)
    request.app.state.redis.set(
        f"oauth:signup:{_digest(ticket)}",
        json.dumps({"provider": provider, "subject": ident.subject, "name": ident.name}),
        ex=TICKET_TTL,
    )
    resp = _go("/signup/social")
    resp.set_cookie(
        TICKET_COOKIE,
        ticket,
        max_age=TICKET_TTL,
        path=COOKIE_PATH,
        httponly=True,
        secure=True,
        samesite="strict",
    )
    _drop(resp, STATE_COOKIE, "lax")
    return resp


def _ticket(request: Request) -> tuple[str, dict]:
    ticket = request.cookies.get(TICKET_COOKIE)
    if not ticket:
        raise AppError(401, "SIGNUP_EXPIRED", "가입 시간이 지났어요. 처음부터 다시 해 주세요.")
    key = f"oauth:signup:{_digest(ticket)}"
    raw = request.app.state.redis.get(key)
    if raw is None:
        raise AppError(401, "SIGNUP_EXPIRED", "가입 시간이 지났어요. 처음부터 다시 해 주세요.")
    return key, json.loads(raw)


class PendingOut(BaseModel):
    provider: str
    suggested_name: str | None


@router.get("/signup", response_model=PendingOut)
def pending(request: Request):
    _, data = _ticket(request)
    return PendingOut(provider=data["provider"], suggested_name=data.get("name"))


class SocialSignupIn(BaseModel):
    handle: str = Field(pattern=r"^[a-z0-9_]{4,20}$")
    display_name: str = Field(min_length=1, max_length=20)

    @field_validator("display_name")
    @classmethod
    def _strip_name(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("empty")
        return v


@router.post("/signup", response_model=TokenOut)
def social_signup(body: SocialSignupIn, request: Request, db: Session = Depends(get_db)):
    # 쿠키로 인증되는 POST → refresh와 같은 CSRF 헤더 검사
    if not request.headers.get("x-requested-with"):
        raise AppError(403, "CSRF_HEADER_REQUIRED", "잘못된 요청입니다.")
    # 일반 가입과 같은 IP당 한도를 함께 쓴다
    enforce_rate_limit(request, [(f"signup:{_key_part(client_ip(request))}", 5, HOUR)])
    key, data = _ticket(request)

    if db.scalar(select(User.id).where(User.handle == body.handle)) is not None:
        raise AppError(409, "HANDLE_TAKEN", "이미 사용 중인 아이디입니다.")
    user = User(handle=body.handle, display_name=body.display_name, password_hash=None)
    db.add(user)
    try:
        db.flush()
        db.add(SocialAccount(provider=data["provider"], subject=data["subject"], user_id=user.id))
        create_default_categories(db, user.id)
        db.commit()
    except IntegrityError as e:
        db.rollback()
        if "pk_social_accounts" in str(e.orig):
            # 같은 표로 두 번 가입(두 탭 등): 이미 만들어진 계정이 있다
            request.app.state.redis.delete(key)
            msg = "이미 가입했어요. 다시 로그인해 주세요."
            raise AppError(409, "ALREADY_SIGNED_UP", msg) from None
        raise AppError(409, "HANDLE_TAKEN", "이미 사용 중인 아이디입니다.") from None

    # 표는 가입에 성공하면 버린다(아이디 중복일 땐 다시 시도 가능)
    request.app.state.redis.delete(key)

    resp = _issue_tokens(request, db, user, family_id=uuid.uuid4())
    _drop(resp, TICKET_COOKIE, "strict")
    return resp
