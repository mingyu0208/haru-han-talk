import { useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router";
import { api } from "../api/client";
import type { CalendarDay, Category, Stories } from "../api/types";
import { useMe } from "../auth";
import { DatePicker } from "../components/DatePicker";
import { Glass } from "../components/Glass";
import { Icon } from "../components/Icon";
import { MonthCalendar } from "../components/MonthCalendar";
import { StreakBadge } from "../components/StreakBadge";
import { Avatar, ErrorBox, MeButton } from "../components/ui";
import { addMonths, kstToday, monthGrid, monthOf } from "../lib/date";
import { errorText, useLoad } from "../lib/hooks";

const enc = encodeURIComponent;

/** 홈("/"): 내 달력. */
export function CalendarPage() {
  const me = useMe();
  return (
    <div className="screen">
      <MyHeader />
      <FriendStories />
      <CalendarView handle={me.handle} mine />
      <UploadFab />
    </div>
  );
}

/** 달력 위: 팔로우한 사람들의 최근 24시간 기록(안 본 사람 먼저). 없으면 줄을 숨긴다. 누르면 스토리 */
function FriendStories() {
  const data = useLoad(() => api.get<Stories>("/feed/stories?scope=following"), []);
  const people = data.data?.people ?? [];
  if (!people.length) return null;
  return (
    <section className="stories" aria-label="친구 스토리">
      <div className="story-row" data-testid="story-row">
        {people.map((p) => (
          <Link key={p.handle} to={`/stories?start=${enc(p.handle)}`} data-testid={`story-${p.handle}`}
            className={p.seen ? "story-dot seen" : "story-dot"}
            aria-label={`${p.display_name}님 스토리${p.seen ? ", 봤음" : ""}`}>
            <span className="story-ring"><Avatar name={p.display_name} url={p.avatar_url} /></span>
            <span className="story-name">{p.display_name}</span>
          </Link>
        ))}
      </div>
    </section>
  );
}

/** 달력 오른쪽 아래 떠 있는 + : 휴대폰(터치 화면)은 앱 카메라로, 컴퓨터는 바로 앨범 올리기로 */
export function UploadFab() {
  const touch = typeof matchMedia === "function" && matchMedia("(pointer: coarse)").matches;
  return (
    <Link to={touch ? "/camera" : "/upload"} className="fab" aria-label="사진 올리기"><Icon name="plus" size={28} /></Link>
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
        // 기록한 날은 그날 사진을 스토리처럼, 빈 날(내 달력)은 그날 화면으로(그날로 올리기)
        <Glass fill={filled / inMonth}>
          <MonthCalendar month={month} days={cal.data?.days ?? []} openEmpty={mine}
            onPick={(d) => nav(`/u/${enc(handle)}/${cal.data?.days.some((x) => x.date === d) ? "story" : "day"}/${d}`)} />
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
      <StreakBadge />
      <MeButton />
    </div>
  );
}
