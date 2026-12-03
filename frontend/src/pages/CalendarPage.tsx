import { useState } from "react";
import { useNavigate, useParams, useSearchParams } from "react-router";
import { api } from "../api/client";
import type { CalendarDay, Category, ListPhoto, Page, Profile } from "../api/types";
import { useAuth, useMe } from "../auth";
import { DatePicker } from "../components/DatePicker";
import { Icon } from "../components/Icon";
import { MonthCalendar } from "../components/MonthCalendar";
import { Avatar, ErrorBox, Loading } from "../components/ui";
import { addMonths, kstToday, monthOf, shortDay } from "../lib/date";
import { errorText, useLoad } from "../lib/hooks";

const enc = encodeURIComponent;

/** 내 달력("/")과 다른 사람 달력("/u/:handle")을 같이 그린다. 무엇이 보일지는 서버가 정한다. */
export function CalendarPage() {
  const me = useMe();
  const params = useParams();
  const handle = params.handle ?? me.handle;
  const mine = handle === me.handle;
  const nav = useNavigate();
  const [sp, setSp] = useSearchParams();
  const month = /^\d{4}-\d{2}$/.test(sp.get("month") ?? "") ? sp.get("month")! : monthOf(kstToday());
  const [cat, setCat] = useState<string | null>(null);
  const [tab, setTab] = useState<"cal" | "list">("cal");
  const [picking, setPicking] = useState(false);

  const profile = useLoad(() => (mine ? Promise.resolve(null) : api.get<Profile>(`/users/${enc(handle)}`)), [handle, mine]);
  const cats = useLoad(() => (mine ? api.get<{ categories: Category[] }>("/me/categories") : Promise.resolve(null)), [mine]);
  const cal = useLoad(
    () => api.get<{ days: CalendarDay[] }>(`/users/${enc(handle)}/calendar?month=${month}` + (mine && cat ? `&category_id=${cat}` : "")),
    [handle, month, cat, mine],
  );

  const setMonth = (m: string) => setSp({ month: m }, { replace: true });
  const [y, m] = month.split("-").map(Number);
  const total = cal.data?.days.reduce((s, d) => s + d.count, 0) ?? 0;

  if (!mine && profile.error) {
    return (
      <div className="screen">
        <OtherHeader handle={handle} />
        <ErrorBox text={errorText(profile.error)} />
      </div>
    );
  }

  return (
    <div className="screen">
      {mine ? <MyHeader name={me.display_name} /> : <OtherHeader handle={handle} profile={profile.data} reload={profile.reload} />}

      {!mine && (
        <div className="segment" style={{ margin: "4px 0 18px" }}>
          <button className={tab === "cal" ? "on" : ""} onClick={() => setTab("cal")}>달력</button>
          <button className={tab === "list" ? "on" : ""} onClick={() => setTab("list")}>사진 목록</button>
        </div>
      )}

      {tab === "list" && !mine ? (
        <PhotoList handle={handle} />
      ) : (
        <>
          <div className="month">
            <h1 className="display" data-testid="month">
              <button className="pick-toggle" aria-expanded={picking} aria-label={`${y}년 ${m}월, 날짜 고르기`} onClick={() => setPicking(!picking)}>
                <small>{y}<Icon name="chevron-down" size={16} /></small>{m}월
              </button>
            </h1>
            <div className="nav">
              {month !== monthOf(kstToday()) && (
                <button className="today-btn" onClick={() => { setPicking(false); setMonth(monthOf(kstToday())); }}>오늘</button>
              )}
              <button aria-label="이전 달" onClick={() => setMonth(addMonths(month, -1))}><Icon name="chevron-left" /></button>
              <button aria-label="다음 달" onClick={() => setMonth(addMonths(month, 1))}><Icon name="chevron-right" /></button>
            </div>
          </div>

          {picking && (
            <DatePicker
              month={month}
              onClose={() => setPicking(false)}
              onMonth={(mo) => { setPicking(false); setMonth(mo); }}
              onDay={(d) => { setPicking(false); nav(`/u/${enc(handle)}/day/${d}`); }}
            />
          )}

          {mine && cats.data && (
            <div className="chips scroll" style={{ marginBottom: 16 }} aria-label="카테고리로 보기">
              <button className={cat === null ? "chip on" : "chip"} onClick={() => setCat(null)}>전체</button>
              {cats.data.categories.map((c) => (
                <button key={c.id} className={cat === c.id ? "chip on" : "chip"} onClick={() => setCat(c.id)}>{c.name}</button>
              ))}
            </div>
          )}

          {cal.error ? (
            <ErrorBox text={errorText(cal.error)} />
          ) : (
            <MonthCalendar month={month} days={cal.data?.days ?? []} openEmpty={mine} onPick={(d) => nav(`/u/${enc(handle)}/day/${d}`)} />
          )}

          <p className="meta month-sum">
            {cal.data && (total
              ? `이번 달 ${total}장을 기록했어요. 사진을 누르면 그날로 가요.`
              : mine ? "아직 이번 달 기록이 없어요. 아래 + 로 첫 장을 올려 보세요." : "이번 달에 볼 수 있는 기록이 없어요.")}
          </p>
          {!mine && (
            <p className="note"><Icon name="lock" size={14} />{profile.data?.display_name ?? handle}님이 나만 보기로 둔 기록은 보이지 않아요</p>
          )}
        </>
      )}
    </div>
  );
}

