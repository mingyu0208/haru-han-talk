import { useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router";
import { api } from "../api/client";
import type { CalendarDay, Category } from "../api/types";
import { useAuth, useMe } from "../auth";
import { DatePicker } from "../components/DatePicker";
import { Icon } from "../components/Icon";
import { MonthCalendar } from "../components/MonthCalendar";
import { StreakBadge } from "../components/StreakBadge";
import { ErrorBox, MeButton } from "../components/ui";
import { addMonths, kstToday, monthOf } from "../lib/date";
import { recapCardMonth, saveSeen } from "../lib/recap";
import { errorText, useLoad } from "../lib/hooks";

const enc = encodeURIComponent;

/** 홈("/"): 내 달력. */
export function CalendarPage() {
  const me = useMe();
  return (
    <div className="screen">
      <MyHeader />
      <StreakBadge />
      <RecapCard />
      <CalendarView handle={me.handle} mine />
    </div>
  );
}

/** 달력 한 달치. 내 홈과 프로필의 '달력' 탭이 같이 쓴다. 무엇이 보일지는 서버가 정한다. */
export function CalendarView({ handle, mine, ownerName }: { handle: string; mine: boolean; ownerName?: string }) {
  const nav = useNavigate();
  const [sp, setSp] = useSearchParams();
  const month = /^\d{4}-\d{2}$/.test(sp.get("month") ?? "") ? sp.get("month")! : monthOf(kstToday());
  const [cat, setCat] = useState<string | null>(null);
  const [picking, setPicking] = useState(false);

  const cats = useLoad(() => (mine ? api.get<{ categories: Category[] }>("/me/categories") : Promise.resolve(null)), [mine]);
  const cal = useLoad(
    () => api.get<{ days: CalendarDay[] }>(`/users/${enc(handle)}/calendar?month=${month}` + (mine && cat ? `&category_id=${cat}` : "")),
    [handle, month, cat, mine],
  );

  const setMonth = (m: string) => setSp((p) => { const n = new URLSearchParams(p); n.set("month", m); return n; }, { replace: true });
  const [y, m] = month.split("-").map(Number);
  const total = cal.data?.days.reduce((s, d) => s + d.count, 0) ?? 0;

  return (
    <>
      <div className="month">
        <h1 className="display" data-testid="month">
          <button className="pick-toggle" aria-expanded={picking} aria-label={`${y}년 ${m}월, 날짜 고르기`} onClick={() => setPicking(!picking)}>
            <small>{y}<Icon name="chevron-down" size={16} /></small>{m}월
          </button>
        </h1>
        <div className="nav">
          {mine && total > 0 && (
            <button className="recap-btn" aria-label={`${m}월 모아보기`} onClick={() => nav(`/recap/${month}`)}>
              <Icon name="play" size={16} />모아보기
            </button>
          )}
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
        <p className="note"><Icon name="lock" size={14} />{ownerName ?? handle}님이 나만 보기로 둔 기록은 보이지 않아요</p>
      )}
    </>
  );
}

/** 새 달 첫 7일: 지난달 기록이 있으면 "모아보기가 준비됐어요". 보거나 닫으면 그달은 다시 안 뜬다. */
function RecapCard() {
  const me = useMe();
  const { setMe } = useAuth();
  const handle = me.handle;
  const month = recapCardMonth(kstToday(), me.recap_seen_month);
  const cal = useLoad(
    () => (month ? api.get<{ days: CalendarDay[] }>(`/users/${enc(handle)}/calendar?month=${month}`) : Promise.resolve(null)),
    [handle, month],
  );
  if (!month || !cal.data?.days.length) return null;
  const cover = cal.data.days[cal.data.days.length - 1].cover_thumb_url;
  return (
    <div className="recap-card" data-testid="recap-card">
      <Link className="recap-card-link" to={`/recap/${month}`}>
        <img src={cover} alt="" />
        <span className="grow"><b>{Number(month.slice(5))}월 모아보기</b>가 준비됐어요</span>
        <Icon name="play" size={20} />
      </Link>
      <button className="icon-btn" aria-label="모아보기 카드 닫기" onClick={() => void saveSeen(month, setMe)}>
        <Icon name="x" size={18} />
      </button>
    </div>
  );
}

function MyHeader() {
  return (
    <div className="bar">
      <p className="wordmark grow">하루한<i>톡!</i></p>
      <MeButton />
    </div>
  );
}
