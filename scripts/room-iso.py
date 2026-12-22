"""아이소메트릭 방 그림을 그려 frontend/src/room/room-atlas.png + sprites.gen.ts 로 저장한다. 외부 그림 없이 전부 여기서 그린다.

사용:  cd backend && uv run --with numpy python ../scripts/room-iso.py [미리보기.png]

- 한 칸 = 8단위. 화면 좌표는 px = x - y, py = (x + y) / 2 - z (2:1 픽셀 아트)
- 가구는 상자·타원체·원기둥으로 만든 입체다. 픽셀마다 시선이 처음 닿는 면을 계산해 칠하므로
  벽을 바꿔 돌려 놓은 그림(l)도 같은 입체에서 나온다
- 뒤쪽 모서리가 (0,0). x축은 오른쪽 벽을 따라, y축은 왼쪽 벽을 따라 앞으로 온다
- 크기(w·h)와 종류는 backend/app/room/catalog.py 가 기준이다
"""

import sys
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))
from app.room.catalog import CATALOG, DEFAULT_LAYOUT, FLOOR_N, WALL_ROWS  # noqa: E402

OUT = ROOT / "frontend/src/room"
U = 8
N = FLOOR_N * U
WALL_TOP = 76  # 벽 칸 0번 줄의 윗변 높이
WALL_H = 80
SHADE = {"x": 0.95, "y": 0.83, "z": 1.05}  # 면마다 밝기: 빛은 오른쪽 앞 위에서


def rgb(c):
    return np.array([int(c[i : i + 2], 16) for i in (1, 3, 5)], float)


class Prim:
    def __init__(self, color, tex=()):
        self.color, self.tex = rgb(color), [(f, rgb(c)) for f, c in tex]


class B(Prim):
    """상자"""

    def __init__(self, x0, y0, z0, x1, y1, z1, color, tex=()):
        super().__init__(color, tex)
        self.lo, self.hi = (x0, y0, z0), (x1, y1, z1)

    def bounds(self):
        return (*self.lo, *self.hi)

    def hit(self, o):
        ts = np.stack([self.hi[i] - o[i] for i in range(3)])
        t = ts.min(0)
        ok = t > np.max(np.stack([self.lo[i] - o[i] for i in range(3)]), 0)
        return np.where(ok, t, -np.inf), ts.argmin(0), None

    def mirror(self, w):
        m = B(w - self.hi[0], self.lo[1], self.lo[2], w - self.lo[0], self.hi[1], self.hi[2], "#000000")
        return self._copy(m, w)

    def _copy(self, m, w):
        m.color = self.color
        m.tex = [((lambda x, y, z, f, g=g: g(w - x, y, z, f)), c) for g, c in self.tex]
        return m


class E(Prim):
    """타원체"""

    def __init__(self, cx, cy, cz, rx, ry, rz, color, tex=()):
        super().__init__(color, tex)
        self.c, self.r = (cx, cy, cz), (rx, ry, rz)

    def bounds(self):
        return tuple(self.c[i] - self.r[i] for i in range(3)) + tuple(self.c[i] + self.r[i] for i in range(3))

    def hit(self, o):
        a = sum(1 / r**2 for r in self.r)
        b = sum((o[i] - self.c[i]) / self.r[i] ** 2 for i in range(3))
        c = sum(((o[i] - self.c[i]) / self.r[i]) ** 2 for i in range(3)) - 1
        d = b * b - a * c
        t = np.where(d > 0, (-b + np.sqrt(np.maximum(d, 0))) / a, -np.inf)
        tt = np.where(d > 0, t, 0)
        n = np.stack([(o[i] + tt - self.c[i]) / self.r[i] ** 2 for i in range(3)])
        return t, np.full(t.shape, 3), n / np.linalg.norm(n, axis=0)

    def mirror(self, w):
        return B._copy(self, E(w - self.c[0], self.c[1], self.c[2], *self.r, "#000000"), w)


class C(Prim):
    """세운 원기둥·원뿔(위 반지름 r1)"""

    def __init__(self, cx, cy, r, z0, z1, color, r1=None, tex=()):
        super().__init__(color, tex)
        self.cx, self.cy, self.r0, self.r1, self.z0, self.z1 = cx, cy, r, r if r1 is None else r1, z0, z1

    def bounds(self):
        r = max(self.r0, self.r1)
        return self.cx - r, self.cy - r, self.z0, self.cx + r, self.cy + r, self.z1

    def hit(self, o):
        k = (self.r1 - self.r0) / (self.z1 - self.z0)
        dx, dy, dr = o[0] - self.cx, o[1] - self.cy, self.r0 + k * (o[2] - self.z0)
        a, b, c = 2 - k * k, dx + dy - k * dr, dx**2 + dy**2 - dr**2
        d = b * b - a * c
        t = np.where(d > 0, (-b + np.sqrt(np.maximum(d, 0))) / a, -np.inf)
        z = o[2] + np.where(d > 0, t, 0)
        t = np.where((z >= self.z0) & (z <= self.z1), t, -np.inf)
        top = self.z1 - o[2]
        cap = (dx + top) ** 2 + (dy + top) ** 2 <= self.r1**2
        tt = np.where(np.isfinite(t), t, 0)
        n = np.stack([dx + tt, dy + tt, np.full(t.shape, -k * max(self.r0, 0.1))])
        n = n / np.maximum(np.linalg.norm(n, axis=0), 1e-6)
        n = np.where(cap, np.array([0, 0, 1.0])[:, None, None], n)
        return np.where(cap, top, t), np.where(cap, 2, 3), n

    def mirror(self, w):
        return B._copy(self, C(w - self.cx, self.cy, self.r0, self.z0, self.z1, "#000000", self.r1), w)


def shade(col, s):
    """어두울수록 살짝 보랏빛, 밝을수록 살짝 노란빛"""
    s = np.asarray(s)[..., None]
    tint = np.where(s < 1, np.array([1.0, 0.985, 1.0]), np.array([1.0, 1.0, 0.985]))
    return np.clip(col * s * tint, 0, 255)


