import { useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router";
import { api } from "../api/client";
import type { CalendarDay, Category } from "../api/types";
import { useMe } from "../auth";
import { DatePicker } from "../components/DatePicker";
import { Glass } from "../components/Glass";
import { Icon } from "../components/Icon";
import { MonthCalendar } from "../components/MonthCalendar";
import { BellButton, ErrorBox } from "../components/ui";
import { addMonths, kstToday, monthGrid, monthOf } from "../lib/date";
import { errorText, useLoad } from "../lib/hooks";

const enc = encodeURIComponent;

/** 홈("/"): 내 달력. */
export function CalendarPage() {
  const me = useMe();
  return (
    <div className="screen">
      <MyHeader />
      <CalendarView handle={me.handle} mine />
      <Link to="/upload" className="fab" aria-label="사진 올리기"><Icon name="plus" size={28} /></Link>
    </div>
  );
}

/** 달력 한 달치. 내 홈과 친구 프로필이 같이 쓴다. 무엇이 보일지는 서버가 정한다. */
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
  const filled = cal.data?.days.length ?? 0; // 기록한 날 수 = 잔이 찬 높이
  const inMonth = monthGrid(month).filter(Boolean).length;

  return (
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
        <ErrorBox text={errorText(cal.error)} onRetry={cal.reload} />
      ) : (
        <Glass fill={filled / inMonth}>
          <MonthCalendar month={month} days={cal.data?.days ?? []} openEmpty={mine}
            onPick={(d) => nav(`/u/${enc(handle)}/day/${d}`)} />
          <p className="month-sum">
            {cal.data && (filled
              ? <><b>{inMonth}일 중 {filled}일</b>을 채웠어요</>
              : mine ? "잔이 비어 있어요. 오른쪽 아래 + 로 첫 장을 올려 보세요." : "이번 달에 볼 수 있는 기록이 없어요.")}
          </p>
        </Glass>
      )}

      {!mine && (
        <p className="note"><Icon name="lock" size={14} />{ownerName ?? handle}님이 나만 보기로 둔 기록은 보이지 않아요</p>
      )}
    </>
  );
}

function MyHeader() {
  return (
    <div className="bar home">
      <p className="wordmark grow">하루한<i>톡!</i></p>
      <BellButton />
    </div>
  );
}
