import { useEffect, useState } from "react";
import { useNavigate } from "react-router";
import { api } from "../api/client";
import type { Notification, Page, Photo } from "../api/types";
import { useMe } from "../auth";
import { Avatar, ErrorBox, Loading, MeButton, MoreButton } from "../components/ui";
import { relativeTime } from "../lib/date";
import { errorText, useLoad } from "../lib/hooks";

const TEXT: Record<Notification["type"], string> = {
  follow_request: "님이 팔로우를 요청했어요",
  follow_accepted: "님이 팔로우 요청을 수락했어요",
  like: "님이 내 기록을 좋아해요",
  comment: "님이 내 기록에 댓글을 남겼어요",
};

export function NotificationsPage() {
  const me = useMe();
  const nav = useNavigate();
  const first = useLoad(() => api.get<Page<"notifications", Notification>>("/me/notifications"), []);
  const [extra, setExtra] = useState<Notification[]>([]);
  const [cursor, setCursor] = useState<string | null | undefined>(undefined);
  const [msg, setMsg] = useState("");
  const list = [...(first.data?.notifications ?? []), ...extra];
  const next = cursor === undefined ? first.data?.next_cursor : cursor;

  // 목록을 열면 받아 온 알림을 읽음으로 바꾼다(화면에는 이번에 새로 온 것을 표시한 채로 둔다)
  useEffect(() => {
    const ids = first.data?.notifications.filter((n) => !n.read).map((n) => n.id) ?? [];
    if (ids.length) api.post("/me/notifications/read", { ids }).catch(() => {});
  }, [first.data]);

  async function open(n: Notification) {
    if (n.type === "follow_request") return nav("/friends");
    if (n.type === "follow_accepted") return nav(`/u/${encodeURIComponent(n.actor.handle)}`);
    if (!n.photo_id) return;
    try {
      // 좋아요·댓글 알림은 내 사진에 대한 것 → 사진의 날짜로 내 날짜 상세를 연다
      const p = await api.get<Photo>(`/photos/${n.photo_id}`);
      nav(`/u/${encodeURIComponent(me.handle)}/day/${p.taken_date}`);
    } catch (e) {
      setMsg(errorText(e));
    }
  }

  async function readAll() {
    await api.post("/me/notifications/read", {}).catch(() => {});
    first.setData((d) => d && { ...d, notifications: d.notifications.map((n) => ({ ...n, read: true })) });
    setExtra((x) => x.map((n) => ({ ...n, read: true })));
  }

  return (
    <div className="screen">
      <div className="bar">
        <h1 className="display grow">알림</h1>
        {list.some((n) => !n.read) && <button className="link" onClick={readAll}>모두 읽음</button>}
        <MeButton />
      </div>
      {first.loading && <Loading />}
      {first.error && <ErrorBox text={errorText(first.error)} onRetry={first.reload} />}
      {msg && <ErrorBox text={msg} />}
      {first.data && !list.length && <p className="empty">새 알림이 없어요. 친구가 좋아요나 댓글을 남기면 여기에 와요.</p>}
      {list.map((n) => (
        <button key={n.id} className={n.read ? "notif" : "notif unread"} onClick={() => open(n)} data-testid="notification">
          <Avatar name={n.actor.display_name} url={n.actor.avatar_url} />
          <div className="txt">
            <b>{n.actor.display_name}</b>{TEXT[n.type] ?? "님의 새 소식이 있어요"}
            <div className="meta">{relativeTime(n.created_at)}</div>
          </div>
        </button>
      ))}
      {next && (
        <MoreButton onMore={async () => {
          const r = await api.get<Page<"notifications", Notification>>(`/me/notifications?cursor=${encodeURIComponent(next)}`);
          setExtra((x) => [...x, ...r.notifications]);
          setCursor(r.next_cursor);
        }} />
      )}
    </div>
  );
}
