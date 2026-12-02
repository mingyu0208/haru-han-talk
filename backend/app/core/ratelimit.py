"""Redis 고정 창(fixed window) rate limit."""

import redis


class RateLimitUnavailable(Exception):
    """Redis에 닿지 않음. 호출 측은 요청을 거부해야 한다(fail closed)."""


class RateLimiter:
    def __init__(self, client: redis.Redis) -> None:
        self._r = client

    def hit(self, key: str, limit: int, window_seconds: int) -> bool:
        """시도 1회를 기록하고, 이번 시도가 허용 범위 안이면 True."""
        k = f"rl:{key}"
        try:
            pipe = self._r.pipeline()
            pipe.incr(k)
            pipe.expire(k, window_seconds, nx=True)  # 첫 시도에만 창 시작
            count, _ = pipe.execute()
        except redis.RedisError as exc:
            raise RateLimitUnavailable from exc
        return int(count) <= limit
