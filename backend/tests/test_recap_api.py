"""월말 모아보기 API 통합 테스트."""

import pytest

from tests.conftest import run_alembic
from tests.test_photos_lifecycle_api import new_photo, published
from tests.test_photos_upload_api import user

pytestmark = pytest.mark.db


def recap(c, h, handle="mingyu_01", month="2026-11"):
    return c.get(f"/api/v1/users/{handle}/recap", params={"month": month}, headers=h)


def dates(r) -> list[str]:
    assert r.status_code == 200, r.text
    return [i["date"] for i in r.json()["items"]]


def test_recap_requires_login(auth_client):
    assert auth_client.get("/api/v1/users/mingyu_01/recap?month=2026-11").status_code == 401


def test_recap_orders_by_date_then_upload(auth_client):
    h = user(auth_client)
    published(auth_client, h, taken_date="2026-11-03")
    first = published(auth_client, h, taken_date="2026-11-01", label="첫눈")
    second = published(auth_client, h, taken_date="2026-11-01")
    r = recap(auth_client, h)
    assert dates(r) == ["2026-11-01", "2026-11-01", "2026-11-03"]
    body = r.json()
    assert body["month"] == "2026-11" and body["days"] == 2
    assert [i["id"] for i in body["items"][:2]] == [first, second]
    it = body["items"][0]
    assert it["label"] == "첫눈" and it["image_url"] and it["media_type"] == "image"
    assert it["video_url"] is None and it["duration_ms"] is None


def test_recap_month_boundary(auth_client):
    h = user(auth_client)
    published(auth_client, h, taken_date="2026-11-30")
    published(auth_client, h, taken_date="2026-12-01")
    assert dates(recap(auth_client, h)) == ["2026-11-30"]
    assert dates(recap(auth_client, h, month="2026-12")) == ["2026-12-01"]


def test_recap_excludes_draft_and_deleted(auth_client):
    h = user(auth_client)
    new_photo(auth_client, h)  # 임시(draft)
    gone = published(auth_client, h)
    assert auth_client.delete(f"/api/v1/photos/{gone}", headers=h).status_code == 204
    published(auth_client, h)
    r = recap(auth_client, h)
    assert len(dates(r)) == 1 and r.json()["days"] == 1


def test_recap_hides_others_private(auth_client):
    b = user(auth_client, "other_02")
    published(auth_client, b, visibility="private")
    a = user(auth_client, "mingyu_01")
    assert dates(recap(auth_client, a, handle="other_02")) == []
    # 본인은 나만 보기도 본다
    assert len(dates(recap(auth_client, b, handle="other_02"))) == 1


def test_recap_bad_month(auth_client):
    h = user(auth_client)
    assert recap(auth_client, h, month="2026-13").status_code == 422


def test_recap_unknown_user(auth_client):
    h = user(auth_client)
    assert recap(auth_client, h, handle="nobody_99").status_code == 404


def test_recap_limit(auth_client, monkeypatch):
    monkeypatch.setattr("app.api.users.RECAP_LIMIT", 2)
    h = user(auth_client)
    for d in ("2026-11-01", "2026-11-02", "2026-11-03"):
        published(auth_client, h, taken_date=d)
    r = recap(auth_client, h)
    assert dates(r) == ["2026-11-01", "2026-11-02"] and r.json()["days"] == 2


# ---------- 새 달 카드: 본 달 기록(계정에 저장 → 기기끼리 공유) ----------

ME = "/api/v1/me"


def test_recap_seen_month_default_none(auth_client):
    h = user(auth_client)
    assert auth_client.get(ME, headers=h).json()["recap_seen_month"] is None


def test_recap_seen_month_only_moves_forward(auth_client):
    h = user(auth_client)
    r = auth_client.patch(ME, json={"recap_seen_month": "2026-11"}, headers=h)
    assert r.status_code == 200 and r.json()["recap_seen_month"] == "2026-11"
    # 지난 달을 다시 봐도 '최근 본 달'은 뒤로 가지 않는다
    r = auth_client.patch(ME, json={"recap_seen_month": "2026-09"}, headers=h)
    assert r.json()["recap_seen_month"] == "2026-11"
    assert auth_client.get(ME, headers=h).json()["recap_seen_month"] == "2026-11"


@pytest.mark.parametrize("bad", ["2026-13", "2026-1", "", None, 202611])
def test_recap_seen_month_rejects_bad(auth_client, bad):
    h = user(auth_client)
    assert auth_client.patch(ME, json={"recap_seen_month": bad}, headers=h).status_code == 422


def test_migration_0012_roundtrip(db):
    db.close()
    run_alembic("downgrade", "0011")
    run_alembic("upgrade", "head")
