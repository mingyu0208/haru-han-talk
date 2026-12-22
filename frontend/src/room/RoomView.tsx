import { useEffect, useMemo, useRef, useState, type KeyboardEvent } from "react";
import type { Look, RoomLayout, RoomPlaced } from "../api/types";
import { Icon } from "../components/Icon";
import { anchorOf, blocksOf, boxOf, CHAR_CELLS, drawOrder, liftOf, onWall, outlineOf, project, VIEW, type Cell } from "./geometry";
import { ItemSprite } from "./ItemSprite";
import { itemAt, loadMask } from "./pick";
import { SPRITES, UNIT, type Cut } from "./sprites.gen";
import { usePanZoom } from "./usePanZoom";
import { Walker } from "./Walker";

const pct = (v: number, of: number) => `${(v / of) * 100}%`;
/** 그림 픽셀 좌표(뒤쪽 모서리 기준) → 방 안의 % 자리 */
const place = (x: number, y: number, w: number, h: number) => ({
  left: pct(VIEW.ox + x, VIEW.w), top: pct(VIEW.oy + y, VIEW.h), width: pct(w, VIEW.w), height: pct(h, VIEW.h),
});
const FRAME_DEPTH = 1.6; // 액자 두께(scripts/room-iso.py)

/** 벽과 같은 기울기로 건 사진 */
function Photo({ p, cut, src }: { p: RoomPlaced; cut: Cut; src: string }) {
  const s = SPRITES[p.id];
  const [x0, z0, x1, z1] = s.photo!;
  const [x, y] = p.flip ? project(FRAME_DEPTH, s.w * UNIT - x0, z1) : project(x0, FRAME_DEPTH, z1);
  return (
    <img className="room-photo" src={src} alt="" draggable={false} style={{
      left: pct(x - cut[4], cut[2]), top: pct(y - cut[5], cut[3]), width: pct(x1 - x0, cut[2]), height: pct(z1 - z0, cut[3]),
      transform: `skewY(${p.flip ? -26.565 : 26.565}deg)`,
    }} />
  );
}

export type RoomEditing = {
  selected: number | null;
  /** 지금 자리에 놓을 수 없음(다른 가구와 부딪침) */
  bad: boolean;
  names: Record<string, string>;
  onSelect: (i: number | null) => void;
  /** 처음 자리에서 화면 기준으로 끈 거리(그림 픽셀) */
  onDrag: (i: number, dx: number, dy: number) => void;
  onDrop: (cancelled: boolean) => void;
};

type Props = {
  layout: RoomLayout;
  photos: Record<string, string>;
  title?: string;
  /** 있으면 꾸미기 화면: 아이템을 끌어서 옮길 수 있다 */
  edit?: RoomEditing;
  /** 방에 사는 캐릭터 */
  walker?: { look: Look; name: string; says: string[] };
  /** 손짓 없는 작은 그림(프로필의 방 문) */
  still?: boolean;
};

