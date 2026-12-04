"""방 아이템 열림·방 보기·저장 API."""

from datetime import date

import pytest
from sqlalchemy import text

from app.room.catalog import CATALOG
from tests.conftest import run_alembic
from tests.test_photos_lifecycle_api import published
from tests.test_photos_upload_api import user

pytestmark = pytest.mark.db

ITEMS = "/api/v1/me/room/items"


def items(c, h) -> dict:
    r = c.get(ITEMS, headers=h)
    assert r.status_code == 200, r.text
    return r.json()


def unlocked_ids(body) -> set[str]:
    return {i["id"] for i in body["items"] if i["unlocked"]}


def streak3_item() -> str:
    return next(i.id for i in CATALOG.values() if i.unlock == {"best_streak": 3})


def set_published(db, pid: str, iso: str) -> None:
    db.execute(text("UPDATE app.photos SET published_at = :t WHERE id = :i"), {"t": iso, "i": pid})
    db.commit()


def test_items_require_login(auth_client):
    assert auth_client.get(ITEMS).status_code == 401


def test_new_user_has_starter_items(auth_client):
    h = user(auth_client)
    body = items(auth_client, h)
    assert body["best_streak"] == 0 and body["posts"] == 0
    assert len(unlocked_ids(body)) == 10
    assert len(body["items"]) == len(CATALOG)
    locked = next(i for i in body["items"] if not i["unlocked"])
    assert locked["unlock"] and locked["unlocked_at"] is None


def test_unlock_by_best_streak_and_never_relock(auth_client, db, monkeypatch):
    monkeypatch.setattr("app.api.room.kst_today", lambda: date(2026, 12, 3))
    h = user(auth_client)
    pids = [published(auth_client, h) for _ in range(3)]
    for pid, day in zip(pids, ("01", "02", "03"), strict=True):
        set_published(db, pid, f"2026-12-{day}T12:00:00+09:00")
    body = items(auth_client, h)
    assert body["best_streak"] == 3 and body["posts"] == 3
    it = next(i for i in body["items"] if i["id"] == streak3_item())
    assert it["unlocked"] is True and it["unlocked_at"]
    # 사진을 다 지워도(기록 수 0) 한번 열린 아이템은 그대로
    for pid in pids:
        assert auth_client.delete(f"/api/v1/photos/{pid}", headers=h).status_code == 204
    db.execute(text("UPDATE app.photos SET published_at = NULL"))
    db.commit()
    body = items(auth_client, h)
    assert body["posts"] == 0 and streak3_item() in unlocked_ids(body)


def test_migration_0013_roundtrip(db):
    db.close()
    run_alembic("downgrade", "0012")
    run_alembic("upgrade", "head")
