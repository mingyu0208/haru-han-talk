import type { ChatMessage } from "../api/types";

/** 받은 최근 쪽을 지금 목록에 합친다: 같은 id는 새 값(읽음 표시)으로 바꾸고, 새 것은 뒤에 붙인다. */
export function mergeMessages(cur: ChatMessage[], fresh: ChatMessage[]): ChatMessage[] {
  const byId = new Map(fresh.map((m) => [m.id, m]));
  const kept = cur.map((m) => byId.get(m.id) ?? m);
  const known = new Set(cur.map((m) => m.id));
  return [...kept, ...fresh.filter((m) => !known.has(m.id))];
}
