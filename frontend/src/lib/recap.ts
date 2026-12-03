// 월말 모아보기: 화면 가득 한 장씩 자동으로 넘기는 진행 규칙.
import { api } from "../api/client";
import type { Me } from "../api/types";
import { addMonths, kstToday, monthOf } from "./date";

export const PHOTO_MS = 2500;
export const VIDEO_MAX_MS = 4000;
const MIN_MS = 1000;

/** 한 장을 보여 주는 시간. 사진 2.5초, 영상은 길이대로 1~4초(재생이 실패해도 이 시간 뒤엔 넘어간다). */
export function slideMs(item: { media_type: string; duration_ms: number | null }): number {
  if (item.media_type !== "video") return PHOTO_MS;
  return Math.max(MIN_MS, Math.min(item.duration_ms ?? VIDEO_MAX_MS, VIDEO_MAX_MS));
}

/** 이전·다음. total번은 마무리 화면이다. */
export function step(index: number, total: number, dir: 1 | -1): number {
  return Math.max(0, Math.min(index + dir, total));
}

/** 화면을 누른 곳: 왼쪽 1/3 이전, 오른쪽 1/3 다음. */
export function tapSide(x: number, width: number): "prev" | "next" | "none" {
  if (x < width / 3) return "prev";
  if (x > (width * 2) / 3) return "next";
  return "none";
}

/**
 * 새 달 1~7일이면 아직 안 본 지난달(YYYY-MM). seenMonth는 계정에 저장된 '마지막으로 본 달'
 * (브라우저 저장소는 보안 규칙상 쓰지 않는다). 기록이 있는지는 화면이 따로 확인한다.
 */
export function recapCardMonth(today: string, seenMonth: string | null): string | null {
  if (Number(today.slice(8, 10)) > 7) return null;
  const prev = addMonths(today.slice(0, 7), -1);
  return seenMonth !== null && prev <= seenMonth ? null : prev;
}

/** 모아보기 카드를 본 달로 기록(다 지난 달만). 계정에 저장돼 다른 기기에서도 다시 안 뜬다. */
export async function saveSeen(month: string, setMe: (me: Me) => void): Promise<void> {
  if (month >= monthOf(kstToday())) return;
  try {
    setMe(await api.patch<Me>("/me", { recap_seen_month: month }));
  } catch {
    /* 저장에 실패해도 카드가 한 번 더 뜰 뿐이다 */
  }
}
