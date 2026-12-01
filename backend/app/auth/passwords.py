"""비밀번호 해시(argon2id)와 비밀번호 정책."""

from functools import lru_cache
from pathlib import Path

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

MIN_LENGTH = 10
# 문자 수 기준. argon2는 길이 제한이 없지만, 아주 긴 입력으로 해시 계산 비용을 키우는 공격을 막는다.
MAX_LENGTH = 72

_hasher = PasswordHasher()  # argon2id, 라이브러리 권장 기본값(RFC 9106 기반)
# 없는 아이디로 로그인할 때 비교할 가짜 해시. 실제 해시 비교와 같은 시간을 쓰게 한다.
_DUMMY_HASH = _hasher.hash("dummy-password-for-timing-equalization")


class PasswordPolicyError(ValueError):
    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


@lru_cache
def _common_passwords() -> frozenset[str]:
    path = Path(__file__).with_name("common_passwords.txt")
    lines = path.read_text(encoding="utf-8").splitlines()
    return frozenset(line.strip().lower() for line in lines if line.strip())


def check_password_policy(password: str, handle: str) -> None:
    if len(password) < MIN_LENGTH:
        raise PasswordPolicyError("TOO_SHORT")
    if len(password) > MAX_LENGTH:
        raise PasswordPolicyError("TOO_LONG")
    if password.lower() in _common_passwords():
        raise PasswordPolicyError("TOO_COMMON")
    if handle and handle.lower() in password.lower():
        raise PasswordPolicyError("CONTAINS_HANDLE")


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str | None, password: str) -> bool:
    """password_hash가 None(없는 사용자)이어도 같은 비용의 비교를 수행하고 False를 돌려준다."""
    try:
        return _hasher.verify(password_hash or _DUMMY_HASH, password) and password_hash is not None
    except (VerificationError, InvalidHashError):
        return False
