import { describe, expect, it } from "vitest";
import { slideMs, step, tapSide } from "./recap";

describe("스토리 진행", () => {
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
