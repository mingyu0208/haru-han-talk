import { describe, expect, it } from "vitest";
import catalogPy from "../../../backend/app/room/catalog.py?raw";
import characterPy from "../../../backend/app/room/character.py?raw";
import type { PartDef } from "../api/types";
import { CLOTH_COLORS, DEFAULT_LOOK, HAIR_COLORS, layersOf, randomLook, SKINS } from "./character";
import { LAYERS } from "./character.gen";
import { clampInto, firstFree, fits, pathTo, snap, standable, startCell } from "./geometry";
import { ART_PX, PALETTE, SPRITES } from "./sprites.gen";

describe("방 칸 계산", () => {
  it("종류별 자리: 가구는 바닥(5~12줄), 벽 소품·액자는 벽(0~4줄), 판 밖은 안 됨", () => {
    expect(fits("furniture", 1, 5, 3, 2)).toBe(true);
    expect(fits("furniture", 1, 4, 1, 1)).toBe(false);
    expect(fits("furniture", 0, 12, 1, 2)).toBe(false);
    expect(fits("wall", 0, 3, 2, 2)).toBe(true);
    expect(fits("wall", 0, 4, 1, 2)).toBe(false);
    expect(fits("frame", 11, 0, 1, 1)).toBe(true);
    expect(fits("furniture", 10, 6, 3, 1)).toBe(false);
    expect(fits("furniture", -1, 6, 1, 1)).toBe(false);
  });

  it("판 밖으로 끌면 들어갈 수 있는 가장 가까운 칸으로", () => {
    expect(clampInto("furniture", 11, 0, 3, 2)).toEqual({ x: 9, y: 5 });
    expect(clampInto("wall", -3, 7, 2, 2)).toEqual({ x: 0, y: 3 });
    expect(clampInto("furniture", 4, 6, 1, 1)).toEqual({ x: 4, y: 6 });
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

describe("캐릭터가 다니는 길", () => {
  const wall = { x: 4, y: 5, w: 1, h: 7 }; // 왼쪽과 오른쪽을 가르는 가구. 맨 앞줄만 비어 있다
  it("가구와 겹치는 칸에는 서지 않는다", () => {
    const free = standable([wall]);
    expect(free).not.toContainEqual({ x: 3, y: 6 }); // 캐릭터 너비 2칸이라 오른발이 닿음
    expect(free).toContainEqual({ x: 2, y: 6 });
    expect(free).toContainEqual({ x: 5, y: 6 });
  });
  it("가구를 돌아서 한 칸씩 간다", () => {
    const free = standable([wall]);
    const path = pathTo({ x: 2, y: 11 }, { x: 5, y: 11 }, free);
    expect(path.at(-1)).toEqual({ x: 5, y: 11 });
    expect(path.some((c) => c.y === 12)).toBe(true);
    let prev = { x: 2, y: 11 };
    for (const c of path) {
      expect(Math.abs(c.x - prev.x) + Math.abs(c.y - prev.y)).toBe(1);
      expect(free).toContainEqual(c);
      prev = c;
    }
  });
  it("막힌 곳으로는 가지 않고, 빈 칸이 없어도 방 안에 선다", () => {
    expect(pathTo({ x: 2, y: 6 }, { x: 8, y: 6 }, standable([{ ...wall, h: 8 }]))).toEqual([]);
    expect(startCell([])).toEqual({ x: 5, y: 12 });
  });
});

/** 서버 목록에서 id와 크기를 읽는다: Item("bed", "furniture", "침대", 4, 3, ...) */
const items = [...catalogPy.matchAll(/^ {4}Item\("(\w+)", "\w+", "[^"]+"(?:, (\d+), (\d+))?/gm)]
  .map((m) => [m[1], Number(m[2] ?? 1), Number(m[3] ?? 1)] as const);
const parts = [...characterPy.matchAll(/^ {4}Part\("(\w+)", "(\w+)"/gm)].map((m) => ({ id: m[1], slot: m[2] }));

describe("픽셀 그림", () => {
  it("서버 목록의 모든 아이템에 크기가 맞는 그림이 있다", () => {
    expect(items.length).toBeGreaterThan(40);
    expect(Object.keys(SPRITES).sort()).toEqual(items.map((i) => i[0]).sort());
    for (const [id, w, h] of items) {
      const s = SPRITES[id];
      if (/^(wp|fl)_/.test(id)) continue; // 무늬는 칸 크기와 상관없이 반복한다
      expect(s.rows.length, id).toBe(h * ART_PX);
      for (const r of s.rows) expect(r.length, id).toBe(w * ART_PX);
    }
  });

  it("쓰인 색은 모두 팔레트에 있다", () => {
    for (const [id, s] of Object.entries(SPRITES)) {
      for (const ch of new Set(s.rows.join(""))) if (ch !== ".") expect(PALETTE[ch], `${id}:${ch}`).toBeTruthy();
    }
  });

  it("액자는 사진이 들어갈 자리를 가진다", () => {
    expect(SPRITES.frame_s.photo).toBeTruthy();
    expect(SPRITES.frame_l.photo).toBeTruthy();
  });
});

describe("캐릭터", () => {
  it("서버 목록의 모든 모양이 서 있을 때와 걸을 때 그려진다", () => {
    expect(parts.length).toBeGreaterThan(35);
    for (const p of parts) {
      for (const step of [0, 1, 2] as const) {
        const drawn = layersOf({ ...DEFAULT_LOOK, [p.slot]: p.id }, step, false).filter(([id]) => id.startsWith(p.id) && LAYERS[id]);
        expect(drawn.length, `${p.id} ${step}`).toBeGreaterThan(0);
      }
    }
  });

  it("색 id가 서버와 같다", () => {
    const ids = (name: string) => [...characterPy.match(new RegExp(`${name} = \\{([^}]+)\\}`))![1].matchAll(/"(\w+)"/g)].map((m) => m[1]).sort();
    expect(Object.keys(SKINS).sort()).toEqual(ids("SKINS"));
    expect(Object.keys(HAIR_COLORS).sort()).toEqual(ids("HAIR_COLORS"));
    expect(Object.keys(CLOTH_COLORS).sort()).toEqual(ids("CLOTH_COLORS"));
  });

  it("무작위로 섞어도 잠긴 모양은 나오지 않는다", () => {
    const defs = parts.map((p, i) => ({ ...p, name: p.id, unlock: null, unlocked: i % 2 === 0 })) as PartDef[];
    const open = new Set(defs.filter((d) => d.unlocked).map((d) => d.id));
    for (let i = 0; i < 200; i++) {
      const l = randomLook(defs);
      for (const id of [l.hair, l.face, l.top, l.bottom, l.shoes, l.hat, l.glasses]) if (id) expect(open).toContain(id);
    }
  });
});