def render(prims, flip=False, shadow=True, line=True, soft=False):
    """입체 목록 → (그림, 왼쪽 위의 화면 좌표). flip = x·y를 바꿔(왼쪽 벽에 기대어) 본 그림."""
    bs = np.array([p.bounds() for p in prims], float)
    lo, hi = bs[:, :3].min(0), bs[:, 3:].max(0)
    if flip:
        lo, hi = lo[[1, 0, 2]], hi[[1, 0, 2]]
    X0, X1 = int(np.floor(lo[0] - hi[1])) - 3, int(np.ceil(hi[0] - lo[1])) + 3
    Y0, Y1 = int(np.floor((lo[0] + lo[1]) / 2 - hi[2])) - 3, int(np.ceil((hi[0] + hi[1]) / 2 - lo[2])) + 4
    u, v = np.meshgrid(np.arange(X0, X1) + 0.5, np.arange(Y0, Y1) + 0.5)
    uu = -u if flip else u
    o = (uu / 2, -uu / 2, -v)
    best = np.full(u.shape, -np.inf)
    pid, face = np.full(u.shape, -1), np.full(u.shape, -1)
    out = np.zeros((*u.shape, 3))
    sx, sy = (SHADE["y"], SHADE["x"]) if flip else (SHADE["x"], SHADE["y"])
    if soft:
        sx, sy = 1.0, 0.93  # 벽·바닥은 넓어서 덜 어둡게
    light = np.array([0.30, 0.52, 0.80]) if flip else np.array([0.52, 0.30, 0.80])
    for i, p in enumerate(prims):
        t, f, n = p.hit(o)
        win = t > best + 1e-6
        if not win.any():
            continue
        tt = np.where(np.isfinite(t), t, 0)
        x, y, z = (o[k] + tt for k in range(3))
        col = np.broadcast_to(p.color, out.shape).copy()
        for fn, c in p.tex:
            col = np.where(np.broadcast_to(fn(x, y, z, f), f.shape)[..., None], c, col)
        s = np.select([f == 0, f == 1, f == 2], [sx, sy, SHADE["z"]], 1.0)
        if n is not None:
            lum = np.tensordot(light, n, 1)
            s = np.where(f == 3, np.select([lum > 0.93, lum > 0.62, lum > 0.28], [1.1, 1.0, 0.89], 0.78), s)
        out = np.where(win[..., None], shade(col, s), out)
        best, pid, face = np.where(win, t, best), np.where(win, i, pid), np.where(win, f, face)

    solid = pid >= 0
    pad = lambda a, v: np.pad(a, 1, constant_values=v)  # noqa: E731
    near = lambda a, v: [pad(a, v)[1 + dy : a.shape[0] + 1 + dy, 1 + dx : a.shape[1] + 1 + dx] for dx, dy in ((0, 1), (1, 0), (-1, 0), (0, -1))]  # noqa: E731
    if line:
        down_pid, down_face = near(pid, -1)[0], near(face, -1)[0]
        edge = solid & (face == 2) & (down_pid == pid) & (down_face != 2)
        out = np.where(edge[..., None], np.clip(out * 1.07 + 6, 0, 255), out)
        behind = np.zeros(u.shape, bool)
        for nb, np_ in zip(near(np.where(solid, best, -1e9), -1e9), near(pid, -1), strict=True):
            behind |= solid & (nb > best + 3) & (np_ != pid) & (np_ >= 0)
        out = np.where(behind[..., None], shade(out, 0.84), out)
        rim = solid & ~np.logical_and.reduce(near(solid, False))
        out = np.where(rim[..., None], shade(out, 0.62), out)
    a = np.where(solid, 255, 0)
    if shadow:
        gx, gy = o[0] + v, o[1] + v
        sh = np.zeros(u.shape, bool)
        for b in bs:
            if b[2] < 4:
                g = 1.6
                rx, ry = (b[3] - b[0]) / 2 + g, (b[4] - b[1]) / 2 + g
                q = (np.abs(gx - (b[0] + b[3]) / 2) / rx) ** 4 + (np.abs(gy - (b[1] + b[4]) / 2) / ry) ** 4
                sh |= q <= 1
        sh &= ~solid
        a = np.where(sh, 46, a)
        out = np.where(sh[..., None], np.array([60, 38, 40.0]), out)
    im = Image.fromarray(np.dstack([out, a]).round().astype("uint8"), "RGBA")
    box = im.getbbox()
    return im.crop(box), (X0 + box[0], Y0 + box[1])


# ---------- 색 ----------
WOOD, WOOD2, WOOD3, CREAM = "#d6ac7c", "#b98a5c", "#8f6644", "#f6ead6"
WHITE, GREY, DARK, INK = "#fbf8f4", "#cfd4d6", "#4b4a57", "#3a3540"
MINT, MINT2, SKY, SKY2 = "#a9d9cb", "#6fb7a5", "#b5d6ea", "#79aecf"
ROSE, ROSE2, LEMON, GOLD = "#eab0ad", "#c9777c", "#f4dc97", "#dfae5a"
LILAC, LILAC2, LEAF, LEAF2, CLAY = "#cbbde4", "#9e8cc6", "#8fbd86", "#5f9468", "#cf8a68"

ITEMS: dict[str, dict] = {}


def item(id_, **kw):
    def deco(fn):
        ITEMS[id_] = {"prims": fn(), **kw}
        return fn
    return deco


def legs(x0, y0, x1, y1, z, c=WOOD3, r=1.2, inset=1.5):
    return [B(x - r, y - r, 0, x + r, y + r, z, c) for x in (x0 + inset, x1 - inset) for y in (y0 + inset, y1 - inset)]


def dots(face, pts, a=0, b=1, r=0.9):
    """면 위의 점무늬. a·b = 그 면에서 쓸 두 축 번호"""
    def fn(*p):
        m = np.zeros(p[0].shape, bool)
        for q, s in pts:
            m |= (np.abs(p[a] - q) < r) & (np.abs(p[b] - s) < r)
        return m & (p[3] == face)
    return fn


# ---------- 바닥 가구. top = 작은 것을 올릴 수 있는 자리 [x, y, w, h(칸), 높이(단위)] ----------
@item("bed", top=[0, 2, 4, 4, 17])
def _():
    return [
        B(0, 0, 0, 32, 3, 27, WOOD), B(2, 3, 14, 30, 3.8, 24, WOOD2), *legs(0, 3, 32, 48, 4), B(0.5, 3, 4, 31.5, 47, 10, WOOD),
        B(1.5, 3, 10, 30.5, 46, 14.5, WHITE), E(9.5, 9.5, 16, 6.6, 4.6, 3.2, WHITE), E(22.5, 9.5, 16, 6.6, 4.6, 3.2, WHITE),
        B(0.8, 16, 8, 31.2, 46.8, 16.6, MINT, [(lambda x, y, z, f: y < 21, "#e6f4ee"), (dots(2, [(6, 27), (14, 32), (22, 27), (27, 34), (8, 38), (18, 41), (26, 43)]), WHITE),
                                                (lambda x, y, z, f: (f != 2) & (z < 9.5), MINT2)]),
        B(0, 46.5, 0, 32, 48, 13, WOOD),
    ]