export function RoomView({ layout, photos, title, edit, walker, still = false }: Props) {
  const box = useRef<HTMLDivElement>(null);
  const cam = useRef<HTMLDivElement>(null);
  const world = useRef<HTMLDivElement>(null);
  const [at, setAt] = useState<Cell | null>(null);
  const grabbed = useRef(-1);

  const blocks = useMemo(() => blocksOf(layout), [layout]);
  const order = useMemo(
    () => drawOrder(layout.items, walker && at ? { ...at, w: CHAR_CELLS, h: CHAR_CELLS } : undefined),
    [layout.items, walker, at],
  );
  const editing = !!edit;
  useEffect(() => { if (editing) loadMask(); }, [editing]);

  const scale = () => VIEW.w / (world.current?.getBoundingClientRect().width || VIEW.w);
  const { onPointerDown, moved, reset, zoom } = usePanZoom(box, cam, edit && {
    begin: (e) => {
      // 눈에 보이는 가구를 먼저, 그림 사이 틈을 눌렀으면 윤곽으로
      const r = world.current!.getBoundingClientRect();
      const u = VIEW.w / r.width;
      const hit = (e.target as Element).closest<HTMLElement>("[data-i]");
      const i = itemAt(layout.items, order, (e.clientX - r.left) * u, (e.clientY - r.top) * u) ?? (hit ? Number(hit.dataset.i) : null);
      if (i === null) return false;
      grabbed.current = i;
      edit.onSelect(grabbed.current);
      return true;
    },
    move: (dx, dy) => { const s = scale(); edit.onDrag(grabbed.current, dx * s, dy * s); },
    end: edit.onDrop,
  }, edit && (() => edit.onSelect(null)));

  // 화살표 키로도 한 칸씩 옮긴다
  function onKey(e: KeyboardEvent, i: number) {
    const p = layout.items[i];
    const u = UNIT;
    const steps: Record<string, [number, number]> = onWall(p.id)
      ? { ArrowLeft: [-u, p.flip ? u / 2 : -u / 2], ArrowRight: [u, p.flip ? -u / 2 : u / 2], ArrowUp: [0, -u], ArrowDown: [0, u] }
      : { ArrowLeft: [-u, -u / 2], ArrowRight: [u, u / 2], ArrowUp: [u, -u / 2], ArrowDown: [-u, u / 2] };
    const d = steps[e.key];
    if (!d || !edit) return;
    e.preventDefault();
    edit.onSelect(i);
    edit.onDrag(i, d[0], d[1]);
    edit.onDrop(false);
  }

  const z = new Map(order.map((i, n) => [i, n + 1]));

  const bg = (id: string) => {
    const c = SPRITES[id]?.r;
    return c && <div className="room-bg" style={place(c[4], c[5], c[2], c[3])}><ItemSprite id={id} /></div>;
  };
  return (
    <div ref={box} className={still ? "room still" : "room"} data-testid={still ? undefined : "room"} role={still ? undefined : "group"}
      aria-label={still ? undefined : title ?? "방"} onPointerDown={still ? undefined : onPointerDown}>
      <div ref={cam} className="room-cam">
        <div ref={world} className="room-world" data-testid={still ? undefined : "room-world"}>
          {bg(layout.floor)}
          {bg(layout.wallpaper)}
          {layout.items.map((p, i) => {
            const s = SPRITES[p.id];
            if (!s) return null;
            const cut = (p.flip && s.l) || s.r;
            const [ax, ay] = anchorOf(p, liftOf(layout.items, i));
            const on = edit?.selected === i;
            const src = p.photo_id && s.photo ? photos[p.photo_id] : undefined;
            const style = { ...place(ax + cut[4], ay + cut[5], cut[2], cut[3]), zIndex: z.get(i) };
            const inner = <><ItemSprite id={p.id} flip={p.flip} />{src && <Photo p={p} cut={cut} src={src} />}</>;
            if (!edit) return <div key={i} className="room-item" style={style} data-testid={still ? undefined : `room-item-${p.id}`}>{inner}</div>;
            return (
              <button key={i} type="button" data-i={i} className={on ? `room-item on${edit.bad ? " bad" : ""}` : "room-item"} style={style}
                data-testid={`room-item-${p.id}`} data-at={`${boxOf(p).x},${boxOf(p).y}`} aria-label={`${edit.names[p.id] ?? p.id} 옮기기`} aria-pressed={on}
                onClick={(e) => e.detail === 0 && edit.onSelect(i)} onKeyDown={(e) => onKey(e, i)}>
                {inner}
                <svg className="room-hit" viewBox={`0 0 ${cut[2]} ${cut[3]}`} aria-hidden>
                  <polygon points={outlineOf(p).map(([x, y]) => `${x - cut[4]},${y - cut[5]}`).join(" ")} />
                </svg>
              </button>
            );
          })}
          {walker && <Walker {...walker} blocks={blocks} z={z.get(-1) ?? 1} still={still} onCell={setAt} />}
        </div>
      </div>
      {!still && (
        <div className="room-zoom">
          {moved && <button type="button" aria-label="처음 크기로" onClick={reset}><Icon name="fit" size={18} /></button>}
          <button type="button" aria-label="축소" onClick={() => zoom(1 / 1.5)}><Icon name="minus" size={18} /></button>
          <button type="button" aria-label="확대" onClick={() => zoom(1.5)}><Icon name="plus" size={18} /></button>
        </div>
      )}
    </div>
  );
}
