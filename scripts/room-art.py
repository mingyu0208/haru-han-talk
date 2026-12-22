"""방 아이템·캐릭터 픽셀 그림을 그려 frontend/src/room/*.gen.ts 로 저장한다. 외부 그림 없이 전부 여기서 그린다.

사용:  cd backend && uv run python ../scripts/room-art.py [미리보기.png]
한 칸 = 16×16 그림 픽셀. 글자 하나 = 색 하나, '.' = 투명.
아이템 크기는 backend/app/room/catalog.py 와 같아야 한다(geometry.test.ts·test_room_catalog.py가 검사).
"""

import sys
from pathlib import Path

from PIL import Image, ImageDraw

T = 16
OUT = Path(__file__).resolve().parent.parent / "frontend/src/room"
# 차분한 색. 윤곽선은 검정 대신 닿은 면과 같은 계열의 진한 색(EDGE). K=눈, Z=볼, f·a=벽지·바닥의 옅은 무늬
COLORS = {
    "k": "#46525f", "q": "rgba(60,40,30,.13)", "w": "#ffffff", "n": "#e3e9ec", "N": "#b9c6cd", "d": "#75858f",
    "l": "#eaf6f2", "m": "#a8dccf", "M": "#70c2af", "e": "#3f9583",
    "L": "#eaf4fb", "s": "#b9dcf0", "S": "#7db8dc", "u": "#4f8dbb",
    "c": "#fdf5e6", "h": "#f0dfc3", "b": "#d9b487", "B": "#b58a62", "D": "#876249",
    "y": "#fae3a0", "Y": "#eabf69", "r": "#f3aeb0", "R": "#de7d8a", "p": "#fadfe1",
    "v": "#d5cbee", "V": "#a594d3", "g": "#b0d79f", "G": "#79b47c", "J": "#4b8560",
    "o": "#f5c3a0", "O": "#e39a6f", "i": "#3c4a72", "I": "#52669a", "t": "#f4eadc", "x": "#465260",
    "A": "#93a4af", "E": "#3b8b7b", "U": "#4a7fa6", "H": "#a47c57", "F": "#6b4a38", "P": "#b9606f",
    "C": "#7867ad", "j": "#3f7254", "z": "#2f3a55", "K": "#3d3338", "Z": "rgba(240,110,110,.34)",
    "f": "#d8ece6", "a": "#e2cba6",
}
EDGE = {c: e for cs, e in (("wnNL", "A"), ("lmMe", "E"), ("sSu", "U"), ("chbtyYoO", "H"), ("BD", "F"), ("rRp", "P"),
                           ("vV", "C"), ("gGJ", "j"), ("iIdxk", "z"), ("123", "4")) for c in cs}
# 캐릭터 색은 역할로 그리고 화면에서 고른 색으로 바꾼다: 1=밝은 면, 2=기본, 3=그늘, 4=윤곽
KEYS = list(COLORS) + ["1", "2", "3", "4"]


class Art:
    def __init__(self, w: int, h: int):
        self.w, self.h = w, h
        self.im = Image.new("L", (w, h), 0)
        self.d = ImageDraw.Draw(self.im)

    @staticmethod
    def c(ch: str) -> int:
        return 0 if ch == "." else KEYS.index(ch) + 1

    def r(self, x0, y0, x1, y1, ch):  # 끝 픽셀 포함
        self.d.rectangle((x0, y0, x1, y1), fill=self.c(ch)); return self

    def rr(self, x0, y0, x1, y1, rad, ch):
        self.d.rounded_rectangle((x0, y0, x1, y1), rad, fill=self.c(ch)); return self

    def e(self, x0, y0, x1, y1, ch):
        self.d.ellipse((x0, y0, x1, y1), fill=self.c(ch)); return self

    def p(self, pts, ch):
        self.d.polygon(pts, fill=self.c(ch)); return self

    def l(self, pts, ch, width=1):
        self.d.line(pts, fill=self.c(ch), width=width); return self

    def dot(self, ch, *pts):
        for x, y in pts:
            if 0 <= x < self.w and 0 <= y < self.h:
                self.im.putpixel((x, y), self.c(ch))
        return self

    def outline(self):
        """그려진 모양 바깥 한 픽셀을, 닿은 면보다 진한 같은 계열 색으로."""
        src = self.im.copy()
        for y in range(self.h):
            for x in range(self.w):
                if src.getpixel((x, y)):
                    continue
                near = [src.getpixel((x + a, y + b)) for a, b in ((0, 1), (0, -1), (1, 0), (-1, 0))
                        if 0 <= x + a < self.w and 0 <= y + b < self.h]
                near = [KEYS[v - 1] for v in near if v]
                if near:
                    self.im.putpixel((x, y), self.c(EDGE.get(near[0], near[0])))
        return self

    def shadow(self, x0, y0, x1, y1):
        """이미 그린 것 뒤에 바닥 그림자."""
        s = Image.new("L", self.im.size, 0)
        ImageDraw.Draw(s).ellipse((x0, y0, x1, y1), fill=self.c("q"))
        s.paste(self.im, (0, 0), self.im.point(lambda v: 255 if v else 0))
        self.im = s
        self.d = ImageDraw.Draw(self.im)
        return self

    def rows(self):
        px = self.im.load()
        return ["".join("." if px[x, y] == 0 else KEYS[px[x, y] - 1] for x in range(self.w)) for y in range(self.h)]


ITEMS: dict[str, dict] = {}


def item(id_, w, h, photo=None, flat=False):
    def deco(fn):
        a = Art(w * T, h * T)
        fn(a)
        ITEMS[id_] = {"rows": a.rows(), "photo": photo, "flat": flat}
        return fn
    return deco


