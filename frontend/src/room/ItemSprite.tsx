import { memo } from "react";
import atlas from "./room-atlas.png";
import { ATLAS, SPRITES } from "./sprites.gen";

/** 방 그림 하나(가구·벽지·바닥). 그림 전체는 아틀라스 한 장이고, 필요한 부분만 보여 준다. */
export const ItemSprite = memo(function ItemSprite({ id, flip = false }: { id: string; flip?: boolean }) {
  const s = SPRITES[id];
  if (!s) return <span className="pixel-missing" aria-hidden />;
  const [x, y, w, h] = (flip && s.l) || s.r;
  // 안쪽 svg가 잘라 낸다: 바깥 비율이 달라도 옆 그림이 비치지 않는다
  return (
    <svg className="pixel" viewBox={`0 0 ${w} ${h}`} aria-hidden>
      <svg width={w} height={h} viewBox={`${x} ${y} ${w} ${h}`} overflow="hidden">
        <image href={atlas} width={ATLAS.w} height={ATLAS.h} />
      </svg>
    </svg>
  );
});
