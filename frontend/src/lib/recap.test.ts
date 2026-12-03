import { beforeEach, describe, expect, it } from "vitest";
import { isSeen, markSeen, recapCardMonth, slideMs, step, tapSide } from "./recap";

describe("모아보기 진행", () => {
  it("한 장 보여 주는 시간: 사진 2.5초, 영상은 길이대로 최대 4초·최소 1초", () => {
    expect(slideMs({ media_type: "image", duration_ms: null })).toBe(2500);
    expect(slideMs({ media_type: "video", duration_ms: 3000 })).toBe(3000);
    expect(slideMs({ media_type: "video", duration_ms: 9000 })).toBe(4000);
    expect(slideMs({ media_type: "video", duration_ms: null })).toBe(4000);
    expect(slideMs({ media_type: "video", duration_ms: 200 })).toBe(1000);
  });

  it("이전·다음: 첫 장에서 이전은 그대로, 마지막 다음은 마무리 화면(total)", () => {
    expect(step(0, 5, -1)).toBe(0);
    expect(step(2, 5, 1)).toBe(3);
    expect(step(4, 5, 1)).toBe(5);
    expect(step(5, 5, 1)).toBe(5);
    expect(step(5, 5, -1)).toBe(4);
  });

  it("누른 곳: 왼쪽 1/3 이전, 오른쪽 1/3 다음, 가운데는 없음", () => {
    expect(tapSide(10, 300)).toBe("prev");
    expect(tapSide(290, 300)).toBe("next");
    expect(tapSide(150, 300)).toBe("none");
  });
});

describe("새 달 카드", () => {
  // 테스트는 Node에서 돈다: 브라우저 localStorage 대신 Map으로 흉내
  beforeEach(() => {
    const m = new Map<string, string>();
    globalThis.localStorage = {
      getItem: (k: string) => m.get(k) ?? null,
      setItem: (k: string, v: string) => void m.set(k, v),
    } as Storage;
  });

  it("새 달 1~7일에만 지난달을 권한다", () => {
    const never = () => false;
    expect(recapCardMonth("2026-12-04", never)).toBe("2026-11");
    expect(recapCardMonth("2026-12-07", never)).toBe("2026-11");
    expect(recapCardMonth("2026-12-08", never)).toBeNull();
    expect(recapCardMonth("2027-01-02", never)).toBe("2026-12");
  });

  it("이미 본 달은 권하지 않는다", () => {
    expect(recapCardMonth("2026-12-04", (m) => m === "2026-11")).toBeNull();
  });

  it("본 달 기록은 저장된다", () => {
    expect(isSeen("2026-11")).toBe(false);
    markSeen("2026-11");
    expect(isSeen("2026-11")).toBe(true);
    expect(isSeen("2026-10")).toBe(false);
  });
});