# ---------- 벽지·바닥 (무늬 한 장을 반복) ----------
@item("wp_mint", 1, 1)
def _(a): a.r(0, 0, 15, 15, "l").r(0, 0, 0, 15, "f").r(7, 0, 7, 15, "f").dot("f", (11, 3), (12, 4), (11, 5), (10, 4), (11, 11))
@item("wp_sky", 2, 1)
def _(a): a.r(0, 0, 31, 15, "L").r(4, 6, 13, 8, "w").e(5, 3, 11, 8, "w").r(20, 12, 27, 13, "w").e(21, 10, 25, 13, "w")
@item("wp_lemon", 1, 1)
def _(a): a.r(0, 0, 15, 15, "c").r(0, 0, 3, 15, "y").r(8, 0, 11, 15, "y").r(3, 0, 3, 15, "h").r(11, 0, 11, 15, "h")
@item("wp_pink", 1, 1)
def _(a): a.r(0, 0, 15, 15, "p").dot("r", (3, 3), (5, 3), (2, 4), (3, 4), (4, 4), (5, 4), (6, 4), (3, 5), (4, 5), (5, 5), (4, 6), (11, 11), (13, 11), (10, 12), (11, 12), (12, 12), (13, 12), (14, 12), (11, 13), (12, 13), (13, 13), (12, 14))
@item("wp_brick", 1, 1)
def _(a):
    a.r(0, 0, 15, 15, "h")
    for y, off in ((0, 0), (4, 8), (8, 0), (12, 8)):
        a.r(0, y, 15, y + 2, "o").r(off, y, off, y + 2, "h").r(0, y, 15, y, "o")
        a.r((off + 1) % 16, y + 2, (off + 1) % 16 + 5, y + 2, "O")
@item("wp_stars", 2, 2)
def _(a):
    a.r(0, 0, 31, 31, "i").dot("y", (6, 5), (5, 6), (6, 6), (7, 6), (6, 7), (22, 20), (21, 21), (22, 21), (23, 21), (22, 22)).dot("s", (14, 13), (28, 4), (3, 25), (17, 29)).dot("w", (25, 10), (10, 20))
@item("wp_forest", 2, 2)
def _(a):
    a.r(0, 0, 31, 31, "l")
    for x, y, c in ((0, 4, "g"), (16, 12, "m")):
        a.p([(x + 8, y), (x + 14, y + 10), (x + 2, y + 10)], c).p([(x + 8, y + 5), (x + 15, y + 16), (x + 1, y + 16)], c).r(x + 7, y + 17, x + 8, y + 19, "b")
@item("fl_wood", 2, 1)
def _(a):
    a.r(0, 0, 31, 15, "h").r(0, 0, 31, 0, "a").r(0, 8, 31, 8, "a").r(10, 1, 10, 7, "a").r(26, 9, 26, 15, "a")
    a.r(14, 3, 20, 3, "t").r(2, 5, 6, 5, "t").r(4, 11, 12, 11, "t").r(16, 13, 22, 13, "t")
@item("fl_tile", 2, 2)
def _(a): a.r(0, 0, 31, 31, "w").r(0, 0, 15, 15, "L").r(16, 16, 31, 31, "L").r(1, 1, 6, 1, "w").r(17, 17, 22, 17, "w")
@item("fl_carpet", 1, 1)
def _(a): a.r(0, 0, 15, 15, "v").dot("V", (2, 3), (9, 1), (13, 6), (5, 9), (11, 12), (1, 14)).dot("L", (6, 4), (14, 10), (3, 11), (10, 7))
@item("fl_check", 2, 2)
def _(a): a.r(0, 0, 31, 31, "c").r(0, 0, 15, 15, "r").r(16, 16, 31, 31, "r").r(0, 15, 15, 15, "p").r(16, 31, 31, 31, "p")
@item("fl_grass", 2, 2)
def _(a):
    a.r(0, 0, 31, 31, "g")
    for x, y in ((3, 5), (12, 14), (22, 3), (27, 19), (7, 25), (18, 28)):
        a.dot("G", (x, y), (x + 1, y - 1), (x + 2, y), (x - 1, y - 1))
    a.dot("w", (16, 8), (18, 8), (17, 7), (17, 9), (5, 17), (7, 17), (6, 16), (6, 18)).dot("Y", (17, 8), (6, 17))
@item("fl_cloud", 2, 2)
def _(a): a.r(0, 0, 31, 31, "s").e(2, 6, 14, 14, "w").e(8, 3, 20, 14, "w").r(4, 11, 20, 14, "L").e(18, 22, 28, 29, "w").e(23, 20, 33, 29, "w").r(20, 27, 31, 29, "L")


# ---------- 가구 ----------
def legs(a, xs, y0, y1, ch="B"):
    for x in xs:
        a.r(x, y0, x + 2, y1, ch)


@item("bed", 4, 3)
def _(a):
    a.rr(2, 6, 9, 43, 3, "b").r(3, 8, 5, 41, "h")                       # 머리판
    a.r(8, 20, 61, 40, "b").r(8, 37, 61, 40, "B").rr(57, 16, 61, 42, 2, "b").r(58, 18, 58, 40, "h")
    a.rr(9, 13, 59, 30, 3, "w").r(9, 29, 59, 33, "n")                   # 매트리스
    a.rr(11, 14, 23, 25, 4, "L").rr(12, 14, 22, 20, 3, "w")             # 베개
    a.rr(27, 12, 59, 31, 3, "m").r(27, 30, 59, 36, "M").r(27, 12, 31, 32, "l").r(27, 33, 31, 36, "m")
    for x, y in ((38, 17), (47, 22), (54, 16), (40, 27), (52, 28)):
        a.e(x, y, x + 2, y + 2, "l")
    a.outline().shadow(3, 38, 62, 47)
@item("sofa", 4, 2)
def _(a):
    a.rr(4, 3, 59, 20, 5, "s").rr(5, 4, 58, 9, 4, "L").r(31, 6, 32, 19, "S")
    a.rr(6, 14, 57, 23, 3, "L").r(6, 20, 57, 23, "s").r(31, 14, 32, 23, "S")
    a.r(5, 23, 58, 26, "S").rr(1, 10, 9, 27, 4, "s").rr(54, 10, 62, 27, 4, "s").rr(2, 11, 8, 15, 3, "L").rr(55, 11, 61, 15, 3, "L")
    a.rr(12, 9, 21, 17, 2, "y").r(13, 17, 20, 17, "Y").r(14, 12, 15, 13, "c").r(18, 12, 19, 13, "c")
    legs(a, (4, 57), 28, 29); a.outline().shadow(1, 26, 62, 31)
