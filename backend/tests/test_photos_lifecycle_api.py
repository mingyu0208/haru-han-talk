"""사진 확정·수정·숨김·삭제·달력·날짜 상세 통합 테스트.

docs/04-plan.md 6단계 완료 기준:
  KST 경계(23:59/00:00) 날짜 / 숨김→해제 시 원래 공개범위 복원 / draft는 달력에 안 나옴
"""

import uuid
from datetime import UTC, date, datetime

import pytest
from sqlalchemy import text

from app.ai.runner import analyze_photo
from app.core.time import kst_today
from tests.test_categories_api import cats
from tests.test_image_processing import jpeg_with_exif
from tests.test_photos_upload_api import upload, user

pytestmark = pytest.mark.db

P = "/api/v1/photos"


def new_photo(c, h, taken="2026:11:01 12:00:00") -> str:
    return upload(c, h, jpeg_with_exif(taken=taken)).json()["photos"][0]["id"]


def confirm(c, h, pid, **over):
    body = {
        "label": "치즈버거",
        "category_ids": [cats(c, h)["햄버거"]["id"]],
        "memo": "점심",
        "taken_date": "2026-11-01",
        "visibility": "followers",
    } | over
    return c.post(f"{P}/{pid}/confirm", json=body, headers=h)


def published(c, h, **over) -> str:
    pid = new_photo(c, h)
    assert confirm(c, h, pid, **over).status_code == 200
    return pid


def calendar(c, h, handle="mingyu_01", month="2026-11", **q):
    return c.get(f"/api/v1/users/{handle}/calendar", params={"month": month, **q}, headers=h)


# ---------- 확정 ----------


def test_confirm_publishes_with_categories(auth_client, db):
    h = user(auth_client)
    pid = new_photo(auth_client, h)
    r = confirm(auth_client, h, pid)
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "published" and body["label"] == "치즈버거"
    assert body["visibility"] == "followers" and body["memo"] == "점심"
    assert body["category_ids"] == [cats(auth_client, h)["햄버거"]["id"]]
    n = db.execute(text("SELECT count(*) FROM app.photo_categories")).scalar_one()
    assert n == 1


def test_confirm_twice_409(auth_client):
    h = user(auth_client)
    pid = published(auth_client, h)
    r = confirm(auth_client, h, pid)
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "PHOTO_NOT_DRAFT"


@pytest.mark.parametrize(
    "over",
    [
        {"category_ids": []},
        {"label": ""},
        {"label": "가" * 51},
        {"memo": "가" * 501},
        {"visibility": "everyone"},
        {"taken_date": "2999-01-01"},  # 미래 날짜
    ],
)
def test_confirm_validation_422(auth_client, over):
    h = user(auth_client)
    assert confirm(auth_client, h, new_photo(auth_client, h), **over).status_code == 422


def test_confirm_with_others_category_rejected(auth_client, db):
    h = user(auth_client)
    other = user(auth_client, "other_01")
    pid = new_photo(auth_client, h)
    r = confirm(auth_client, h, pid, category_ids=[cats(auth_client, other)["피자"]["id"]])
    assert r.status_code == 400
    assert r.json()["error"]["code"] == "INVALID_CATEGORY"
    assert db.execute(text("SELECT status FROM app.photos")).scalar_one() == "draft"


def test_confirm_with_mix_of_mine_and_others_category_rejected(auth_client, db):
    h = user(auth_client)
    other = user(auth_client, "other_01")
    pid = new_photo(auth_client, h)
    mixed = [cats(auth_client, h)["햄버거"]["id"], cats(auth_client, other)["피자"]["id"]]
    r = confirm(auth_client, h, pid, category_ids=mixed)
    assert r.status_code == 400
    assert db.execute(text("SELECT count(*) FROM app.photo_categories")).scalar_one() == 0


def test_confirm_others_photo_404(auth_client):
    owner = user(auth_client, "owner_01")
    attacker = user(auth_client, "attacker_01")
    pid = new_photo(auth_client, owner)
    cid = cats(auth_client, attacker)["햄버거"]["id"]
    assert confirm(auth_client, attacker, pid, category_ids=[cid]).status_code == 404


