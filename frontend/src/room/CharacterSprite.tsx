import { memo } from "react";
import type { Look } from "../api/types";
import { layersOf } from "./character";
import { CHAR_H, CHAR_W, LAYERS } from "./character.gen";
import { pixelPaths } from "./PixelSprite";
import { PALETTE } from "./sprites.gen";

/** 조각 그림은 색과 상관없이 같으므로 한 번만 계산해 둔다 */
const cache = new Map<string, [string, string][]>();
function pathsOf(id: string) {
  const l = LAYERS[id];
  if (!l) return [];
  let p = cache.get(id);
  if (!p) cache.set(id, (p = pixelPaths(l.rows, l.x, l.y)));
  return p;
}

/** 내 캐릭터. 조각을 겹쳐 그리고 1·2·3번 칸을 고른 색으로 칠한다. */
export const CharacterSprite = memo(function CharacterSprite({ look, step = 0, blink = false, flip = false }: {
  look: Look; step?: 0 | 1 | 2; blink?: boolean; flip?: boolean;
}) {
  return (
    <svg className="pixel character" viewBox={`0 0 ${CHAR_W} ${CHAR_H}`} shapeRendering="crispEdges" aria-hidden
      style={flip ? { transform: "scaleX(-1)" } : undefined}>
      {layersOf(look, step, blink).map(([id, tones], n) => pathsOf(id).map(([ch, d]) => (
        <path key={`${n}${ch}`} d={d} fill={PALETTE[ch] ?? tones[Number(ch) - 1]} />
      )))}
    </svg>
  );
});