@item("beanbag", 2, 2)
def _(a): a.e(3, 12, 28, 29, "V").e(5, 5, 25, 26, "v").e(8, 7, 17, 14, "L").e(8, 9, 20, 19, "v").l([(12, 6), (15, 3), (18, 6)], "V", 2).outline().shadow(2, 25, 30, 31)
@item("chair", 2, 2)
def _(a):
    a.rr(7, 2, 23, 14, 4, "o").rr(8, 3, 22, 7, 3, "y").r(9, 14, 11, 18, "B").r(19, 14, 21, 18, "B")
    a.rr(5, 17, 25, 22, 2, "y").r(5, 21, 25, 23, "o"); legs(a, (6, 22), 24, 29); a.outline().shadow(4, 26, 27, 31)
@item("desk", 3, 3)
def _(a):
    a.rr(9, 4, 30, 19, 2, "x").r(11, 6, 28, 16, "s").r(11, 6, 28, 8, "L").e(17, 9, 23, 15, "m").r(18, 20, 21, 22, "N").r(14, 22, 25, 23, "N")
    a.rr(35, 14, 41, 23, 1, "R").r(37, 10, 37, 14, "Y").r(39, 11, 39, 14, "G")
    a.r(1, 23, 46, 27, "h").r(1, 27, 46, 29, "b").r(3, 30, 6, 44, "B").r(29, 30, 44, 44, "b").r(30, 31, 43, 36, "h").r(30, 38, 43, 43, "h").r(35, 33, 38, 34, "B").r(35, 40, 38, 41, "B")
    a.outline().shadow(1, 41, 46, 47)
@item("table", 3, 2)
def _(a):
    a.rr(18, 2, 24, 12, 1, "L").r(18, 6, 24, 12, "m").dot("w", (20, 8), (22, 10), (20, 5)).l([(22, 1), (21, 6)], "R")
    a.e(28, 8, 38, 13, "w").e(30, 6, 36, 11, "o").dot("y", (32, 7), (34, 8))
    a.e(3, 9, 44, 20, "c").e(3, 13, 44, 23, "h"); a.e(3, 9, 44, 20, "c")
    a.rr(18, 2, 24, 13, 1, "L").r(18, 6, 24, 13, "m").dot("w", (20, 8), (22, 10), (20, 5)).l([(23, 0), (21, 6)], "R")
    a.e(28, 10, 39, 15, "w").e(30, 7, 37, 13, "o").dot("y", (32, 8), (35, 9)); legs(a, (10, 35), 23, 29); a.outline().shadow(4, 25, 43, 31)
@item("rug", 4, 2, flat=True)
def _(a): a.e(1, 2, 62, 29, "M").e(3, 4, 60, 27, "l").e(8, 7, 55, 24, "m").e(12, 9, 51, 22, "w").e(18, 12, 45, 19, "l")
@item("rug_lemon", 3, 2, flat=True)
def _(a):
    a.e(3, 2, 44, 29, "Y").e(5, 4, 42, 27, "c").e(7, 5, 40, 26, "y")
    for x, y in ((23, 5), (23, 26), (7, 15), (40, 15), (12, 8), (35, 8), (12, 23), (35, 23)): a.l([(23, 15), (x, y)], "c")
    a.e(21, 13, 25, 17, "c")
@item("plant", 1, 2)
def _(a):
    a.e(1, 2, 8, 12, "G").e(7, 1, 14, 11, "g").e(0, 9, 7, 18, "g").e(8, 9, 15, 19, "G").e(4, 6, 11, 18, "g").l([(7, 8), (7, 20)], "J")
    a.p([(3, 20), (12, 20), (11, 29), (4, 29)], "w").r(2, 19, 13, 21, "n").r(9, 22, 10, 28, "n").im.putpixel((0, 0), 0); a.outline().shadow(1, 27, 14, 31)
@item("lamp", 1, 3)
def _(a): a.p([(4, 2), (11, 2), (14, 14), (1, 14)], "y").p([(5, 3), (7, 3), (5, 13), (3, 13)], "c").r(1, 13, 14, 14, "Y").r(7, 15, 8, 43, "B").rr(3, 43, 12, 45, 1, "b").outline().shadow(1, 42, 14, 47)
@item("tv", 3, 2)
def _(a):
    a.rr(6, 1, 41, 19, 2, "x").r(8, 3, 39, 17, "S").r(8, 12, 39, 17, "g").e(28, 4, 33, 9, "y").e(11, 5, 20, 9, "w").p([(14, 17), (22, 9), (30, 17)], "G")
    a.r(2, 21, 45, 28, "b").r(2, 21, 45, 22, "h").r(4, 24, 21, 27, "h").r(26, 24, 43, 27, "h").r(11, 25, 14, 25, "B").r(33, 25, 36, 25, "B").outline().shadow(1, 26, 46, 31)
@item("fridge", 2, 3)
def _(a):
    a.rr(3, 2, 28, 44, 3, "m").rr(4, 3, 9, 43, 2, "l").r(3, 17, 28, 18, "e").r(23, 21, 24, 29, "w").r(23, 9, 24, 14, "w")
    a.r(12, 23, 17, 28, "c").dot("R", (14, 23)).e(13, 7, 17, 11, "y").r(5, 44, 26, 44, "e").outline().shadow(2, 41, 29, 47)
@item("bookshelf", 2, 3)
def _(a):
    a.r(2, 2, 29, 44, "b").r(2, 2, 29, 3, "h").r(4, 5, 27, 42, "D")
    for y, cs in ((5, "RySmVYr"), (18, "mVoLRgS"), (31, "yrSGvO")):
        x = 5
        for n, c in enumerate(cs):
            a.r(x, y + 1 + (n % 3), x + 2, y + 9, c); x += 3
        a.r(4, y + 10, 27, y + 12, "b")
    a.outline().shadow(1, 41, 30, 47)
