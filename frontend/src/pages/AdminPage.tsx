import { useState, type FormEvent } from "react";
import { Link, Navigate, useParams } from "react-router";
import { api } from "../api/client";
import type { AdminPhoto, AdminSummary, AdminUser, AdminUserDetail, AuditItem } from "../api/types";
import { VISIBILITY_LABEL } from "../api/types";
import { useMe } from "../auth";
import { Avatar, BackBar, ErrorBox, Loading } from "../components/ui";
import { formatDay, relativeTime } from "../lib/date";
import { errorText, useLoad } from "../lib/hooks";

const enc = encodeURIComponent;
const day = (iso: string) => formatDay(iso.slice(0, 10), true);

/** 관리자 메뉴(ADMIN_HANDLES 아이디만). 서버도 관리자가 아니면 404를 준다. */
export function AdminPage() {
  const me = useMe();
  const [tab, setTab] = useState<"users" | "audit">("users");
  if (!me.is_admin) return <Navigate to="/" replace />;
  return (
    <div className="screen">
      <BackBar>관리</BackBar>
      <Summary />
      <div className="segment" role="tablist" style={{ margin: "14px 0 16px" }}>
        <button role="tab" aria-selected={tab === "users"} className={tab === "users" ? "on" : ""} onClick={() => setTab("users")}>회원</button>
        <button role="tab" aria-selected={tab === "audit"} className={tab === "audit" ? "on" : ""} onClick={() => setTab("audit")}>열람 기록</button>
      </div>
      {tab === "users" ? <Users /> : <Audit />}
    </div>
  );
}

function Summary() {
  const s = useLoad(() => api.get<AdminSummary>("/admin/summary"), []);
  if (!s.data) return s.error ? <ErrorBox text={errorText(s.error)} /> : null;
  return (
    <dl className="admin-summary" data-testid="admin-summary">
      <div><dd>{s.data.users}</dd><dt>전체 회원</dt></div>
      <div><dd>{s.data.joined_today}</dd><dt>오늘 가입</dt></div>
      <div><dd>{s.data.posted_today}</dd><dt>오늘 기록한 사람</dt></div>
    </dl>
  );
}

function Users() {
  const [input, setInput] = useState("");
  const [q, setQ] = useState("");
  const first = useLoad(
    () => api.get<{ users: AdminUser[]; next_cursor: string | null }>(`/admin/users${q ? `?q=${enc(q)}` : ""}`),
    [q],
  );
  const [extra, setExtra] = useState<AdminUser[]>([]);
  const [cursor, setCursor] = useState<string | null | undefined>(undefined);
  const next = cursor === undefined ? first.data?.next_cursor : cursor;
  const users = [...(first.data?.users ?? []), ...extra];

  function search(e: FormEvent) {
    e.preventDefault();
    setExtra([]);
    setCursor(undefined);
    setQ(input.trim());
  }
  async function more() {
    if (!next) return;
    const sep = q ? `?q=${enc(q)}&` : "?";
    const r = await api.get<{ users: AdminUser[]; next_cursor: string | null }>(`/admin/users${sep}cursor=${enc(next)}`);
    setExtra((x) => [...x, ...r.users]);
    setCursor(r.next_cursor);
  }

  return (
    <>
      <form onSubmit={search} className="input" style={{ marginBottom: 12 }}>
        <input aria-label="회원 찾기" placeholder="아이디나 이름 앞부분" value={input} maxLength={20}
          autoCapitalize="none" onChange={(e) => setInput(e.target.value)} />
      </form>
      {first.loading && <Loading />}
      {first.error && <ErrorBox text={errorText(first.error)} />}
      {first.data && !users.length && <p className="empty">찾는 회원이 없어요.</p>}
      <ul className="admin-list">
        {users.map((u) => (
          <li key={u.handle}>
            <Link to={`/admin/u/${enc(u.handle)}`} className="admin-user" data-testid="admin-user">
              <Avatar name={u.display_name} size="sm" />
              <div className="grow">
                <b>{u.display_name}</b> <span className="meta">@{u.handle}{u.is_private ? " · 비공개" : ""}</span>
                <div className="meta">
                  기록 {u.posts} · 가입 {day(u.created_at)} · 접속 {u.last_active ? relativeTime(u.last_active) : "없음"}
                </div>
              </div>
            </Link>
          </li>
        ))}
      </ul>
      {next && <button className="link" onClick={more}>더 보기</button>}
    </>
  );
}

function Audit() {
  const a = useLoad(() => api.get<{ items: AuditItem[] }>("/admin/audit"), []);
  if (a.loading) return <Loading />;
  if (a.error) return <ErrorBox text={errorText(a.error)} />;
  const items = a.data?.items ?? [];
  if (!items.length) return <p className="empty">아직 열람 기록이 없어요.</p>;
  return (
    <ul className="admin-list">
      {items.map((x, i) => (
        <li key={i} className="audit-row" data-testid="audit-row">
          <b>@{x.admin_handle}</b>님이 <b>@{x.target_handle}</b>님의 기록을 봤어요
          <div className="meta">{new Date(x.at).toLocaleString("ko-KR")}</div>
        </li>
      ))}
    </ul>
  );
}

/** 회원 상세: 그 회원의 모든 기록(나만 보기·친구 공개·숨김 포함). 볼 때마다 열람 기록이 남는다. */
export function AdminUserPage() {
  const me = useMe();
  const { handle = "" } = useParams();
  const d = useLoad(() => api.get<AdminUserDetail>(`/admin/users/${enc(handle)}`), [handle]);
  const [open, setOpen] = useState<AdminPhoto | null>(null);
  if (!me.is_admin) return <Navigate to="/" replace />;
  return (
    <div className="screen">
      <BackBar>@{handle}</BackBar>
      {d.loading && <Loading />}
      {d.error && <ErrorBox text={errorText(d.error)} />}
      {d.data && (
        <>
          <p className="meta">
            {d.data.user.display_name} · 기록 {d.data.user.posts} · 가입 {day(d.data.user.created_at)}
            {d.data.user.is_private ? " · 비공개 계정" : ""}
          </p>
          {!d.data.photos.length && <p className="empty">기록이 없어요.</p>}
          <div className="admin-grid">
            {d.data.photos.map((p) => (
              <button key={p.id} className="admin-photo" data-testid="admin-photo" onClick={() => setOpen(p)}>
                <img src={p.thumb_url} alt={p.label ?? "사진"} loading="lazy" />
                <span className="admin-tag">{p.visibility === "hidden" ? "숨김" : VISIBILITY_LABEL[p.visibility]}</span>
                <span className="meta">{formatDay(p.date)}</span>
              </button>
            ))}
          </div>
        </>
      )}
      {open && (
        <div className="room-dialog-back" onClick={() => setOpen(null)}>
          <div className="room-dialog" role="dialog" aria-modal="true" aria-label={open.label ?? "사진"} onClick={(e) => e.stopPropagation()}>
            {open.media_type === "video" && open.video_url
              ? <video src={open.video_url} poster={open.image_url} controls playsInline style={{ width: "100%" }} />
              : <img src={open.image_url} alt={open.label ?? "사진"} style={{ width: "100%" }} />}
            <p className="meta">{formatDay(open.date)} · {open.label ?? "이름 없음"}</p>
            <button className="btn ghost wide" onClick={() => setOpen(null)}>닫기</button>
          </div>
        </div>
      )}
    </div>
  );
}
