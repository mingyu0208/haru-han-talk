"""연속 기록 계산(순수 함수). 기준일 2026-12-03(목), 이번 주 = 11/30(월) ~ 12/6(일)."""

from datetime import date, timedelta

from app.streak import compute_streak

TODAY = date(2026, 12, 3)


def d(m: int, day: int) -> date:
    return date(2026, m, day)


def test_empty():
    s = compute_streak(set(), TODAY)
    assert s.current == 0 and s.best == 0 and s.today_done is False
    assert s.week == ["missed", "missed", "missed", "today", "future", "future", "future"]


def test_three_days_including_today():
    s = compute_streak({d(12, 1), d(12, 2), d(12, 3)}, TODAY)
    assert s.current == 3 and s.today_done is True
    assert s.week[1:4] == ["done"] * 3 and s.week[0] == "missed"


def test_today_not_done_keeps_streak():
    s = compute_streak({d(12, 1), d(12, 2)}, TODAY)
    assert s.current == 2 and s.today_done is False
    assert s.week[3] == "today"


def test_one_gap_frozen():
    s = compute_streak({d(11, 30), d(12, 2), d(12, 3)}, TODAY)
    assert s.current == 3
    assert s.week[1] == "frozen"
    assert s.freeze_used_this_week is True


def test_second_gap_same_week_breaks():
    # 12/1(화) 얼리기 사용 → 12/3(목) 두 번째 빈 날에서 끊김. 오늘은 12/4(금)
    s = compute_streak({d(11, 30), d(12, 2)}, d(12, 4))
    assert s.current == 0
    assert s.week[:5] == ["done", "frozen", "done", "missed", "today"]


def test_freeze_resets_each_week():
    days = {d(11, 24) + timedelta(i) for i in range(7)} - {d(11, 26)}
    days |= {d(12, 2), d(12, 3)}  # 12/1 빔
    s = compute_streak(days, TODAY)
    assert s.current == 8  # 얼린 이틀은 일수에 안 들어감


def test_gap_before_any_record_not_frozen():
    s = compute_streak({d(12, 3)}, TODAY)
    assert s.current == 1
    assert s.week[:3] == ["missed"] * 3
    assert s.freeze_used_this_week is False


def test_best_kept_after_break():
    days = {d(11, 1) + timedelta(i) for i in range(10)} | {d(12, 3)}
    s = compute_streak(days, TODAY)
    assert s.best == 10 and s.current == 1
