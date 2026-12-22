import { useMemo, type PointerEvent, type ReactNode } from "react";
import type { RoomLayout, RoomPlaced } from "../api/types";
import { GRID_H, GRID_W, WALL_ROWS, type Box } from "./geometry";
import { PatternFill, PixelSprite } from "./PixelSprite";
import { ART_PX, SPRITES } from "./sprites.gen";

/** 아이템 크기(칸)는 그림에서 계산한다(남의 방을 볼 때도 목록 없이 그릴 수 있게) */
export function sizeOf(id: string): { w: number; h: number } {
  const s = SPRITES[id];
  return s ? { w: s.rows[0].length / ART_PX, h: s.rows.length / ART_PX } : { w: 1, h: 1 };
}

/** 캐릭터가 지나갈 수 없는 칸(러그·벽 소품 빼고) */
export function blocksOf(layout: RoomLayout): Box[] {
  return layout.items.filter((p) => p.y >= WALL_ROWS && !SPRITES[p.id]?.flat).map((p) => ({ x: p.x, y: p.y, ...sizeOf(p.id) }));
}

/** 앞뒤: 바닥에 까는 것(러그) → 벽 소품·액자 → 가구. 가구와 캐릭터는 아래 칸일수록 앞(3 + 맨 아랫줄) */
const depth = (p: RoomPlaced) => (SPRITES[p.id]?.flat ? 1 : p.y < WALL_ROWS ? 2 : 2 + p.y + sizeOf(p.id).h);

/** 그리는 순서(같은 깊이면 나중에 놓은 것이 앞) */
function order(items: RoomPlaced[]): [RoomPlaced, number][] {
  return items
    .map((p, i) => [p, i] as [RoomPlaced, number])
    .sort(([a, ai], [b, bi]) => depth(a) - depth(b) || ai - bi);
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
  /** 방 안의 캐릭터 등 아이템 위에 얹을 것 */
  children?: ReactNode;
};

export function RoomView({ layout, photos, title, selected = null, names = {}, onItemDown, children }: Props) {
  const W = GRID_W * ART_PX;
  const H = GRID_H * ART_PX;
  const wall = WALL_ROWS * ART_PX;
  const items = useMemo(() => order(layout.items), [layout.items]);
  return (
    <div className="room" data-testid="room" role="group" aria-label={title ?? "방"}>
      <svg className="room-bg" viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="none" shapeRendering="crispEdges" aria-hidden>
        <PatternFill id={layout.wallpaper} x={0} y={0} w={W} h={wall} />
        <PatternFill id={layout.floor} x={0} y={wall} w={W} h={H - wall} />
        <rect x={0} y={wall - 5} width={W} height={5} fill="#ecdcc3" />
        <rect x={0} y={wall - 5} width={W} height={1} fill="#f8eedd" />
        <rect x={0} y={wall - 1} width={W} height={1} fill="#c9ab84" />
        <rect x={0} y={wall} width={W} height={3} fill="rgba(60,40,30,.08)" />
      </svg>
      {items.map(([p, i]) => {
        const { w, h } = sizeOf(p.id);
        const style = { left: `${(p.x / GRID_W) * 100}%`, top: `${(p.y / GRID_H) * 100}%`, width: `${(w / GRID_W) * 100}%`, height: `${(h / GRID_H) * 100}%`, zIndex: selected === i ? 45 : depth(p) };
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
      {children}
    </div>
  );
}
