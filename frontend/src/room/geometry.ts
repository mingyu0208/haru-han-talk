// 방 판 칸 계산. 규칙은 서버(backend/app/room/catalog.py)와 같다: 12×9칸, 위 3줄 벽, 아래 6줄 바닥.
export const GRID_W = 12;
export const GRID_H = 9;
export const WALL_ROWS = 3;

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
