"""웹 푸시 공개키·구독 등록/삭제.

구독 주소(endpoint)는 서버가 나중에 직접 요청을 보내는 곳이다. 아무 주소나 받으면
서버가 내부망이나 남의 서버로 요청을 보내게 만들 수 있으므로(SSRF) https + 알려진
푸시 서비스 도메인만 받는다.
"""

import re
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_db
from app.core.errors import AppError
from app.models import PushSubscription, User

router = APIRouter(tags=["push"])

MAX_SUBSCRIPTIONS = 5
EXACT_HOSTS = {"fcm.googleapis.com", "updates.push.services.mozilla.com", "web.push.apple.com"}
SUFFIX_HOSTS = (".notify.windows.com",)
B64URL = re.compile(r"^[A-Za-z0-9_\-=]+$")


def allowed_endpoint(url: str) -> bool:
    try:
        u = urlsplit(url)
        port = u.port
    except ValueError:
        return False
    host = (u.hostname or "").lower()
    if u.scheme != "https" or u.username or u.password or port not in (None, 443):
        return False
    return host in EXACT_HOSTS or any(host.endswith(s) and len(host) > len(s) for s in SUFFIX_HOSTS)


class Keys(BaseModel):
    p256dh: str = Field(min_length=1, max_length=200)
    auth: str = Field(min_length=1, max_length=100)

    @field_validator("p256dh", "auth")
    @classmethod
    def _b64(cls, v: str) -> str:
        if not B64URL.match(v):
            raise ValueError("base64url")
        return v


class SubscribeIn(BaseModel):
    endpoint: str = Field(max_length=1000)
    keys: Keys

    @field_validator("endpoint")
    @classmethod
    def _endpoint(cls, v: str) -> str:
        if not allowed_endpoint(v):
            raise ValueError("허용되지 않은 푸시 주소")
        return v


class UnsubscribeIn(BaseModel):
    endpoint: str = Field(max_length=1000)


@router.get("/push/key")
def public_key(request: Request, me: User = Depends(get_current_user)):
    s = request.app.state.settings
    if not s.push_enabled:
        raise AppError(404, "PUSH_DISABLED", "알림 기능이 꺼져 있어요.")
    return {"public_key": s.vapid_public_key}


@router.post("/me/push-subscriptions", status_code=204)
def subscribe(
    body: SubscribeIn, me: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    sub = db.scalar(select(PushSubscription).where(PushSubscription.endpoint == body.endpoint))
    if sub is None:
        sub = PushSubscription(endpoint=body.endpoint)
        db.add(sub)
    # 같은 기기에서 다른 계정으로 로그인했으면 새 계정으로 옮긴다
    sub.user_id, sub.p256dh, sub.auth = me.id, body.keys.p256dh, body.keys.auth
    db.flush()
    ids = db.scalars(
        select(PushSubscription.id)
        .where(PushSubscription.user_id == me.id)
        .order_by(PushSubscription.created_at.desc(), PushSubscription.id.desc())
        .offset(MAX_SUBSCRIPTIONS)
    ).all()
    if ids:
        db.execute(delete(PushSubscription).where(PushSubscription.id.in_(ids)))
    db.commit()
    return Response(status_code=204)


@router.delete("/me/push-subscriptions", status_code=204)
def unsubscribe(
    body: UnsubscribeIn, me: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    db.execute(
        delete(PushSubscription).where(
            PushSubscription.endpoint == body.endpoint, PushSubscription.user_id == me.id
        )
    )
    db.commit()
    return Response(status_code=204)
