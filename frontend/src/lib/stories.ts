// 피드 스토리: 사람 사이 이동 규칙.

const SWIPE_PX = 50;

/** 옆으로 쓸기 방향. 왼쪽으로 쓸면 다음(1), 오른쪽은 이전(-1), 짧거나 세로 움직임이면 0 */
export function swipeDir(dx: number, dy: number): 1 | -1 | 0 {
  if (Math.abs(dx) < SWIPE_PX || Math.abs(dx) <= Math.abs(dy)) return 0;
  return dx < 0 ? 1 : -1;
}

/** 다음·이전 사람 번호. 마지막 사람 다음은 null(피드로 돌아감), 첫 사람 이전은 그대로 */
export function nextPerson(i: number, n: number, dir: 1 | -1): number | null {
  const j = i + dir;
  if (j >= n) return null;
  return Math.max(0, j);
}

/**
 * 피드(화면 가득 넘겨 보기)에서 다음·이전 묶음. 다음 묶음이 있으면 {to},
 * 끝인데 서버에 더 있으면 {load}(불러온 뒤 다음으로), 더 갈 곳이 없으면 null(그 자리에 멈춤).
 */
export function feedAdvance(at: number, len: number, hasMore: boolean, dir: 1 | -1): { to: number } | { load: true } | null {
  const j = at + dir;
  if (j < 0) return null;
  if (j < len) return { to: j };
  return hasMore ? { load: true } : null;
}
