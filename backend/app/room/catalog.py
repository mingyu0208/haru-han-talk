"""방 아이템 목록과 여는 조건. 그림은 프론트(src/room/sprites.gen.ts)가 같은 id로 가진다.

설계: docs/superpowers/specs/2026-12-04-room-design.md
- 방은 12×13칸. 위 5줄은 벽, 아래 8줄은 바닥
- 처음부터 쓰는 아이템 15개, 나머지는 최고 연속 기록·기록 수로 열리거나
  친구가 한 명이라도 생기면 모두 열린다(한번 열리면 다시 잠기지 않음)
- 그림은 scripts/room-art.py. 크기(w·h)를 바꾸면 그림도 같이 바꾼다
"""

from dataclasses import dataclass
from typing import Literal

GRID_W, GRID_H, WALL_ROWS = 12, 13, 5
MAX_ITEMS = 40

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
    Item("wp_mint", "wallpaper", "민트 줄무늬"),
    Item("wp_sky", "wallpaper", "구름 하늘"),
    Item("wp_lemon", "wallpaper", "레몬 줄무늬"),
    Item("fl_wood", "floor", "나무 바닥"),
    Item("fl_tile", "floor", "하늘 타일"),
    Item("fl_check", "floor", "딸기 체크"),
    Item("bed", "furniture", "침대", 4, 3),
    Item("desk", "furniture", "컴퓨터 책상", 3, 3),
    Item("chair", "furniture", "의자", 2, 2),
    Item("table", "furniture", "간식 탁자", 3, 2),
    Item("rug", "furniture", "민트 러그", 4, 2, flat=True),
    Item("teddy", "furniture", "곰 인형"),
    Item("window", "wall", "창문", 2, 2),
    Item("poster", "wall", "사이다 포스터", 2, 2),
    Item("frame_s", "frame", "작은 액자"),
    # 최고 연속 기록으로
    Item("plant", "furniture", "화분", 1, 2, {"best_streak": 3}),
    Item("beanbag", "furniture", "빈백", 2, 2, {"best_streak": 5}),
    Item("wp_stars", "wallpaper", "별밤", unlock={"best_streak": 7}),
    Item("garland", "wall", "꼬마전구", 4, 1, {"best_streak": 7}),
    Item("sofa", "furniture", "소파", 4, 2, {"best_streak": 14}),
    Item("cat", "furniture", "고양이", 2, 2, {"best_streak": 14}),
    Item("lamp", "furniture", "스탠드 조명", 1, 3, {"best_streak": 30}),
    Item("neon", "wall", "톡! 네온사인", 3, 2, {"best_streak": 30}),
    Item("dog", "furniture", "강아지", 2, 2, {"best_streak": 50}),
    Item("trophy", "furniture", "금빛 트로피", 1, 2, {"best_streak": 100}),
    # 기록 수로
    Item("wp_pink", "wallpaper", "하트", unlock={"posts": 5}),
    Item("rug_lemon", "furniture", "레몬 러그", 3, 2, {"posts": 5}, flat=True),
    Item("clock", "wall", "벽시계", 1, 1, {"posts": 10}),
    Item("shelf", "wall", "벽 선반", 3, 1, {"posts": 10}),
    Item("fl_cloud", "floor", "구름 바닥", unlock={"posts": 10}),
    Item("fl_carpet", "floor", "보라 카펫", unlock={"posts": 10}),
    Item("tv", "furniture", "텔레비전", 3, 2, {"posts": 20}),
    Item("wp_brick", "wallpaper", "벽돌", unlock={"posts": 20}),
    Item("frame_l", "frame", "큰 액자", 2, 2, {"posts": 30}),
    Item("bookshelf", "furniture", "책장", 2, 3, {"posts": 30}),
    Item("aquarium", "furniture", "어항", 2, 2, {"posts": 40}),
    Item("wp_forest", "wallpaper", "숲", unlock={"posts": 40}),
    Item("fl_grass", "floor", "잔디", unlock={"posts": 40}),
    Item("fridge", "furniture", "냉장고", 2, 3, {"posts": 50}),
    Item("window_l", "wall", "커튼 창문", 4, 3, {"posts": 50}),
    Item("guitar", "furniture", "기타", 1, 3, {"posts": 50}),
    Item("tree", "furniture", "트리", 2, 3, {"posts": 70}),
    Item("vending", "furniture", "사이다 자판기", 2, 3, {"posts": 100}),
]

CATALOG: dict[str, Item] = {i.id: i for i in _ITEMS}


def _at(id_: str, x: int, y: int) -> dict:
    return {"id": id_, "x": x, "y": y, "flip": False, "photo_id": None}


DEFAULT_LAYOUT: dict = {
    "wallpaper": "wp_mint",
    "floor": "fl_wood",
    "items": [
        _at("window", 5, 1),
        _at("poster", 9, 1),
        _at("rug", 4, 9),
        _at("bed", 0, 5),
        _at("teddy", 4, 6),
        _at("desk", 9, 5),
        _at("chair", 9, 8),
    ],
}


def meets(unlock: dict[str, int] | None, best: int, posts: int) -> bool:
    if unlock is None:
        return True
    if "best_streak" in unlock:
        return best >= unlock["best_streak"]
    return posts >= unlock.get("posts", 0)


def rows_for(kind: str) -> tuple[int, int]:
    """종류별로 아이템 전체가 들어가야 하는 줄 범위(벽: 0~4, 바닥: 5~12)."""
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

    목록·아이템 크기·방 크기가 바뀌어도 방이 깨지지 않게, 자리도 놓을 수 있는 곳으로 맞춘다.
    """

    def ok(slot: str) -> str:
        item = CATALOG.get(layout.get(slot, ""))
        return item.id if item and item.kind == slot else DEFAULT_LAYOUT[slot]

    def spot(p: dict) -> dict:
        item = CATALOG[p["id"]]
        top, bottom = rows_for(item.kind)
        return {
            "x": max(0, min(p.get("x", 0), GRID_W - item.w)),
            "y": max(top, min(p.get("y", 0), bottom - item.h + 1)),
        }

    items = [
        {
            "id": p["id"],
            **spot(p),
            "flip": bool(p.get("flip", False)),
            "photo_id": p.get("photo_id"),
        }
        for p in layout.get("items", [])
        if p.get("id") in CATALOG and CATALOG[p["id"]].kind not in ("wallpaper", "floor")
    ]
    return {"wallpaper": ok("wallpaper"), "floor": ok("floor"), "items": items}
