"""상태 확인.

- /health       : 프로세스가 살아 있는지 (의존 서비스 확인 안 함)
- /health/ready : DB·Redis·저장소에 실제로 연결되는지. 하나라도 실패하면 503.
  운영 환경에서는 어느 구성요소가 실패했는지 숨긴다(내부 구조 노출 방지).
"""

import logging
from collections.abc import Callable

import boto3
import redis
from botocore.config import Config
from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy import text

from app.config import Settings
from app.db import get_engine

logger = logging.getLogger("haru.health")
router = APIRouter(tags=["health"])

Check = Callable[[], bool]


def _safe(name: str, fn: Callable[[], None]) -> bool:
    try:
        fn()
        return True
    except Exception as exc:  # 어떤 실패든 '사용 불가'로 처리 (fail closed)
        logger.warning("readiness check failed: %s (%s)", name, type(exc).__name__)
        return False


def build_checks(settings: Settings) -> dict[str, Check]:
    def db() -> None:
        with get_engine(settings.database_url.get_secret_value()).connect() as conn:
            conn.execute(text("SELECT 1"))

    def cache() -> None:
        client = redis.Redis.from_url(
            settings.redis_url.get_secret_value(), socket_timeout=2, socket_connect_timeout=2
        )
        try:
            client.ping()
        finally:
            client.close()

    def storage() -> None:
        s3 = boto3.client(
            "s3",
            endpoint_url=settings.s3_endpoint,
            aws_access_key_id=settings.s3_access_key.get_secret_value(),
            aws_secret_access_key=settings.s3_secret_key.get_secret_value(),
            region_name="us-east-1",
            config=Config(
                connect_timeout=2,
                read_timeout=2,
                retries={"max_attempts": 1},
                s3={"addressing_style": "path"},
            ),
        )
        s3.list_buckets()

    return {
        "database": lambda: _safe("database", db),
        "redis": lambda: _safe("redis", cache),
        "storage": lambda: _safe("storage", storage),
    }


def get_checks(request: Request) -> dict[str, Check]:
    return request.app.state.readiness_checks


@router.get("/health")
def liveness() -> dict:
    return {"status": "ok"}


@router.get("/health/ready")
def readiness(
    request: Request, response: Response, checks: dict[str, Check] = Depends(get_checks)
) -> dict:
    results = {name: check() for name, check in checks.items()}
    ok = all(results.values())
    response.status_code = 200 if ok else 503
    body: dict = {"status": "ok" if ok else "unavailable"}
    if not request.app.state.settings.is_prod:
        body["checks"] = {k: "ok" if v else "fail" for k, v in results.items()}
    return body
