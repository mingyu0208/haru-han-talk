"""방 아이템 목록·여는 조건(순수)."""

from collections import Counter

from app.room.catalog import CATALOG, GRID_H, GRID_W, WALL_ROWS, meets


def test_starter_items():
    starter = [i for i in CATALOG.values() if i.unlock is None]
    assert len(starter) == 10
    kinds = Counter(i.kind for i in starter)
    assert kinds == {"wallpaper": 2, "floor": 2, "furniture": 4, "frame": 1, "wall": 1}


def test_item_sizes_fit_their_area():
    assert (GRID_W, GRID_H, WALL_ROWS) == (12, 9, 3)
    for i in CATALOG.values():
        assert i.id and i.name
        assert i.w >= 1 and i.h >= 1 and i.w <= GRID_W
        if i.kind in ("wall", "frame"):
            assert i.h <= WALL_ROWS
        if i.kind == "furniture":
            assert i.h <= GRID_H - WALL_ROWS


def test_unlock_rules_are_known_kinds():
    for i in CATALOG.values():
        if i.unlock is not None:
            assert len(i.unlock) == 1 and next(iter(i.unlock)) in ("best_streak", "posts")


def test_meets():
    assert meets(None, 0, 0)
    assert meets({"best_streak": 7}, 6, 99) is False
    assert meets({"best_streak": 7}, 7, 0)
    assert meets({"posts": 10}, 0, 10)
    assert meets({"posts": 10}, 99, 9) is False
