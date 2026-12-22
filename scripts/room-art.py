"""캐릭터 픽셀 그림을 그려 frontend/src/room/character.gen.ts 로 저장한다(방·가구는 room-iso.py). 외부 그림 없이 전부 여기서 그린다.

사용:  cd backend && uv run python ../scripts/room-art.py [미리보기.png]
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
    s = head + f"export const CHAR_W = {CW};\nexport const CHAR_H = {CH};\n"
    s += "export const PALETTE: Record<string, string> = {" + ", ".join(f'{k}: "{v}"' for k, v in COLORS.items()) + "};\n"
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
    x = y = 4
    def put(rows, ox, oy, tint=("#ffe3cc", "#ffd0ae", "#eea983")):
        for yy, r in enumerate(rows):
            for xx, ch in enumerate(r):
                if ch != "." and ox + xx < 560 and oy + yy < 560: sheet.putpixel((ox + xx, oy + yy), rgb(ch, tint))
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
