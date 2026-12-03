import type { CalendarDay } from "../api/types";
import { kstToday, monthGrid, WEEKDAYS } from "../lib/date";

type Props = {
  month: string;
  days: CalendarDay[];
  onPick: (day: string) => void;
  /** 내 달력: 기록 없는 날(오늘까지)도 눌러서 그날로 가 기록을 올릴 수 있다 */
  openEmpty?: boolean;
};

/** 사진 모자이크 달력: 기록한 날은 그날 사진이 칸을 꽉 채운다. */
export function MonthCalendar({ month, days, onPick, openEmpty = false }: Props) {
  const byDate = new Map(days.map((d) => [d.date, d]));
  const today = kstToday();
  return (
    <div role="grid" aria-label="달력">
      <div className="weekdays" role="row">
        {WEEKDAYS.map((w, i) => (
          <div key={w} className={i === 0 ? "sun" : ""} role="columnheader">{w}</div>
        ))}
      </div>
      <div className="days">
        {monthGrid(month).map((day, i) => {
          if (!day) return <div key={`e${i}`} className="cell blank" aria-hidden="true" />;
          const d = byDate.get(day);
          const n = Number(day.slice(8));
          // 날짜 문자열(YYYY-MM-DD)은 사전순 비교가 곧 날짜 비교
          const open = !!d || (openEmpty && day <= today);
          const cls = ["cell", d ? "has" : "", open && !d ? "open" : "", i % 7 === 0 ? "sun" : "", day === today ? "today" : ""]
            .filter(Boolean)
            .join(" ");
          return (
            <button
              key={day}
              className={cls}
              disabled={!open}
              onClick={() => open && onPick(day)}
              aria-label={d ? `${n}일, 사진 ${d.count}장` : open ? `${n}일, 기록 없음` : `${n}일`}
              data-date={day}
            >
              {d && <img className="thumb" src={d.cover_thumb_url} alt="" loading="lazy" />}
              <span className="n">{n}</span>
              {d && d.count > 1 && <span className="plus">+{d.count - 1}</span>}
            </button>
          );
        })}
      </div>
    </div>
  );
}