function MyHeader({ name }: { name: string }) {
  const { logout } = useAuth();
  const [open, setOpen] = useState(false);
  return (
    <div className="bar">
      <p className="wordmark grow">하루한<i>톡!</i></p>
      <button className="icon-btn" aria-label="내 메뉴" aria-expanded={open} onClick={() => setOpen(!open)}>
        <Avatar name={name} size="sm" />
      </button>
      {open && (
        <div className="menu">
          <p className="lead" style={{ marginBottom: 10 }}>{name}</p>
          <button className="pill soft" onClick={() => logout()}>로그아웃</button>
        </div>
      )}
    </div>
  );
}

const RELATION: Record<string, string> = { accepted: "팔로잉 중", pending: "요청 보냄", none: "" };

function OtherHeader({ handle, profile, reload }: { handle: string; profile?: Profile | null; reload?: () => void }) {
  const nav = useNavigate();
  const [menu, setMenu] = useState(false);
  const [msg, setMsg] = useState("");

  async function act(fn: () => Promise<unknown>, done?: string) {
    setMsg("");
    try {
      await fn();
      if (done) setMsg(done);
      reload?.();
    } catch (e) {
      setMsg(errorText(e));
    }
  }

  const rel = profile?.relation.i_follow ?? "none";
  return (
    <>
      <div className="bar">
        <button className="icon-btn" aria-label="뒤로" onClick={() => nav(-1)}><Icon name="chevron-left" size={26} /></button>
        <span className="grow" />
        {profile && <button className="icon-btn" aria-label="더보기" aria-expanded={menu} onClick={() => setMenu(!menu)}>⋯</button>}
      </div>
      <div className="row" style={{ gap: 14, marginBottom: 18 }}>
        <Avatar name={profile?.display_name ?? handle} size="lg" />
        <div className="grow">
          <p className="title" data-testid="profile-name">{profile?.display_name ?? ""}</p>
          <p className="meta" style={{ margin: "2px 0 0" }}>@{handle}</p>
        </div>
        {profile && rel === "none" && (
          <button className="pill" onClick={() => act(() => api.post(`/users/${enc(handle)}/follow`), "팔로우 요청을 보냈어요.")}>팔로우 요청</button>
        )}
        {profile && rel !== "none" && <span className="pill soft">{RELATION[rel]}</span>}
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

function PhotoList({ handle }: { handle: string }) {
  const nav = useNavigate();
  const [extra, setExtra] = useState<ListPhoto[]>([]);
  const [cursor, setCursor] = useState<string | null | undefined>(undefined);
  const first = useLoad(() => api.get<Page<"photos", ListPhoto>>(`/users/${enc(handle)}/photos`), [handle]);
  if (first.loading) return <Loading />;
  if (first.error) return <ErrorBox text={errorText(first.error)} />;
  const photos = [...(first.data?.photos ?? []), ...extra];
  const next = cursor === undefined ? first.data?.next_cursor : cursor;
  if (!photos.length) return <p className="empty">볼 수 있는 기록이 아직 없어요.</p>;
  return (
    <>
      <div className="picker">
        {photos.map((p) => (
          <button key={p.id} className="cell has" onClick={() => nav(`/u/${enc(handle)}/day/${p.taken_date}`)}
            aria-label={`${shortDay(p.taken_date)} ${p.label ?? ""}`}>
            <img src={p.thumb_url} alt="" loading="lazy" />
            <span className="n">{shortDay(p.taken_date)}</span>
          </button>
        ))}
      </div>
      {next && (
        <button className="link" onClick={async () => {
          const r = await api.get<Page<"photos", ListPhoto>>(`/users/${enc(handle)}/photos?cursor=${enc(next)}`);
          setExtra((x) => [...x, ...r.photos]);
          setCursor(r.next_cursor);
        }}>더 보기</button>
      )}
    </>
  );
}
