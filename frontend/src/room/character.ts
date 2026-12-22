import type { Look, PartDef, PartSlot } from "../api/types";

/** 색 하나 = [밝은 면, 기본, 그늘]. id는 서버(backend/app/room/character.py)와 같다 */
export type Tone = { name: string; tones: [string, string, string] };

export const SKINS: Record<string, Tone> = {
  s1: { name: "아주 밝은 피부", tones: ["#fff0e4", "#ffe2cf", "#f2bfa2"] },
  s2: { name: "밝은 피부", tones: ["#ffe3cc", "#ffd0ae", "#eea983"] },
  s3: { name: "따뜻한 피부", tones: ["#f7cfa6", "#eebc8b", "#d2935f"] },
  s4: { name: "구릿빛 피부", tones: ["#dfa877", "#cf925f", "#ad6f40"] },
  s5: { name: "갈색 피부", tones: ["#b57c53", "#a0683f", "#7d4c2b"] },
  s6: { name: "짙은 갈색 피부", tones: ["#8a5a3f", "#75472f", "#56301d"] },
};
export const HAIR_COLORS: Record<string, Tone> = {
  black: { name: "검정", tones: ["#4b5563", "#2d3640", "#1c242c"] },
  brown: { name: "갈색", tones: ["#8d6852", "#6a4938", "#4d3327"] },
  blonde: { name: "금색", tones: ["#fbe8b8", "#ecca82", "#cda257"] },
  red: { name: "빨강", tones: ["#e09a7c", "#c46f51", "#9c523a"] },
  pink: { name: "분홍", tones: ["#f8cdd6", "#e9a0b0", "#c97b8f"] },
  mint: { name: "민트", tones: ["#c6ebe1", "#93d3c4", "#68b3a2"] },
  blue: { name: "파랑", tones: ["#a7cdf5", "#6a9fe0", "#477bbd"] },
  silver: { name: "은색", tones: ["#ffffff", "#dbe3ea", "#b2bfca"] },
};
export const CLOTH_COLORS: Record<string, Tone> = {
  mint: { name: "민트", tones: ["#c6ebe1", "#93d3c4", "#68b3a2"] },
  sky: { name: "하늘", tones: ["#d3e8f5", "#a3cbe6", "#749fc6"] },
  lemon: { name: "레몬", tones: ["#fdf0c8", "#f5dc93", "#dbb761"] },
  pink: { name: "분홍", tones: ["#fbdde0", "#f0b0b8", "#d6848f"] },
  purple: { name: "보라", tones: ["#e0d4fa", "#b7a1ec", "#9279d6"] },
  orange: { name: "주황", tones: ["#fbdcc4", "#f0b48e", "#d68d63"] },
  navy: { name: "남색", tones: ["#6d84b8", "#4a6296", "#354976"] },
  white: { name: "흰색", tones: ["#ffffff", "#e8eef0", "#c5d3d6"] },
  black: { name: "검정", tones: ["#6b7780", "#46525b", "#303a42"] },
  brown: { name: "갈색", tones: ["#d8b890", "#b98f62", "#936c45"] },
};

export type ColorKey = "skin" | "hair_color" | "top_color" | "bottom_color" | "shoes_color";
export const COLORS: Record<ColorKey, Record<string, Tone>> = {
  skin: SKINS, hair_color: HAIR_COLORS, top_color: CLOTH_COLORS, bottom_color: CLOTH_COLORS, shoes_color: CLOTH_COLORS,
};

export const DEFAULT_LOOK: Look = {
  skin: "s2", hair: "hair_short", hair_color: "brown", face: "face_smile",
  top: "top_hoodie", top_color: "mint", bottom: "bottom_pants", bottom_color: "navy", shoes: "shoes_sneakers", shoes_color: "white",
  hat: null, glasses: null,
};

const pick = <T,>(list: T[], rnd: () => number): T => list[Math.floor(rnd() * list.length)];

/** 열린 모양 안에서 무작위로 섞기. 모자·안경은 절반쯤만 */
export function randomLook(parts: PartDef[], rnd: () => number = Math.random): Look {
  const part = (slot: PartSlot) => pick(parts.filter((p) => p.slot === slot && p.unlocked), rnd).id;
  const color = (k: ColorKey) => pick(Object.keys(COLORS[k]), rnd);
  return {
    skin: color("skin"), hair: part("hair"), hair_color: color("hair_color"), face: part("face"),
    top: part("top"), top_color: color("top_color"), bottom: part("bottom"), bottom_color: color("bottom_color"),
    shoes: part("shoes"), shoes_color: color("shoes_color"),
    hat: rnd() < 0.5 ? part("hat") : null, glasses: rnd() < 0.3 ? part("glasses") : null,
  };
}

/** 윤곽선(4번 칸): 그늘을 더 어둡게 한 같은 계열 색 */
const edge = (hex: string) => "#" + [1, 3, 5].map((i) => Math.round(parseInt(hex.slice(i, i + 2), 16) * 0.72).toString(16).padStart(2, "0")).join("");

/** 뒤에서 앞으로 그릴 조각과 그 조각에 칠할 색. step 0=서기 1·2=걷기 */
export function layersOf(look: Look, step: 0 | 1 | 2, blink: boolean): [string, string[]][] {
  const c = (k: ColorKey) => {
    const t = (COLORS[k][look[k]] ?? Object.values(COLORS[k])[0]).tones;
    return [...t, edge(t[2])];
  };
  const skin = c("skin"), hair = c("hair_color");
  // 웃는 눈·선 눈은 이미 감은 모양이라 깜빡이지 않는다
  const face = blink && (look.face === "face_smile" || look.face === "face_big") ? "face_blink" : look.face;
  return [
    [`${look.hair}_b`, hair], [`legs_${step}`, skin], ["body", skin],
    [`${look.shoes}_${step}`, c("shoes_color")], [`${look.bottom}_${step}`, c("bottom_color")], [look.bottom, c("bottom_color")],
    [look.top, c("top_color")], ["head", skin], [face, skin], [`${look.hair}_f`, hair],
    [look.glasses ?? "", skin], [look.hat ?? "", skin],
  ];
}
