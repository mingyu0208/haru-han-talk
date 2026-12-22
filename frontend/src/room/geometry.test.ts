import { describe, expect, it } from "vitest";
import catalogPy from "../../../backend/app/room/catalog.py?raw";
import characterPy from "../../../backend/app/room/character.py?raw";
import type { PartDef } from "../api/types";
import { CLOTH_COLORS, DEFAULT_LOOK, HAIR_COLORS, layersOf, randomLook, SKINS } from "./character";
import { LAYERS, PALETTE } from "./character.gen";
import type { RoomPlaced } from "../api/types";
import { clampCam, zoomAt } from "./usePanZoom";
import { anchorOf, boxOf, collides, dragged, drawOrder, firstSpot, FLOOR_N, liftOf, nearestFree, pathTo, ridersOf, standable, startCell, WALL_ROWS } from "./geometry";
import { ATLAS, SPRITES, UNIT } from "./sprites.gen";

const at = (id: string, x: number, y: number, flip = false): RoomPlaced => ({ id, x, y, flip, photo_id: null });

describe("아이소메트릭 방의 자리", () => {
  it("돌려 놓으면 너비와 깊이가 바뀐다(벽 소품은 그대로)", () => {
    expect(boxOf(at("bed", 1, 2))).toEqual({ x: 1, y: 2, w: 4, h: 6 });
    expect(boxOf(at("bed", 1, 2, true))).toEqual({ x: 1, y: 2, w: 6, h: 4 });
    expect(boxOf(at("poster", 1, 2, true))).toEqual({ x: 1, y: 2, w: 3, h: 4 });
  });

  it("끈 방향대로 간다: 한 칸은 화면에서 옆으로 8, 아래로 4", () => {
    const chair = at("chair", 5, 5);
    expect(dragged(chair, 8, 4)).toMatchObject({ x: 6, y: 5 });
    expect(dragged(chair, -8, 4)).toMatchObject({ x: 5, y: 6 });
    expect(dragged(chair, 0, 16)).toMatchObject({ x: 7, y: 7 });
    expect(dragged(chair, 0, 999)).toMatchObject({ x: 10, y: 10 }); // 방 밖으로는 못 나간다
  });

  it("벽 소품을 모서리 너머로 끌면 반대쪽 벽에 걸린다", () => {
    const p = at("frame_s", 0, 3); // 오른쪽 벽의 맨 왼쪽
    expect(dragged(p, 16, 8)).toEqual({ x: 2, y: 3, flip: false });
    expect(dragged(p, -40, 0).flip).toBe(true);
    expect(dragged({ ...p, flip: true, x: 9 }, 60, 0).flip).toBe(false);
  });

  it("끌어서 놓은 화면 자리가 끈 거리와 같다(어느 벽이든)", () => {
    for (const p of [at("window", 3, 2), at("window", 3, 2, true), at("desk", 2, 2), at("desk", 2, 2, true)]) {
      const wall = p.id === "window";
      const [dx, dy] = wall ? [16, p.flip ? 0 : 16] : [16, 8];
      const [x0, y0] = anchorOf(p);
      const [x1, y1] = anchorOf({ ...p, ...dragged(p, dx, dy) });
      expect([x1 - x0, y1 - y0]).toEqual([dx, dy]);
    }
  });
});

describe("부딪침과 올려놓기", () => {
  it("가구끼리는 겹치지 못하고, 러그 위에는 놓을 수 있다", () => {
    expect(collides([at("bed", 0, 0), at("chair", 3, 5)], 1)).toBe(true);
    expect(collides([at("bed", 0, 0), at("chair", 4, 5)], 1)).toBe(false);
    expect(collides([at("rug", 0, 0), at("chair", 2, 2)], 1)).toBe(false);
  });
  it("벽 소품은 같은 벽에서만 부딪친다", () => {
    expect(collides([at("window", 2, 2), at("poster", 3, 2)], 1)).toBe(true);
    expect(collides([at("window", 2, 2), at("poster", 3, 2, true)], 1)).toBe(false);
  });
  it("작은 것은 침대 위에 올라가고, 침대를 옮길 때 따라갈 수 있게 알려 준다", () => {
    const items = [at("bed", 0, 0), at("teddy", 1, 3), at("chair", 1, 3)];
    expect(collides(items.slice(0, 2), 1)).toBe(false);
    expect(liftOf(items, 1)).toBe(SPRITES.bed.top![4]);
    expect(ridersOf(items, 0)).toEqual([1]);
    expect(collides([items[0], items[2]], 1)).toBe(true); // 의자는 올릴 수 없다
    expect(collides([items[0], at("teddy", 3, 5)], 1)).toBe(true); // 반쯤 걸치면 안 된다
  });
  it("새로 놓을 자리는 비어 있고, 꽉 차면 없다고 알려 준다", () => {
    const items: RoomPlaced[] = [];
    for (let i = 0; i < 30; i++) {
      const s = firstSpot(items, "tree");
      if (!s) break;
      items.push({ id: "tree", ...s, photo_id: null });
      expect(collides(items, i)).toBe(false);
    }
    expect(firstSpot(items, "tree")).toBeNull();
    expect(items.length).toBeGreaterThan(2);
    expect(nearestFree([at("poster", 0, 0)], "poster", { x: 0, y: 0, flip: false })).not.toEqual({ x: 0, y: 0, flip: false });
  });
});