def test_ai_result_does_not_overwrite_confirmed_photo(auth_client, db):
    """SECURITY 5-5: 늦게 도착한 AI 결과가 사용자가 확정한 값을 덮어쓰지 않는다."""
    h = user(auth_client)
    pid = published(auth_client, h)
    db.execute(text("UPDATE app.photos SET ai_status = 'pending'"))
    db.commit()

    class LateAi:
        def analyze(self, image, categories):
            return '{"label": "피자", "confidence": 0.99, "category_ids": []}'

    analyze_photo(auth_client.app.state.session_factory, LateAi(), uuid.UUID(pid), b"x")
    got = auth_client.get(f"{P}/{pid}", headers=h).json()
    assert got["label"] == "치즈버거" and got["ai"]["label"] is None


# ---------- 수정 ----------


def test_patch_fields(auth_client):
    h = user(auth_client)
    pid = published(auth_client, h)
    pizza = cats(auth_client, h)["피자"]["id"]
    r = auth_client.patch(
        f"{P}/{pid}",
        json={"label": "화덕피자", "category_ids": [pizza], "taken_date": "2026-11-30"},
        headers=h,
    )
    assert r.status_code == 200
    b = r.json()
    assert (b["label"], b["category_ids"], b["taken_date"]) == ("화덕피자", [pizza], "2026-11-30")
    assert b["memo"] == "점심"  # 안 보낸 값은 그대로


def test_patch_others_photo_404_and_unchanged(auth_client):
    owner = user(auth_client, "owner_01")
    attacker = user(auth_client, "attacker_01")
    pid = published(auth_client, owner)
    r = auth_client.patch(f"{P}/{pid}", json={"memo": "해킹"}, headers=attacker)
    assert r.status_code == 404
    assert auth_client.get(f"{P}/{pid}", headers=owner).json()["memo"] == "점심"


# ---------- 숨김 ----------


@pytest.mark.parametrize("original", ["public", "followers"])
def test_hide_then_unhide_restores_original_visibility(auth_client, original):
    h = user(auth_client)
    pid = published(auth_client, h, visibility=original)
    r = auth_client.post(f"{P}/{pid}/hide", headers=h)
    assert r.status_code == 200 and r.json()["visibility"] == "private"
    assert auth_client.post(f"{P}/{pid}/hide", headers=h).json()["visibility"] == "private"
    r = auth_client.post(f"{P}/{pid}/unhide", headers=h)
    assert r.json()["visibility"] == original  # 두 번 숨겨도 원래 값 유지


def test_hidden_flag_distinguishes_hidden_from_originally_private(auth_client):
    """화면이 '숨김 해제' 버튼을 숨긴 사진에만 보이도록, 숨김 상태를 응답에 알려준다(10단계)."""
    h = user(auth_client)
    hid = published(auth_client, h, visibility="public")
    priv = published(auth_client, h, visibility="private")
    assert auth_client.post(f"{P}/{hid}/hide", headers=h).json()["hidden"] is True
    assert auth_client.get(f"{P}/{priv}", headers=h).json()["hidden"] is False
    day = auth_client.get("/api/v1/users/mingyu_01/days/2026-11-01", headers=h).json()["photos"]
    assert {p["id"]: p["hidden"] for p in day} == {hid: True, priv: False}
    assert auth_client.post(f"{P}/{hid}/unhide", headers=h).json()["hidden"] is False


def test_hide_others_photo_404(auth_client):
    owner = user(auth_client, "owner_01")
    attacker = user(auth_client, "attacker_01")
    pid = published(auth_client, owner, visibility="public")
    assert auth_client.post(f"{P}/{pid}/hide", headers=attacker).status_code == 404
    assert auth_client.get(f"{P}/{pid}", headers=owner).json()["visibility"] == "public"


# ---------- 삭제 ----------


def test_delete_soft_deletes_and_removes_files(auth_client, db, fake_storage):
    h = user(auth_client)
    pid = published(auth_client, h)
    assert len(fake_storage.objects) == 2
    assert auth_client.delete(f"{P}/{pid}", headers=h).status_code == 204
    assert fake_storage.objects == {}  # 개인정보: 파일은 즉시 삭제
    assert db.execute(text("SELECT deleted_at IS NOT NULL FROM app.photos")).scalar_one()
    assert auth_client.get(f"{P}/{pid}", headers=h).status_code == 404
    assert auth_client.delete(f"{P}/{pid}", headers=h).status_code == 404


def test_delete_others_photo_404(auth_client, fake_storage):
    owner = user(auth_client, "owner_01")
    attacker = user(auth_client, "attacker_01")
    pid = published(auth_client, owner)
    assert auth_client.delete(f"{P}/{pid}", headers=attacker).status_code == 404
    assert len(fake_storage.objects) == 2


