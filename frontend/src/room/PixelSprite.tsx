import { memo } from "react";
import { PALETTE, SPRITES } from "./sprites";

/** 픽셀 그림 하나. 같은 색이 이어지는 칸은 사각형 하나로 합쳐 그린다. 모르는 id는 점선 상자. */
export const PixelSprite = memo(function PixelSprite({ id, flip = false }: { id: string; flip?: boolean }) {
  const s = SPRITES[id];
  if (!s) return <div className="pixel-missing" aria-hidden />;
  const w = s.rows[0].length;
  const h = s.rows.length;
  const rects = [];
  for (let y = 0; y < h; y++) {
    const row = s.rows[y];
    let x = 0;
    while (x < w) {
      const ch = row[x];
      let run = 1;
      while (x + run < w && row[x + run] === ch) run++;
      if (ch !== ".") rects.push(<rect key={`${x},${y}`} x={x} y={y} width={run} height={1} fill={PALETTE[ch]} />);
      x += run;
    }
  }
  return (
    <svg className="pixel" viewBox={`0 0 ${w} ${h}`} preserveAspectRatio="none" shapeRendering="crispEdges" aria-hidden
      style={flip ? { transform: "scaleX(-1)" } : undefined}>
      {rects}
    </svg>
  );
});

/** 벽지·바닥 무늬(8×8 한 장)를 판에 반복해 까는 SVG 패턴 */
export function PatternFill({ id, x, y, w, h }: { id: string; x: number; y: number; w: number; h: number }) {
  const s = SPRITES[id];
  if (!s) return null;
  const pid = `pat-${id}`;
  return (
    <g>
      <defs>
        <pattern id={pid} width={8} height={8} patternUnits="userSpaceOnUse">
          {s.rows.flatMap((row, ry) => [...row].map((ch, rx) =>
            ch === "." ? null : <rect key={`${rx},${ry}`} x={rx} y={ry} width={1} height={1} fill={PALETTE[ch]} />))}
        </pattern>
      </defs>
      <rect x={x} y={y} width={w} height={h} fill={`url(#${pid})`} />
    </g>
  );
}