describe("앞뒤 순서", () => {
  it("러그 → 벽 → 가구, 앞에 있는 가구가 나중에 그려진다", () => {
    const items = [at("chair", 6, 6), at("window", 1, 1), at("bed", 0, 0), at("rug", 4, 4), at("teddy", 1, 3)];
    expect(drawOrder(items)).toEqual([3, 1, 2, 4, 0]);
  });
  it("긴 가구 뒤와 앞에 선 캐릭터", () => {
    const items = [at("sofa", 0, 5)]; // x 0~6, y 5~8
    expect(drawOrder(items, { x: 4, y: 3, w: 2, h: 2 })).toEqual([-1, 0]);
    expect(drawOrder(items, { x: 0, y: 8, w: 2, h: 2 })).toEqual([0, -1]);
  });
});

describe("캐릭터가 다니는 길", () => {
  const wall = { x: 5, y: 0, w: 1, h: 10 }; // 맨 앞 두 줄만 비어 있다
  it("가구와 겹치는 칸에는 서지 않고, 돌아서 한 칸씩 간다", () => {
    const free = standable([wall]);
    expect(free).not.toContainEqual({ x: 4, y: 2 }); // 두 칸을 차지해 오른발이 닿는다
    expect(free).toContainEqual({ x: 3, y: 2 });
    const path = pathTo({ x: 2, y: 8 }, { x: 7, y: 8 }, free);
    expect(path.at(-1)).toEqual({ x: 7, y: 8 });
    expect(path.some((c) => c.y === 10)).toBe(true);
    let prev = { x: 2, y: 8 };
    for (const c of path) {
      expect(Math.abs(c.x - prev.x) + Math.abs(c.y - prev.y)).toBe(1);
      expect(free).toContainEqual(c);
      prev = c;
    }
  });
  it("막힌 곳으로는 가지 않고, 빈 칸이 없어도 방 안에 선다", () => {
    expect(pathTo({ x: 2, y: 6 }, { x: 8, y: 6 }, standable([{ ...wall, h: 12 }]))).toEqual([]);
    expect(startCell([])).toEqual({ x: 10, y: 10 });
  });
});

describe("확대와 이동", () => {
  it("손가락이 짚은 곳을 붙잡은 채 커진다", () => {
    const c = zoomAt({ k: 1, x: 0, y: 0 }, 2, 100, 50);
    expect(c).toEqual({ k: 2, x: -100, y: -50 });
    expect((100 - c.x) / c.k).toBe(100);
  });
  it("아무리 끌어도 방이 화면을 벗어나지 않고, 배율에 한계가 있다", () => {
    for (const v of [-9999, 9999]) {
      for (const k of [0.7, 1, 3]) {
        const c = clampCam({ k, x: v, y: v }, 300, 400);
        expect(c.x).toBeLessThan(300 * 0.7);
        expect(c.x + 300 * k).toBeGreaterThan(300 * 0.3);
      }
    }
    expect(clampCam({ k: 50, x: 0, y: 0 }, 300, 300).k).toBe(5);
  });
});

/** 서버 목록에서 id와 크기를 읽는다: Item("bed", "furniture", "침대", 4, 3, ...) */
const items = [...catalogPy.matchAll(/^ {4}Item\("(\w+)", "\w+", "[^"]+"(?:, (\d+), (\d+))?/gm)]
  .map((m) => [m[1], Number(m[2] ?? 1), Number(m[3] ?? 1)] as const);
const parts = [...characterPy.matchAll(/^ {4}Part\("(\w+)", "(\w+)"/gm)].map((m) => ({ id: m[1], slot: m[2] }));

describe("방 그림", () => {
  it("서버 목록의 모든 아이템에 크기가 같은 그림이 있다", () => {
    expect(items.length).toBeGreaterThan(40);
    expect(Object.keys(SPRITES).sort()).toEqual(items.map((i) => i[0]).sort());
    for (const [id, w, h] of items) expect([SPRITES[id].w, SPRITES[id].h], id).toEqual([w, h]);
    expect(catalogPy).toContain(`FLOOR_N, WALL_ROWS = ${FLOOR_N}, ${WALL_ROWS}`);
  });

  it("놓는 아이템은 양쪽 벽 방향 그림이 있고, 모두 아틀라스 안에 있다", () => {
    for (const [id, s] of Object.entries(SPRITES)) {
      if (!/^(wp|fl)_/.test(id)) expect(s.l, id).toBeTruthy();
      for (const c of [s.r, s.l]) if (c) expect(c[0] >= 0 && c[1] >= 0 && c[0] + c[2] <= ATLAS.w && c[1] + c[3] <= ATLAS.h, id).toBe(true);
    }
  });

  it("액자는 사진이 들어갈 자리를 가진다", () => {
    for (const id of ["frame_s", "frame_l"]) {
      const [x0, z0, x1, z1] = SPRITES[id].photo!;
      expect(x0 > 0 && z0 > 0 && x1 < SPRITES[id].w * UNIT && z1 < SPRITES[id].h * UNIT).toBe(true);
    }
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

  it("쓰인 색은 모두 팔레트에 있다", () => {
    for (const [id, l] of Object.entries(LAYERS)) {
      for (const ch of new Set(l.rows.join(""))) if (!".1234".includes(ch)) expect(PALETTE[ch], `${id}:${ch}`).toBeTruthy();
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
