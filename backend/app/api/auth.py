"""인증 API: 가입 · 로그인 · 재발급(교체 + 재사용 탐지) · 로그아웃.  docs/03-api.md 1절"""

import hashlib
import uuid
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.categories import create_default_categories
from app.api.deps import client_ip, enforce_rate_limit, get_current_user, get_db
from app.auth.passwords import (
    PasswordPolicyError,
    check_password_policy,
    hash_password,
    verify_password,
)
from app.auth.tokens import (
    ACCESS_TTL,
    REFRESH_TTL,
    create_access_token,
    hash_refresh_token,
    new_refresh_token,
)
from app.core.errors import AppError
from app.models import RefreshToken, User

router = APIRouter(prefix="/auth", tags=["auth"])

COOKIE_NAME = "refresh_token"
COOKIE_PATH = "/api/v1/auth"  # 인증 API에만 전송 → 다른 API 요청에는 리프레시 토큰이 실리지 않음

MINUTE, HOUR = 60, 3600

# 재발급 응답이 도중에 끊기면(새로고침·터널 끊김) 브라우저에는 이미 교체된 옛 쿠키가 남는다.
# 교체 직후 이 시간 안에 옛 토큰이 다시 오면 탈취로 보지 않고 한 번 더 교체해 준다.
REUSE_GRACE = timedelta(seconds=10)


# ---------- 요청/응답 형식 ----------


class SignupIn(BaseModel):
    handle: str = Field(pattern=r"^[a-z0-9_]{4,20}$")
    display_name: str = Field(min_length=1, max_length=20)
    # 정책(10~72자 등) 검사는 check_password_policy가 한다. 여기서는 터무니없는 크기만 막는다.
    password: str = Field(max_length=256)

    @field_validator("display_name")
    @classmethod
    def _strip_name(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("empty")
        return v


class LoginIn(BaseModel):
    # 로그인에는 형식 규칙을 적용하지 않는다(형식 오류 응답으로 계정 규칙을 알려주지 않기 위해).
    handle: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=256)


class UserOut(BaseModel):
    id: uuid.UUID
    handle: str
    display_name: str


class SignupOut(BaseModel):
    user: UserOut


class TokenOut(BaseModel):
    access_token: str
    expires_in: int = int(ACCESS_TTL.total_seconds())


# ---------- 내부 도우미 ----------


def _now() -> datetime:
    return datetime.now(UTC)


def _key_part(value: str) -> str:
    # Redis 키에 사용자 입력을 그대로 넣지 않는다(구분자 충돌·길이 문제 방지).
    return hashlib.sha256(value.encode()).hexdigest()[:32]


def store_refresh_token(db: Session, user: User, family_id: uuid.UUID) -> str:
    """새 리프레시 토큰을 저장(해시만)하고 원문을 돌려준다. commit까지 한다."""
    raw = new_refresh_token()
    db.add(
        RefreshToken(
            user_id=user.id,
            token_hash=hash_refresh_token(raw),
            family_id=family_id,
            expires_at=_now() + REFRESH_TTL,
        )
    )
    db.commit()
    return raw


def _issue_tokens(request: Request, db: Session, user: User, family_id: uuid.UUID) -> JSONResponse:
    raw = store_refresh_token(db, user, family_id)
    secret = request.app.state.settings.jwt_secret.get_secret_value()
    body = TokenOut(access_token=create_access_token(str(user.id), secret, now=_now()))
    response = JSONResponse(body.model_dump())
    set_refresh_cookie(response, raw)
    return response


def set_refresh_cookie(response: Response, raw: str) -> None:
    response.set_cookie(
        COOKIE_NAME,
        raw,
        max_age=int(REFRESH_TTL.total_seconds()),
        path=COOKIE_PATH,
        httponly=True,  # JS(XSS)로 읽을 수 없음
        secure=True,  # HTTPS로만 전송 (localhost는 브라우저가 예외 허용)
        samesite="strict",  # 다른 사이트에서 시작된 요청에는 쿠키를 싣지 않음 (CSRF 1차 방어)
    )


