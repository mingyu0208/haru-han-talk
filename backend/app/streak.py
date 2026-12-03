"""연속 기록(🔥) 계산.

저장하지 않고 게시한 날(KST) 목록으로부터 매번 계산한다(숫자가 어긋날 일이 없다).
규칙(설계: docs/superpowers/specs/2026-12-03-streak-reminder-design.md)
- 그날 1개 이상 게시한 날 = 1일
- 오늘은 아직 안 올렸어도 끊기지 않는다(자정 전까지)
- 월~일 한 주에 빈 날 1일은 자동으로 메워진다(얼리기). 메운 날은 일수에 안 들어간다
"""

import uuid
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import Literal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.time import KST
from app.models import Photo

LOOKBACK_DAYS = 400

DayState = Literal["done", "frozen", "missed", "today", "future"]


@dataclass(frozen=True)
class Streak:
    current: int
    best: int
    today_done: bool
    freeze_used_this_week: bool
    week: list[DayState]


def _week_start(d: date) -> date:
    return d - timedelta(days=d.weekday())  # 월요일


def compute_streak(days: set[date], today: date) -> Streak:
    run = best = 0
    frozen: set[date] = set()
    frozen_weeks: set[date] = set()
    past = sorted(x for x in days if x <= today)
    d = past[0] if past else today
    while d <= today:
        if d in days:
            run += 1
            best = max(best, run)
        elif d != today:
            wk = _week_start(d)
            if run > 0 and wk not in frozen_weeks:
                frozen.add(d)
                frozen_weeks.add(wk)
            else:
                run = 0
        d += timedelta(days=1)

    start = _week_start(today)
    week: list[DayState] = []
    for i in range(7):
        x = start + timedelta(days=i)
        if x > today:
            week.append("future")
        elif x in days:
            week.append("done")
        elif x == today:
            week.append("today")
        else:
            week.append("frozen" if x in frozen else "missed")

    return Streak(
        current=run,
        best=best,
        today_done=today in days,
        freeze_used_this_week=start in frozen_weeks,
        week=week,
    )


def published_days(db: Session, user_id: uuid.UUID, today: date) -> set[date]:
    """최근 400일 동안 게시한 날(KST). 지운 사진도 그날 기록으로 친다(deleted_at 무시)."""
    since = datetime.combine(today - timedelta(days=LOOKBACK_DAYS), time(), tzinfo=KST)
    kst_day = func.date(func.timezone("Asia/Seoul", Photo.published_at))
    rows = db.scalars(
        select(kst_day).where(Photo.owner_id == user_id, Photo.published_at >= since).distinct()
    )
    return set(rows)
