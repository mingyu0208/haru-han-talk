"""웹 푸시 한 건 보내기. 실패해도 예외를 밖으로 던지지 않는다(다음 사람 전송이 계속되도록)."""

import json
import logging
from typing import Literal, Protocol

from py_vapid import Vapid
from pywebpush import WebPushException, webpush

from app.config import Settings

log = logging.getLogger(__name__)

TIMEOUT_S = 10
TTL_S = 2 * 60 * 60  # 기기가 꺼져 있으면 2시간까지 푸시 서버가 보관


class Subscription(Protocol):
    endpoint: str
    p256dh: str
    auth: str


def send_push(
    settings: Settings, sub: Subscription, payload: dict
) -> Literal["ok", "gone", "error"]:
    assert settings.vapid_private_key is not None
    try:
        webpush(
            subscription_info={
                "endpoint": sub.endpoint,
                "keys": {"p256dh": sub.p256dh, "auth": sub.auth},
            },
            data=json.dumps(payload, ensure_ascii=False),
            vapid_private_key=Vapid.from_raw(
                settings.vapid_private_key.get_secret_value().encode()
            ),
            vapid_claims={
                "sub": settings.vapid_subject
            },  # webpush가 aud·exp를 채워 넣으므로 매번 새 dict
            timeout=TIMEOUT_S,
            ttl=TTL_S,
        )
        return "ok"
    except WebPushException as e:
        status = getattr(e.response, "status_code", None)
        if status in (404, 410):  # 구독 만료·해지
            return "gone"
        log.warning("push failed: status=%s", status)  # endpoint·키는 남기지 않음
        return "error"
    except Exception as e:  # noqa: BLE001 — 네트워크 오류 등도 다음 사람 전송을 막지 않는다
        log.warning("push failed: %s", type(e).__name__)
        return "error"