@item("vending", 2, 3)
def _(a):
    a.rr(2, 1, 29, 44, 2, "M").r(2, 1, 5, 44, "m").r(5, 4, 20, 31, "L").r(5, 3, 20, 3, "e")
    for y in (6, 14, 22):
        for n, x in enumerate((6, 10, 14, 18)):
            a.r(x, y, x + 1, y + 5, "mySr"[(n + y) % 4]).dot("w", (x, y + 1))
        a.r(5, y + 6, 20, y + 6, "N")
    a.r(23, 5, 27, 12, "x").r(24, 7, 26, 8, "y").r(23, 15, 27, 19, "w").r(5, 35, 20, 40, "x").r(8, 37, 17, 39, "d").e(23, 24, 27, 28, "y").outline().shadow(1, 41, 30, 47)
@item("aquarium", 2, 2)
def _(a):
    a.rr(2, 4, 29, 20, 2, "s").r(2, 4, 29, 6, "L").r(3, 17, 28, 20, "h").l([(7, 17), (6, 13), (8, 10)], "G", 2).l([(24, 17), (25, 12)], "J", 2)
    a.e(11, 9, 17, 13, "O").p([(17, 11), (20, 9), (20, 13)], "o").dot("k", (12, 10)).e(17, 13, 21, 16, "y").dot("w", (10, 7), (9, 6)); a.r(3, 22, 28, 29, "b").r(3, 22, 28, 23, "h").outline().shadow(1, 27, 30, 31)
@item("tree", 2, 3)
def _(a):
    a.p([(15, 3), (24, 16), (7, 16)], "G").p([(15, 10), (27, 27), (4, 27)], "G").p([(15, 18), (29, 38), (2, 38)], "G")
    a.p([(15, 3), (15, 38), (2, 38), (8, 27), (5, 27), (9, 16), (7, 16)], "g")
    a.dot("Y", (15, 0), (14, 1), (15, 1), (16, 1), (15, 2)); 
    for x, y, c in ((12, 13, "R"), (19, 15, "y"), (9, 24, "S"), (20, 25, "R"), (14, 21, "w"), (7, 34, "y"), (15, 32, "R"), (24, 34, "S")): a.e(x, y, x + 2, y + 2, c)
    a.r(13, 39, 18, 41, "B").p([(9, 40), (22, 40), (20, 45), (11, 45)], "R").outline().shadow(3, 41, 28, 47)
@item("guitar", 1, 3)
def _(a): a.r(7, 4, 8, 24, "B").rr(5, 1, 10, 6, 1, "D").e(3, 20, 12, 31, "O").e(1, 27, 14, 43, "O").e(3, 22, 8, 30, "o").e(3, 29, 9, 40, "o").e(5, 27, 10, 32, "x").r(5, 36, 10, 37, "D").l([(7, 6), (7, 36)], "c").outline().shadow(1, 41, 14, 47)
@item("cat", 2, 2)
def _(a):
    a.l([(25, 26), (28, 20), (26, 15)], "o", 3).e(8, 14, 24, 29, "o").e(12, 19, 20, 29, "c").p([(7, 9), (8, 2), (13, 6)], "o").p([(23, 9), (22, 2), (17, 6)], "o").e(6, 4, 24, 18, "o")
    a.dot("p", (9, 6), (21, 6)).e(11, 11, 19, 17, "c").r(10, 10, 11, 12, "k").r(19, 10, 20, 12, "k").dot("R", (15, 12), (14, 15), (16, 15)).dot("O", (14, 5), (15, 5), (16, 5), (15, 6)).r(10, 27, 13, 29, "c").r(18, 27, 21, 29, "c").outline().shadow(5, 26, 27, 31)
@item("dog", 2, 2)
def _(a):
    a.l([(24, 22), (27, 17)], "c", 3).e(8, 14, 24, 29, "c").e(6, 3, 24, 18, "c").e(3, 4, 9, 16, "b").e(21, 4, 27, 16, "b").e(10, 9, 20, 17, "w")
    a.r(10, 9, 11, 11, "k").r(19, 9, 20, 11, "k").e(13, 10, 17, 13, "k").r(14, 15, 16, 17, "R").r(9, 18, 22, 19, "S").e(14, 19, 17, 22, "y").r(10, 27, 13, 29, "w").r(18, 27, 21, 29, "w").outline().shadow(5, 26, 27, 31)
@item("teddy", 1, 1)
def _(a): a.e(2, 1, 5, 4, "b").e(10, 1, 13, 4, "b").e(2, 7, 13, 14, "b").e(3, 1, 12, 9, "b").e(6, 5, 9, 8, "c").e(5, 9, 10, 13, "h").dot("k", (5, 4), (10, 4), (7, 6), (8, 6)).outline()
@item("trophy", 1, 2)
def _(a):
    a.e(0, 7, 15, 16, "Y").e(3, 9, 12, 14, ".").p([(3, 4), (12, 4), (11, 15), (8, 19), (7, 19), (4, 15)], "y").r(3, 4, 12, 5, "c").r(10, 6, 11, 14, "Y").r(7, 19, 8, 23, "Y").r(4, 23, 11, 25, "Y").r(3, 26, 12, 29, "D")
    a.dot("w", (6, 8), (6, 9), (6, 10)).outline().shadow(1, 27, 14, 31)


# ---------- 벽 소품·액자 ----------
@item("window", 2, 2)
def _(a): a.r(1, 1, 30, 27, "w").r(4, 4, 27, 24, "s").e(6, 12, 15, 18, "w").e(11, 9, 20, 18, "w").r(8, 16, 20, 18, "L").r(15, 4, 16, 24, "w").r(4, 13, 27, 14, "w").r(0, 27, 31, 30, "n").outline()
@item("window_l", 4, 3)
def _(a):
    a.r(8, 5, 55, 41, "w").r(11, 8, 52, 38, "s").r(11, 27, 52, 38, "m").e(8, 24, 32, 44, "g").e(28, 27, 58, 46, "G").r(8, 39, 55, 41, "w").r(8, 42, 55, 46, ".")
    a.e(38, 11, 45, 18, "y").e(15, 13, 25, 18, "w").r(31, 8, 32, 38, "w").r(5, 41, 58, 44, "n")
    for x0, x1, s in ((3, 15, 1), (60, 48, -1)):
        lo, hi = min(x0, x1), max(x0, x1); a.r(lo, 4, hi, 40, "p")
        for x in range(lo + 2, hi, 4): a.r(x, 4, x, 40, "r")
    a.r(1, 2, 62, 4, "b").outline()
