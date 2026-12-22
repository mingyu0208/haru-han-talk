import { useEffect } from "react";
import { Link } from "react-router";
import { api } from "../api/client";
import type { ChatSummary } from "../api/types";
import { Avatar, ErrorBox, Loading } from "../components/ui";
import { relativeTime } from "../lib/date";
import { errorText, useLoad } from "../lib/hooks";

const enc = encodeURIComponent;
const LIST_POLL_MS = 10_000;

/** 대화 탭: 대화한 사람(최근 순) + 아직 대화 안 한 맞팔 친구. 10초마다 새로 확인 */
export function ChatsPage() {
  const list = useLoad(() => api.get<{ chats: ChatSummary[] }>("/chats"), []);
  const { reload } = list;
  useEffect(() => {
    const t = window.setInterval(() => { if (document.visibilityState === "visible") reload(); }, LIST_POLL_MS);
    return () => window.clearInterval(t);
  }, [reload]);
  const chats = list.data?.chats ?? [];
  return (
    <div className="screen">
      <div className="bar"><h1 className="display grow">대화</h1></div>
      {list.loading && !list.data && <Loading />}
      {list.error && <ErrorBox text={errorText(list.error)} onRetry={list.reload} />}
      {list.data && !chats.length && (
        <p className="empty">서로 팔로우한 친구와 대화할 수 있어요. 프로필의 친구 찾기에서 친구를 찾아보세요.</p>
      )}
      <ul className="chat-list">
        {chats.map((c) => (
          <li key={c.handle}>
            <Link to={`/chats/${enc(c.handle)}`} className="chat-row" data-testid={`chat-${c.handle}`}>
              <Avatar name={c.display_name} url={c.avatar_url} />
              <div className="grow chat-row-text">
                <b>{c.display_name}</b>
                <span className="meta">
                  {c.last ? (c.last.mine ? "나: " : "") + (c.last.body ?? "사진") : "대화를 시작해 보세요"}
                </span>
              </div>
              <div className="chat-row-side">
                {c.last && <span className="meta">{relativeTime(c.last.at)}</span>}
                {c.unread > 0 && <span className="badge" data-testid="chat-unread" aria-label={`안 읽은 메시지 ${c.unread}개`}>{c.unread > 99 ? "99+" : c.unread}</span>}
              </div>
            </Link>
          </li>
        ))}
      </ul>
    </div>
  );
}
