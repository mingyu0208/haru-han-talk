import { describe, expect, it } from "vitest";
import { feedAdvance, nextPerson, swipeDir } from "./stories";

describe("스토리 넘기기", () => {
  it("옆으로 쓸기: 가로 50px 이상이고 세로보다 크면. 왼쪽으로 쓸면 다음(1), 오른쪽은 이전(-1)", () => {
    expect(swipeDir(-80, 10)).toBe(1);
    expect(swipeDir(80, 10)).toBe(-1);
    expect(swipeDir(30, 0)).toBe(0);
    expect(swipeDir(-80, 120)).toBe(0);
  });

  it("다음 사람: 끝을 넘으면 null(피드로), 첫 사람에서 이전은 그대로", () => {
    expect(nextPerson(0, 3, 1)).toBe(1);
    expect(nextPerson(2, 3, 1)).toBeNull();
    expect(nextPerson(0, 3, -1)).toBe(0);
    expect(nextPerson(2, 3, -1)).toBe(1);
  });
});

describe("피드 넘기기", () => {
  it("다음 묶음, 끝이면 더 불러오기, 더 없으면 멈춤", () => {
    expect(feedAdvance(0, 3, false, 1)).toEqual({ to: 1 });
    expect(feedAdvance(2, 3, true, 1)).toEqual({ load: true });
    expect(feedAdvance(2, 3, false, 1)).toBeNull();
  });
  it("뒤로는 처음에서 멈춤", () => {
    expect(feedAdvance(0, 3, true, -1)).toBeNull();
    expect(feedAdvance(2, 3, false, -1)).toEqual({ to: 1 });
  });
});
