"""저녁 기록 알림 작업(reminder 컨테이너).

    python -m app.reminders

1분마다 '지금 보낼 차례인 사람'을 찾아 웹 푸시를 보낸다.
- 21시대(21:00~21:59)·23시대 KST, 오늘 게시한 기록이 없는 사람에게만
- 기록 없이 지난 날이 3일 이상이면 21시만, 7일 이상이면 보내지 않는다(알림 폭탄 방지)
- (사용자, 날짜, 시각) 기록을 먼저 남기고 보낸다 → 재시작·반복 실행에도 1번만
- 알림에는 일수만 넣는다(사진·글·이름 같은 개인 내용 없음)
"""

import logging
import time
from collections.abc import Callable
from datetime import date, datetime

from sqlalchemy import delete, exists, func, select
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.core.time import KST, kst_today
from app.db import make_session_factory
from app.models import PushSubscription, ReminderLog, User
from app.push import send_push
from app.streak import compute_streak, published_days

log = logging.getLogger("reminders")

SLOTS = (21, 23)
LATE_SLOT_MAX_IDLE = 3  # 이 이상 쉬었으면 23시 알림은 안 보냄
STOP_IDLE = 7  # 이 이상 쉬었으면 알림을 멈춤(다시 기록하면 재개)
INTERVAL_S = 60


def slot_for(now: datetime) -> int | None:
    h = now.astimezone(KST).hour
    return h if h in SLOTS else None


def idle_days(last_active: date | None, created: date, today: date) -> int:
    """오늘 이전에 기록 없이 지나간 날 수."""
    return max(0, (today - (last_active or created)).days - 1)


def message(current: int, slot: int) -> dict:
    if current == 0:
        body = "오늘 하루를 사진 한 장으로 남겨 보세요"
    elif slot == 21:
        body = f"오늘 하루, 사진 한 장 남겨 볼까요? 🔥{current}일째 이어가는 중"
    else:
        body = f"자정까지 1장이면 🔥{current + 1}일째!"
    return {"title": "하루한톡", "body": body, "url": "/camera"}


Sender = Callable[[Settings, PushSubscription, dict], str]


def run_once(db: Session, settings: Settings, now: datetime, send: Sender = send_push) -> int:
    slot = slot_for(now)
    if slot is None:
        return 0
    today = kst_today(now)
    users = db.scalars(
        select(User).where(
            User.reminders_enabled.is_(True),
            User.deleted_at.is_(None),
            exists().where(PushSubscription.user_id == User.id),
            ~exists().where(
                ReminderLog.user_id == User.id, ReminderLog.day == today, ReminderLog.slot == slot
            ),
        )
    ).all()
    sent = 0
    for u in users:
        days = published_days(db, u.id, today)
        if today in days:
            continue
        idle = idle_days(max(days) if days else None, u.created_at.astimezone(KST).date(), today)
        if idle >= STOP_IDLE or (slot == 23 and idle >= LATE_SLOT_MAX_IDLE):
            continue
        payload = message(compute_streak(days, today).current, slot)
        db.add(ReminderLog(user_id=u.id, day=today, slot=slot))
        db.commit()  # 보내기 전에 남긴다: 중간에 죽어도 다시 보내지 않음
        subs = db.scalars(select(PushSubscription).where(PushSubscription.user_id == u.id)).all()
        for s in subs:
            result = send(settings, s, payload)
            if result == "gone":
                db.execute(delete(PushSubscription).where(PushSubscription.id == s.id))
            elif result == "ok":
                s.last_success_at = func.now()
        db.commit()
        sent += 1
    return sent


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    settings = get_settings()
    if not settings.push_enabled:
        log.info("VAPID 키가 없어 알림을 보내지 않습니다(대기).")
        while True:
            time.sleep(3600)
    factory = make_session_factory(settings.database_url.get_secret_value())
    log.info("저녁 기록 알림 시작")
    while True:
        try:
            with factory() as db:
                n = run_once(db, settings, datetime.now(KST))
                if n:
                    log.info("알림 %d명", n)
        except Exception:  # noqa: BLE001 — 한 번 실패해도 작업은 계속
            log.exception("알림 작업 실패")
        time.sleep(INTERVAL_S)


if __name__ == "__main__":
    main()