def _revoke_family(db: Session, family_id: uuid.UUID, now: datetime) -> int:
    """로그인 1회분(가족)의 살아 있는 토큰을 모두 폐기하고 폐기한 개수를 돌려준다."""
    return db.execute(
        update(RefreshToken)
        .where(RefreshToken.family_id == family_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=now)
    ).rowcount


def _clear_cookie(response: Response) -> None:
    response.delete_cookie(
        COOKIE_NAME, path=COOKIE_PATH, httponly=True, secure=True, samesite="strict"
    )


def _refresh_error(request: Request, code: str) -> JSONResponse:
    """재발급 실패: 401 + 쿠키 삭제. (AppError 대신 직접 응답해야 쿠키 삭제 헤더를 붙일 수 있다)"""
    request_id = getattr(request.state, "request_id", None)
    body = {"error": {"code": code, "message": "다시 로그인해 주세요.", "request_id": request_id}}
    response = JSONResponse(body, status_code=401)
    _clear_cookie(response)
    return response


# ---------- 엔드포인트 ----------


@router.post("/signup", status_code=201, response_model=SignupOut)
def signup(body: SignupIn, request: Request, db: Session = Depends(get_db)):
    enforce_rate_limit(request, [(f"signup:{_key_part(client_ip(request))}", 5, HOUR)])
    try:
        check_password_policy(body.password, handle=body.handle)
    except PasswordPolicyError as e:
        raise AppError(
            422, "WEAK_PASSWORD", "더 안전한 비밀번호를 사용해 주세요.", reason=e.reason
        ) from None

    if db.scalar(select(User.id).where(User.handle == body.handle)) is not None:
        raise AppError(409, "HANDLE_TAKEN", "이미 사용 중인 아이디입니다.")
    user = User(
        handle=body.handle,
        display_name=body.display_name,
        password_hash=hash_password(body.password),
    )
    db.add(user)
    try:
        db.flush()  # user.id 확정 + 아이디 중복이면 여기서 IntegrityError
        create_default_categories(
            db, user.id
        )  # 같은 트랜잭션: 사용자만 생기고 카테고리가 없는 상태 방지
        db.commit()
    except IntegrityError:  # 동시에 같은 아이디로 가입한 경우
        db.rollback()
        raise AppError(409, "HANDLE_TAKEN", "이미 사용 중인 아이디입니다.") from None
    return SignupOut(user=UserOut(id=user.id, handle=user.handle, display_name=user.display_name))


@router.post("/login", response_model=TokenOut)
def login(body: LoginIn, request: Request, db: Session = Depends(get_db)):
    handle = body.handle.strip().lower()  # 아이디는 소문자만 존재 → 대소문자 바꿔 제한 우회 방지
    ip = _key_part(client_ip(request))
    who = f"{_key_part(handle)}:{ip}"
    enforce_rate_limit(
        request,
        [
            (f"login:m:{who}", 5, MINUTE),
            (f"login:h:{who}", 20, HOUR),
            # 아이디를 바꿔 가며 대입(password spraying) 차단. 공유 IP(학교·회사)를 고려해 넉넉히.
            (f"login:ip:m:{ip}", 30, MINUTE),
            (f"login:ip:h:{ip}", 100, HOUR),
        ],
    )

    user = db.scalar(select(User).where(User.handle == handle, User.deleted_at.is_(None)))
    # 사용자가 없어도 같은 비용의 해시 비교를 해서 응답 시간 차이를 없앤다(타이밍 공격 방지).
    ok = verify_password(user.password_hash if user else None, body.password)
    if not (user and ok):
        raise AppError(401, "INVALID_CREDENTIALS", "아이디 또는 비밀번호가 올바르지 않습니다.")
    return _issue_tokens(request, db, user, family_id=uuid.uuid4())


