// 아이소메트릭 방의 좌표 계산. 규칙은 서버(backend/app/room/catalog.py)와 같다.
// - 뒤쪽 모서리가 (0,0). x는 오른쪽 벽을, y는 왼쪽 벽을 따라 앞으로 온다. 바닥 12×12칸
// - 벽 소품은 x = 벽을 따라 왼→오, y = 위에서부터 줄. flip이면 왼쪽 벽
// - 바닥 가구는 flip이면 왼쪽 벽에 기댄 방향이라 너비와 깊이가 바뀐다
// - 화면(그림 픽셀): px = x - y, py = (x + y) / 2 - z
import type { RoomLayout, RoomPlaced } from "../api/types";
import { SPRITES, UNIT, WALL_TOP } from "./sprites.gen";

export const FLOOR_N = 12;
export const WALL_ROWS = 9;
const SIDE = FLOOR_N * UNIT;

/** 방 전체가 들어가는 그림 크기와 그 안에서 뒤쪽 모서리의 자리 */
export const VIEW = { w: 208, h: 194, ox: 104, oy: 88 };

export type Box = { x: number; y: number; w: number; h: number };
export type Cell = { x: number; y: number };
export type Spot = { x: number; y: number; flip: boolean };

export const project = (x: number, y: number, z: number): [number, number] => [x - y, (x + y) / 2 - z];

/** 벽에 거는 것인가: 그림이 액자 자리를 가졌거나 벽 소품 */
export const onWall = (id: string) => !!SPRITES[id]?.wall;
export const isFlat = (id: string) => !!SPRITES[id]?.flat;

/** 차지하는 칸(바닥이면 너비×깊이, 벽이면 너비×높이) */
export function boxOf(p: { id: string } & Spot): Box {
  const s = SPRITES[p.id] ?? { w: 1, h: 1 };
  return p.flip && !onWall(p.id) ? { x: p.x, y: p.y, w: s.h, h: s.w } : { x: p.x, y: p.y, w: s.w, h: s.h };
}

const maxSpot = (id: string, flip: boolean): Cell => {
  const b = boxOf({ id, x: 0, y: 0, flip });
  return { x: FLOOR_N - b.w, y: (onWall(id) ? WALL_ROWS : FLOOR_N) - b.h };
};

const clamp = (v: number, lo: number, hi: number) => Math.max(lo, Math.min(v, hi));
export function clampSpot(id: string, s: Spot): Spot {
  const m = maxSpot(id, s.flip);
  return { x: clamp(s.x, 0, m.x), y: clamp(s.y, 0, m.y), flip: s.flip };
}

/** 화면에서 (dx, dy)그림 픽셀만큼 끌었을 때의 자리. 벽 소품은 모서리를 넘어가면 반대쪽 벽으로 옮겨 간다 */
export function dragged(p: { id: string } & Spot, dx: number, dy: number): Spot {
  if (!onWall(p.id)) {
    return clampSpot(p.id, {
      x: p.x + Math.round((dx / UNIT + (2 * dy) / UNIT) / 2),
      y: p.y + Math.round(((2 * dy) / UNIT - dx / UNIT) / 2),
      flip: p.flip,
    });
  }
  // 두 벽 모두 윗변의 화면 높이는 |가운데에서의 거리| / 2 만큼 내려온다
  const half = (SPRITES[p.id].w * UNIT) / 2;
  const cx = p.x * UNIT + half - (p.flip ? SIDE : 0);
  const cy = Math.abs(cx) / 2 + p.y * UNIT;
  const nx = cx + dx;
  const flip = nx === 0 ? p.flip : nx < 0;
  return clampSpot(p.id, {
    x: Math.round((nx - half + (flip ? SIDE : 0)) / UNIT),
    y: Math.round((cy + dy - Math.abs(nx) / 2) / UNIT),
    flip,
  });
}

const hits = (a: Box, b: Box) => a.x < b.x + b.w && b.x < a.x + a.w && a.y < b.y + b.h && b.y < a.y + a.h;
const inside = (a: Box, b: Box) => a.x >= b.x && a.y >= b.y && a.x + a.w <= b.x + b.w && a.y + a.h <= b.y + b.h;

