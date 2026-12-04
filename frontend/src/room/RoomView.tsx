import type { PointerEvent } from "react";
import type { RoomLayout, RoomPlaced } from "../api/types";
import { GRID_H, GRID_W, WALL_ROWS } from "./geometry";
import { PatternFill, PixelSprite } from "./PixelSprite";
import { ART_PX, SPRITES } from "./sprites";

/** 아이템 크기(칸)는 그림에서 계산한다(남의 방을 볼 때도 목록 없이 그릴 수 있게) */
export function sizeOf(id: string): { w: number; h: number } {
  const s = SPRITES[id];
  return s ? { w: s.rows[0].length / ART_PX, h: s.rows.length / ART_PX } : { w: 1, h: 1 };
}

/** 그리는 순서: 바닥에 까는 것(러그) → 벽 소품·액자 → 가구(아래 칸일수록 앞) */
function order(items: RoomPlaced[]): [RoomPlaced, number][] {
  const rank = (p: RoomPlaced) => (SPRITES[p.id]?.flat ? 0 : p.y < WALL_ROWS ? 1 : 2);
  return items
    .map((p, i) => [p, i] as [RoomPlaced, number])
    .sort(([a, ai], [b, bi]) => rank(a) - rank(b) || a.y + sizeOf(a.id).h - (b.y + sizeOf(b.id).h) || ai - bi);
}

type Props = {
  layout: RoomLayout;
  photos: Record<string, string>;
  title?: string;
  selected?: number | null;
  /** 아이템 이름(화면 읽기용). 없으면 id */
  names?: Record<string, string>;
  /** 꾸미기 화면: 아이템을 누르면(끌기 시작) 호출. i = layout.items 안의 번호 */
  onItemDown?: (i: number, e: PointerEvent<HTMLButtonElement>) => void;
};

export function RoomView({ layout, photos, title, selected = null, names = {}, onItemDown }: Props) {
  const W = GRID_W * ART_PX;
  const H = GRID_H * ART_PX;
  const wall = WALL_ROWS * ART_PX;
  return (
    <div className="room" data-testid="room" role="img" aria-label={title ?? "방"}>
      <svg className="room-bg" viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="none" shapeRendering="crispEdges" aria-hidden>
        <PatternFill id={layout.wallpaper} x={0} y={0} w={W} h={wall} />
        <PatternFill id={layout.floor} x={0} y={wall} w={W} h={H - wall} />
        <rect x={0} y={wall - 1} width={W} height={1} fill="#a0663a" />
      </svg>
      {order(layout.items).map(([p, i]) => {
        const { w, h } = sizeOf(p.id);
        const style = { left: `${(p.x / GRID_W) * 100}%`, top: `${(p.y / GRID_H) * 100}%`, width: `${(w / GRID_W) * 100}%`, height: `${(h / GRID_H) * 100}%` };
        const photo = p.photo_id ? photos[p.photo_id] : undefined;
        const inset = SPRITES[p.id]?.photo;
        const inner = (
          <>
            <PixelSprite id={p.id} flip={p.flip} />
            {photo && inset && (
              <img className="room-photo" src={photo} alt="" draggable={false} style={{
                left: `${(inset.x / (w * ART_PX)) * 100}%`, top: `${(inset.y / (h * ART_PX)) * 100}%`,
                width: `${(inset.w / (w * ART_PX)) * 100}%`, height: `${(inset.h / (h * ART_PX)) * 100}%`,
              }} />
            )}
          </>
        );
        return onItemDown ? (
          <button key={i} type="button" className={selected === i ? "room-item on" : "room-item"} style={style}
            data-testid={`room-item-${p.id}`} aria-label={`${names[p.id] ?? p.id} 옮기기`} aria-pressed={selected === i}
            onPointerDown={(e) => onItemDown(i, e)}>
            {inner}
          </button>
        ) : (
          <div key={i} className="room-item" style={style} data-testid={`room-item-${p.id}`}>{inner}</div>
        );
      })}
    </div>
  );
}
