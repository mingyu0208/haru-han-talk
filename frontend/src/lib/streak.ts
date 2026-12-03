/** 연속 기록(🔥) 화면 도우미. 계산 자체는 서버(GET /me/streak)가 한다. */

const MILESTONES = [7, 30, 100, 365];

export const isMilestone = (n: number) => MILESTONES.includes(n);

/** 숫자가 올라가는 순간의 진동(웅-웅-웅). 아이폰 사파리는 진동을 지원하지 않는다. */
export const vibratePattern = (n: number) => (isMilestone(n) ? [80, 50, 80, 50, 80, 50, 400] : [60, 40, 60, 40, 180]);

export function headline(n: number): string {
  if (n === 1) return "첫 기록! 내일도 만나요";
  if (isMilestone(n)) return `🎉 ${n}일 달성!`;
  return `🔥 ${n}일 연속 기록!`;
}

export const WEEKDAYS = ["월", "화", "수", "목", "금", "토", "일"];

export const reducedMotion = () => typeof matchMedia === "function" && matchMedia("(prefers-reduced-motion: reduce)").matches;