@item("clock", 1, 1)
def _(a): a.e(1, 1, 14, 14, "M").e(3, 3, 12, 12, "w").l([(7, 8), (7, 5)], "k").l([(7, 8), (10, 8)], "R").outline()
@item("poster", 2, 2)
def _(a): a.r(4, 1, 27, 30, "y").r(5, 2, 26, 29, "S").p([(11, 10), (21, 10), (20, 26), (12, 26)], "L").p([(11, 14), (21, 14), (20, 26), (12, 26)], "m").dot("w", (14, 17), (17, 20), (15, 23), (18, 15)).l([(18, 13), (21, 5)], "R", 2).r(8, 4, 13, 5, "w").r(8, 7, 11, 7, "w").outline()
@item("shelf", 3, 1)
def _(a): a.r(1, 11, 46, 13, "b").r(1, 11, 46, 11, "h").r(5, 3, 7, 10, "R").r(8, 4, 10, 10, "y").r(11, 2, 13, 10, "S").e(20, 4, 26, 10, "g").r(21, 8, 25, 10, "w").rr(34, 5, 40, 10, 1, "w").r(36, 7, 38, 8, "r").outline()
@item("garland", 4, 1)
def _(a):
    pts = [(x, round(3 + 5 * (1 - ((x % 32 - 16) / 16) ** 2))) for x in range(64)]; a.l(pts, "d")
    for n, x in enumerate(range(3, 64, 8)):
        y = pts[x][1]; a.e(x - 2, y + 1, x + 2, y + 5, "yRmSv"[n % 5]).dot("w", (x - 1, y + 2))
@item("neon", 3, 2)
def _(a):
    a.rr(1, 3, 46, 28, 5, "i"); g = "m"
    a.l([(8, 8), (22, 8)], g, 2).l([(9, 8), (9, 17)], g, 2).l([(9, 12), (20, 12)], g, 2).l([(9, 17), (22, 17)], g, 2)
    a.l([(15, 17), (15, 20)], g, 2).l([(6, 20), (25, 20)], g, 2).l([(9, 23), (22, 23)], g, 2).l([(22, 23), (22, 27)], g, 2)
    a.l([(36, 7), (36, 18)], "y", 3).r(35, 22, 37, 24, "y").outline()
@item("frame_s", 1, 1, photo=(3, 3, 10, 10))
def _(a): a.r(1, 1, 14, 14, "b").r(1, 1, 14, 1, "h").r(3, 3, 12, 12, "c").p([(4, 12), (8, 7), (12, 12)], "m").outline()
@item("frame_l", 2, 2, photo=(4, 4, 24, 24))
def _(a): a.r(1, 1, 30, 30, "y").r(1, 1, 30, 2, "c").r(29, 3, 30, 30, "Y").r(4, 4, 27, 27, "c").e(18, 7, 23, 12, "Y").p([(4, 27), (12, 13), (20, 27)], "m").p([(14, 27), (21, 18), (27, 27)], "M").outline()


# ---------- 캐릭터 (32×44). 역할색 1·2·3은 화면에서 고른 색 ----------
CW, CH = 32, 44
LAYERS: dict[str, dict] = {}


def layer(id_):
    def deco(fn):
        a = Art(CW, CH)
        fn(a)
        box = a.im.getbbox() or (0, 0, 1, 1)
        LAYERS[id_] = {"x": box[0], "y": box[1], "rows": [r[box[0]:box[2]] for r in a.rows()[box[1]:box[3]]]}
        return fn
    return deco


# 걷기 그림 0=서기 1=왼발 2=오른발. (왼다리 올림, 오른다리 올림)
STEP = ((0, 0), (2, 0), (0, 2))
for f, (lf, rt) in enumerate(STEP):
    @layer(f"legs_{f}")
    def _(a, lf=lf, rt=rt): a.r(11, 32, 14, 41 - lf, "2").r(17, 32, 20, 41 - rt, "2").r(14, 34, 14, 41 - lf, "3").r(20, 34, 20, 41 - rt, "3").outline()
    @layer(f"shoes_sneakers_{f}")
    def _(a, lf=lf, rt=rt):
        for x, up in ((10, lf), (17, rt)): a.rr(x, 38 - up, x + 4, 42 - up, 1, "2").r(x, 42 - up, x + 4, 42 - up, "w").dot("1", (x + 1, 39 - up), (x + 2, 39 - up))
        a.outline()
    @layer(f"shoes_boots_{f}")
    def _(a, lf=lf, rt=rt):
        for x, up in ((10, lf), (17, rt)): a.r(x, 35 - up, x + 4, 42 - up, "2").r(x, 35 - up, x + 4, 36 - up, "1").r(x, 42 - up, x + 4, 42 - up, "3")
        a.outline()
    @layer(f"shoes_sandals_{f}")
    def _(a, lf=lf, rt=rt):
        for x, up in ((10, lf), (17, rt)): a.r(x, 42 - up, x + 4, 42 - up, "2").r(x, 40 - up, x + 4, 40 - up, "2")
    @layer(f"bottom_pants_{f}")
    def _(a, lf=lf, rt=rt): a.r(10, 30, 21, 33, "2").r(10, 33, 14, 39 - lf, "2").r(17, 33, 21, 39 - rt, "2").r(14, 34, 14, 39 - lf, "3").r(21, 33, 21, 39 - rt, "3").r(10, 31, 10, 38 - lf, "1").outline()
    @layer(f"bottom_wide_{f}")
    def _(a, lf=lf, rt=rt): a.r(10, 30, 21, 33, "2").p([(10, 33), (15, 33), (15, 40 - lf), (8, 40 - lf)], "2").p([(16, 33), (21, 33), (23, 40 - rt), (16, 40 - rt)], "2").l([(15, 34), (15, 40 - lf)], "3").l([(21, 34), (22, 40 - rt)], "3").outline()
