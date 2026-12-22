import { useState } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router";
import { api } from "../api/client";
import type { ListPhoto, Page, Profile, Room } from "../api/types";
import { useMe } from "../auth";
import { Icon } from "../components/Icon";
import { Avatar, ErrorBox, Loading, MoreButton } from "../components/ui";
import { shortDay } from "../lib/date";
import { errorText, useLoad } from "../lib/hooks";
import { RoomView } from "../room/RoomView";
import { CalendarView } from "./CalendarPage";

const enc = encodeURIComponent;
type Tab = "grid" | "cal" | "room";

/**
 * 프로필("/me", "/u/:handle"): 위에 사진·이름·소개·숫자, 아래에 기록 격자·달력·방 탭.
 * 비공개 계정이면 친구가 아닌 사람에게는 머리 부분만 보인다(기록은 서버가 막는다).
 */
export function ProfilePage() {
  const me = useMe();
  const params = useParams();
  const handle = params.handle ?? me.handle;
  const mine = handle === me.handle;
  const [sp, setSp] = useSearchParams();
  const raw = sp.get("tab");
  const tab: Tab = raw === "cal" || raw === "room" ? raw : "grid";
  const profile = useLoad(() => api.get<Profile>(`/users/${enc(handle)}`), [handle]);
  const p = profile.data;

  const setTab = (t: Tab) =>
    setSp((prev) => { const n = new URLSearchParams(prev); if (t !== "grid") n.set("tab", t); else n.delete("tab"); return n; }, { replace: true });

  return (
    <div className="screen">
      <ProfileBar handle={handle} mine={mine} profile={p} reload={profile.reload} />
      {profile.error ? (
        <ErrorBox text={errorText(profile.error)} onRetry={profile.reload} />
      ) : !p ? (
        <Loading />
      ) : (
        <>
          <ProfileHead p={p} mine={mine} reload={profile.reload} />
          {p.can_view_posts ? (
            <>
              <div className="segment" role="tablist" style={{ margin: "4px 0 18px" }}>
                <button role="tab" aria-selected={tab === "grid"} className={tab === "grid" ? "on" : ""} onClick={() => setTab("grid")}>기록</button>
                <button role="tab" aria-selected={tab === "cal"} className={tab === "cal" ? "on" : ""} onClick={() => setTab("cal")}>달력</button>
                <button role="tab" aria-selected={tab === "room"} className={tab === "room" ? "on" : ""} onClick={() => setTab("room")}>방</button>
              </div>
              {tab === "grid" && <PhotoGrid handle={handle} mine={mine} />}
              {tab === "cal" && <CalendarView handle={handle} mine={mine} ownerName={p.display_name} />}
              {tab === "room" && <RoomSection handle={handle} mine={mine} name={p.display_name} />}
            </>
          ) : (
            <div className="locked" data-testid="private-locked">
              <Icon name="lock" size={28} />
              <p className="lead">비공개 계정이에요</p>
              <p className="meta">팔로우 요청이 수락되면 {p.display_name}님의 기록을 볼 수 있어요.</p>
            </div>
          )}
        </>
      )}
    </div>
  );
}

/** 프로필의 방 탭(보기 전용). 내 것이면 꾸미기로 가는 길 */
function RoomSection({ handle, mine, name }: { handle: string; mine: boolean; name: string }) {
  const room = useLoad(() => api.get<Room>(`/users/${enc(handle)}/room`), [handle]);
  if (room.error) return <ErrorBox text={errorText(room.error)} onRetry={room.reload} />;
  if (!room.data) return <Loading />;
  return (
    <section className="room-section">
      <RoomView layout={room.data.layout} photos={room.data.photos} title={`${name}님의 방`} />
      {mine && <Link className="room-edit-link" to="/me/room"><Icon name="pencil" size={16} />방 꾸미기</Link>}
    </section>
  );
}

function ProfileBar({ handle, mine, profile, reload }: { handle: string; mine: boolean; profile?: Profile | null; reload: () => void }) {
  const nav = useNavigate();
  const [menu, setMenu] = useState(false);
  const [msg, setMsg] = useState("");
  const rel = profile?.relation.i_follow ?? "none";

  async function act(fn: () => Promise<unknown>, done?: string) {
    setMsg("");
    try {
      await fn();
      if (done) setMsg(done);
      reload();
    } catch (e) {
      setMsg(errorText(e));
    }
  }

  return (
    <>
      <div className="bar">
        {!mine && <button className="icon-btn" aria-label="뒤로" onClick={() => nav(-1)}><Icon name="chevron-left" size={26} /></button>}
        <p className="lead grow handle-title">@{handle}{profile?.is_private && <Icon name="lock" size={14} />}</p>
        {mine && <Link className="icon-btn" to="/settings" aria-label="설정"><Icon name="settings" size={24} /></Link>}
        {!mine && profile && <button className="icon-btn" aria-label="더보기" aria-expanded={menu} onClick={() => setMenu(!menu)}><Icon name="more" size={26} /></button>}
      </div>
      {menu && profile && (
        <div className="sheet">
          <div className="row" style={{ flexWrap: "wrap" }}>
            {rel !== "none" && (
              <button className="pill soft" onClick={() => act(() => api.del(`/users/${enc(handle)}/follow`), rel === "pending" ? "요청을 취소했어요." : "팔로우를 끊었어요.")}>
                {rel === "pending" ? "요청 취소" : "팔로우 끊기"}
              </button>
            )}
            <button className="pill warn" onClick={() => act(() => api.post(`/users/${enc(handle)}/block`)).then(() => nav("/friends", { replace: true }))}>
              차단하기
            </button>
          </div>
          <p className="meta" style={{ margin: "10px 0 0" }}>차단하면 서로의 기록과 계정이 보이지 않아요.</p>
        </div>
      )}
      {msg && <p className="notice" role="status">{msg}</p>}
    </>
  );
}

