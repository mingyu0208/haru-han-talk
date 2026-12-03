// 카메라에서 찍은 사진·영상을 올리기 화면으로 넘기는 임시 보관함(메모리에만, 새로고침하면 사라짐).
let pending: File[] = [];

export function setCaptures(files: File[]): void {
  pending = files;
}

/** 한 번 꺼내면 비운다(다시 들어와도 같은 파일이 또 올라가지 않게). */
export function takeCaptures(): File[] {
  const f = pending;
  pending = [];
  return f;
}

export const MAX_ITEMS = 5; // 한 번에 올릴 수 있는 사진·영상 수(서버 한도와 같음)
export const MAX_VIDEO_SECONDS = 60;
export const MAX_VIDEO_BYTES = 100 * 1024 * 1024;
export const VIDEO_TYPES = ["video/mp4", "video/quicktime", "video/webm"];
export const isVideo = (f: File) => f.type.startsWith("video/");