@item("desk", top=[0, 0, 2, 3, 22])
def _():
    return [
        B(0, 0, 19, 48, 23, 22, WOOD), *[B(x, y, 0, x + 2.5, y + 2.5, 19, WOOD2) for x in (1, 28) for y in (1, 19)],
        B(31, 1, 2, 47, 22, 19, WOOD2, [(lambda x, y, z, f: (f == 1) & ((np.abs(z - 10.5) < 0.6)), WOOD3), (lambda x, y, z, f: (f == 1) & (np.abs(x - 39) < 2) & ((np.abs(z - 15) < 0.8) | (np.abs(z - 6) < 0.8)), CREAM)]),
        B(21, 4, 22, 29, 9, 23, GREY), B(24, 6, 23, 26, 7.5, 27, GREY),
        B(15, 5, 26, 36, 8, 41, DARK, [(lambda x, y, z, f: (f == 1) & (x > 16.3) & (x < 34.7) & (z > 27.5) & (z < 39.6), SKY), (lambda x, y, z, f: (f == 1) & (x > 16.3) & (x < 34.7) & (z > 27.5) & (z < 31 + 2.5 * np.sin(x / 2.6)), MINT2), (lambda x, y, z, f: (f == 1) & ((x - 30) ** 2 + (z - 36.5) ** 2 < 4), LEMON)]),
        B(18, 13, 22, 33, 18, 23.2, WHITE, [(lambda x, y, z, f: (f == 2) & (np.floor(x) % 2 == 0) & (y > 14) & (y < 17), GREY)]),
        C(42, 7, 2.6, 22, 28, ROSE2), B(41, 6, 28, 42, 7, 33, GOLD), B(43, 7, 28, 44, 8, 32, LEAF2),
    ]


@item("chair")
def _():
    return [*legs(1, 1, 15, 15, 9), B(1, 1, 9, 15, 15, 11, WOOD), B(1.5, 3, 11, 14.5, 14.5, 13, LEMON), B(1, 0.5, 11, 3, 2.8, 26, WOOD2), B(13, 0.5, 11, 15, 2.8, 26, WOOD2), B(1, 0.5, 17, 15, 2.6, 26, WOOD)]


@item("table", top=[2, 0, 2, 3, 13])
def _():
    return [
        *legs(2, 2, 30, 22, 11), B(0.5, 0.5, 11, 31.5, 23.5, 13, WOOD),
        C(9, 7, 3, 13, 21, "#d9efe9", tex=[(lambda x, y, z, f: (z < 18.5) & (f == 3), MINT)]), C(10, 6, 0.8, 21, 25, ROSE2),
        C(7.5, 16.5, 5, 13, 14, WHITE), C(7.5, 16.5, 3.2, 14, 17, CLAY, 2.2), E(7.5, 16.5, 17.5, 2, 2, 1.6, ROSE2),
    ]


