import { describe, expect, it } from "vitest";
import { headline, isMilestone, vibratePattern } from "./streak";

describe("연속 기록 도우미", () => {
  it("고비 날: 7·30·100·365일", () => {
    for (const n of [7, 30, 100, 365]) expect(isMilestone(n)).toBe(true);
    for (const n of [0, 1, 8, 31, 366]) expect(isMilestone(n)).toBe(false);
  });

  it("진동 패턴: 평소 웅-웅-웅, 고비 날은 더 길게", () => {
    expect(vibratePattern(5)).toEqual([60, 40, 60, 40, 180]);
    expect(vibratePattern(30)).toEqual([80, 50, 80, 50, 80, 50, 400]);
  });

  it("문구", () => {
    expect(headline(1)).toBe("첫 기록! 내일도 만나요");
    expect(headline(5)).toBe("🔥 5일 연속 기록!");
    expect(headline(30)).toBe("🎉 30일 달성!");
  });
});
