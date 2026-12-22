"""방 아이템 열림·방 보기·저장 API."""

from datetime import date

import pytest
from sqlalchemy import text

from app.room.catalog import CATALOG, DEFAULT_LAYOUT
from tests.conftest import run_alembic
from tests.test_authz_matrix import accept_all, follow
from tests.test_photos_lifecycle_api import new_photo, published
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
    assert len(unlocked_ids(body)) == 15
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


# ---------- 방 보기·저장 ----------

ME_ROOM = "/api/v1/me/room"


def room(c, h, handle="mingyu_01"):
    return c.get(f"/api/v1/users/{handle}/room", headers=h)


def put(c, h, items, wallpaper="wp_mint", floor="fl_wood"):
    return c.put(ME_ROOM, json={"wallpaper": wallpaper, "floor": floor, "items": items}, headers=h)


def it(id_, x, y, photo_id=None, flip=False):
    return {"id": id_, "x": x, "y": y, "flip": flip, "photo_id": photo_id}


def test_default_room(auth_client):
    h = user(auth_client)
    r = room(auth_client, h)
    assert r.status_code == 200 and r.json()["layout"] == DEFAULT_LAYOUT
    assert r.json()["photos"] == {}


def test_save_and_view_room_with_photo(auth_client):
    h = user(auth_client)
    pid = published(auth_client, h)
    r = put(auth_client, h, [it("bed", 1, 6), it("frame_s", 2, 0, pid, flip=True)], "wp_sky")
    assert r.status_code == 200, r.text
    body = room(auth_client, h).json()
    assert body["layout"]["wallpaper"] == "wp_sky"
    assert body["layout"]["items"] == [it("bed", 1, 6), it("frame_s", 2, 0, pid, flip=True)]
    assert body["photos"][pid]  # 서명된 썸네일 주소


@pytest.mark.parametrize(
    "items,wallpaper,floor",
    [
        ([it("plant", 1, 6)], "wp_mint", "fl_wood"),  # 잠긴 아이템
        ([it("bed", 1, 7)], "wp_mint", "fl_wood"),  # 앞으로 삐져나옴(깊이 6)
        ([it("window", 1, 6)], "wp_mint", "fl_wood"),  # 벽 아래로 삐져나옴(높이 4)
        ([it("bed", 7, 0, flip=True)], "wp_mint", "fl_wood"),  # 돌리면 너비가 6칸
        ([it("bed", 9, 6)], "wp_mint", "fl_wood"),  # 판 밖(x+w>12)
        ([it("chair", 0, 11)], "wp_mint", "fl_wood"),  # 판 밖(y)
        ([it("chair", -1, 6)], "wp_mint", "fl_wood"),
        ([it("chair", 0, 6)] * 41, "wp_mint", "fl_wood"),  # 41개
        ([it("nope", 0, 6)], "wp_mint", "fl_wood"),  # 모르는 id
        ([it("hat_cap", 0, 6)], "wp_mint", "fl_wood"),  # 캐릭터 모양을 방에
        ([it("wp_sky", 0, 0)], "wp_mint", "fl_wood"),  # 벽지를 아이템으로
        ([], "bed", "fl_wood"),  # 벽지 자리에 가구
        ([], "wp_mint", "wp_sky"),  # 바닥 자리에 벽지
        ([], "wp_stars", "fl_wood"),  # 잠긴 벽지
    ],
)
def test_invalid_layout_rejected(auth_client, items, wallpaper, floor):
    h = user(auth_client)
    assert put(auth_client, h, items, wallpaper, floor).status_code == 422