def disc(cx, cy, rx, ry, *rings):
    return [(lambda x, y, z, f, k=k: ((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2 < k * k, c) for k, c in rings]


@item("rug", flat=True)
def _():
    edge = [(lambda x, y, z, f: (x > 2) & (x < 46) & (y > 2) & (y < 38), "#e9f4ef"), (lambda x, y, z, f: (x > 4) & (x < 44) & (y > 4) & (y < 36), MINT),
            (lambda x, y, z, f: (x > 8) & (x < 40) & (y > 8) & (y < 32), "#e9f4ef"), (lambda x, y, z, f: (x > 10) & (x < 38) & (y > 10) & (y < 30), "#c4e6db")]
    return [B(1, 1, 0, 47, 39, 1, MINT2, edge)]


@item("rug_lemon", flat=True)
def _():
    spoke = lambda x, y, z, f: (np.abs(np.sin(4 * np.arctan2(y - 20, x - 20))) * np.hypot(x - 20, y - 20) < 2.6) & (np.hypot(x - 20, y - 20) < 16)  # noqa: E731
    return [C(20, 20, 19, 0, 1, GOLD, tex=[*disc(20, 20, 17.5, 17.5, (1, CREAM), (0.92, LEMON)), (spoke, CREAM)])]


def creature(cx, cy, deg=45):
    """앞을 deg 방향(45 = 화면 정면)으로 둔 좌표: (앞으로, 옆으로, 높이) → 타원체 중심"""
    a = np.radians(deg)
    return lambda fwd, side, z: (cx + fwd * np.cos(a) + side * np.sin(a), cy + fwd * np.sin(a) - side * np.cos(a), z)


def face_on(at, r, z, items):
    """반지름 r 머리(중심 높이 z) 겉면에 눈·코를 붙인다. items = (좌우 각도, 위아래 각도, 크기, 색)"""
    out = []
    for az, el, size, c in items:
        p, q = np.radians(az), np.radians(el)
        out.append(E(*at(r * np.cos(q) * np.cos(p), r * np.cos(q) * np.sin(p), z + r * np.sin(q)), size, size, size, c))
    return out


@item("teddy", small=True)
def _():
    f, m, at = "#cb9b6c", "#f0dcbd", creature(8, 8)
    ball = lambda p, r, c: E(*p, r, r, r, c)  # noqa: E731
    return [ball(at(0, 0, 4.8), 4.6, f), ball(at(1.9, 0, 4.6), 3.3, m), ball(at(3.6, -3.4, 2), 2, f), ball(at(3.6, 3.4, 2), 2, f), ball(at(1.5, -4.2, 6), 1.7, f), ball(at(1.5, 4.2, 6), 1.7, f),
            ball(at(0, 0, 12.6), 5, f), ball(at(-0.4, -4.2, 16.4), 1.9, f), ball(at(-0.4, 4.2, 16.4), 1.9, f), ball(at(3.6, 0, 11.2), 2, m), *face_on(at, 5, 12.6, [(-32, 9, 0.9, INK), (32, 9, 0.9, INK)]), ball(at(5.5, 0, 11.9), 0.8, INK)]


@item("plant", small=True)
def _():
    leaves = [(8, 8, 24, 3.4, 3.4, 6, LEAF), (4, 8, 20, 3.2, 2.6, 5, LEAF2), (12, 7, 20, 3.2, 2.6, 5.4, LEAF), (8, 4.4, 20, 2.8, 3, 5, LEAF2), (8, 12, 18, 3, 3, 4.6, LEAF), (4.6, 11.5, 16, 2.6, 2.4, 3.4, LEAF), (12, 11.5, 16, 2.6, 2.4, 3.4, LEAF2)]
    return [C(8, 8, 3.8, 0, 8, WHITE, 5), C(8, 8, 5.4, 8, 10, WHITE), C(8, 8, 4.4, 10, 10.4, WOOD3), C(8, 8, 1, 10, 18, LEAF2), *[E(*q) for q in leaves]]


@item("trophy", small=True)
def _():
    return [B(1.5, 1.5, 0, 6.5, 6.5, 4, WOOD3, [(lambda x, y, z, f: (f != 2) & (z > 1.4) & (z < 2.8), GOLD)]), C(4, 4, 1, 4, 8, GOLD), E(0.6, 4, 12, 1.6, 0.8, 2.2, GOLD), E(7.4, 4, 12, 1.6, 0.8, 2.2, GOLD), C(4, 4, 1.4, 8, 15, "#f0c974", 3.4), C(4, 4, 2.6, 15, 15.3, GOLD)]


@item("beanbag")
def _():
    return [E(12, 12, 6.5, 11, 11, 6.6, LILAC2), E(12, 10.5, 11, 8.6, 8, 7.4, LILAC), E(12, 9, 18, 2, 2, 1.8, LILAC2)]


@item("sofa")
def _():
    c, d = "#a9c6dc", "#c3d9e8"
    return [*legs(1, 2, 47, 23, 3), B(1, 1, 3, 47, 22, 9, c), B(1, 0.5, 9, 47, 6.5, 22, c), B(6.5, 6, 9, 23.8, 23, 12.6, d), B(24.2, 6, 9, 41.5, 23, 12.6, d), B(7, 5.5, 12.6, 23.8, 9.5, 21, d), B(24.2, 5.5, 12.6, 41, 9.5, 21, d),
            B(0.5, 1, 3, 6.5, 23.5, 16, c), B(41.5, 1, 3, 47.5, 23.5, 16, c), B(9, 9.5, 12.6, 17, 12, 20, LEMON, [(lambda x, y, z, f: (f == 1) & (np.abs(x - 13) < 1) & (np.abs(z - 16.4) < 2.4), GOLD)])]


@item("cat", small=True)
def _():
    c, w, at = "#edb98c", "#fdf3e6", creature(8, 8)
    ball = lambda p, r, c: E(*p, r, r, r, c)  # noqa: E731
    ears = [C(*at(0, k, 0)[:2], 2.3, 17, 22.4, c, 0.2) for k in (-3.6, 3.6)]
    return [E(*at(-0.5, 0, 5.4), 4.9, 4.9, 5.8, c), ball(at(2.2, 0, 5.2), 3.3, w), ball(at(3.8, -2.4, 1.5), 1.7, w), ball(at(3.8, 2.4, 1.5), 1.7, w), *[ball(at(-3 + k * 0.4, 4 + k * 0.7, 1.6 + k * k * 0.14), 1.5, CLAY if k > 4 else c) for k in range(7)],
            E(*at(0, 0, 14), 5.6, 5.6, 4.9, c), *ears, *face_on(at, 5.3, 14, [(0, 62, 1, CLAY), (-24, 58, 0.9, CLAY), (24, 58, 0.9, CLAY), (-34, 3, 1.05, INK), (34, 3, 1.05, INK), (-52, -14, 1, ROSE), (52, -14, 1, ROSE)]), ball(at(4.2, 0, 11.9), 1.7, w), ball(at(5.7, 0, 12.8), 0.7, ROSE2)]


@item("dog")
def _():
    c, b, w, at = "#faf0e0", "#c08f62", "#ffffff", creature(8, 8)
    ball = lambda p, r, c: E(*p, r, r, r, c)  # noqa: E731
    return [E(*at(-0.5, 0, 5.8), 5.1, 5.1, 6, c), ball(at(3.8, -2.6, 1.6), 1.8, w), ball(at(3.8, 2.6, 1.6), 1.8, w), ball(at(-4, 3, 6), 1.8, b), ball(at(-4.4, 4, 8), 1.5, b), C(*at(0, 0, 0)[:2], 4.9, 9.4, 11, SKY2), ball(at(5, 0, 9.4), 1.1, GOLD),
            E(*at(0, 0, 15.4), 5.7, 5.7, 5.1, c), E(*at(0.4, -5.2, 14.4), 1.9, 1.9, 4.3, b), E(*at(0.4, 5.2, 14.4), 1.9, 1.9, 4.3, b), *face_on(at, 5.4, 15.4, [(-32, 4, 1.05, INK), (32, 4, 1.05, INK)]), ball(at(4.3, 0, 13.2), 2.2, w), ball(at(6.2, 0, 14.2), 1.1, INK), ball(at(5.6, 0, 11.6), 0.9, ROSE2)]


@item("lamp")
def _():
    return [C(8, 8, 5, 0, 1.6, WOOD3), C(8, 8, 0.9, 1.6, 34, WOOD2), C(8, 8, 7, 32, 44, "#f6e3ae", 4.4, [(lambda x, y, z, f: (f == 3) & ((z < 33.4) | (z > 42.8)), GOLD)])]


@item("tv")
def _():
    scr = lambda x, z: (x > 7) & (x < 33) & (z > 13.8) & (z < 32.2)  # noqa: E731
    return [*legs(1, 1, 39, 15, 3), B(0.5, 0.5, 3, 39.5, 15.5, 11, WOOD, [(lambda x, y, z, f: (f == 1) & ((np.abs(x - 20) < 0.6) | (np.abs(z - 9.4) < 0.4)), WOOD2), (lambda x, y, z, f: (f == 1) & (np.abs(z - 7) < 0.7) & ((np.abs(x - 10) < 1.6) | (np.abs(x - 30) < 1.6)), WOOD3)]),
            B(15, 4, 11, 25, 10, 12, DARK), B(5.5, 5, 12, 34.5, 7.6, 33.6, DARK, [(lambda x, y, z, f: (f == 1) & scr(x, z), "#9fcbe2"), (lambda x, y, z, f: (f == 1) & scr(x, z) & (z < 24 - np.abs(x - 24) * 0.8), LEAF2), (lambda x, y, z, f: (f == 1) & scr(x, z) & (z < 18.5 + 1.5 * np.sin(x / 3)), LEAF), (lambda x, y, z, f: (f == 1) & ((x - 12) ** 2 + (z - 28) ** 2 < 6), LEMON)])]


@item("fridge", top=[0, 0, 3, 3, 46])
def _():
    return [B(1, 1, 0, 23, 22, 2, DARK), B(0.5, 0.5, 2, 23.5, 22, 46, "#bfe0d6"), B(1, 22, 3, 23, 23.4, 29, "#cdeae1"), B(1, 22, 30, 23, 23.4, 45, "#cdeae1"),
            B(19, 23.4, 17, 20.4, 24, 27, WHITE), B(19, 23.4, 32, 20.4, 24, 38, WHITE), B(6, 23.4, 35, 10, 23.7, 40, LEMON), B(8, 23.4, 20, 13, 23.7, 26, WHITE, [(lambda x, y, z, f: (np.abs(z - 23.5) < 0.6), ROSE2)])]


@item("bookshelf", top=[0, 0, 4, 2, 48])
def _():
    out = [B(0, 0, 0, 32, 2, 48, WOOD3), B(0, 0, 0, 1.8, 15, 48, WOOD), B(30.2, 0, 0, 32, 15, 48, WOOD)] + [B(0, 0, z, 32, 15, z + 2, WOOD) for z in (1, 16, 31, 46)]
    rows = [[ROSE2, GOLD, SKY2, WHITE, MINT2, LILAC2, CLAY, LEAF2], [MINT, LILAC, ROSE, SKY2, GOLD, WHITE], [SKY, ROSE2, LEAF, LEMON, LILAC2, CLAY, MINT2]]
    for r, cs in enumerate(rows):
        x = 2.4
        for k, c in enumerate(cs):
            w = 2.4 + (k * 7 + r) % 3 * 0.7
            out.append(B(x, 3, 3 + 15 * r, x + w, 12.5, 3 + 15 * r + 9 + (k * 5 + r) % 4, c, [(lambda x_, y, z, f, r=r: (f == 1) & (np.abs(z - (6 + 15 * r)) < 0.6), CREAM)]))
            x += w + 0.1
    out += [E(27, 8, 21.5, 2.6, 2.6, 3.2, WHITE), C(27, 8, 1.2, 24, 27, LEAF2, 2.4)]
    return out


@item("vending")
def _():
    out = [B(1, 1, 0, 23, 22, 2, DARK), B(0.5, 0.5, 2, 23.5, 22.5, 50, MINT2, [(lambda x, y, z, f: (f == 0) & (z > 40) & (z < 44), CREAM)]), B(2, 22.5, 19, 17, 22.8, 43, "#e9f4f7"), B(2, 22.5, 44.5, 22, 23.2, 48.8, CREAM, [(lambda x, y, z, f: (f == 1) & (np.floor(x / 2) % 2 == 0) & (np.abs(z - 46.6) < 1), ROSE2)])]
    cs = [MINT, LEMON, SKY2, ROSE, LILAC, CLAY, SKY, GOLD, LEAF]
    for r in range(3):
        out.append(B(2, 22.6, 19.6 + 8 * r, 17, 24, 20.4 + 8 * r, GREY))
        out += [B(3.2 + 3.5 * k, 22.8, 20.4 + 8 * r, 5.4 + 3.5 * k, 24, 25.4 + 8 * r, cs[(k + r * 3) % 9]) for k in range(4)]
    return out + [B(18.6, 22.5, 34, 22, 23, 40, DARK), B(19, 22.5, 28, 21.6, 23.2, 31, GOLD), B(4, 22.5, 6, 18, 23, 13, DARK)]


@item("aquarium")
def _():
    water = lambda x, y, z, f: (f != 2) & (z > 14) & (z < 25)  # noqa: E731
    fish = lambda x, z, c: [E(x, 14.4, z, 2.2, 0.7, 1.5, c), B(x + 1.8, 14.2, z - 1.2, x + 3.2, 14.9, z + 1.2, c)]  # noqa: E731
    weed = lambda x, y, z, f: (f != 2) & (z > 14) & (((np.abs(x - 20 - np.sin(z)) < 0.9) & (z < 22)) | ((np.abs(x - 4 - np.sin(z + 2)) < 0.9) & (z < 20)))  # noqa: E731
    return [*legs(0.5, 0.5, 23.5, 15.5, 2), B(0.5, 0.5, 2, 23.5, 15.5, 11, WOOD, [(lambda x, y, z, f: (f == 1) & (np.abs(x - 12) < 0.6), WOOD2)]),
            B(1.5, 1.5, 11, 22.5, 14.5, 27, "#dff0f6", [(water, "#a6d3e6"), (lambda x, y, z, f: (f != 2) & (z < 14), "#ecd9b2"), (weed, LEAF2), (lambda x, y, z, f: (f == 2) & (x > 2.6) & (x < 21.4) & (y > 2.6) & (y < 13.4), "#bfe2ef")]), *fish(8, 21, "#ee8f52"), *fish(14, 17, "#f0c060")]


@item("guitar")
def _():
    return [B(5, 3, 0, 11, 11, 2, WOOD3), E(8, 7, 7.5, 5.6, 2.2, 6, "#dd9a62"), E(8, 7, 15, 4.4, 2, 4.4, "#dd9a62"), B(7, 6.4, 17, 9, 9, 33, WOOD3), B(6.2, 6, 33, 9.8, 8.6, 39, DARK), E(8, 8.9, 13, 1.8, 0.6, 1.8, INK), B(6.4, 8.8, 5.6, 9.6, 9.6, 6.8, WOOD3)]


@item("tree")
def _():
    out = [C(16, 16, 6, 0, 7, ROSE2, 7), C(16, 16, 2.4, 7, 13, WOOD3)]
    for z0, z1, r in ((11, 29, 14.5), (23, 40, 11.5), (34, 51, 8)):
        out.append(C(16, 16, r, z0, z1, LEAF2 if r > 12 else "#6fa374", 1.2))
    balls = [(15, 14.2, 0.6, ROSE2), (15, 14.2, 1.5, GOLD), (17, 12.6, 1.05, SKY2), (19, 11.4, 0.1, LEMON), (26, 10, 0.75, ROSE), (28, 8.8, 1.4, LEMON), (30, 7.2, 0.2, ROSE2), (37, 6.8, 1.0, SKY), (41, 4.6, 0.5, GOLD), (42, 4.2, 1.45, ROSE2)]
    out += [E(16 + r * np.cos(a), 16 + r * np.sin(a), z, 1.4, 1.4, 1.4, c) for z, r, a, c in balls]
    return out + [E(16, 16, 53, 2.2, 2.2, 2.6, "#f3cd6b")]


# ---------- 벽 소품. x = 벽을 따라 왼→오, y = 벽에서 나온 두께, z = 아래가 0 ----------
def front(fn):
    return lambda x, y, z, f: (f == 1) & fn(x, z)


@item("window")
def _():
    g = lambda x, z: (x > 3) & (x < 29) & (z > 5) & (z < 29)  # noqa: E731
    return [B(1, 0, 3, 31, 1.6, 31, WHITE, [(front(g), "#b9dcef"), (front(lambda x, z: g(x, z) & (((x - 10) / 6) ** 2 + ((z - 14) / 3) ** 2 < 1)), WHITE), (front(lambda x, z: g(x, z) & (((x - 22) / 5) ** 2 + ((z - 23) / 2.4) ** 2 < 1)), WHITE),
                                             (front(lambda x, z: g(x, z) & (np.abs(x + z - 34) < 1.4)), "#d6ecf7"), (front(lambda x, z: (np.abs(x - 16) < 1) | (np.abs(z - 17) < 0.9)), WHITE)]), B(0, 0, 1, 32, 4, 3.4, CREAM)]


@item("window_l")
def _():
    g = lambda x, z: (x > 9) & (x < 39) & (z > 8) & (z < 42)  # noqa: E731
    cur = [(lambda x, y, z, f: (f == 1) & (np.floor(x / 1.5) % 2 == 0), ROSE)]
    return [B(7, 0, 6, 41, 1.6, 44, WHITE, [(front(g), "#bfe0f0"), (front(lambda x, z: g(x, z) & ((x - 32) ** 2 + (z - 34) ** 2 < 14)), LEMON), (front(lambda x, z: g(x, z) & (((x - 17) / 6) ** 2 + ((z - 33) / 2.6) ** 2 < 1)), WHITE), (front(lambda x, z: g(x, z) & (z < 20 + 4 * np.sin(x / 5))), LEAF),
                                             (front(lambda x, z: g(x, z) & (z < 14 + 3 * np.cos(x / 6))), LEAF2), (front(lambda x, z: np.abs(x - 24) < 0.9), WHITE)]), B(6, 0, 4, 42, 4, 6.4, CREAM),
            B(1, 0, 3, 10, 3, 45, "#f3cfcc", cur), B(38, 0, 3, 47, 3, 45, "#f3cfcc", cur), B(0, 0, 45, 48, 3.6, 47, WOOD2)]


@item("poster")
def _():
    glass = lambda x, z: (z > 7) & (z < 20) & (np.abs(x - 12) < 4 + (z - 7) * 0.13)  # noqa: E731
    return [B(1, 0, 1, 23, 1, 31, CREAM, [(front(lambda x, z: (x > 2.4) & (x < 21.6) & (z > 2.4) & (z < 29.6)), "#86bcd6"), (front(lambda x, z: (np.abs(x - 14.5 - (z - 20) * 0.35) < 0.9) & (z > 17) & (z < 26)), ROSE2), (front(glass), "#e8f6f1"), (front(lambda x, z: glass(x, z) & (z < 16.5)), MINT),
                                           (front(lambda x, z: ((np.abs(x - 10.5) < 0.8) & (np.abs(z - 11) < 0.8)) | ((np.abs(x - 13.5) < 0.8) & (np.abs(z - 14) < 0.8))), WHITE), (front(lambda x, z: (x > 4) & (x < 10) & (np.abs(z - 26) < 0.8)), WHITE)])]


@item("garland")
def _():
    out, sag = [], lambda x: 13 - 6 * (1 - ((x % 32 - 16) / 16) ** 2)
    out += [B(x, 0, sag(x + 1), x + 2, 0.8, sag(x + 1) + 1, DARK) for x in range(0, 64, 2)]
    return out + [E(x, 1.4, sag(x) - 2, 1.9, 1.4, 2.4, c) for x, c in zip(range(4, 64, 8), [LEMON, ROSE2, MINT, SKY2, LILAC, LEMON, ROSE2, MINT], strict=True)]


@item("neon")
def _():
    # '톡!' 획: 가로 x0~x1, 세로 z0~z1. 기울여도 깨지지 않게 두 픽셀 단위로 둔다
    tok = [(8, 30, 26, 28), (8, 10, 16, 28), (8, 28, 21, 23), (8, 30, 16, 18), (18, 20, 11, 16), (6, 32, 10, 12), (8, 30, 6, 8), (28, 30, 2, 8)]
    bang = [(40, 44, 13, 28), (40, 44, 5, 9)]
    lit = lambda rs: front(lambda x, z: np.logical_or.reduce([(x > a) & (x < b) & (z > c) & (z < d) for a, b, c, d in rs]))  # noqa: E731
    return [B(1, 0, 0.5, 51, 1.6, 31.5, "#474a70", [(lit(tok), "#cffbee"), (lit(bang), "#ffe9a0")])]


@item("clock")
def _():
    r = lambda x, z: np.hypot(x - 8, z - 8)  # noqa: E731
    return [E(8, 0, 8, 7, 2, 7, MINT2, [(lambda x, y, z, f: r(x, z) < 5.4, WHITE), (lambda x, y, z, f: (np.abs(x - 8) < 0.7) & (z > 7.6) & (z < 12.4), INK), (lambda x, y, z, f: (np.abs(z - 8) < 0.7) & (x > 7.6) & (x < 11.6), ROSE2)])]


@item("shelf")
def _():
    return [B(0.5, 0, 2, 39.5, 8, 4, WOOD), B(3, 1, 4, 5.4, 7, 14, ROSE2), B(5.5, 1, 4, 7.6, 7, 12, LEMON), B(7.7, 1, 4, 10.4, 7, 15, SKY2), B(10.5, 1, 4, 12.4, 7, 13, MINT), C(20, 4, 2.4, 4, 8, WHITE, 3), E(20, 4, 11, 3.4, 3, 3.4, LEAF), E(18, 4.6, 9.4, 1.8, 1.8, 2, LEAF2), C(32, 4, 2.8, 4, 9, WHITE), E(35, 4, 6.6, 1, 0.8, 1.6, WHITE)]


def frame(w, h, c):
    pic = lambda x, z: (x > 3) & (x < w - 3) & (z > 3) & (z < h - 3)  # noqa: E731
    return [B(0.8, 0, 0.8, w - 0.8, 1.6, h - 0.8, c, [(front(pic), CREAM), (front(lambda x, z: pic(x, z) & (z < 3 + (h - 6) * 0.62 - np.abs(x - w * 0.42) * 0.9)), MINT2), (front(lambda x, z: pic(x, z) & (np.hypot(x - w * 0.7, z - h * 0.7) < w * 0.08)), GOLD)])]


ITEMS["frame_s"] = {"prims": frame(24, 24, WOOD2), "photo": (3, 3, 21, 21)}
ITEMS["frame_l"] = {"prims": frame(40, 32, WHITE), "photo": (3, 3, 37, 29)}


# ---------- 벽지·바닥 ----------
def star(s, z, pts, r):
    m = np.zeros(np.broadcast(s, z).shape, bool)
    for a, b in pts:
        m |= (np.abs(s - a) + np.abs(z - b)) < r
    return m


def brick(s, z):
    row = np.floor(z / 6)
    return (z % 6 < 1) | ((s + (row % 2) * 7) % 14 < 1)


def pine(s, z):
    s1, z1 = (s + 12 * (np.floor(z / 26) % 2)) % 24 - 12, z % 26
    return (z1 > 6) & (z1 < 22) & (np.abs(s1) < (22 - z1) * 0.42)


def heart(s, z):
    a, b = (s + 9 * (np.floor(z / 14) % 2)) % 18 - 9, z % 14 - 7
    return (np.hypot(np.abs(a) - 1.4, b - 1) < 1.8) | ((np.abs(a) < 2.8 + b * 0.9) & (b < 1.2) & (b > -2.8))


def cloud(s, z, sx, sz):
    a, b = (s + sx / 2 * (np.floor(z / sz) % 2)) % sx - sx / 2, z % sz - sz / 2
    return (((a + 2) / 6) ** 2 + (b / 2.4) ** 2 < 1) | (np.hypot(a - 2, b - 1.4) < 3.6)


WALLS = {  # 바탕색, [(무늬(s, z), 색)]. s = 벽을 따라 왼→오
    "wp_mint": ("#e3f1ea", [(lambda s, z: s % 12 < 1.2, "#cfe5db")]),
    "wp_sky": ("#d5e6f1", [(lambda s, z: cloud(s, z, 36, 22), "#f4f8fa")]),
    "wp_lemon": ("#f6ebcb", [(lambda s, z: s % 16 < 8, "#f1dfae")]),
    "wp_stars": ("#4d5480", [(lambda s, z: star(s, z, [(8, 66), (30, 40), (52, 70), (74, 48), (88, 68), (16, 24), (62, 22)], 2.2), "#f4dc97"), (lambda s, z: star(s, z, [(20, 56), (42, 60), (64, 58), (84, 30), (40, 20), (6, 42), (54, 38)], 1.1), "#c9d3ee")]),
    "wp_pink": ("#f3dcd9", [(heart, "#e6bcba")]),
    "wp_brick": ("#d9a58a", [(brick, "#eacdb9")]),
    "wp_forest": ("#dfe9d8", [(pine, "#a9c7a0"), (lambda s, z: (np.abs((s + 12 * (np.floor(z / 26) % 2)) % 24 - 12) < 0.9) & (z % 26 > 3) & (z % 26 <= 6), "#b18c69")]),
}


def plank(x, y):
    row = np.floor(y / 6)
    return (y % 6 < 0.9) | ((x + row * 17) % 40 < 0.9)


FLOORS = {
    "fl_wood": ("#dcb98d", [(lambda x, y: np.floor(y / 6) % 3 == 1, "#d5b083"), (plank, "#c39b6d")]),
    "fl_tile": ("#eef3f5", [(lambda x, y: (np.floor(x / 12) + np.floor(y / 12)) % 2 == 0, "#cfe1ea"), (lambda x, y: (x % 12 < 0.8) | (y % 12 < 0.8), "#dde7eb")]),
    "fl_check": ("#f7ecdd", [(lambda x, y: (np.floor(x / 12) + np.floor(y / 12)) % 2 == 0, "#e4b0ab")]),
    "fl_cloud": ("#bcd9ea", [(lambda x, y: cloud(x + y, x - y + 200, 40, 24), "#f2f7fa")]),
    "fl_carpet": ("#c6b8dc", [(lambda x, y: (x < 4) | (y < 4) | (x > 92) | (y > 92), "#a793c8"), (lambda x, y: (x % 12 < 1.6) & (y % 12 < 1.6), "#ded4ee")]),
    "fl_grass": ("#a9cc93", [(lambda x, y: np.sin(x * 1.7) * np.sin(y * 1.3 + x * 0.6) > 0.86, "#86b178"), (lambda x, y: ((x * 7 + y * 3) % 61 < 1.6) & ((x * 2 + y * 9) % 53 < 3), "#fdf6e0")]),
}


def wall_art(base, pats):
    """두 벽. 왼쪽 벽은 s = N - y, 오른쪽 벽은 s = x"""
    R = [((lambda x, y, z, f, p=p: (f == 1) & p(x, z)), c) for p, c in pats]
    L = [((lambda x, y, z, f, p=p: (f == 0) & p(N - y, z)), c) for p, c in pats]
    cap = "#efe4d4"
    top = [(lambda x, y, z, f: (f == 2) | (z < 0), cap)]
    return [
        B(-4, -4, -6, N, 0, WALL_H, base, [*R, *top, (lambda x, y, z, f: f == 0, cap)]), B(-4, -4, -6, 0, N, WALL_H, base, [*L, *top, (lambda x, y, z, f: f == 1, cap)]),
        B(0, 0, 0, N, 1.2, 6, "#f3e8d8"), B(0, 0, 0, 1.2, N, 6, "#f3e8d8"),
    ]


def floor_art(base, pats):
    return [B(0, 0, -6, N, N, 0, base, [((lambda x, y, z, f, p=p: (f == 2) & p(x, y)), c) for p, c in pats] + [(lambda x, y, z, f: f != 2, "#cfae87")])]


# ---------- 저장 ----------
def build():
    """id → {변형: (그림, 화면 좌표)}"""
    art = {}
    for id_, d in CATALOG.items():
        if d.kind == "wallpaper":
            art[id_] = {"r": render(wall_art(*WALLS[id_]), shadow=False, soft=True)}
        elif d.kind == "floor":
            art[id_] = {"r": render(floor_art(*FLOORS[id_]), shadow=False, soft=True)}
        else:
            it = ITEMS[id_]
            wall = d.kind != "furniture"
            for p in it["prims"]:
                b = p.bounds()
                assert b[0] >= -1.5 and b[3] <= d.w * U + 1.5, f"{id_} 너비 {b}"
                assert b[5] <= d.h * U if wall else (b[1] >= -1.5 and b[4] <= d.h * U + 1.5), f"{id_} 깊이·높이 {b}"
            left = [p.mirror(d.w * U) for p in it["prims"]] if wall else it["prims"]
            on = not wall and not it.get("flat")
            art[id_] = {"r": render(it["prims"], False, on), "l": render(left, True, on)}
    return art


def pack(art, width=640):
    todo = sorted(((im, k, v) for k, vs in art.items() for v, (im, _) in vs.items()), key=lambda t: -t[0].height)
    x = y = rowh = 0
    spots = {}
    for im, k, v in todo:
        if x + im.width > width:
            x, y, rowh = 0, y + rowh + 1, 0
        spots[k, v] = (x, y)
        x += im.width + 1
        rowh = max(rowh, im.height)
    sheet = Image.new("RGBA", (width, y + rowh))
    for im, k, v in todo:
        sheet.paste(im, spots[k, v])
    return sheet, spots


def main():
    art = build()
    sheet, spots = pack(art)
    sheet.save(OUT / "room-atlas.png", optimize=True)
    s = "// scripts/room-iso.py 가 만든 파일. 직접 고치지 말 것.\n"
    s += f"export const ATLAS = {{ w: {sheet.width}, h: {sheet.height} }};\n"
    s += f"export const UNIT = {U};\nexport const WALL_TOP = {WALL_TOP};\nexport const WALL_H = {WALL_H};\n"
    s += "/** [아틀라스 x, y, 너비, 높이, 기준점에서의 dx, dy] */\nexport type Cut = [number, number, number, number, number, number];\n"
    s += "export type Sprite = {\n  w: number; h: number; tall: number;\n  /** r = 오른쪽 벽 쪽, l = 왼쪽 벽 쪽으로 놓은 그림 */\n  r: Cut; l?: Cut;\n  wall?: boolean; flat?: boolean; small?: boolean;\n"
    s += "  /** 작은 것을 올릴 수 있는 자리: x, y, w, h(칸), 높이(단위) */\n  top?: [number, number, number, number, number];\n  /** 액자 사진 자리: x0, z0, x1, z1(단위) */\n  photo?: [number, number, number, number];\n};\n"
    s += "export const SPRITES: Record<string, Sprite> = {\n"
    for id_, d in CATALOG.items():
        it = ITEMS.get(id_, {})
        cuts = "".join(f" {v}: [{', '.join(map(str, (*spots[id_, v], *im.size, *at)))}]," for v, (im, at) in art[id_].items())
        extra = " wall: true," if d.kind in ("wall", "frame") else ""
        extra += "".join(f" {k}: true," for k in ("flat", "small") if it.get(k)) + "".join(f" {k}: {list(it[k])}," for k in ("top", "photo") if it.get(k))
        tall = max((p.bounds()[5] for p in it["prims"]), default=0) if it else 0
        s += f"  {id_}: {{ w: {d.w}, h: {d.h}, tall: {round(tall)},{cuts}{extra} }},\n"
    (OUT / "sprites.gen.ts").write_text(s + "};\n", encoding="utf-8")
    print("아틀라스", sheet.size, (OUT / "room-atlas.png").stat().st_size // 1024, "KB")
    if len(sys.argv) > 1:
        preview(art, sys.argv[1])


def compose(art, layout):
    im = Image.new("RGBA", (N * 2 + 16, N + WALL_H + 24), "#f4f7f8")
    ox, oy = N + 8, WALL_H + 10
    def put(cut, X, Y):
        g, (dx, dy) = cut
        im.alpha_composite(g, (int(ox + X + dx), int(oy + Y + dy)))
    put(art[layout["floor"]]["r"], 0, 0)
    put(art[layout["wallpaper"]]["r"], 0, 0)
    def key(p):
        d = CATALOG[p["id"]]
        w, h = (d.h, d.w) if p["flip"] else (d.w, d.h)
        return (0,) if d.kind != "furniture" else (1,) if d.flat else (2, p["x"] + p["y"] + (w + h) / 2)
    for p in sorted(layout["items"], key=key):
        d = CATALOG[p["id"]]
        if d.kind == "furniture":
            x, y, z = p["x"] * U, p["y"] * U, p.get("z", 0)
        else:
            z = WALL_TOP - (p["y"] + d.h) * U
            x, y = (0, N - (p["x"] + d.w) * U) if p["flip"] else (p["x"] * U, 0)
        put(art[p["id"]]["l" if p["flip"] else "r"], x - y, (x + y) // 2 - z)
    return im


def preview(art, path):
    room = compose(art, DEFAULT_LAYOUT)
    room = room.resize((room.width * 4, room.height * 4), 0)
    cells = [im for k, vs in art.items() if CATALOG[k].kind not in ("wallpaper", "floor") for _, (im, _) in vs.items()]
    sheet = Image.new("RGBA", (room.width, room.height + 900), "#f4f7f8")
    sheet.alpha_composite(room, (0, 0))
    x, y, rowh = 6, room.height + 6, 0
    for c in cells:
        c = c.resize((c.width * 2, c.height * 2), 0)
        if x + c.width > sheet.width:
            x, y, rowh = 6, y + rowh + 6, 0
        sheet.alpha_composite(c, (x, y))
        x += c.width + 8
        rowh = max(rowh, c.height)
    sheet.save(path)


if __name__ == "__main__":
    main()
