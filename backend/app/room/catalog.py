"""방 아이템 목록과 여는 조건. 그림은 프론트(src/room/sprites.gen.ts)가 같은 id로 가진다.

설계: docs/superpowers/specs/2026-12-04-room-design.md, 아이소메트릭 방은 docs/05-design.md
- 방은 비스듬히 내려다본 두 벽과 바닥. 바닥 12×12칸, 벽은 각각 12칸 너비 × 9줄
- 바닥 가구: x는 오른쪽 벽을 따라, y는 왼쪽 벽을 따라 앞으로. (w, h) = (너비, 깊이).
  flip이면 왼쪽 벽에 기댄 방향이라 너비와 깊이가 바뀐다
- 벽 소품·액자: x는 벽을 따라 왼쪽에서 오른쪽, y는 위에서부터 줄. flip이면 왼쪽 벽, 아니면 오른쪽 벽
- 처음부터 쓰는 아이템 15개, 나머지는 최고 연속 기록·기록 수로 열리거나
  친구가 한 명이라도 생기면 모두 열린다(한번 열리면 다시 잠기지 않음)
- 그림은 scripts/room-iso.py. 크기(w·h)를 바꾸면 그림도 같이 바꾼다
"""

from dataclasses import dataclass
from typing import Literal

FLOOR_N, WALL_ROWS = 12, 9
MAX_ITEMS = 40
LAYOUT_V = 2  # 배치 형식. 1(없음) = 정면에서 본 12×13칸 방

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
    Item("bed", "furniture", "침대", 4, 6),
    Item("desk", "furniture", "컴퓨터 책상", 6, 3),
    Item("chair", "furniture", "의자", 2, 2),
    Item("table", "furniture", "간식 탁자", 4, 3),
    Item("rug", "furniture", "민트 러그", 6, 5, flat=True),
    Item("teddy", "furniture", "곰 인형", 2, 2),
    Item("window", "wall", "창문", 4, 4),
    Item("poster", "wall", "사이다 포스터", 3, 4),
    Item("frame_s", "frame", "작은 액자", 3, 3),
    # 최고 연속 기록으로
    Item("plant", "furniture", "화분", 2, 2, {"best_streak": 3}),
    Item("beanbag", "furniture", "빈백", 3, 3, {"best_streak": 5}),
    Item("wp_stars", "wallpaper", "별밤", unlock={"best_streak": 7}),
    Item("garland", "wall", "꼬마전구", 8, 2, {"best_streak": 7}),
    Item("sofa", "furniture", "소파", 6, 3, {"best_streak": 14}),
    Item("cat", "furniture", "고양이", 2, 2, {"best_streak": 14}),
    Item("lamp", "furniture", "스탠드 조명", 2, 2, {"best_streak": 30}),
    Item("neon", "wall", "톡! 네온사인", 7, 4, {"best_streak": 30}),
    Item("dog", "furniture", "강아지", 2, 2, {"best_streak": 50}),
    Item("trophy", "furniture", "금빛 트로피", 1, 1, {"best_streak": 100}),
    # 기록 수로
    Item("wp_pink", "wallpaper", "하트", unlock={"posts": 5}),
    Item("rug_lemon", "furniture", "레몬 러그", 5, 5, {"posts": 5}, flat=True),
    Item("clock", "wall", "벽시계", 2, 2, {"posts": 10}),
    Item("shelf", "wall", "벽 선반", 5, 2, {"posts": 10}),
    Item("fl_cloud", "floor", "구름 바닥", unlock={"posts": 10}),
    Item("fl_carpet", "floor", "보라 카펫", unlock={"posts": 10}),
    Item("tv", "furniture", "텔레비전", 5, 2, {"posts": 20}),
    Item("wp_brick", "wallpaper", "벽돌", unlock={"posts": 20}),
    Item("frame_l", "frame", "큰 액자", 5, 4, {"posts": 30}),
    Item("bookshelf", "furniture", "책장", 4, 2, {"posts": 30}),
    Item("aquarium", "furniture", "어항", 3, 2, {"posts": 40}),
    Item("wp_forest", "wallpaper", "숲", unlock={"posts": 40}),
    Item("fl_grass", "floor", "잔디", unlock={"posts": 40}),
    Item("fridge", "furniture", "냉장고", 3, 3, {"posts": 50}),
    Item("window_l", "wall", "커튼 창문", 6, 6, {"posts": 50}),
    Item("guitar", "furniture", "기타", 2, 2, {"posts": 50}),
    Item("tree", "furniture", "트리", 4, 4, {"posts": 70}),
    Item("vending", "furniture", "사이다 자판기", 3, 3, {"posts": 100}),
]

