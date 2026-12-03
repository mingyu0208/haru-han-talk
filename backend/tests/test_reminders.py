"""저녁 기록 알림 작업. 시계와 푸시 전송은 가짜로 바꿔서 시험한다."""

import uuid
from datetime import date, datetime, timedelta

import pytest
from sqlalchemy import select

from app.core.time import KST
from app.models import Photo, PushSubscription, ReminderLog, User
from app.reminders import idle_days, message, run_once, slot_for
from app.vapid_keygen import generate
from tests.conftest import make_settings

TODAY = date(2026, 12, 3)


def at(h: int, m: int = 0, day: date = TODAY) -> datetime:
    return datetime(day.year, day.month, day.day, h, m, tzinfo=KST)


# ---------- 순수 함수 ----------


@pytest.mark.parametrize(
    ("hm", "slot"),
    [
        ((20, 59), None),
        ((21, 0), 21),
        ((21, 59), 21),
        ((22, 0), None),
        ((23, 30), 23),
        ((0, 5), None),
    ],
)
def test_slot_for(hm, slot):
    assert slot_for(at(*hm)) == slot


def test_slot_for_uses_kst_not_utc():
    assert slot_for(datetime(2026, 12, 3, 12, 0, tzinfo=KST).astimezone(KST)) is None
    utc = datetime.fromisoformat("2026-12-03T12:30:00+00:00")  # KST 21:30
    assert slot_for(utc) == 21


def test_idle_days():
    assert idle_days(TODAY - timedelta(days=1), date(2026, 1, 1), TODAY) == 0
    assert idle_days(TODAY - timedelta(days=4), date(2026, 1, 1), TODAY) == 3
    assert idle_days(None, TODAY, TODAY) == 0  # 오늘 가입
    assert idle_days(None, TODAY - timedelta(days=8), TODAY) == 7


def test_message_texts():
    assert message(12, 21)["body"] == "오늘 하루, 사진 한 장 남겨 볼까요? 🔥12일째 이어가는 중"
    assert message(12, 23)["body"] == "자정까지 1장이면 🔥13일째!"
    assert message(0, 21)["body"] == "오늘 하루를 사진 한 장으로 남겨 보세요"
    assert message(0, 23)["body"] == "오늘 하루를 사진 한 장으로 남겨 보세요"
    m = message(3, 21)
    assert m["title"] == "하루한톡" and m["url"] == "/camera"


# ---------- DB ----------


@pytest.fixture
def settings():
    priv, pub = generate()
    return make_settings(vapid_private_key=priv, vapid_public_key=pub)


class Sender:
    def __init__(self, results: dict[str, str] | None = None):
        self.calls: list[tuple[str, dict]] = []
        self.results = results or {}

    def __call__(self, settings, sub, payload):
        self.calls.append((sub.endpoint, payload))
        return self.results.get(sub.endpoint, "ok")


def mk_user(db, handle="mingyu_01", joined_days_ago=1, enabled=True, subs=1) -> User:
    u = User(
        handle=handle,
        display_name="민규",
        password_hash=None,
        reminders_enabled=enabled,
        created_at=at(9, day=TODAY - timedelta(days=joined_days_ago)),
    )
    db.add(u)
    db.flush()
    for i in range(subs):
        db.add(
            PushSubscription(
                user_id=u.id,
                endpoint=f"https://fcm.googleapis.com/{handle}/{i}",
                p256dh="p",
                auth="a",
            )
        )
    db.commit()
    return u


def post_on(db, u: User, day: date, deleted=False) -> None:
    k = uuid.uuid4().hex
    db.add(
        Photo(
            owner_id=u.id,
            storage_key=k,
            thumb_key=k + "t",
            width=1,
            height=1,
            taken_date=day,
            date_source="upload",
            status="published",
            published_at=at(12, day=day),
            deleted_at=at(13, day=day) if deleted else None,
        )
    )
    db.commit()