def test_frame_photo_rules(auth_client):
    other = user(auth_client, "other_02")
    theirs = published(auth_client, other)
    h = user(auth_client)
    draft = new_photo(auth_client, h)
    mine = published(auth_client, h)
    assert put(auth_client, h, [it("chair", 0, 6, mine)]).status_code == 422  # 액자 아님
    assert put(auth_client, h, [it("frame_s", 0, 0, theirs)]).status_code == 422  # 남의 사진
    assert put(auth_client, h, [it("frame_s", 0, 0, draft)]).status_code == 422  # 임시
    assert put(auth_client, h, [it("frame_s", 0, 0, "not-a-uuid")]).status_code == 422
    assert put(auth_client, h, [it("frame_s", 0, 0)]).status_code == 200  # 빈 액자는 됨


def test_private_account_room_hidden_from_non_friend(auth_client):
    owner = user(auth_client, "owner_01")
    auth_client.patch("/api/v1/me", json={"is_private": True}, headers=owner)
    viewer = user(auth_client, "viewer_01")
    assert room(auth_client, viewer, "owner_01").status_code == 404
    follow(auth_client, viewer, "owner_01")
    accept_all(auth_client, owner)
    assert room(auth_client, viewer, "owner_01").status_code == 200


def test_blocked_room_404(auth_client):
    owner = user(auth_client, "owner_01")
    viewer = user(auth_client, "viewer_01")
    auth_client.post("/api/v1/users/viewer_01/block", headers=owner)
    assert room(auth_client, viewer, "owner_01").status_code == 404


def test_frame_photo_filtered_by_visibility_and_deletion(auth_client):
    owner = user(auth_client, "owner_01")
    secret = published(auth_client, owner, visibility="private")
    shown = published(auth_client, owner, visibility="public")
    items = [it("frame_s", 0, 0, secret), it("frame_s", 1, 0, shown)]
    assert put(auth_client, owner, items).status_code == 200
    viewer = user(auth_client, "viewer_01")
    assert set(room(auth_client, viewer, "owner_01").json()["photos"]) == {shown}
    assert set(room(auth_client, owner, "owner_01").json()["photos"]) == {secret, shown}
    assert auth_client.delete(f"/api/v1/photos/{shown}", headers=owner).status_code == 204
    r = room(auth_client, viewer, "owner_01")
    assert r.status_code == 200 and r.json()["photos"] == {}


def test_unknown_saved_item_skipped(auth_client, db):
    h = user(auth_client)
    assert put(auth_client, h, [it("bed", 0, 5)]).status_code == 200
    db.execute(
        text(
            "UPDATE app.rooms SET layout = jsonb_set(layout, '{items}', "
            'layout->\'items\' || \'[{"id": "gone", "x": 0, "y": 4}]\'::jsonb)'
        )
    )
    db.commit()
    r = room(auth_client, h)
    assert r.status_code == 200 and [i["id"] for i in r.json()["layout"]["items"]] == ["bed"]


def unlock_all_for(c, handles: str) -> None:
    s = c.app.state.settings
    c.app.state.settings = s.model_copy(update={"room_unlock_all_handles": handles})


def test_dev_handle_gets_every_item_others_do_not(auth_client):
    dev = user(auth_client, "dev_01")
    other = user(auth_client, "other_01")
    unlock_all_for(auth_client, " dev_01 , someone_9 ")
    assert unlocked_ids(items(auth_client, dev)) == set(CATALOG)
    assert len(unlocked_ids(items(auth_client, other))) == 15
    # 잠긴 아이템(최고 연속 100일 트로피)도 저장할 수 있다
    layout = {**DEFAULT_LAYOUT, "items": [{"id": "trophy", "x": 0, "y": 6, "flip": False}]}
    assert auth_client.put("/api/v1/me/room", json=layout, headers=dev).status_code == 200
    assert auth_client.put("/api/v1/me/room", json=layout, headers=other).status_code == 422


def test_unlock_all_off_by_default(settings):
    assert settings.room_unlock_all_handles == ""


