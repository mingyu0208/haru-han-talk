import { memo } from "react";
import { PALETTE, SPRITES } from "./sprites.gen";

/** 글자 그림 → 색마다 path 하나(가로로 이어진 칸은 한 조각). 요소 수가 색 수만큼이라 많이 그려도 가볍다. */
export function pixelPaths(rows: string[], ox = 0, oy = 0): [string, string][] {
  const d = new Map<string, string>();
  rows.forEach((row, y) => {
    for (let x = 0; x < row.length;) {
      const ch = row[x];
      let run = 1;
      while (row[x + run] === ch) run++;
      if (ch !== ".") d.set(ch, `${d.get(ch) ?? ""}M${ox + x} ${oy + y}h${run}v1h-${run}z`);
      x += run;
    }
  });
  return [...d];
}

/** 방 아이템 그림 하나. 모르는 id는 점선 상자. */
export const PixelSprite = memo(function PixelSprite({ id, flip = false }: { id: string; flip?: boolean }) {
  const s = SPRITES[id];
  if (!s) return <div className="pixel-missing" aria-hidden />;
  return (
    <svg className="pixel" viewBox={`0 0 ${s.rows[0].length} ${s.rows.length}`} shapeRendering="crispEdges" aria-hidden
      style={flip ? { transform: "scaleX(-1)" } : undefined}>
      {pixelPaths(s.rows).map(([ch, d]) => <path key={ch} d={d} fill={PALETTE[ch]} />)}
    </svg>
  );
});

/** 벽지·바닥 무늬 한 장을 판에 반복해 까는 SVG 패턴 */
export const PatternFill = memo(function PatternFill({ id, x, y, w, h }: { id: string; x: number; y: number; w: number; h: number }) {
  const s = SPRITES[id];
  if (!s) return null;
  const pid = `pat-${id}`;
  return (
    <g>
      <defs>
        <pattern id={pid} x={x} y={y} width={s.rows[0].length} height={s.rows.length} patternUnits="userSpaceOnUse">
          {pixelPaths(s.rows).map(([ch, d]) => <path key={ch} d={d} fill={PALETTE[ch]} />)}
        </pattern>
      </defs>
      <rect x={x} y={y} width={w} height={h} fill={`url(#${pid})`} />
    </g>
  );
});
