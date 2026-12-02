import type { CalendarDay } from "../api/types";
import { kstToday, monthGrid, WEEKDAYS } from "../lib/date";

type Props = { month: string; days: CalendarDay[]; onPick: (day: string) => void };

/** 사진 모자이크 달력: 기록한 날은 그날 사진이 칸을 꽉 채운다. */
export function MonthCalendar({ month, days, onPick }: Props) {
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
          const cls = ["cell", d ? "has" : "", i % 7 === 0 ? "sun" : "", day === today ? "today" : ""].filter(Boolean).join(" ");
          return (
            <button
              key={day}
              className={cls}
              disabled={!d}
              onClick={() => d && onPick(day)}
              aria-label={d ? `${n}일, 사진 ${d.count}장` : `${n}일`}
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
