import { describe, expect, it } from "vitest";
import { addMonths, kstToday, monthGrid, relativeTime } from "./date";

describe("날짜 도우미", () => {
  it("오늘은 한국 시간 기준이다(UTC 15시 = 다음 날 0시)", () => {
    expect(kstToday(new Date("2026-11-30T14:59:00Z"))).toBe("2026-11-30");
    expect(kstToday(new Date("2026-11-30T15:00:00Z"))).toBe("2026-12-01");
  });

  it("달력은 일요일부터 시작하고, 앞쪽 빈칸 수가 1일의 요일과 같다", () => {
    const g = monthGrid("2026-11"); // 2026-11-01 = 일요일
    expect(g.slice(0, 1)).toEqual(["2026-11-01"]);
    const d = monthGrid("2026-12"); // 2026-12-01 = 화요일
    expect(d.slice(0, 3)).toEqual([null, null, "2026-12-01"]);
    expect(d.filter(Boolean)).toHaveLength(31);
    expect(d.length % 7).toBe(0);
  });

  it("윤년 2월", () => {
    expect(monthGrid("2028-02").filter(Boolean)).toHaveLength(29);
  });

  it("월 이동은 연도를 넘는다", () => {
    expect(addMonths("2026-12", 1)).toBe("2027-01");
    expect(addMonths("2026-01", -1)).toBe("2025-12");
  });

  it("상대 시간", () => {
    const now = new Date("2026-12-03T10:00:00Z");
    expect(relativeTime("2026-12-03T09:59:30Z", now)).toBe("방금");
    expect(relativeTime("2026-12-03T09:50:00Z", now)).toBe("10분 전");
    expect(relativeTime("2026-12-03T07:00:00Z", now)).toBe("3시간 전");
    expect(relativeTime("2026-12-01T10:00:00Z", now)).toBe("2일 전");
  });
});
