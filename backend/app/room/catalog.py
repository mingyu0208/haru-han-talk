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
