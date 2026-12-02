"""요청마다 쓰는 공통 의존성: DB 세션, 현재 사용자, rate limit."""

import uuid
from collections.abc import Iterator

from fastapi import Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.tokens import InvalidTokenError, decode_access_token
from app.core.errors import AppError
from app.core.ratelimit import RateLimiter, RateLimitUnavailable
from app.models import User


def get_db(request: Request) -> Iterator[Session]:
    session = request.app.state.session_factory()
    try:
        yield session
    finally:
        session.close()


def unauthorized() -> AppError:
    return AppError(
        401, "UNAUTHORIZED", "로그인이 필요합니다.", headers={"WWW-Authenticate": "Bearer"}
    )


def get_current_user(request: Request, db: Session = Depends(get_db)) -> User:
    scheme, _, token = request.headers.get("authorization", "").partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise unauthorized()
    secret = request.app.state.settings.jwt_secret.get_secret_value()
    try:
        user_id = uuid.UUID(decode_access_token(token, secret))
    except (InvalidTokenError, ValueError) as exc:
        raise unauthorized() from exc
    user = db.scalar(select(User).where(User.id == user_id, User.deleted_at.is_(None)))
    if user is None:  # 탈퇴한 사용자의 토큰은 만료 전이라도 거부
        raise unauthorized()
    return user


def client_ip(request: Request) -> str:
    # 운영에서는 uvicorn --proxy-headers 가 nginx가 덮어쓴 X-Forwarded-For 로 이 값을 채운다.
    # 앱이 요청 헤더를 직접 읽지 않으므로 클라이언트가 보낸 헤더로 IP를 바꿀 수 없다.
    return request.client.host if request.client else "unknown"


def enforce_rate_limit(request: Request, rules: list[tuple[str, int, int]], cost: int = 1) -> None:
    """rules: (key, limit, window_seconds). 모든 규칙에 cost만큼 기록하고, 하나라도 넘으면 429."""
    limiter = RateLimiter(request.app.state.redis)
    try:
        allowed = [limiter.hit(key, limit, window, cost) for key, limit, window in rules]
    except RateLimitUnavailable as exc:
        raise AppError(503, "SERVICE_UNAVAILABLE", "잠시 후 다시 시도해 주세요.") from exc
    if not all(allowed):
        raise AppError(
            429, "TOO_MANY_REQUESTS", "요청이 너무 많습니다. 잠시 후 다시 시도해 주세요."
        )