# ---------- 달력 ----------


def test_draft_not_on_calendar(auth_client):
    h = user(auth_client)
    new_photo(auth_client, h)  # draft
    assert calendar(auth_client, h).json()["days"] == []


def test_calendar_counts_and_cover(auth_client):
    h = user(auth_client)
    for _ in range(3):
        published(auth_client, h)
    published(auth_client, h, taken_date="2026-11-25")
    published(auth_client, h, taken_date="2026-10-31")  # 다른 달
    r = calendar(auth_client, h)
    assert r.status_code == 200
    days = {d["date"]: d for d in r.json()["days"]}
    assert set(days) == {"2026-11-01", "2026-11-25"}
    assert days["2026-11-01"]["count"] == 3
    assert days["2026-11-01"]["cover_thumb_url"].startswith("signed://")


def test_calendar_category_filter(auth_client):
    h = user(auth_client)
    c = cats(auth_client, h)
    published(auth_client, h)  # 햄버거
    published(auth_client, h, category_ids=[c["피자"]["id"]], taken_date="2026-11-02")
    days = calendar(auth_client, h, category_id=c["피자"]["id"]).json()["days"]
    assert [d["date"] for d in days] == ["2026-11-02"]


@pytest.mark.parametrize("month", ["2026-13", "2026-1", "abc", "2026-12-01"])
def test_calendar_bad_month_422(auth_client, month):
    h = user(auth_client)
    assert calendar(auth_client, h, month=month).status_code == 422


def test_others_calendar_shows_only_public(auth_client):
    """7단계(팔로우) 전까지 남에게는 전체 공개만 보인다. 숨김(나만 보기)은 절대 안 보임."""
    owner = user(auth_client, "owner_01")
    viewer = user(auth_client, "viewer_01")
    published(auth_client, owner, visibility="public")
    published(auth_client, owner, visibility="followers", taken_date="2026-11-02")
    published(auth_client, owner, visibility="private", taken_date="2026-11-03")
    hidden = published(auth_client, owner, visibility="public", taken_date="2026-11-04")
    auth_client.post(f"{P}/{hidden}/hide", headers=owner)

    days = calendar(auth_client, viewer, handle="owner_01").json()["days"]
    assert [d["date"] for d in days] == ["2026-11-01"]
    mine = calendar(auth_client, owner, handle="owner_01").json()["days"]
    assert len(mine) == 4


def test_unknown_user_calendar_404(auth_client):
    h = user(auth_client)
    r = calendar(auth_client, h, handle="nobody_here")
    assert r.status_code == 404
    assert r.json()["error"]["code"] == "USER_NOT_FOUND"


# ---------- 날짜 상세 ----------


def test_day_detail(auth_client):
    h = user(auth_client)
    pid = published(auth_client, h)
    r = auth_client.get("/api/v1/users/mingyu_01/days/2026-11-01", headers=h)
    assert r.status_code == 200
    (p,) = r.json()["photos"]
    assert p["id"] == pid and p["label"] == "치즈버거" and p["memo"] == "점심"
    assert [c["name"] for c in p["categories"]] == ["햄버거"]
    assert p["image_url"].startswith("signed://")


def test_day_detail_for_other_hides_non_public(auth_client):
    owner = user(auth_client, "owner_01")
    viewer = user(auth_client, "viewer_01")
    published(auth_client, owner, visibility="followers")
    r = auth_client.get("/api/v1/users/owner_01/days/2026-11-01", headers=viewer)
    assert r.status_code == 200 and r.json()["photos"] == []


# ---------- KST 날짜 경계 ----------


@pytest.mark.parametrize(
    ("utc", "expected"),
    [
        (datetime(2026, 11, 30, 14, 59, tzinfo=UTC), date(2026, 11, 30)),  # KST 11-30 23:59
        (datetime(2026, 11, 30, 15, 0, tzinfo=UTC), date(2026, 12, 1)),  # KST 12-01 00:00
    ],
)
def test_kst_day_boundary(utc, expected):
    assert kst_today(now=utc) == expected


def test_exif_2359_stays_on_that_day(auth_client):
    h = user(auth_client)
    pid = new_photo(auth_client, h, taken="2026:11:30 23:59:59")
    assert auth_client.get(f"{P}/{pid}", headers=h).json()["taken_date"] == "2026-11-30"
