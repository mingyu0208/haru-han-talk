"""내 캐릭터: 고를 수 있는 모양·색과 여는 조건. 그림은 프론트(src/room/character.gen.ts)가 가진다.

모양은 PARTS, 색은 COLORS의 id로만 저장한다(화면이 보낸 색 값을 그대로 쓰지 않음).
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Part:
    id: str
    slot: str
    name: str
    unlock: dict[str, int] | None = None


_PARTS = [
    Part("hair_short", "hair", "짧은 머리"),
    Part("hair_part", "hair", "가르마"),
    Part("hair_spiky", "hair", "삐죽 머리"),
    Part("hair_curly", "hair", "곱슬머리"),
    Part("hair_bob", "hair", "단발"),
    Part("hair_long", "hair", "긴 머리"),
    Part("hair_pony", "hair", "포니테일"),
    Part("hair_twin", "hair", "양 갈래"),
    Part("hair_bun", "hair", "올림머리"),
    Part("face_smile", "face", "미소"),
    Part("face_big", "face", "반짝 눈"),
    Part("face_happy", "face", "활짝"),
    Part("face_wink", "face", "윙크"),
    Part("face_cool", "face", "시크"),
    Part("face_sleepy", "face", "졸림"),
    Part("top_tee", "top", "티셔츠"),
    Part("top_stripe", "top", "줄무늬 티"),
    Part("top_hoodie", "top", "후드티"),
    Part("top_shirt", "top", "셔츠"),
    Part("top_overall", "top", "멜빵"),
    Part("top_dress", "top", "원피스"),
    Part("top_jacket", "top", "재킷", {"posts": 30}),
    Part("bottom_pants", "bottom", "긴바지"),
    Part("bottom_wide", "bottom", "통바지"),
    Part("bottom_shorts", "bottom", "반바지"),
    Part("bottom_skirt", "bottom", "짧은 치마"),
    Part("bottom_long", "bottom", "긴 치마"),
    Part("shoes_sneakers", "shoes", "운동화"),
    Part("shoes_boots", "shoes", "장화"),
    Part("shoes_sandals", "shoes", "샌들"),
    Part("hat_cap", "hat", "야구 모자"),
    Part("hat_ribbon", "hat", "리본"),
    Part("hat_beanie", "hat", "털모자", {"best_streak": 3}),
    Part("hat_cat", "hat", "고양이 귀", {"best_streak": 7}),
    Part("hat_flower", "hat", "꽃 화관", {"posts": 10}),
    Part("hat_straw", "hat", "밀짚모자", {"posts": 20}),
    Part("hat_crown", "hat", "왕관", {"best_streak": 30}),
    Part("glasses_round", "glasses", "동그란 안경"),
    Part("glasses_square", "glasses", "빨간 뿔테"),
    Part("glasses_sun", "glasses", "선글라스", {"posts": 10}),
]
PARTS: dict[str, Part] = {p.id: p for p in _PARTS}

SKINS = {"s1", "s2", "s3", "s4", "s5", "s6"}
HAIR_COLORS = {"black", "brown", "blonde", "red", "pink", "mint", "blue", "silver"}
CLOTH_COLORS = {
    "mint",
    "sky",
    "lemon",
    "pink",
    "purple",
    "orange",
    "navy",
    "white",
    "black",
    "brown",
}
COLORS = {
    "skin": SKINS,
    "hair_color": HAIR_COLORS,
    "top_color": CLOTH_COLORS,
    "bottom_color": CLOTH_COLORS,
    "shoes_color": CLOTH_COLORS,
}
SLOTS = ("hair", "face", "top", "bottom", "shoes", "hat", "glasses")
OPTIONAL = {"hat", "glasses"}  # 비워 둘 수 있는 자리


def validate_look(look: dict, unlocked: set[str]) -> list[str]:
    """캐릭터 검사. 오류 문장 목록(비면 통과)."""
    errors = []
    for slot in SLOTS:
        value = look.get(slot)
        if value is None and slot in OPTIONAL:
            continue
        part = PARTS.get(value or "")
        if part is None or part.slot != slot:
            errors.append(f"{slot}: 알 수 없는 모양")
        elif part.id not in unlocked:
            errors.append(f"{slot}: 아직 열리지 않은 모양")
    errors += [f"{k}: 알 수 없는 색" for k, ids in COLORS.items() if look.get(k) not in ids]
    return errors
