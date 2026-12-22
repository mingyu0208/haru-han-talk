import type { RoomItemDef, RoomItems } from "../api/types";
import { Icon } from "../components/Icon";

/** 잠긴 아이템 아래 작은 글씨: 여는 조건과 지금 상태 */
export function lockText(unlock: RoomItemDef["unlock"], best: number, posts: number): string {
  if (unlock?.best_streak) return `연속 ${unlock.best_streak}일 (최고 ${best}일)`;
  if (unlock?.posts) return `기록 ${unlock.posts}개 (지금 ${posts}개)`;
  return "";
}

/** 친구가 없으면 "한 명 추가하면 전부 열려요". 저장하지 않은 것이 있을 수 있어 이동은 화면이 정한다 */
export function FriendUnlock({ defs, onGo }: { defs: RoomItems; onGo: () => void }) {
  if (defs.friend || [...defs.items, ...defs.parts].every((d) => d.unlocked)) return null;
  return (
    <button type="button" className="request-bar friend-unlock" onClick={onGo}>
      <Icon name="lock" size={18} /><span className="grow">친구 한 명만 생기면 모두 열려요</span><Icon name="chevron-right" size={18} />
    </button>
  );
}
