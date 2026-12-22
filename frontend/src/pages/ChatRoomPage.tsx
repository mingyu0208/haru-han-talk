import { Fragment, useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import { Link, useParams } from "react-router";
import { api, ApiError } from "../api/client";
import type { ChatMessage, Profile } from "../api/types";
import { Icon } from "../components/Icon";
import { Avatar, BackBar, ErrorBox, Loading, MoreButton } from "../components/ui";
import { mergeMessages as merge } from "../lib/chat";
import { formatDay, kstToday } from "../lib/date";
import { errorText, useLoad } from "../lib/hooks";

const enc = encodeURIComponent;
const POLL_MS = 3000;
const dayOf = (m: ChatMessage) => kstToday(new Date(m.at));
type Page = { messages: ChatMessage[]; can_send: boolean };

/**
 * 1:1 대화방. 화면이 보이는 동안 3초마다 최근 메시지를 다시 받아(새 메시지·읽음 표시) 합친다.
 * 글은 React가 글자로만 그린다(HTML로 해석하지 않음).
 */
export function ChatRoomPage() {
  const { handle = "" } = useParams();
  const profile = useLoad(() => api.get<Profile>(`/users/${enc(handle)}`), [handle]);
  const [msgs, setMsgs] = useState<ChatMessage[]>([]);
  const [canSend, setCanSend] = useState(false);
  const [loaded, setLoaded] = useState(false);
  const [more, setMore] = useState(false);
  const [err, setErr] = useState("");
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const end = useRef<HTMLDivElement>(null);
  const lastSeen = useRef("");

  const poll = useCallback(async () => {
    try {
      const r = await api.get<Page>(`/chats/${enc(handle)}/messages`);
      setMsgs((cur) => merge(cur, r.messages));
      setCanSend(r.can_send);
      setLoaded(true);
      setMore((m) => m || r.messages.length >= 50);
      const lastTheirs = [...r.messages].reverse().find((m) => !m.mine);
      if (lastTheirs && !lastTheirs.read) await api.post(`/chats/${enc(handle)}/read`);
    } catch (e) {
      setErr(e instanceof ApiError && e.status === 404 ? "대화할 수 없는 사용자예요." : errorText(e));
      setLoaded(true);
    }
  }, [handle]);

  useEffect(() => {
    setMsgs([]);
    void poll();
    const t = window.setInterval(() => { if (document.visibilityState === "visible") void poll(); }, POLL_MS);
    return () => window.clearInterval(t);
  }, [poll]);

  // 새 메시지가 붙으면 맨 아래로
  const last = msgs[msgs.length - 1]?.id ?? "";
  useEffect(() => {
    if (last && last !== lastSeen.current) end.current?.scrollIntoView?.({ block: "end" });
    lastSeen.current = last;
  }, [last]);

  async function older() {
    if (!msgs.length) return;
    const r = await api.get<Page>(`/chats/${enc(handle)}/messages?before=${msgs[0].id}`);
    setMsgs((cur) => [...r.messages, ...cur]);
    setMore(r.messages.length >= 50);
  }

  async function sendText(e: FormEvent) {
    e.preventDefault();
    const body = text.trim();
    if (!body) return;
    setBusy(true);
    setErr("");
    try {
      const m = await api.post<ChatMessage>(`/chats/${enc(handle)}/messages`, { body });
      setMsgs((cur) => merge(cur, [m]));
      setText("");
    } catch (e2) {
      setErr(errorText(e2));
    } finally {
      setBusy(false);
    }
  }

  async function sendPhoto(f: File | undefined) {
    if (!f) return;
    setBusy(true);
    setErr("");
    try {
      const form = new FormData();
      form.append("file", f);
      const m = await api.upload<ChatMessage>(`/chats/${enc(handle)}/photo`, form);
      setMsgs((cur) => merge(cur, [m]));
    } catch (e2) {
      setErr(errorText(e2));
    } finally {
      setBusy(false);
    }
  }

  const name = profile.data?.display_name ?? handle;
  const lastMine = [...msgs].reverse().find((m) => m.mine);
  return (
    <div className="screen chat-room">
      <BackBar><Link to={`/u/${enc(handle)}`} className="chat-peer"><Avatar name={name} url={profile.data?.avatar_url} size="sm" /><b className="lead">{name}</b></Link></BackBar>
      {!loaded && <Loading />}
      {more && <MoreButton onMore={older}>이전 메시지 보기</MoreButton>}
      <div className="chat-msgs" aria-live="polite">
        {msgs.map((m, i) => (
          <Fragment key={m.id}>
          {dayOf(m) !== (i > 0 ? dayOf(msgs[i - 1]) : "") && <p className="chat-day">{formatDay(dayOf(m))}</p>}
          <div className={m.mine ? "msg mine" : "msg theirs"} data-testid={m.mine ? "bubble-mine" : "bubble-theirs"}>
            {m.thumb_url && (
              <a href={m.image_url ?? m.thumb_url} target="_blank" rel="noopener noreferrer">
                <img src={m.thumb_url} alt="보낸 사진" loading="lazy" />
              </a>
            )}
            {m.body && <span>{m.body}</span>}
            {m.mine && m.id === lastMine?.id && m.read && <small className="read">읽음</small>}
          </div>
          </Fragment>
        ))}
        {loaded && !msgs.length && !err && <p className="empty">{canSend ? "첫 메시지를 보내 보세요." : "아직 주고받은 메시지가 없어요."}</p>}
        <div ref={end} />
      </div>
      {err && <ErrorBox text={err} />}
      {loaded && !canSend && !err && <p className="note"><Icon name="lock" size={14} />서로 팔로우해야 보낼 수 있어요</p>}
      {canSend && (
        <form className="chat-input" onSubmit={sendText}>
          <label className="icon-btn" aria-label="사진 보내기">
            <Icon name="image" size={22} />
            <input type="file" accept="image/jpeg,image/png,image/webp,image/heic" hidden data-testid="chat-photo-input"
              disabled={busy} onChange={(e) => { void sendPhoto(e.target.files?.[0]); e.target.value = ""; }} />
          </label>
          <input aria-label="메시지" placeholder="메시지 보내기" value={text} maxLength={1000}
            onChange={(e) => setText(e.target.value)} />
          <button className="send" aria-label="보내기" disabled={busy || !text.trim()}><Icon name="send" size={22} /></button>
        </form>
      )}
    </div>
  );
}
