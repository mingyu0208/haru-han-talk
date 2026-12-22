"""방 아이템 목록·배치 검사(순수)."""

from app.room.catalog import (
    CATALOG,
    DEFAULT_LAYOUT,
    FLOOR_N,
    WALL_ROWS,
    clean_layout,
    validate_layout,
)
from app.room.character import PARTS, SLOTS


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
    assert validate_layout(shown, {"p"}) == []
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
        return validate_layout(layout, set())

    assert errors(8, 6, False) == [] and errors(9, 6, False) and errors(8, 7, False)
    assert errors(6, 8, True) == [] and errors(7, 8, True) and errors(6, 9, True)


def test_character_parts():
    assert not set(PARTS) & set(CATALOG)
    for slot in SLOTS:
        assert any(p.slot == slot for p in PARTS.values())


def test_default_layout_is_valid():
    assert validate_layout(DEFAULT_LAYOUT, set()) == []
