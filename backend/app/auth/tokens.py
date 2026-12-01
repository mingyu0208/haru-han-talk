"""액세스 토큰(JWT, 15분)과 리프레시 토큰(무작위값, DB에는 SHA-256 해시만)."""

import hashlib
import secrets
import uuid
from datetime import UTC, datetime, timedelta

import jwt

ACCESS_TTL = timedelta(minutes=15)
REFRESH_TTL = timedelta(days=14)
ALGORITHM = "HS256"


class InvalidTokenError(Exception):
    pass


def create_access_token(user_id: str, secret: str, now: datetime | None = None) -> str:
    now = now or datetime.now(UTC)
    claims = {
        "sub": user_id,
        "typ": "access",
        "iat": int(now.timestamp()),
        "exp": int((now + ACCESS_TTL).timestamp()),
        "jti": uuid.uuid4().hex,
    }
    return jwt.encode(claims, secret, algorithm=ALGORITHM)


def decode_access_token(token: str, secret: str) -> str:
    try:
        # algorithms를 고정해야 alg=none 등 다른 알고리즘으로 바꾼 위조 토큰을 거부한다.
        claims = jwt.decode(
            token, secret, algorithms=[ALGORITHM], options={"require": ["exp", "iat", "sub"]}
        )
    except jwt.PyJWTError as exc:
        raise InvalidTokenError from exc
    if claims.get("typ") != "access":
        raise InvalidTokenError
    return str(claims["sub"])


def new_refresh_token() -> str:
    return secrets.token_urlsafe(32)


def hash_refresh_token(token: str) -> str:
    # 무작위 256비트 값이라 솔트 없는 SHA-256으로 충분하다(추측 불가).
    # 쿠키 값으로 DB 행을 찾아야 하므로 같은 입력은 같은 해시가 나와야 한다.
    return hashlib.sha256(token.encode()).hexdigest()
