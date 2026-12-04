import { describe, expect, it } from "vitest";
import { clampInto, firstFree, fits, snap } from "./geometry";
import { ART_PX, PALETTE, SPRITES } from "./sprites";

describe("방 칸 계산", () => {
  it("종류별 자리: 가구는 바닥(3~8줄), 벽 소품·액자는 벽(0~2줄), 판 밖은 안 됨", () => {
    expect(fits("furniture", 1, 4, 3, 2)).toBe(true);
    expect(fits("furniture", 1, 2, 1, 1)).toBe(false);
    expect(fits("furniture", 0, 8, 1, 2)).toBe(false);
    expect(fits("wall", 0, 0, 2, 2)).toBe(true);
    expect(fits("wall", 0, 2, 1, 2)).toBe(false);
    expect(fits("frame", 11, 0, 1, 1)).toBe(true);
    expect(fits("furniture", 10, 4, 3, 1)).toBe(false);
    expect(fits("furniture", -1, 4, 1, 1)).toBe(false);
  });

  it("판 밖으로 끌면 들어갈 수 있는 가장 가까운 칸으로", () => {
    expect(clampInto("furniture", 11, 0, 3, 2)).toEqual({ x: 9, y: 3 });
    expect(clampInto("wall", -3, 7, 2, 2)).toEqual({ x: 0, y: 1 });
    expect(clampInto("furniture", 4, 5, 1, 1)).toEqual({ x: 4, y: 5 });
  });

  it("화면 좌표를 칸으로", () => {
    expect(snap(37, 16)).toBe(2);
    expect(snap(7, 16)).toBe(0);
    expect(snap(-5, 16)).toBe(-1);
  });

  it("새로 놓을 자리는 언제나 놓을 수 있는 칸", () => {
    for (const [kind, w, h] of [["furniture", 3, 2], ["wall", 2, 2], ["frame", 1, 1], ["furniture", 2, 3]] as const) {
      const p = firstFree(kind, w, h, []);
      expect(fits(kind, p.x, p.y, w, h)).toBe(true);
    }
  });
});

// 서버 목록(backend/app/room/catalog.py)과 같은 id. 그림이 빠지면 방에 점선 상자가 보인다.
const CATALOG_IDS: Record<string, [number, number]> = {
  wp_mint: [1, 1], wp_sky: [1, 1], wp_stars: [1, 1], fl_wood: [1, 1], fl_tile: [1, 1], fl_cloud: [1, 1],
  bed: [3, 2], desk: [2, 2], chair: [1, 1], rug: [3, 2], frame_s: [1, 1], window: [2, 2],
  plant: [1, 1], sofa: [3, 2], lamp: [1, 2], trophy: [1, 1], clock: [1, 1], frame_l: [2, 2],
  bookshelf: [2, 3], vending: [2, 3],
};

describe("픽셀 그림", () => {
  it("목록의 모든 아이템에 크기가 맞는 그림이 있다", () => {
    expect(Object.keys(SPRITES).sort()).toEqual(Object.keys(CATALOG_IDS).sort());
    for (const [id, [w, h]] of Object.entries(CATALOG_IDS)) {
      const s = SPRITES[id];
      expect(s.rows.length, id).toBe(h * ART_PX);
      for (const r of s.rows) expect(r.length, id).toBe(w * ART_PX);
    }
  });

  it("쓰인 색은 모두 팔레트에 있다", () => {
    for (const [id, s] of Object.entries(SPRITES)) {
      for (const ch of s.rows.join("")) if (ch !== ".") expect(PALETTE[ch], `${id}:${ch}`).toBeTruthy();
    }
  });

  it("액자는 사진이 들어갈 자리를 가진다", () => {
    expect(SPRITES.frame_s.photo).toBeTruthy();
    expect(SPRITES.frame_l.photo).toBeTruthy();
  });
});