/** 가구 위에서 작은 것을 올릴 수 있는 자리 */
function topOf(p: RoomPlaced): (Box & { z: number }) | null {
  const t = SPRITES[p.id]?.top;
  if (!t) return null;
  const [x, y, w, h, z] = t;
  return p.flip ? { x: p.x + y, y: p.y + x, w: h, h: w, z } : { x: p.x + x, y: p.y + y, w, h, z };
}

/** 작은 것(q)이 가구(host) 위에 온전히 올라가 있으면 그 높이, 아니면 null */
function restsOn(host: RoomPlaced, q: RoomPlaced): number | null {
  const top = SPRITES[q.id]?.small ? topOf(host) : null;
  return top && inside(boxOf(q), top) ? top.z : null;
}

/** 가구 i 위에 올라가 있는 것들의 번호 */
export function ridersOf(items: RoomPlaced[], i: number): number[] {
  return items.flatMap((q, n) => (n !== i && !onWall(q.id) && restsOn(items[i], q) !== null ? [n] : []));
}

/** 놓인 높이(단위). 가구 위면 그 윗면 */
export function liftOf(items: RoomPlaced[], i: number): number {
  for (let n = 0; n < items.length; n++) {
    const z = n === i || onWall(items[n].id) ? null : restsOn(items[n], items[i]);
    if (z !== null) return z;
  }
  return 0;
}

/** 다른 아이템과 부딪치는가. 러그는 아무것과도 부딪치지 않고, 작은 것은 가구 위에 올릴 수 있다 */
export function collides(items: RoomPlaced[], i: number): boolean {
  const p = items[i];
  if (isFlat(p.id)) return false;
  const wall = onWall(p.id);
  return items.some((q, n) => {
    if (n === i || isFlat(q.id) || onWall(q.id) !== wall || (wall && q.flip !== p.flip)) return false;
    return hits(boxOf(p), boxOf(q)) && (wall || (restsOn(q, p) === null && restsOn(p, q) === null));
  });
}

/** want에서 가장 가까운, 부딪치지 않는 자리. 없으면 null. 벽 소품은 두 벽을 모두 본다 */
export function nearestFree(items: RoomPlaced[], id: string, want: Spot): Spot | null {
  let best: Spot | null = null;
  let bestScore = Infinity;
  for (const flip of onWall(id) ? [want.flip, !want.flip] : [want.flip]) {
    const m = maxSpot(id, flip);
    for (let y = 0; y <= m.y; y++) {
      for (let x = 0; x <= m.x; x++) {
        const score = Math.hypot(x - want.x, y - want.y) + (flip === want.flip ? 0 : 6);
        if (score >= bestScore) continue;
        if (collides([...items, { id, x, y, flip, photo_id: null }], items.length)) continue;
        best = { x, y, flip };
        bestScore = score;
      }
    }
  }
  return best;
}

/** 서랍에서 꺼낸 아이템을 처음 놓을 자리: 바닥은 가운데, 벽은 오른쪽 벽 가운데에서 가까운 빈 곳 */
export function firstSpot(items: RoomPlaced[], id: string): Spot | null {
  const m = maxSpot(id, false);
  return nearestFree(items, id, { x: Math.round(m.x / 2), y: onWall(id) ? Math.min(2, m.y) : Math.round(m.y / 2), flip: false });
}

/** 뒤에서 앞으로 그리는 순서. actor(캐릭터가 선 칸)는 -1번으로 들어간다. 겹치지 않는 상자는 앞뒤가 항상 정해진다 */
export function drawOrder(items: RoomPlaced[], actor?: Box): number[] {
  const all = items.map((_, i) => i);
  const flat = all.filter((i) => isFlat(items[i].id));
  const wall = all.filter((i) => onWall(items[i].id));
  const rest = all.filter((i) => !isFlat(items[i].id) && !onWall(items[i].id));
  const riders = new Map(rest.map((i) => [i, ridersOf(items, i)]));
  const riding = new Set([...riders.values()].flat());
  const boxes = new Map(rest.map((i) => [i, boxOf(items[i])]));
  let left = rest.filter((i) => !riding.has(i));
  if (actor) { boxes.set(-1, actor); left = [...left, -1]; }
  const behind = (a: Box, b: Box) => !hits(a, b) && (a.x + a.w <= b.x || a.y + a.h <= b.y) && !(b.x + b.w <= a.x || b.y + b.h <= a.y);
  const near = (i: number) => { const b = boxes.get(i)!; return b.x + b.y + (b.w + b.h) / 2; };
  const solid: number[] = [];
  while (left.length) {
    const ready = left.filter((i) => !left.some((j) => j !== i && behind(boxes.get(j)!, boxes.get(i)!)));
    const next = (ready.length ? ready : left).reduce((a, b) => (near(b) < near(a) ? b : a));
    solid.push(next, ...(riders.get(next) ?? []).sort((a, b) => near(a) - near(b)));
    left = left.filter((i) => i !== next);
  }
  return [...flat, ...wall, ...solid];
}