@router.post("/refresh", response_model=TokenOut)
def refresh(request: Request, db: Session = Depends(get_db)):
    # CSRF 2차 방어: 다른 사이트의 form/img 요청은 이 헤더를 붙일 수 없고,
    # fetch로 붙이면 CORS 사전 요청(preflight)에서 허용 출처가 아니면 막힌다.
    if not request.headers.get("x-requested-with"):
        raise AppError(403, "CSRF_HEADER_REQUIRED", "잘못된 요청입니다.")

    raw = request.cookies.get(COOKIE_NAME)
    if not raw:
        raise AppError(401, "UNAUTHORIZED", "다시 로그인해 주세요.")

    # 같은 토큰으로 동시에 두 요청이 와도 하나만 교체에 성공하도록 행을 잠근다.
    token = db.scalar(
        select(RefreshToken)
        .where(RefreshToken.token_hash == hash_refresh_token(raw))
        .with_for_update()
    )
    now = _now()
    if token is None:
        db.rollback()
        return _refresh_error(request, "UNAUTHORIZED")

    if token.revoked_at is not None:
        # 이미 교체(또는 로그아웃)된 토큰이 다시 왔다 = 탈취 의심.
        # 공격자와 정상 사용자 중 누가 최신 토큰을 갖고 있는지 알 수 없으므로 가족 전체를 폐기한다.
        #
        # 예외(REUSE_GRACE): 방금 교체된 토큰이고 가족이 아직 살아 있으면 끊긴 응답의 재시도로 본다.
        # 이때도 살아 있던 토큰은 폐기하고 새것 하나만 준다. 유효한 토큰은 언제나 하나뿐이라,
        # 공격자가 이 틈을 쓰더라도 상대가 다음에 재발급할 때 재사용으로 드러나 둘 다 끊긴다.
        # 로그아웃·탈취 탐지로 끝난 가족은 살아 있는 토큰이 없으므로 되살아나지 않는다.
        alive = _revoke_family(db, token.family_id, now)
        if not (alive and now - token.revoked_at <= REUSE_GRACE):
            db.commit()
            return _refresh_error(request, "REFRESH_TOKEN_REUSED")

    user = db.get(User, token.user_id)
    if token.expires_at <= now or user is None or user.deleted_at is not None:
        db.rollback()
        return _refresh_error(request, "UNAUTHORIZED")

    if token.revoked_at is None:
        token.revoked_at = now  # 교체: 쓴 토큰은 즉시 폐기
    return _issue_tokens(request, db, user, family_id=token.family_id)


@router.post("/logout", status_code=204)
def logout(request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    raw = request.cookies.get(COOKIE_NAME)
    if raw:
        family = db.scalar(
            select(RefreshToken.family_id).where(
                RefreshToken.token_hash == hash_refresh_token(raw),
                RefreshToken.user_id == user.id,  # 남의 토큰은 건드리지 않음
            )
        )
        if family is not None:
            # 쿠키의 토큰 하나가 아니라 로그인 1회분 전체를 끝낸다(REUSE_GRACE로 되살아나지 않게)
            _revoke_family(db, family, _now())
            db.commit()
    response = Response(status_code=204)
    _clear_cookie(response)
    return response


class PasswordChangeIn(BaseModel):
    current: str = Field(max_length=256)
    new: str = Field(max_length=256)  # 정책 검사는 check_password_policy


@router.post("/password", response_model=TokenOut)
def change_password(
    body: PasswordChangeIn,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """비밀번호 바꾸기. 성공하면 모든 기기의 로그인을 끊고 이 기기에만 새 토큰을 준다.

    현재 비밀번호가 틀리면 401이 아니라 400: 화면이 '로그인 만료'로 오해해 재발급하지 않게.
    """
    enforce_rate_limit(request, [(f"pwchange:{user.id}", 5, 15 * MINUTE)])
    if user.password_hash is None:
        raise AppError(400, "NO_PASSWORD", "소셜 로그인 계정에는 비밀번호가 없습니다.")
    if not verify_password(user.password_hash, body.current):
        raise AppError(400, "WRONG_PASSWORD", "현재 비밀번호가 올바르지 않습니다.")
    try:
        check_password_policy(body.new, handle=user.handle)
    except PasswordPolicyError as e:
        raise AppError(
            422, "WEAK_PASSWORD", "더 안전한 비밀번호를 사용해 주세요.", reason=e.reason
        ) from None
    user.password_hash = hash_password(body.new)
    db.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user.id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=_now())
    )
    return _issue_tokens(request, db, user, family_id=uuid.uuid4())  # commit 포함