@layer("bottom_shorts")
def _(a): a.r(10, 30, 21, 33, "2").r(9, 33, 14, 35, "2").r(17, 33, 22, 35, "2").r(9, 35, 14, 35, "3").r(17, 35, 22, 35, "3").r(10, 30, 21, 30, "1").outline()
@layer("bottom_skirt")
def _(a): a.p([(11, 30), (20, 30), (24, 36), (7, 36)], "2").l([(13, 31), (11, 36)], "3").l([(18, 31), (20, 36)], "3").l([(8, 36), (23, 36)], "1").outline()
@layer("bottom_long")
def _(a): a.p([(11, 30), (20, 30), (24, 39), (7, 39)], "2").l([(13, 31), (10, 39)], "3").l([(18, 31), (21, 39)], "3").l([(16, 32), (16, 39)], "1").outline()


def torso(a, sleeve="2", short=False):
    a.rr(10, 22, 21, 31, 2, "2").r(20, 25, 21, 31, "3")
    end = 26 if short else 29
    a.rr(7, 23, 10, end, 1, sleeve).rr(21, 23, 24, end, 1, sleeve).r(10, 25, 10, end, "3").r(21, 25, 21, end, "3")


@layer("body")
def _(a):
    a.rr(10, 22, 21, 33, 2, "2").rr(7, 23, 9, 31, 1, "2").rr(22, 23, 24, 31, 1, "2").r(14, 19, 17, 23, "3").outline()
@layer("head")
def _(a):
    a.e(3, 11, 7, 17, "2").e(24, 11, 28, 17, "2").e(5, 3, 26, 22, "2").r(5, 10, 26, 15, "2").e(8, 19, 23, 22, "3").e(7, 14, 24, 21, "2").outline()
@layer("top_tee")
def _(a): torso(a, short=True); a.r(13, 22, 18, 22, "3").r(11, 24, 12, 29, "1").outline()
@layer("top_hoodie")
def _(a): torso(a); a.e(10, 20, 21, 25, "3").r(12, 27, 19, 30, "1").dot("w", (14, 25), (14, 26), (17, 25), (17, 26)).outline()
@layer("top_stripe")
def _(a):
    torso(a)
    for y in (24, 27, 30): a.r(10, y, 21, y, "w")
    a.dot("w", (7, 27), (8, 27), (9, 27), (22, 27), (23, 27), (24, 27)).outline()
@layer("top_shirt")
def _(a): torso(a); a.r(15, 23, 16, 31, "1").dot("k", (15, 25), (15, 28)).p([(12, 22), (15, 25), (15, 22)], "w").p([(19, 22), (16, 25), (16, 22)], "w").outline()
@layer("top_overall")
def _(a):
    a.rr(10, 22, 21, 31, 2, "w").rr(7, 23, 10, 27, 1, "w").rr(21, 23, 24, 27, 1, "w").r(10, 25, 10, 27, "n").r(21, 25, 21, 27, "n").r(12, 25, 19, 33, "2").r(12, 22, 13, 25, "2").r(18, 22, 19, 25, "2").r(10, 29, 21, 33, "2").r(14, 26, 17, 28, "1").dot("Y", (12, 25), (19, 25)).outline()
@layer("top_dress")
def _(a): torso(a, short=True); a.p([(11, 29), (20, 29), (25, 37), (6, 37)], "2").l([(13, 30), (10, 37)], "3").l([(18, 30), (21, 37)], "3").r(10, 28, 21, 29, "1").r(13, 22, 18, 22, "w").outline()
@layer("top_jacket")
def _(a): torso(a); a.r(14, 22, 17, 31, "w").r(13, 23, 13, 31, "1").r(18, 23, 18, 31, "3").r(10, 31, 12, 31, "3").outline()

# 얼굴 (눈·입·볼). face_blink는 눈 깜빡임
def cheeks(a): a.r(7, 16, 9, 17, "Z").r(22, 16, 24, 17, "Z")
def smile(a): a.dot("K", (14, 17), (15, 18), (16, 18), (17, 17))
@layer("face_smile")
def _(a): cheeks(a); smile(a); a.r(10, 13, 11, 15, "K").r(20, 13, 21, 15, "K").dot("w", (10, 13), (20, 13))
@layer("face_big")
def _(a): cheeks(a); smile(a); a.r(9, 12, 11, 15, "K").r(20, 12, 22, 15, "K").dot("w", (9, 12), (10, 12), (9, 13), (20, 12), (21, 12), (20, 13)).dot("u", (11, 15), (10, 15), (22, 15), (21, 15))
@layer("face_happy")
def _(a): cheeks(a); a.dot("K", (9, 14), (10, 13), (11, 13), (12, 14), (19, 14), (20, 13), (21, 13), (22, 14)).r(14, 16, 17, 16, "K").r(14, 17, 17, 17, "R").r(15, 18, 16, 18, "R")
@layer("face_wink")
def _(a): cheeks(a); smile(a); a.r(10, 13, 11, 15, "K").dot("w", (10, 13)).dot("K", (19, 14), (20, 13), (21, 13), (22, 14))
@layer("face_cool")
def _(a): a.r(9, 14, 11, 14, "K").r(20, 14, 22, 14, "K").r(10, 15, 11, 15, "K").r(20, 15, 21, 15, "K").r(9, 11, 11, 11, "K").r(20, 11, 22, 11, "K").r(14, 18, 16, 18, "K").dot("K", (17, 17))
@layer("face_sleepy")
def _(a): cheeks(a); a.r(9, 14, 11, 14, "K").r(20, 14, 22, 14, "K").r(15, 17, 16, 18, "K")
@layer("face_blink")
def _(a): cheeks(a); smile(a); a.r(9, 14, 11, 14, "K").r(20, 14, 22, 14, "K")


# 머리: _b는 머리 뒤(몸보다 뒤), _f는 앞
def cap(a, low=11):
    a.e(4, 1, 27, 21, "2").r(4, min(11, low), 27, low, "2")
    a.d.rectangle((0, low + 1, 31, 43), fill=0)
