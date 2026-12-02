// 날짜는 서버와 같이 한국 시간(KST, UTC+9) 기준의 "YYYY-MM-DD" 문자열로 다룬다.
// Date 객체의 지역 시간대(사용자 PC 설정)에 기대지 않는다.

const KST_MS = 9 * 3600 * 1000;
export const WEEKDAYS = ["일", "월", "화", "수", "목", "금", "토"];

const pad = (n: number) => String(n).padStart(2, "0");

export function kstToday(now: Date = new Date()): string {
  return new Date(now.getTime() + KST_MS).toISOString().slice(0, 10);
}

export const monthOf = (day: string) => day.slice(0, 7);

export function addMonths(month: string, delta: number): string {
  const [y, m] = month.split("-").map(Number);
  const i = y * 12 + (m - 1) + delta;
  return `${Math.floor(i / 12)}-${pad((i % 12) + 1)}`;
}

/** 일요일 시작 달력 칸. 달에 속하지 않는 칸은 null. 길이는 7의 배수. */
export function monthGrid(month: string): (string | null)[] {
  const [y, m] = month.split("-").map(Number);
  const first = new Date(Date.UTC(y, m - 1, 1)).getUTCDay();
  const days = new Date(Date.UTC(y, m, 0)).getUTCDate();
  const cells: (string | null)[] = Array(first).fill(null);
  for (let d = 1; d <= days; d++) cells.push(`${month}-${pad(d)}`);
  while (cells.length % 7) cells.push(null);
  return cells;
}

export function weekdayOf(day: string): number {
  const [y, m, d] = day.split("-").map(Number);
  return new Date(Date.UTC(y, m - 1, d)).getUTCDay();
}

export function formatMonth(month: string): string {
  const [y, m] = month.split("-").map(Number);
  return `${y}년 ${m}월`;
}

export function formatDay(day: string, withYear = false): string {
  const [y, m, d] = day.split("-").map(Number);
  const w = WEEKDAYS[weekdayOf(day)];
  return withYear ? `${y}년 ${m}월 ${d}일 (${w})` : `${m}월 ${d}일 ${w}요일`;
}

export function shortDay(day: string): string {
  const [, m, d] = day.split("-").map(Number);
  return `${m}월 ${d}일`;
}

export function relativeTime(iso: string, now: Date = new Date()): string {
  const s = Math.max(0, (now.getTime() - new Date(iso).getTime()) / 1000);
  if (s < 60) return "방금";
  if (s < 3600) return `${Math.floor(s / 60)}분 전`;
  if (s < 86400) return `${Math.floor(s / 3600)}시간 전`;
  if (s < 86400 * 7) return `${Math.floor(s / 86400)}일 전`;
  return shortDay(kstToday(new Date(iso)));
}