def test_layout_from_the_front_view_room_is_moved_into_place(auth_client, db):
    """정면에서 본 방이던 때 저장한 배치도 새 방의 자리로 보이고, 그대로 다시 저장된다."""
    h = user(auth_client)
    assert put(auth_client, h, [it("bed", 0, 5)]).status_code == 200
    old = '{"wallpaper": "wp_sky", "floor": "fl_wood", "items": ['
    old += '{"id": "bed", "x": 9, "y": 5}, {"id": "window", "x": 11, "y": 1}]}'
    db.execute(text("UPDATE app.rooms SET layout = CAST(:o AS jsonb)"), {"o": old})
    db.commit()
    layout = room(auth_client, h).json()["layout"]
    assert layout["wallpaper"] == "wp_sky"
    assert layout["items"] == [it("bed", 8, 0), it("window", 8, 2)]
    assert put(auth_client, h, layout["items"]).status_code == 200
    assert room(auth_client, h).json()["layout"]["items"] == layout["items"]


# ---------- 친구가 생기면 모두 열림 ----------


def all_open(body) -> bool:
    return all(i["unlocked"] for i in body["items"] + body["parts"])


def test_accepted_friend_unlocks_everything_for_both_and_stays(auth_client):
    a = user(auth_client, "friend_a1")
    b = user(auth_client, "friend_b1")
    follow(auth_client, a, "friend_b1")
    # 요청만 보낸 상태로는 안 열린다
    for h in (a, b):
        assert not all_open(items(auth_client, h)) and items(auth_client, h)["friend"] is False
    accept_all(auth_client, b)
    for h in (a, b):
        assert all_open(items(auth_client, h)) and items(auth_client, h)["friend"] is True
    assert put(auth_client, a, [it("vending", 0, 6)], "wp_stars").status_code == 200
    # 친구를 끊어도 이미 열린 것은 다시 잠기지 않는다
    assert auth_client.delete("/api/v1/users/friend_b1/follow", headers=a).status_code < 300
    assert items(auth_client, a)["friend"] is False and all_open(items(auth_client, a))


# ---------- 내 캐릭터 ----------

LOOK = {
    "skin": "s2",
    "hair": "hair_bob",
    "hair_color": "brown",
    "face": "face_smile",
    "top": "top_hoodie",
    "top_color": "mint",
    "bottom": "bottom_pants",
    "bottom_color": "navy",
    "shoes": "shoes_sneakers",
    "shoes_color": "white",
    "hat": None,
    "glasses": "glasses_round",
}


def save_look(c, h, **change):
    return c.put("/api/v1/me/character", json={**LOOK, **change}, headers=h)


def test_character_requires_login(auth_client):
    assert auth_client.put("/api/v1/me/character", json=LOOK).status_code == 401


def test_save_character_and_visitor_sees_it(auth_client):
    h = user(auth_client)
    assert room(auth_client, h).json()["character"] is None
    assert save_look(auth_client, h).json() == LOOK
    assert save_look(auth_client, h, hat="hat_cap").status_code == 200  # 다시 저장
    visitor = user(auth_client, "visitor_1")
    assert room(auth_client, visitor).json()["character"] == {**LOOK, "hat": "hat_cap"}


@pytest.mark.parametrize(
    "change",
    [
        {"hat": "hat_crown"},  # 잠긴 모양
        {"hair": None},  # 꼭 있어야 하는 자리
        {"hair": "hat_cap"},  # 다른 자리의 모양
        {"top": "bed"},
        {"top": "nope"},
        {"skin": "#ffffff"},  # 색은 정해진 id만
        {"hair_color": "s1"},
        {"top_color": "url(//evil.example)"},
        {"face": "x" * 100},
    ],
)
def test_invalid_character_rejected(auth_client, change):
    h = user(auth_client)
    assert save_look(auth_client, h, **change).status_code == 422
    assert room(auth_client, h).json()["character"] is None


def test_migration_0017_roundtrip(db):
    db.close()
    run_alembic("downgrade", "0016")
    run_alembic("upgrade", "head")