def shine(a): a.l([(9, 5), (13, 3)], "1").l([(8, 6), (12, 4)], "1")


@layer("hair_short_f")
def _(a): cap(a, 12); a.p([(7, 9), (24, 9), (24, 13), (7, 13)], ".").p([(7, 8), (19, 8), (15, 11), (12, 9), (9, 12), (7, 12)], "2").p([(17, 8), (25, 8), (25, 13), (22, 9)], "2").r(4, 12, 5, 13, "3"); shine(a); a.outline()
@layer("hair_bob_b")
def _(a): a.rr(3, 4, 28, 23, 6, "3").outline()
@layer("hair_bob_f")
def _(a): cap(a, 11); a.r(8, 10, 23, 11, "."); a.r(3, 10, 6, 21, "2").r(25, 10, 28, 21, "2").r(5, 19, 6, 21, "3").r(25, 19, 26, 21, "3"); shine(a); a.outline()
@layer("hair_long_b")
def _(a): a.rr(2, 4, 29, 34, 7, "3").r(5, 26, 6, 33, "2").r(25, 26, 26, 33, "2").outline()
@layer("hair_long_f")
def _(a): cap(a, 12); a.p([(9, 8), (15, 7), (23, 12), (23, 12), (8, 12)], ".").p([(14, 5), (24, 7), (24, 13), (20, 9)], "2").p([(16, 5), (7, 7), (7, 13), (10, 9)], "2").r(2, 11, 5, 24, "2").r(26, 11, 29, 24, "2"); shine(a); a.outline()
@layer("hair_twin_b")
def _(a): a.e(0, 9, 7, 28, "2").e(24, 9, 31, 28, "2").e(1, 20, 6, 28, "3").e(25, 20, 30, 28, "3").outline()
@layer("hair_twin_f")
def _(a): cap(a, 10); a.r(9, 9, 22, 10, "."); a.r(4, 9, 6, 12, "2").r(25, 9, 27, 12, "2").r(1, 9, 5, 11, "R").r(26, 9, 30, 11, "R"); shine(a); a.outline()
@layer("hair_pony_b")
def _(a): a.p([(24, 3), (31, 8), (30, 24), (26, 27), (25, 14)], "2").p([(28, 14), (30, 24), (26, 27)], "3").outline()
@layer("hair_pony_f")
def _(a): cap(a, 11); a.p([(8, 11), (12, 8), (22, 8), (24, 11)], ".").r(24, 3, 26, 6, "y"); shine(a); a.outline()
@layer("hair_curly_f")
def _(a):
    for x, y in ((2, 8), (4, 3), (8, 1), (13, 1), (18, 1), (22, 4), (23, 8), (2, 12), (23, 12)): a.e(x, y, x + 7, y + 7, "2")
    a.r(9, 5, 22, 7, "2")
    for x, y in ((10, 6), (15, 6), (19, 6)): a.e(x - 2, y, x + 4, y + 4, "2")
    a.dot("1", (8, 3), (9, 2), (15, 2), (16, 1), (22, 4)).dot("3", (6, 12), (26, 12), (12, 9), (18, 9)); a.outline()
@layer("hair_spiky_f")
def _(a): a.p([(4, 13), (3, 6), (7, 7), (7, 1), (12, 4), (16, 0), (19, 4), (25, 1), (24, 7), (29, 6), (27, 13), (24, 9), (21, 12), (18, 8), (14, 11), (11, 8), (7, 12)], "2"); shine(a); a.outline()
@layer("hair_bun_f")
def _(a): a.e(10, 0, 21, 8, "2").e(4, 3, 27, 21, "2").d.rectangle((0, 11, 31, 43), fill=0); a.p([(8, 11), (15, 8), (24, 11)], ".").r(11, 6, 20, 6, "3").r(4, 10, 5, 13, "2").r(26, 10, 27, 13, "2").l([(12, 2), (15, 1)], "1").outline()
@layer("hair_part_f")
def _(a): cap(a, 13); a.p([(15, 6), (24, 13), (24, 14), (7, 14), (7, 13)], ".").r(15, 1, 16, 6, "3"); shine(a); a.outline()

@layer("hat_cap")
def _(a): a.e(5, 0, 26, 16, "R").r(0, 8, 31, 43, ".").r(5, 7, 26, 9, "R").rr(3, 8, 28, 10, 1, "p").e(13, 2, 18, 6, "w").outline()
@layer("hat_beanie")
def _(a): a.e(5, 1, 26, 17, "M").r(0, 8, 31, 43, ".").rr(4, 7, 27, 10, 1, "l").e(13, 0, 18, 3, "w").l([(10, 4), (10, 6)], "m").l([(16, 4), (16, 6)], "m").l([(21, 4), (21, 6)], "m").outline()
@layer("hat_ribbon")
def _(a): a.p([(17, 5), (10, 1), (10, 9)], "R").p([(17, 5), (24, 1), (24, 9)], "R").e(15, 3, 19, 7, "r").outline()
@layer("hat_flower")
def _(a):
    for x, c in ((5, "r"), (10, "y"), (15, "v"), (20, "r"), (25, "y")):
        y = 6 - (2 if 8 < x < 22 else 0); a.e(x - 2, y - 2, x + 2, y + 2, c).dot("w", (x, y))
    a.dot("G", (7, 8), (12, 6), (18, 6), (23, 8)).outline()
@layer("hat_cat")
def _(a): a.p([(4, 8), (5, 0), (12, 4)], "x").p([(27, 8), (26, 0), (19, 4)], "x").p([(6, 6), (7, 2), (10, 4)], "r").p([(25, 6), (24, 2), (21, 4)], "r").l([(5, 7), (9, 4), (22, 4), (26, 7)], "x", 2).outline()
@layer("hat_crown")
def _(a): a.p([(8, 8), (7, 0), (12, 4), (16, 0), (19, 4), (24, 0), (23, 8)], "y").r(8, 7, 23, 8, "Y").dot("R", (12, 6), (19, 6)).dot("S", (15, 6), (16, 6)).outline()
@layer("hat_straw")
def _(a): a.rr(8, 0, 23, 9, 4, "h").r(8, 6, 23, 7, "R").e(0, 6, 31, 11, "h").r(8, 5, 23, 7, "R").r(9, 2, 9, 4, "c").outline()
@layer("glasses_round")
def _(a):
    for x in (7, 17): a.d.ellipse((x, 10, x + 7, 17), outline=a.c("k"))
    a.r(14, 13, 17, 13, "k")
