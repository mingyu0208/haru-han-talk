"""인증 보안 부품 단위 테스트 (DB 불필요)."""

import time
from datetime import UTC, datetime, timedelta

import fakeredis
import jwt
import pytest

from app.auth.passwords import (
    PasswordPolicyError,
    check_password_policy,
    hash_password,
    verify_password,
)
from app.auth.tokens import (
    ACCESS_TTL,
    InvalidTokenError,
    create_access_token,
    decode_access_token,
    hash_refresh_token,
    new_refresh_token,
)
from app.core.ratelimit import RateLimiter, RateLimitUnavailable

SECRET = "s" * 40


# ---------- 비밀번호 ----------


def test_password_hash_is_argon2id_and_not_plaintext():
    h = hash_password("correct-horse-battery")
    assert h.startswith("$argon2id$")
    assert "correct-horse-battery" not in h


def test_same_password_hashes_differently_each_time():
    # 솔트가 매번 달라야 같은 비밀번호 사용자끼리 해시로 구분되지 않는다.
    assert hash_password("correct-horse-battery") != hash_password("correct-horse-battery")


def test_verify_password():
    h = hash_password("correct-horse-battery")
    assert verify_password(h, "correct-horse-battery") is True
    assert verify_password(h, "wrong-horse-battery") is False


def test_verify_without_user_hash_returns_false_but_still_does_the_work():
    # 없는 아이디일 때도 실제 해시 비교만큼 시간을 써야 응답 시간으로 아이디 존재를 알 수 없다.
    real = hash_password("correct-horse-battery")

    def median(fn) -> float:
        times = []
        for _ in range(5):
            t = time.perf_counter()
            fn()
            times.append(time.perf_counter() - t)
        return sorted(times)[2]

    t_real = median(lambda: verify_password(real, "wrong-password-1"))
    t_missing = median(lambda: verify_password(None, "wrong-password-1"))
    assert verify_password(None, "anything-at-all") is False
    assert t_missing > t_real * 0.5


@pytest.mark.parametrize(
    "pw,reason",
    [
        ("short-pw1", "TOO_SHORT"),  # 9자
        ("a" * 73, "TOO_LONG"),
        ("1234567890", "TOO_COMMON"),
        ("Password123", "TOO_COMMON"),  # 대소문자만 달라도 거부
        ("mingyu_01abc", "CONTAINS_HANDLE"),
    ],
)
def test_password_policy_rejects(pw, reason):
    with pytest.raises(PasswordPolicyError) as e:
        check_password_policy(pw, handle="mingyu_01")
    assert e.value.reason == reason


def test_password_policy_accepts_reasonable_password():
    check_password_policy("탄산이-톡-터지는-하루", handle="mingyu_01")
    check_password_policy("x" * 72, handle="mingyu_01")


# ---------- 액세스 토큰 (JWT) ----------


def test_access_token_roundtrip_and_15min_ttl():
    now = datetime.now(UTC)
    token = create_access_token("user-1", SECRET, now=now)
    assert decode_access_token(token, SECRET) == "user-1"
    claims = jwt.decode(token, SECRET, algorithms=["HS256"])
    assert claims["exp"] - claims["iat"] == 15 * 60
    assert ACCESS_TTL == timedelta(minutes=15)


def test_expired_access_token_rejected():
    old = datetime.now(UTC) - timedelta(minutes=16)
    token = create_access_token("user-1", SECRET, now=old)
    with pytest.raises(InvalidTokenError):
        decode_access_token(token, SECRET)


def test_token_signed_with_other_key_rejected():
    token = create_access_token("user-1", "o" * 40)
    with pytest.raises(InvalidTokenError):
        decode_access_token(token, SECRET)


def test_alg_none_token_rejected():
    # 서명 없는 토큰(alg=none)을 받아들이면 누구나 아무 사용자로 위장할 수 있다.
    now = int(time.time())
    forged = jwt.encode(
        {"sub": "user-1", "typ": "access", "iat": now, "exp": now + 600},
        key=None,
        algorithm="none",
    )
    with pytest.raises(InvalidTokenError):
        decode_access_token(forged, SECRET)


def test_token_with_wrong_type_rejected():
    now = int(time.time())
    other = jwt.encode(
        {"sub": "user-1", "typ": "refresh", "iat": now, "exp": now + 600}, SECRET, "HS256"
    )
    with pytest.raises(InvalidTokenError):
        decode_access_token(other, SECRET)


def test_garbage_token_rejected():
    with pytest.raises(InvalidTokenError):
        decode_access_token("not.a.jwt", SECRET)


# ---------- 리프레시 토큰 ----------


def test_refresh_token_is_random_and_hashed_with_sha256():
    a, b = new_refresh_token(), new_refresh_token()
    assert a != b
    assert len(a) >= 43  # 32바이트 이상의 무작위값
    h = hash_refresh_token(a)
    assert len(h) == 64 and all(c in "0123456789abcdef" for c in h)
    assert a not in h
    assert hash_refresh_token(a) == h  # 조회용이므로 같은 입력은 같은 해시


# ---------- Rate limit ----------


def test_rate_limiter_blocks_after_limit():
    rl = RateLimiter(fakeredis.FakeRedis())
    results = [rl.hit("k", limit=5, window_seconds=60) for _ in range(6)]
    assert results == [True] * 5 + [False]


def test_rate_limiter_keys_are_independent():
    rl = RateLimiter(fakeredis.FakeRedis())
    for _ in range(5):
        rl.hit("a", limit=5, window_seconds=60)
    assert rl.hit("a", limit=5, window_seconds=60) is False
    assert rl.hit("b", limit=5, window_seconds=60) is True


def test_rate_limiter_window_expires():
    r = fakeredis.FakeRedis()
    rl = RateLimiter(r)
    for _ in range(5):
        rl.hit("k", limit=5, window_seconds=60)
    assert 0 < r.ttl("rl:k") <= 60  # 창이 끝나면 키가 사라진다
    r.delete("rl:k")
    assert rl.hit("k", limit=5, window_seconds=60) is True


def test_rate_limiter_fails_closed_when_redis_down():
    # Redis가 죽었다고 제한 없이 통과시키면 그 틈에 무차별 대입이 가능하다.
    import redis

    down = redis.Redis(host="127.0.0.1", port=1, socket_connect_timeout=0.2)
    with pytest.raises(RateLimitUnavailable):
        RateLimiter(down).hit("k", limit=5, window_seconds=60)
