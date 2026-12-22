// 방 판 칸 계산. 규칙은 서버(backend/app/room/catalog.py)와 같다: 12×13칸, 위 5줄 벽, 아래 8줄 바닥.
export const GRID_W = 12;
export const GRID_H = 13;
export const WALL_ROWS = 5;

export type PlaceKind = "furniture" | "wall" | "frame";

/** 아이템 전체가 들어가야 하는 줄 범위 [첫 줄, 끝 줄] */
export function allowedRows(kind: PlaceKind): [number, number] {
  return kind === "furniture" ? [WALL_ROWS, GRID_H - 1] : [0, WALL_ROWS - 1];
}

export function fits(kind: PlaceKind, x: number, y: number, w: number, h: number): boolean {
  const [top, bottom] = allowedRows(kind);
  return x >= 0 && x + w <= GRID_W && y >= top && y + h - 1 <= bottom;
}

const clamp = (v: number, lo: number, hi: number) => Math.max(lo, Math.min(v, hi));

/** 끌어서 판 밖으로 나가면 들어갈 수 있는 가장 가까운 칸으로 */
export function clampInto(kind: PlaceKind, x: number, y: number, w: number, h: number): { x: number; y: number } {
  const [top, bottom] = allowedRows(kind);
  return { x: clamp(x, 0, GRID_W - w), y: clamp(y, top, bottom - h + 1) };
}

/** 화면 좌표(px) → 칸 번호 */
export function snap(px: number, cell: number): number {
  return Math.floor(px / cell);
}

/** 서랍에서 새로 꺼낸 아이템을 놓을 자리: 가능한 칸 중 판 가운데에 가장 가까운 곳(겹쳐도 됨) */
export function firstFree(
  kind: PlaceKind, w: number, h: number,
  placed: { x: number; y: number }[],
): { x: number; y: number } {
  const [top, bottom] = allowedRows(kind);
  const cx = (GRID_W - w) / 2;
  const cy = (top + bottom - h + 1) / 2;
  const taken = new Set(placed.map((p) => `${p.x},${p.y}`));
  let best = { x: Math.round(cx), y: Math.round(cy) };
  let bestScore = Infinity;
  for (let y = top; y + h - 1 <= bottom; y++) {
    for (let x = 0; x + w <= GRID_W; x++) {
      // 같은 자리에 겹쳐 놓이지 않게 이미 있는 자리는 멀게 친다
      const score = Math.hypot(x - cx, y - cy) + (taken.has(`${x},${y}`) ? 100 : 0);
      if (score < bestScore) { bestScore = score; best = { x, y }; }
    }
  }
  return best;
}

/** 캐릭터 크기(칸). 발이 닿는 맨 아랫줄만 자리를 차지한다 */
export const CHAR_CELLS = { w: 2, h: 2.75 };

export type Box = { x: number; y: number; w: number; h: number };
export type Cell = { x: number; y: number };

/** 캐릭터가 설 수 있는 칸(발의 왼쪽 칸). blocks = 가구가 차지한 칸(러그는 빼고) */
export function standable(blocks: Box[]): Cell[] {
  const out: Cell[] = [];
  for (let y = WALL_ROWS; y < GRID_H; y++) {
    for (let x = 0; x + CHAR_CELLS.w <= GRID_W; x++) {
      if (!blocks.some((b) => x < b.x + b.w && x + CHAR_CELLS.w > b.x && y >= b.y && y < b.y + b.h)) out.push({ x, y });
    }
  }
  return out;
}

/** 처음 서 있을 자리: 방 가운데 앞쪽에서 가장 가까운 빈 칸. 빈 칸이 없으면 맨 앞 가운데 */
export function startCell(free: Cell[]): Cell {
  const want = { x: 5, y: 10 };
  const far = (c: Cell) => Math.hypot(c.x - want.x, c.y - want.y);
  return free.reduce<Cell | null>((a, c) => (!a || far(c) < far(a) ? c : a), null) ?? { x: 5, y: GRID_H - 1 };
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
