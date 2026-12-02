"""카테고리 API 통합 테스트 (실제 PostgreSQL 필요).

docs/04-plan.md 3단계 완료 기준:
  1) 남의 카테고리 수정·삭제 404  2) 미분류 삭제 불가  3) 삭제 후 사진이 미분류에 연결됨
"""

import uuid

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

pytestmark = pytest.mark.db

PW = "탄산이-톡-터지는-하루"
DEFAULTS = ["햄버거", "피자", "치킨", "여행/나들이", "등산", "러닝", "미분류"]
URL = "/api/v1/me/categories"


def user(c, handle) -> dict:
    """가입 + 로그인 → Authorization 헤더."""
    assert (
        c.post(
            "/api/v1/auth/signup",
            json={"handle": handle, "display_name": handle[:20], "password": PW},
        ).status_code
        == 201
    )
    r = c.post("/api/v1/auth/login", json={"handle": handle, "password": PW})
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def cats(c, h) -> dict[str, dict]:
    r = c.get(URL, headers=h)
    assert r.status_code == 200
    return {x["name"]: x for x in r.json()["categories"]}


def add_photo(db, owner_handle: str, *category_ids: str) -> str:
    """업로드 기능(4단계) 전이라 DB에 직접 사진을 만든다."""
    owner_id = db.execute(
        text("SELECT id FROM app.users WHERE handle = :h"), {"h": owner_handle}
    ).scalar_one()
    pid = uuid.uuid4()
    db.execute(
        text(
            "INSERT INTO app.photos (id, owner_id, storage_key, thumb_key, width, height,"
            " taken_date, date_source) VALUES (:id, :o, :k, :t, 10, 10, '2026-12-01', 'manual')"
        ),
        {"id": pid, "o": owner_id, "k": f"k-{pid}", "t": f"t-{pid}"},
    )
    for cid in category_ids:
        db.execute(
            text(
                "INSERT INTO app.photo_categories (photo_id, category_id, owner_id)"
                " VALUES (:p, :c, :o)"
            ),
            {"p": pid, "c": cid, "o": owner_id},
        )
    db.commit()
    return str(pid)


def photo_category_names(db, photo_id: str) -> set[str]:
    rows = db.execute(
        text(
            "SELECT c.name FROM app.photo_categories pc JOIN app.categories c"
            " ON c.id = pc.category_id WHERE pc.photo_id = :p"
        ),
        {"p": photo_id},
    ).scalars()
    return set(rows)


# ---------- 기본 카테고리 ----------


def test_signup_creates_seven_default_categories(auth_client):
    h = user(auth_client, "mingyu_01")
    got = cats(auth_client, h)
    assert set(got) == set(DEFAULTS)
    assert [n for n, x in got.items() if x["is_system"]] == ["미분류"]


def test_categories_require_login(auth_client):
    assert auth_client.get(URL).status_code == 401


# ---------- 추가 ----------


def test_create_category(auth_client):
    h = user(auth_client, "mingyu_01")
    r = auth_client.post(URL, json={"name": "  라멘 "}, headers=h)
    assert r.status_code == 201
    assert r.json()["name"] == "라멘"  # 앞뒤 공백 제거
    assert "라멘" in cats(auth_client, h)


def test_duplicate_name_409_including_unicode_normalization(auth_client):
    h = user(auth_client, "mingyu_01")
    assert auth_client.post(URL, json={"name": "피자"}, headers=h).status_code == 409
    # '라멘'을 조합형(NFC)과 분해형(NFD)으로 보내면 눈에는 같아 보인다 → 같은 이름으로 취급
    import unicodedata

    assert auth_client.post(URL, json={"name": "라멘"}, headers=h).status_code == 201
    nfd = unicodedata.normalize("NFD", "라멘")
    r = auth_client.post(URL, json={"name": nfd}, headers=h)
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "CATEGORY_NAME_TAKEN"


def test_same_name_allowed_for_different_users(auth_client):
    a = user(auth_client, "user_aaaa")
    b = user(auth_client, "user_bbbb")
    assert auth_client.post(URL, json={"name": "라멘"}, headers=a).status_code == 201
    assert auth_client.post(URL, json={"name": "라멘"}, headers=b).status_code == 201


@pytest.mark.parametrize(
    "name", ["", "   ", "가" * 21, "줄\n바꿈", "널\x00문자", "탭\t탭", "보이지않는​공백"]
)
def test_invalid_names_422(auth_client, name):
    h = user(auth_client, "mingyu_01")
    assert auth_client.post(URL, json={"name": name}, headers=h).status_code == 422


def test_max_50_categories(auth_client):
    h = user(auth_client, "mingyu_01")
    for i in range(50 - len(DEFAULTS)):
        assert auth_client.post(URL, json={"name": f"c{i}"}, headers=h).status_code == 201
    r = auth_client.post(URL, json={"name": "하나더"}, headers=h)
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "CATEGORY_LIMIT_REACHED"


# ---------- 이름 변경 ----------