CATALOG: dict[str, Item] = {i.id: i for i in _ITEMS}


def _at(id_: str, x: int, y: int, flip: bool = False) -> dict:
    return {"id": id_, "x": x, "y": y, "flip": flip, "photo_id": None}


DEFAULT_LAYOUT: dict = {
    "wallpaper": "wp_mint",
    "floor": "fl_wood",
    "items": [
        _at("window", 4, 1, True),
        _at("poster", 2, 2),
        _at("rug", 4, 5),
        _at("bed", 0, 0),
        _at("desk", 6, 0),
        _at("chair", 7, 3),
        _at("teddy", 0, 9),
    ],
}


def meets(unlock: dict[str, int] | None, best: int, posts: int) -> bool:
    if unlock is None:
        return True
    if "best_streak" in unlock:
        return best >= unlock["best_streak"]
    return posts >= unlock.get("posts", 0)


def max_spot(item: Item, flip: bool) -> tuple[int, int]:
    """그 아이템을 놓을 수 있는 가장 큰 (x, y). 가장 작은 값은 (0, 0)."""
    if item.kind in ("wall", "frame"):
        return FLOOR_N - item.w, WALL_ROWS - item.h
    w, d = (item.h, item.w) if flip else (item.w, item.h)
    return FLOOR_N - w, FLOOR_N - d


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
        mx, my = max_spot(item, p.get("flip", False))
        if not (0 <= p["x"] <= mx and 0 <= p["y"] <= my):
            errors.append(f"{n}: 놓을 수 없는 자리")
        if p.get("photo_id") is not None:
            if item.kind != "frame":
                errors.append(f"{n}: 사진은 액자에만")
            elif p["photo_id"] not in own_photo_ids:
                errors.append(f"{n}: 내가 올린 사진만 걸 수 있음")
    return errors


def _from_front_view(placed: list[dict]) -> list[dict]:
    """정면 방(형식 1)의 배치를 두 벽 방으로 옮긴다. 비슷한 자리에서 가장 가까운 빈 곳에 놓는다.

    예전 칸: 너비 12, 벽은 0~4줄, 바닥은 5~12줄. 새 가구가 더 넓어 자리가 없으면 그 아이템은 뺀다.
    """
    taken: dict[str, set[tuple[int, int]]] = {"floor": set(), "right": set(), "left": set()}
    out = []
    for p in placed:
        item = CATALOG[p["id"]]
        on_wall = item.kind in ("wall", "frame")
        x, y = p.get("x", 0), p.get("y", 0)
        flip = on_wall and x < 6  # 벽 왼쪽 절반은 왼쪽 벽으로
        if on_wall:
            want = ((x % 6) * 2, y * 2)
            area = taken["left" if flip else "right"]
        else:
            want = (x, (y - 5) * 11 // 7)
            area = taken["floor"]
        mx, my = max_spot(item, flip)
        spots = sorted(
            ((sx, sy) for sx in range(mx + 1) for sy in range(my + 1)),
            key=lambda s: (s[0] - want[0]) ** 2 + (s[1] - want[1]) ** 2,
        )
        for sx, sy in spots:
            cells = {(sx + i, sy + j) for i in range(item.w) for j in range(item.h)}
            if item.flat or not cells & area:
                if not item.flat:
                    area |= cells
                out.append({**p, "x": sx, "y": sy, "flip": flip})
                break
    return out


def clean_layout(layout: dict) -> dict:
    """저장된 배치에서 지금 목록에 없는 아이템은 빼고 보여 준다.

    목록·아이템 크기·방 크기가 바뀌어도 방이 깨지지 않게, 자리도 놓을 수 있는 곳으로 맞춘다.
    """

    def ok(slot: str) -> str:
        item = CATALOG.get(layout.get(slot, ""))
        return item.id if item and item.kind == slot else DEFAULT_LAYOUT[slot]

    placed = [
        p
        for p in layout.get("items", [])
        if p.get("id") in CATALOG and CATALOG[p["id"]].kind not in ("wallpaper", "floor")
    ]
    if layout.get("v") != LAYOUT_V:
        placed = _from_front_view(placed)

    def spot(p: dict) -> dict:
        mx, my = max_spot(CATALOG[p["id"]], bool(p.get("flip", False)))
        return {"x": max(0, min(p.get("x", 0), mx)), "y": max(0, min(p.get("y", 0), my))}

    items = [
        {
            "id": p["id"],
            **spot(p),
            "flip": bool(p.get("flip", False)),
            "photo_id": p.get("photo_id"),
        }
        for p in placed
    ]
    return {"wallpaper": ok("wallpaper"), "floor": ok("floor"), "items": items}
