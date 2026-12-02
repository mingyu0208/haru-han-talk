"""사진 업로드 API 통합 테스트 (실제 PostgreSQL + 가짜 저장소).

docs/04-plan.md 4단계 완료 기준:
  .php를 .jpg로 이름만 바꾼 파일 거부 / GPS 사진 저장본에 EXIF 없음 / 압축 폭탄 거부
  / 11MB 413 / 6장 400 / (버킷 직접 접근 403 은 smoke-stage4.sh 에서 실제 저장소로 확인)
"""

import io
import re
import uuid
from datetime import date

import pytest
from PIL import Image
from sqlalchemy import text

from app.core.time import kst_today
from tests.test_image_processing import jpeg_with_exif, png_header_only

pytestmark = pytest.mark.db

PW = "탄산이-톡-터지는-하루"
URL = "/api/v1/photos"


def user(c, handle="mingyu_01") -> dict:
    c.post(
        "/api/v1/auth/signup",
        json={"handle": handle, "display_name": "민규", "password": PW},
    )
    r = c.post("/api/v1/auth/login", json={"handle": handle, "password": PW})
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def upload(c, h, *blobs: bytes, name="photo.jpg", ctype="image/jpeg"):
    files = [("files", (name, b, ctype)) for b in blobs]
    return c.post(URL, files=files, headers=h)


def photo_count(db) -> int:
    return db.execute(text("SELECT count(*) FROM app.photos")).scalar_one()


# ---------- 정상 업로드 ----------


def test_upload_creates_draft_and_strips_gps(auth_client, db, fake_storage):
    h = user(auth_client)
    r = upload(auth_client, h, jpeg_with_exif(gps=True, taken="2026:11:30 23:59:00"))
    assert r.status_code == 201
    p = r.json()["photos"][0]
    assert p["status"] == "draft"
    assert p["ai_status"] == "disabled"  # 테스트 설정은 AI 꺼짐
    assert p["taken_date"] == "2026-11-30" and p["date_source"] == "exif"
    assert p["thumb_url"]

    row = db.execute(
        text("SELECT storage_key, thumb_key, owner_id FROM app.photos WHERE id = :i"),
        {"i": p["id"]},
    ).one()
    # 저장 이름은 무작위 값(원본 파일명 미사용)
    assert re.fullmatch(r"[0-9a-f]{32}", row.storage_key)
    assert re.fullmatch(r"[0-9a-f]{32}", row.thumb_key)
    assert set(fake_storage.objects) == {row.storage_key, row.thumb_key}
    for blob in fake_storage.objects.values():
        assert b"Exif" not in blob
        assert dict(Image.open(io.BytesIO(blob)).getexif()) == {}


def test_without_exif_date_uses_kst_today(auth_client):
    h = user(auth_client)
    p = upload(auth_client, h, jpeg_with_exif(taken=None)).json()["photos"][0]
    assert p["date_source"] == "upload"
    assert date.fromisoformat(p["taken_date"]) == kst_today()


def test_upload_five_at_once(auth_client, db):
    h = user(auth_client)
    r = upload(auth_client, h, *[jpeg_with_exif() for _ in range(5)])
    assert r.status_code == 201
    assert len(r.json()["photos"]) == 5
    assert photo_count(db) == 5


def test_upload_requires_login(auth_client):
    assert upload(auth_client, {}, jpeg_with_exif()).status_code == 401


# ---------- 거부 ----------


def test_php_renamed_to_jpg_rejected(auth_client, db, fake_storage):
    h = user(auth_client)
    r = upload(auth_client, h, b"<?php system($_GET['c']); ?>", name="shell.jpg")
    assert r.status_code == 400
    assert r.json()["error"]["code"] == "INVALID_IMAGE_TYPE"
    assert photo_count(db) == 0 and fake_storage.objects == {}


def test_six_files_400(auth_client, db, fake_storage):
    h = user(auth_client)
    r = upload(auth_client, h, *[jpeg_with_exif() for _ in range(6)])
    assert r.status_code == 400
    assert r.json()["error"]["code"] == "TOO_MANY_FILES"
    assert photo_count(db) == 0 and fake_storage.objects == {}


def test_eleven_mb_413(auth_client, db):
    h = user(auth_client)
    big = b"\xff\xd8\xff\xe0" + b"\x00" * (11 * 1024 * 1024)
    r = upload(auth_client, h, big)
    assert r.status_code == 413
    assert r.json()["error"]["code"] == "FILE_TOO_LARGE"
    assert photo_count(db) == 0


def test_decompression_bomb_rejected(auth_client, db):
    h = user(auth_client)
    r = upload(auth_client, h, png_header_only(20000, 20000), name="bomb.png", ctype="image/png")
    assert r.status_code == 400
    assert r.json()["error"]["code"] == "IMAGE_TOO_MANY_PIXELS"
    assert photo_count(db) == 0


def test_one_bad_file_rejects_whole_batch(auth_client, db, fake_storage):
    """일부만 저장되는 일이 없다: 하나라도 거부되면 아무것도 저장하지 않는다."""
    h = user(auth_client)
    r = upload(auth_client, h, jpeg_with_exif(), b"not an image at all")
    assert r.status_code == 400
    assert photo_count(db) == 0 and fake_storage.objects == {}


def test_storage_failure_leaves_nothing_behind(auth_client, db, fake_storage):
    h = user(auth_client)
    fake_storage.fail_after = 3  # 4번째 저장에서 실패
    r = upload(auth_client, h, jpeg_with_exif(), jpeg_with_exif(), jpeg_with_exif())
    assert r.status_code == 503
    assert photo_count(db) == 0
    assert fake_storage.objects == {}  # 이미 올린 파일도 지움


def test_upload_rate_limit_30_photos_per_hour(auth_client):
    h = user(auth_client)
    for _ in range(6):
        assert (
            upload(auth_client, h, *[jpeg_with_exif(gps=False) for _ in range(5)]).status_code
            == 201
        )
    r = upload(auth_client, h, jpeg_with_exif())
    assert r.status_code == 429


# ---------- 조회 ----------


def test_owner_gets_photo_with_signed_urls(auth_client):
    h = user(auth_client)
    pid = upload(auth_client, h, jpeg_with_exif()).json()["photos"][0]["id"]
    r = auth_client.get(f"{URL}/{pid}", headers=h)
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "draft"
    assert body["image_url"].startswith("signed://") and body["thumb_url"].startswith("signed://")
    assert body["ai"]["status"] == "disabled"


def test_others_draft_photo_is_404(auth_client):
    owner = user(auth_client, "owner_01")
    other = user(auth_client, "other_01")
    pid = upload(auth_client, owner, jpeg_with_exif()).json()["photos"][0]["id"]
    r1 = auth_client.get(f"{URL}/{pid}", headers=other)
    r2 = auth_client.get(f"{URL}/{uuid.uuid4()}", headers=other)
    assert r1.status_code == r2.status_code == 404
    assert r1.json()["error"]["code"] == r2.json()["error"]["code"] == "PHOTO_NOT_FOUND"