def test_rename_own_category(auth_client):
    h = user(auth_client, "mingyu_01")
    cid = cats(auth_client, h)["피자"]["id"]
    r = auth_client.patch(f"{URL}/{cid}", json={"name": "화덕피자"}, headers=h)
    assert r.status_code == 200
    got = cats(auth_client, h)
    assert "화덕피자" in got and "피자" not in got


def test_rename_to_existing_name_409(auth_client):
    h = user(auth_client, "mingyu_01")
    cid = cats(auth_client, h)["피자"]["id"]
    assert auth_client.patch(f"{URL}/{cid}", json={"name": "치킨"}, headers=h).status_code == 409


# ---------- 완료 기준 1: 남의 카테고리 ----------


def test_others_category_is_invisible_and_404(auth_client):
    owner = user(auth_client, "owner_01")
    attacker = user(auth_client, "attacker_01")
    victim_cid = cats(auth_client, owner)["피자"]["id"]

    assert victim_cid not in {x["id"] for x in cats(auth_client, attacker).values()}
    r1 = auth_client.patch(f"{URL}/{victim_cid}", json={"name": "해킹"}, headers=attacker)
    r2 = auth_client.delete(f"{URL}/{victim_cid}", headers=attacker)
    r3 = auth_client.delete(f"{URL}/{uuid.uuid4()}", headers=attacker)  # 존재하지 않는 id
    assert r1.status_code == r2.status_code == r3.status_code == 404
    assert r1.json()["error"]["code"] == r3.json()["error"]["code"] == "CATEGORY_NOT_FOUND"
    assert "피자" in cats(auth_client, owner)  # 원래 주인 쪽은 그대로


def test_malformed_category_id_422(auth_client):
    h = user(auth_client, "mingyu_01")
    assert auth_client.delete(f"{URL}/not-a-uuid", headers=h).status_code == 422


# ---------- 완료 기준 2: 미분류 ----------


def test_system_category_cannot_be_deleted_or_renamed(auth_client):
    h = user(auth_client, "mingyu_01")
    cid = cats(auth_client, h)["미분류"]["id"]
    d = auth_client.delete(f"{URL}/{cid}", headers=h)
    p = auth_client.patch(f"{URL}/{cid}", json={"name": "기타"}, headers=h)
    assert d.status_code == p.status_code == 400
    assert d.json()["error"]["code"] == "SYSTEM_CATEGORY_IMMUTABLE"
    assert cats(auth_client, h)["미분류"]["is_system"] is True


def test_db_allows_only_one_system_category_per_user(auth_client, db):
    user(auth_client, "mingyu_01")
    with pytest.raises(IntegrityError):
        db.execute(
            text(
                "INSERT INTO app.categories (id, owner_id, name, is_system)"
                " SELECT gen_random_uuid(), id, '또미분류', true FROM app.users"
            )
        )
        db.commit()
    db.rollback()


# ---------- 완료 기준 3: 삭제 후 미분류 이동 ----------


def test_delete_moves_orphan_photos_to_uncategorized(auth_client, db):
    h = user(auth_client, "mingyu_01")
    c = cats(auth_client, h)
    only_pizza = add_photo(db, "mingyu_01", c["피자"]["id"])
    pizza_and_trip = add_photo(db, "mingyu_01", c["피자"]["id"], c["여행/나들이"]["id"])

    assert auth_client.delete(f"{URL}/{c['피자']['id']}", headers=h).status_code == 204

    assert "피자" not in cats(auth_client, h)
    assert photo_category_names(db, only_pizza) == {"미분류"}
    assert photo_category_names(db, pizza_and_trip) == {
        "여행/나들이"
    }  # 다른 카테고리가 있으면 그대로


# ---------- DB가 마지막 방어선: 남의 카테고리를 내 사진에 붙이기 ----------


def test_db_rejects_linking_others_category_to_my_photo(auth_client, db):
    user(auth_client, "owner_01")
    other = user(auth_client, "other_01")
    others_cid = cats(auth_client, other)["피자"]["id"]
    with pytest.raises(IntegrityError):
        add_photo(db, "owner_01", others_cid)
    db.rollback()


# ---------- 마이그레이션: 기존 가입자에게도 기본 카테고리 생성 ----------


def test_migration_backfills_categories_for_existing_users(db):
    from tests.conftest import run_alembic

    db.close()
    run_alembic("downgrade", "0002")
    try:
        db.execute(
            text(
                "INSERT INTO app.users (id, handle, display_name, password_hash)"
                " VALUES (gen_random_uuid(), 'old_user', '예전', '$argon2id$x')"
            )
        )
        db.commit()
        run_alembic("upgrade", "head")
        rows = db.execute(
            text(
                "SELECT name, is_system FROM app.categories c JOIN app.users u ON u.id = c.owner_id"
            )
        ).all()
    finally:
        run_alembic("upgrade", "head")
    assert sorted(n for n, _ in rows) == sorted(DEFAULTS)
    assert [n for n, s in rows if s] == ["미분류"]
