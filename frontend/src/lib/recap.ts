// 화면 가득 한 장씩 자동으로 넘기는 진행 규칙(스토리·피드 공용).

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
