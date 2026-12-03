"""연속 기록 API·게시 시각·알림 켜기 설정 통합 테스트."""

from datetime import date

import pytest
from sqlalchemy import text

from tests.conftest import run_alembic
from tests.test_photos_lifecycle_api import confirm, new_photo, published
from tests.test_photos_upload_api import user

pytestmark = pytest.mark.db

S = "/api/v1/me/streak"


def streak(c, h):
    r = c.get(S, headers=h)
    assert r.status_code == 200
    return r.json()


def set_published(db, pid: str, iso: str) -> None:
    db.execute(text("UPDATE app.photos SET published_at = :t WHERE id = :i"), {"t": iso, "i": pid})
    db.commit()


def test_streak_requires_login(auth_client):
    assert auth_client.get(S).status_code == 401


def test_confirm_sets_published_at_and_counts_today(auth_client, db):
    h = user(auth_client)
    pid = published(auth_client, h)
    q = "SELECT count(*) FROM app.photos WHERE id = :i AND published_at IS NOT NULL"
    n = db.execute(text(q), {"i": pid}).scalar_one()
    assert n == 1
    s = streak(auth_client, h)
    assert s["today_done"] is True and s["current"] == 1 and s["best"] == 1
    assert len(s["week"]) == 7


def test_backfilled_past_date_not_counted(auth_client, db, monkeypatch):
    monkeypatch.setattr("app.api.me.kst_today", lambda: date(2026, 12, 3))
    h = user(auth_client)
    # 촬영일(taken_date)을 지난날로 해도, 게시한 순간으로 센다
    pid = published(auth_client, h, taken_date="2026-11-01")
    set_published(db, pid, "2026-12-03T01:00:00+09:00")
    s = streak(auth_client, h)
    assert s["today_done"] is True and s["current"] == 1
    # 실제로 사흘 전에 게시한 기록은 그날로 센다(11/30 기록, 12/1 얼리기, 12/2 끊김)
    pid2 = published(auth_client, h)
    set_published(db, pid2, "2026-11-30T12:00:00+09:00")
    s = streak(auth_client, h)
    assert s["week"][:4] == ["done", "frozen", "missed", "done"]


def test_kst_midnight_boundary(auth_client, db, monkeypatch):
    monkeypatch.setattr("app.api.me.kst_today", lambda: date(2026, 12, 3))
    h = user(auth_client)
    pid = published(auth_client, h)
    set_published(db, pid, "2026-12-02T14:59:59Z")  # KST 12/2 23:59:59
    s = streak(auth_client, h)
    assert s["today_done"] is False and s["week"][2] == "done"
    set_published(db, pid, "2026-12-02T15:00:00Z")  # KST 12/3 00:00:00
    s = streak(auth_client, h)
    assert s["today_done"] is True and s["week"][2] == "missed"


def test_deleted_photo_still_counts(auth_client):
    h = user(auth_client)
    pid = published(auth_client, h)
    assert auth_client.delete(f"/api/v1/photos/{pid}", headers=h).status_code == 204
    assert streak(auth_client, h)["today_done"] is True


def test_draft_not_counted(auth_client):
    h = user(auth_client)
    pid = new_photo(auth_client, h)
    assert streak(auth_client, h)["today_done"] is False
    assert confirm(auth_client, h, pid).status_code == 200
    assert streak(auth_client, h)["today_done"] is True


def test_other_users_records_not_counted(auth_client):
    a = user(auth_client, "mingyu_01")
    published(auth_client, a)
    b = user(auth_client, "other_02")
    assert streak(auth_client, b)["current"] == 0


def test_reminders_enabled_toggle(auth_client):
    h = user(auth_client)
    assert auth_client.get("/api/v1/me", headers=h).json()["reminders_enabled"] is True
    r = auth_client.patch("/api/v1/me", json={"reminders_enabled": False}, headers=h)
    assert r.status_code == 200 and r.json()["reminders_enabled"] is False
    assert auth_client.get("/api/v1/me", headers=h).json()["reminders_enabled"] is False


def test_migration_0011_roundtrip(db):
    db.close()
    run_alembic("downgrade", "0010")
    run_alembic("upgrade", "head")
