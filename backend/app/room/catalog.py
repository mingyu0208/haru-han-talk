"""방 아이템 목록과 여는 조건. 그림은 프론트(src/room/sprites.ts)가 같은 id로 가진다.

설계: docs/superpowers/specs/2026-12-04-room-design.md
- 방은 12×9칸. 위 3줄은 벽, 아래 6줄은 바닥
- 처음부터 쓰는 아이템 10개, 나머지는 최고 연속 기록·기록 수로 열린다(한번 열리면 다시 잠기지 않음)
"""

from dataclasses import dataclass
from typing import Literal

GRID_W, GRID_H, WALL_ROWS = 12, 9, 3
MAX_ITEMS = 30

Kind = Literal["wallpaper", "floor", "furniture", "wall", "frame"]


@dataclass(frozen=True)
class Item:
    id: str
    kind: Kind
    name: str
    w: int = 1
    h: int = 1
    unlock: dict[str, int] | None = None  # {"best_streak": N} 또는 {"posts": N}
    flat: bool = False  # 러그처럼 바닥에 깔려 다른 가구보다 먼저 그린다


_ITEMS = [
    # 처음부터
    Item("wp_mint", "wallpaper", "민트 벽지"),
    Item("wp_sky", "wallpaper", "하늘 벽지"),
    Item("fl_wood", "floor", "나무 바닥"),
    Item("fl_tile", "floor", "타일 바닥"),
    Item("bed", "furniture", "침대", 3, 2),
    Item("desk", "furniture", "책상", 2, 2),
    Item("chair", "furniture", "의자", 1, 1),
    Item("rug", "furniture", "러그", 3, 2, flat=True),
    Item("frame_s", "frame", "작은 액자", 1, 1),
    Item("window", "wall", "창문", 2, 2),
    # 최고 연속 기록으로
    Item("plant", "furniture", "화분", 1, 1, {"best_streak": 3}),
    Item("wp_stars", "wallpaper", "별무늬 벽지", unlock={"best_streak": 7}),
    Item("sofa", "furniture", "소파", 3, 2, {"best_streak": 14}),
    Item("lamp", "furniture", "스탠드 조명", 1, 2, {"best_streak": 30}),
    Item("trophy", "furniture", "금빛 트로피", 1, 1, {"best_streak": 100}),
    # 기록 수로
    Item("clock", "wall", "벽시계", 1, 1, {"posts": 10}),
    Item("fl_cloud", "floor", "구름 바닥", unlock={"posts": 10}),
    Item("frame_l", "frame", "큰 액자", 2, 2, {"posts": 30}),
    Item("bookshelf", "furniture", "책장", 2, 3, {"posts": 30}),
    Item("vending", "furniture", "사이다 자판기", 2, 3, {"posts": 100}),
]

CATALOG: dict[str, Item] = {i.id: i for i in _ITEMS}

DEFAULT_LAYOUT: dict = {
    "wallpaper": "wp_mint",
    "floor": "fl_wood",
    "items": [
        {"id": "window", "x": 5, "y": 0, "flip": False, "photo_id": None},
        {"id": "rug", "x": 4, "y": 5, "flip": False, "photo_id": None},
        {"id": "bed", "x": 0, "y": 3, "flip": False, "photo_id": None},
        {"id": "desk", "x": 9, "y": 3, "flip": False, "photo_id": None},
        {"id": "chair", "x": 9, "y": 5, "flip": False, "photo_id": None},
    ],
}


def meets(unlock: dict[str, int] | None, best: int, posts: int) -> bool:
    if unlock is None:
        return True
    if "best_streak" in unlock:
        return best >= unlock["best_streak"]
    return posts >= unlock.get("posts", 0)


def rows_for(kind: str) -> tuple[int, int]:
    """종류별로 아이템 전체가 들어가야 하는 줄 범위(벽: 0~2, 바닥: 3~8)."""
    return (0, WALL_ROWS - 1) if kind in ("wall", "frame") else (WALL_ROWS, GRID_H - 1)


def validate_layout(layout: dict, unlocked: set[str], own_photo_ids: set) -> list[str]:
    """방 배치 검사. 오류 문장 목록(비면 통과).

    화면이 막아도 요청을 조작할 수 있으므로 서버가 다시 본다.
    """
    errors: list[str] = []
    for slot in ("wallpaper", "floor"):
        item = CATALOG.get(layout[slot])
        if item is None or item.kind != slot:
            errors.append(f"{slot}: 알 수 없는 아이템")
        elif item.id not in unlocked:
            errors.append(f"{slot}: 아직 열리지 않은 아이템")
    placed = layout["items"]
    if len(placed) > MAX_ITEMS:
        errors.append(f"아이템은 {MAX_ITEMS}개까지")
    for n, p in enumerate(placed):
        item = CATALOG.get(p["id"])
        if item is None or item.kind in ("wallpaper", "floor"):
            errors.append(f"{n}: 알 수 없는 아이템")
            continue
        if item.id not in unlocked:
            errors.append(f"{n}: 아직 열리지 않은 아이템")
        top, bottom = rows_for(item.kind)
        x, y = p["x"], p["y"]
        if not (0 <= x and x + item.w <= GRID_W and top <= y and y + item.h - 1 <= bottom):
            errors.append(f"{n}: 놓을 수 없는 자리")
        if p.get("photo_id") is not None:
            if item.kind != "frame":
                errors.append(f"{n}: 사진은 액자에만")
            elif p["photo_id"] not in own_photo_ids:
                errors.append(f"{n}: 내가 올린 사진만 걸 수 있음")
    return errors


def clean_layout(layout: dict) -> dict:
    """저장된 배치에서 지금 목록에 없는 아이템은 빼고 보여 준다.

    목록이 바뀌어도 방이 깨지지 않게.
    """

    def ok(slot: str) -> str:
        item = CATALOG.get(layout.get(slot, ""))
        return item.id if item and item.kind == slot else DEFAULT_LAYOUT[slot]

    items = [
        {
            "id": p["id"],
            "x": p.get("x", 0),
            "y": p.get("y", 0),
            "flip": bool(p.get("flip", False)),
            "photo_id": p.get("photo_id"),
        }
        for p in layout.get("items", [])
        if p.get("id") in CATALOG and CATALOG[p["id"]].kind not in ("wallpaper", "floor")
    ]
    return {"wallpaper": ok("wallpaper"), "floor": ok("floor"), "items": items}
