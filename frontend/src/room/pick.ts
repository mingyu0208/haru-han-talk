import type { RoomPlaced } from "../api/types";
import atlas from "./room-atlas.png";
import { anchorOf, liftOf, VIEW } from "./geometry";
import { ATLAS, SPRITES } from "./sprites.gen";

let alpha: Uint8ClampedArray | null = null;
let loading = false;

/** 그림의 투명도를 한 번 읽어 둔다. 실패하면 윤곽(다각형)으로 고른다 */
export function loadMask() {
  if (loading) return;
  loading = true;
  const img = new Image();
  img.onload = () => {
    const c = document.createElement("canvas");
    c.width = ATLAS.w;
    c.height = ATLAS.h;
    const g = c.getContext("2d");
    if (!g) return;
    g.drawImage(img, 0, 0);
    alpha = g.getImageData(0, 0, ATLAS.w, ATLAS.h).data;
  };
  img.src = atlas;
}

/** (x, y)그림 픽셀에 실제로 보이는 아이템. 그림이 칠해진 곳만 치고, 앞에 그려진 것부터 본다. 없으면 null */
export function itemAt(items: RoomPlaced[], order: number[], x: number, y: number): number | null {
  if (!alpha) return null;
  for (const i of [...order].reverse()) {
    const p = items[i];
    const s = p && SPRITES[p.id];
    if (!s) continue;
    const [u, v, w, h, dx, dy] = (p.flip && s.l) || s.r;
    const [ax, ay] = anchorOf(p, liftOf(items, i));
    const px = Math.floor(x - VIEW.ox - ax - dx), py = Math.floor(y - VIEW.oy - ay - dy);
    if (px >= 0 && py >= 0 && px < w && py < h && alpha[((v + py) * ATLAS.w + u + px) * 4 + 3] > 128) return i;
  }
  return null;
}
