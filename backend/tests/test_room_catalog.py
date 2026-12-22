"""방 아이템 목록·여는 조건(순수)."""

from collections import Counter

from app.room.catalog import (
    CATALOG,
    DEFAULT_LAYOUT,
    FLOOR_N,
    WALL_ROWS,
    clean_layout,
    meets,
    validate_layout,
)
from app.room.character import PARTS, SLOTS


def test_starter_items():
    starter = [i for i in CATALOG.values() if i.unlock is None]
    assert len(starter) == 15
    kinds = Counter(i.kind for i in starter)
    assert kinds == {"wallpaper": 3, "floor": 3, "furniture": 6, "frame": 1, "wall": 2}


def test_item_sizes_fit_their_area():
    assert (FLOOR_N, WALL_ROWS) == (12, 9)
    for i in CATALOG.values():
        assert i.id and i.name
        assert 1 <= i.w <= FLOOR_N
        assert 1 <= i.h <= (WALL_ROWS if i.kind in ("wall", "frame") else FLOOR_N)


def test_front_view_layout_moves_to_the_two_wall_room():
    """정면 방(형식 표시 없음)의 배치: 겹치지 않게 새 자리로, 사진은 그대로. 다시 저장할 수 있다."""
    old = [("window", 5, 1), ("frame_s", 1, 0), ("bed", 0, 5), ("desk", 9, 5), ("chair", 9, 8)]
    old += [("rug", 4, 9), ("teddy", 4, 6), ("vending", 10, 10)]
    items = [{"id": i, "x": x, "y": y, "flip": False, "photo_id": None} for i, x, y in old]
    items[1]["photo_id"] = "p"
    shown = clean_layout({"wallpaper": "wp_mint", "floor": "fl_wood", "items": items})
    assert [p["id"] for p in shown["items"]] == [i for i, _, _ in old]
    assert shown["items"][0]["flip"] is True and shown["items"][1]["photo_id"] == "p"
    assert validate_layout(shown, set(CATALOG), {"p"}) == []
    seen = set()
    for p in shown["items"]:
        d = CATALOG[p["id"]]
        if d.kind != "furniture" or d.flat:
            continue
        cells = {(p["x"] + a, p["y"] + b) for a in range(d.w) for b in range(d.h)}
        assert not cells & seen
        seen |= cells
    # 새 형식은 그대로 둔다
    assert clean_layout({**shown, "v": 2})["items"] == shown["items"]


def test_turned_furniture_swaps_width_and_depth():
    def errors(x, y, flip):
        bed = {"id": "bed", "x": x, "y": y, "flip": flip}
        layout = {"wallpaper": "wp_mint", "floor": "fl_wood", "items": [bed]}
        return validate_layout(layout, set(CATALOG), set())

    assert errors(8, 6, False) == [] and errors(9, 6, False) and errors(8, 7, False)
    assert errors(6, 8, True) == [] and errors(7, 8, True) and errors(6, 9, True)


def test_unlock_rules_are_known_kinds():
    for i in [*CATALOG.values(), *PARTS.values()]:
        if i.unlock is not None:
            assert len(i.unlock) == 1 and next(iter(i.unlock)) in ("best_streak", "posts")


def test_meets():
    assert meets(None, 0, 0)
    assert meets({"best_streak": 7}, 6, 99) is False
    assert meets({"best_streak": 7}, 7, 0)
    assert meets({"posts": 10}, 0, 10)
    assert meets({"posts": 10}, 99, 9) is False


def test_default_layout_can_be_saved_by_a_new_user():
    starter = {i.id for i in CATALOG.values() if i.unlock is None}
    assert validate_layout(DEFAULT_LAYOUT, starter, set()) == []


def test_character_parts():
    assert not set(PARTS) & set(CATALOG)  # 열림 표(room_unlocks)를 같이 쓴다
    for slot in SLOTS:
        assert any(p.slot == slot and p.unlock is None for p in PARTS.values())