@layer("glasses_square")
def _(a):
    for x in (7, 17): a.d.rectangle((x, 11, x + 7, 16), outline=a.c("R"))
    a.r(14, 13, 17, 13, "R")
@layer("glasses_sun")
def _(a): a.rr(7, 11, 14, 16, 1, "x").rr(17, 11, 24, 16, 1, "x").r(14, 12, 17, 12, "x").dot("S", (9, 12), (10, 12), (19, 12), (20, 12))


# ---------- 저장 ----------
def main() -> None:
    q = lambda rows: "[" + ",".join(f'"{r}"' for r in rows) + "]"  # noqa: E731
    head = "// scripts/room-art.py 가 만든 파일. 직접 고치지 말 것.\n"
    s = head + 'export const ART_PX = 16;\n'
    s += "export const PALETTE: Record<string, string> = {" + ", ".join(f'{k}: "{v}"' for k, v in COLORS.items()) + "};\n"
    s += "export type Sprite = { rows: string[]; flat?: boolean; photo?: { x: number; y: number; w: number; h: number } };\n"
    s += "export const SPRITES: Record<string, Sprite> = {\n"
    for i, v in ITEMS.items():
        extra = " flat: true," if v["flat"] else ""
        if v["photo"]:
            extra += " photo: { x: %d, y: %d, w: %d, h: %d }," % v["photo"]
        s += f"  {i}: {{{extra} rows: {q(v['rows'])} }},\n"
    (OUT / "sprites.gen.ts").write_text(s + "};\n", encoding="utf-8")
    s = head + f"export const CHAR_W = {CW};\nexport const CHAR_H = {CH};\n"
    s += "/** 겹쳐 그리는 조각. x·y는 전체 그림 안의 위치 */\nexport const LAYERS: Record<string, { x: number; y: number; rows: string[] }> = {\n"
    for i, v in LAYERS.items():
        s += f"  {i}: {{ x: {v['x']}, y: {v['y']}, rows: {q(v['rows'])} }},\n"
    (OUT / "character.gen.ts").write_text(s + "};\n", encoding="utf-8")
    if len(sys.argv) > 1:
        preview(sys.argv[1])


def rgb(ch, tint=("#ffe3cc", "#ffd0ae", "#eea983")):
    if ch == "4": return tuple(int(int(tint[2][i:i + 2], 16) * 0.72) for i in (1, 3, 5))
    v = COLORS.get(ch) or tint[int(ch) - 1]
    return (188, 214, 212) if v.startswith("rgba") else tuple(int(v[i:i + 2], 16) for i in (1, 3, 5))


def preview(path: str) -> None:
    sheet = Image.new("RGB", (560, 560), (214, 240, 235))
    x = y = 4; rowh = 0
    def put(rows, ox, oy, tint=("#ffe3cc", "#ffd0ae", "#eea983")):
        for yy, r in enumerate(rows):
            for xx, ch in enumerate(r):
                if ch != "." and ox + xx < 560 and oy + yy < 560: sheet.putpixel((ox + xx, oy + yy), rgb(ch, tint))
    for v in ITEMS.values():
        w, h = len(v["rows"][0]), len(v["rows"])
        if x + w > 556: x, y, rowh = 4, y + rowh + 4, 0
        put(v["rows"], x, y); x += w + 4; rowh = max(rowh, h)
    y += rowh + 8; x = 4
    hairs = ["short", "bob", "long", "twin", "pony", "curly", "spiky", "bun", "part"]
    tops = ["tee", "hoodie", "stripe", "shirt", "overall", "dress", "jacket"]
    bots = ["pants_0", "shorts", "skirt", "wide_0", "long"]
    faces = ["smile", "big", "happy", "wink", "cool", "sleepy"]
    hats = [None] * 9 + ["cap", "beanie", "ribbon", "flower", "cat", "crown", "straw", None, None]
    hc = [("#7a5a48", "#5b3f32", "#432c22"), ("#ffe9a6", "#f3c95b", "#d9a43a"), ("#4b5563", "#2d3640", "#1c242c"), ("#ffc0cf", "#f58ba5", "#d9688a")]
    tc = [("#b5f0df", "#6fdcc0", "#3fb596"), ("#ffd3dc", "#ff9aa8", "#ec6f86"), ("#fff0b3", "#ffdf6b", "#e8bb3c"), ("#c5e8fb", "#86c9f0", "#569fd0")]
    bc = [("#6d84b8", "#4a6296", "#354976"), ("#ffffff", "#e8eef0", "#c5d3d6"), ("#d8b890", "#b98f62", "#936c45")]
    for n in range(18):
        L = lambda k: LAYERS.get(k)  # noqa: E731
        hr = hairs[n % 9]; f = n % 3
        seq = [(f"hair_{hr}_b", hc[n % 4]), (f"legs_{f}", None), ("body", None), (["shoes_sneakers", "shoes_boots", "shoes_sandals"][n % 3] + f"_{f}", tc[(n + 1) % 4]),
               ("bottom_" + bots[n % 5], bc[n % 3]), ("top_" + tops[n % 7], tc[n % 4]), ("head", None), ("face_" + faces[n % 6], None), (f"hair_{hr}_f", hc[n % 4]),
               ("glasses_" + ["round", "square", "sun"][n % 3] if n % 4 == 3 else "", None), (f"hat_{hats[n]}", None)]
        if x + CW > 556: x, y = 4, y + CH + 6
        for k, t in seq:
            if L(k): put(L(k)["rows"], x + L(k)["x"], y + L(k)["y"], t or ("#ffe3cc", "#ffd0ae", "#eea983"))
        x += CW + 6
    sheet.crop((0, 0, 560, min(560, y + CH + 6))).resize((1680, 3 * min(560, y + CH + 6)), 0).save(path)


main()