// ---------- 캐릭터 ----------
/** 캐릭터가 차지하는 바닥 칸 */
export const CHAR_CELLS = 2;

/** 캐릭터가 지나갈 수 없는 곳(러그·벽 소품 빼고) */
export function blocksOf(layout: RoomLayout): Box[] {
  return layout.items.filter((p) => !onWall(p.id) && !isFlat(p.id)).map(boxOf);
}

export function standable(blocks: Box[]): Cell[] {
  const out: Cell[] = [];
  for (let y = 0; y + CHAR_CELLS <= FLOOR_N; y++) {
    for (let x = 0; x + CHAR_CELLS <= FLOOR_N; x++) {
      if (!blocks.some((b) => hits({ x, y, w: CHAR_CELLS, h: CHAR_CELLS }, b))) out.push({ x, y });
    }
  }
  return out;
}

/** 처음 서 있을 자리: 방 가운데 앞쪽에서 가장 가까운 빈 칸. 빈 칸이 없으면 맨 앞 */
export function startCell(free: Cell[]): Cell {
  const want = { x: 6, y: 7 };
  const far = (c: Cell) => Math.hypot(c.x - want.x, c.y - want.y);
  return free.reduce<Cell | null>((a, c) => (!a || far(c) < far(a) ? c : a), null) ?? { x: FLOOR_N - CHAR_CELLS, y: FLOOR_N - CHAR_CELLS };
}

/** 빈 칸만 밟고 가는 가장 짧은 길(출발 칸 제외). 갈 수 없으면 빈 배열 */
export function pathTo(from: Cell, to: Cell, free: Cell[]): Cell[] {
  const key = (c: Cell) => `${c.x},${c.y}`;
  const open = new Set(free.map(key));
  const prev = new Map<string, Cell | null>([[key(from), null]]);
  const queue = [from];
  for (let i = 0; i < queue.length; i++) {
    const c = queue[i];
    if (key(c) === key(to)) {
      const path: Cell[] = [];
      for (let p: Cell | null | undefined = c; p && key(p) !== key(from); p = prev.get(key(p))) path.unshift(p);
      return path;
    }
    for (const [dx, dy] of [[1, 0], [-1, 0], [0, 1], [0, -1]]) {
      const n = { x: c.x + dx, y: c.y + dy };
      if (open.has(key(n)) && !prev.has(key(n))) { prev.set(key(n), c); queue.push(n); }
    }
  }
  return [];
}

// ---------- 아이템의 화면 자리 ----------
/** 아이템 기준점(뒤쪽 아래 모서리)의 화면 좌표. lift = 가구 위에 올려진 높이 */
export function anchorOf(p: RoomPlaced, lift = 0): [number, number] {
  if (!onWall(p.id)) return project(p.x * UNIT, p.y * UNIT, lift);
  const { w, h } = SPRITES[p.id];
  const z = WALL_TOP - (p.y + h) * UNIT;
  return p.flip ? project(0, SIDE - (p.x + w) * UNIT, z) : project(p.x * UNIT, 0, z);
}

/** 손가락이 닿는 모양(입체의 윤곽). 네모 그림의 빈 모서리가 뒤 가구를 가리지 않게 한다. 기준점에서의 좌표 */
export function outlineOf(p: RoomPlaced): [number, number][] {
  const s = SPRITES[p.id];
  const b = boxOf(p);
  const w = b.w * UNIT, d = b.h * UNIT;
  if (onWall(p.id)) {
    const at = (t: number, z: number) => (p.flip ? project(0, w - t, z) : project(t, 0, z));
    return [at(0, 0), at(0, d), at(w, d), at(w, 0)];
  }
  const t = s.tall;
  return [project(0, 0, t), project(w, 0, t), project(w, 0, 0), project(w, d, 0), project(0, d, 0), project(0, d, t)];
}