@pytest.mark.db
def test_sends_to_user_without_record_today(db, settings):
    u = mk_user(db)
    post_on(db, u, TODAY - timedelta(days=1))
    send = Sender()
    assert run_once(db, settings, at(21, 5), send) == 1
    assert send.calls[0][1]["body"].endswith("🔥1일째 이어가는 중")


@pytest.mark.db
def test_skips_user_who_posted_today(db, settings):
    u = mk_user(db)
    post_on(db, u, TODAY, deleted=True)  # 지운 기록도 오늘 기록으로 친다
    send = Sender()
    assert run_once(db, settings, at(21, 5), send) == 0 and send.calls == []


@pytest.mark.db
def test_skips_disabled_deleted_and_no_subscription(db, settings):
    mk_user(db, "off_user", enabled=False)
    mk_user(db, "no_sub", subs=0)
    gone = mk_user(db, "left_user")
    gone.deleted_at = at(8)
    db.commit()
    send = Sender()
    assert run_once(db, settings, at(21, 5), send) == 0


@pytest.mark.db
def test_outside_slot_sends_nothing(db, settings):
    mk_user(db)
    send = Sender()
    assert run_once(db, settings, at(22, 0), send) == 0


@pytest.mark.db
def test_idle_3_only_21(db, settings):
    u = mk_user(db)
    post_on(db, u, TODAY - timedelta(days=4))  # 지난 사흘 비어 있음
    send = Sender()
    assert run_once(db, settings, at(21, 0), send) == 1
    assert run_once(db, settings, at(23, 0), send) == 0


@pytest.mark.db
def test_idle_2_gets_both(db, settings):
    u = mk_user(db)
    post_on(db, u, TODAY - timedelta(days=3))
    send = Sender()
    assert run_once(db, settings, at(21, 0), send) == 1
    assert run_once(db, settings, at(23, 0), send) == 1


@pytest.mark.db
def test_idle_7_stops(db, settings):
    u = mk_user(db)
    post_on(db, u, TODAY - timedelta(days=8))
    mk_user(db, "new_user", joined_days_ago=0)  # 오늘 가입, 기록 없음 → 보냄
    send = Sender()
    assert run_once(db, settings, at(21, 0), send) == 1
    assert send.calls[0][0].startswith("https://fcm.googleapis.com/new_user/")


@pytest.mark.db
def test_no_duplicate_send(db, settings):
    mk_user(db, subs=2)
    send = Sender()
    assert run_once(db, settings, at(21, 0), send) == 1
    assert run_once(db, settings, at(21, 30), send) == 0
    assert len(send.calls) == 2  # 기기 2대에 한 번씩
    logs = db.scalars(select(ReminderLog)).all()
    assert [(x.day, x.slot) for x in logs] == [(TODAY, 21)]


@pytest.mark.db
def test_gone_deletes_subscription_and_continues(db, settings):
    a = mk_user(db, "aaa_user")
    mk_user(db, "bbb_user")
    send = Sender({"https://fcm.googleapis.com/aaa_user/0": "gone"})
    assert run_once(db, settings, at(21, 0), send) == 2
    left = db.scalars(select(PushSubscription.user_id)).all()
    assert a.id not in left and len(left) == 1


@pytest.mark.db
def test_error_keeps_subscription_ok_updates_success(db, settings):
    mk_user(db, "aaa_user")
    mk_user(db, "bbb_user")
    send = Sender({"https://fcm.googleapis.com/aaa_user/0": "error"})
    run_once(db, settings, at(21, 0), send)
    subs = {s.endpoint: s for s in db.scalars(select(PushSubscription))}
    assert subs["https://fcm.googleapis.com/aaa_user/0"].last_success_at is None
    assert subs["https://fcm.googleapis.com/bbb_user/0"].last_success_at is not None


@pytest.mark.db
def test_payload_has_no_personal_content(db, settings):
    u = mk_user(db, "secret_handle")
    post_on(db, u, TODAY - timedelta(days=1))
    send = Sender()
    run_once(db, settings, at(21, 0), send)
    text = str(send.calls[0][1])
    assert "secret_handle" not in text and "민규" not in text