const RELATION: Record<string, string> = { accepted: "팔로잉", pending: "요청 보냄" };

function ProfileHead({ p, mine, reload }: { p: Profile; mine: boolean; reload: () => void }) {
  const [msg, setMsg] = useState("");
  const rel = p.relation.i_follow;
  async function follow() {
    setMsg("");
    try {
      await api.post(`/users/${enc(p.handle)}/follow`);
      setMsg("팔로우 요청을 보냈어요.");
      reload();
    } catch (e) {
      setMsg(errorText(e));
    }
  }
  return (
    <section className="profile-head">
      <div className="row" style={{ gap: 18 }}>
        <Avatar name={p.display_name} url={p.avatar_url} size="xl" />
        <dl className="stats grow">
          <div><dd data-testid="count-posts">{p.counts.posts}</dd><dt>기록</dt></div>
          {/* 내 프로필만 숫자를 눌러 목록으로(남의 팔로워 목록은 보여 주지 않는다) */}
          {mine ? (
            <>
              <div className="stat-link"><dd>{p.counts.followers}</dd><dt>팔로워</dt>
                <Link to="/friends?tab=followers" aria-label={`팔로워 ${p.counts.followers}`} /></div>
              <div className="stat-link"><dd>{p.counts.following}</dd><dt>팔로잉</dt>
                <Link to="/friends?tab=following" aria-label={`팔로잉 ${p.counts.following}`} /></div>
            </>
          ) : (
            <>
              <div><dd>{p.counts.followers}</dd><dt>팔로워</dt></div>
              <div><dd>{p.counts.following}</dd><dt>팔로잉</dt></div>
            </>
          )}
        </dl>
      </div>
      <p className="title" data-testid="profile-name">{p.display_name}</p>
      {p.bio && <p className="bio" data-testid="profile-bio">{p.bio}</p>}
      <div className="row profile-actions">
        {mine ? (
          <>
            <Link className="pill soft grow" to="/me/edit">프로필 편집</Link>
            <Link className="pill soft grow" to="/friends">친구 찾기</Link>
          </>
        ) : rel === "accepted" && p.relation.follows_me === "accepted" ? (
          <>
            <span className="state grow">{RELATION[rel]}</span>
            <Link className="pill" to={`/chats/${enc(p.handle)}`}>메시지</Link>
          </>
        ) : rel === "none" ? (
          <button className="pill grow" onClick={follow}>팔로우 요청</button>
        ) : (
          <span className="state grow">{RELATION[rel]}</span>
        )}
      </div>
      {mine && <RequestsBar />}
      {msg && <p className="notice" role="status">{msg}</p>}
    </section>
  );
}

/** 받은 팔로우 요청이 있으면 "팔로우 요청 N"(친구 화면으로) */
function RequestsBar() {
  const r = useLoad(() => api.get<{ requests: unknown[] }>("/me/follow-requests"), []);
  const n = r.data?.requests.length ?? 0;
  if (!n) return null;
  return <Link className="request-bar" to="/friends"><Icon name="user-plus" size={20} /><span className="grow">팔로우 요청 {n}</span><Icon name="chevron-right" size={18} /></Link>;
}

function PhotoGrid({ handle, mine }: { handle: string; mine: boolean }) {
  const nav = useNavigate();
  const [extra, setExtra] = useState<ListPhoto[]>([]);
  const [cursor, setCursor] = useState<string | null | undefined>(undefined);
  const first = useLoad(() => api.get<Page<"photos", ListPhoto>>(`/users/${enc(handle)}/photos?limit=30`), [handle]);
  if (first.loading) return <Loading />;
  if (first.error) return <ErrorBox text={errorText(first.error)} />;
  const photos = [...(first.data?.photos ?? []), ...extra];
  const next = cursor === undefined ? first.data?.next_cursor : cursor;
  if (!photos.length) {
    return mine ? (
      <div className="empty-day">
        <p className="lead">아직 올린 기록이 없어요.</p>
        <Link className="btn pop" to="/upload">첫 기록 올리기</Link>
      </div>
    ) : (
      <p className="empty">볼 수 있는 기록이 아직 없어요.</p>
    );
  }
  return (
    <>
      <div className="grid3" data-testid="profile-grid">
        {photos.map((p) => (
          <button key={p.id} onClick={() => nav(`/u/${enc(handle)}/day/${p.taken_date}`)} aria-label={`${shortDay(p.taken_date)} ${p.label ?? ""}`.trim()}>
            <img src={p.thumb_url} alt="" loading="lazy" />
            {p.media_type === "video" && <span className="play-badge" aria-label="영상"><Icon name="play" size={14} /></span>}
          </button>
        ))}
      </div>
      {next && (
        <MoreButton onMore={async () => {
          const r = await api.get<Page<"photos", ListPhoto>>(`/users/${enc(handle)}/photos?limit=30&cursor=${enc(next)}`);
          setExtra((x) => [...x, ...r.photos]);
          setCursor(r.next_cursor);
        }} />
      )}
    </>
  );
}
