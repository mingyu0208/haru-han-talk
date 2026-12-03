import { useEffect, useRef, useState } from "react";
import { kstToday, monthGrid, WEEKDAYS } from "../lib/date";

type Props = {
  month: string; // 지금 보고 있는 달 YYYY-MM
  onMonth: (month: string) => void;
  onDay: (day: string) => void;
  onClose: () => void;
};

const FIRST_YEAR = 2010;
const pad = (n: number) => String(n).padStart(2, "0");

/** 연·월·일을 골라 그 달(또는 그날)로 바로 간다. 테두리 없는 칩 모양, 오지 않은 날짜는 고를 수 없다. */
export function DatePicker({ month, onMonth, onDay, onClose }: Props) {
  const today = kstToday();
  const [ty, tm] = today.split("-").map(Number);
  const [year, setYear] = useState(Number(month.slice(0, 4)));
  const [mon, setMon] = useState(Number(month.slice(5, 7)));
  const [day, setDay] = useState<string | null>(null);
  const yearRow = useRef<HTMLDivElement>(null);

  // 고른 연도가 보이도록 가로 스크롤을 맞춘다
  useEffect(() => {
    yearRow.current?.querySelector<HTMLElement>("[aria-checked='true']")?.scrollIntoView({ inline: "center", block: "nearest" });
  }, []);

  const years = Array.from({ length: ty - FIRST_YEAR + 1 }, (_, i) => FIRST_YEAR + i);
  const monthFuture = (y: number, m: number) => y > ty || (y === ty && m > tm);
  const ym = `${year}-${pad(mon)}`;

  function pickYear(y: number) {
    setYear(y);
    if (monthFuture(y, mon)) setMon(tm); // 올해로 바꿨는데 고른 달이 아직 안 왔으면 이번 달로
    setDay(null);
  }

  return (
    <div className="date-picker" role="dialog" aria-label="연·월·일 고르기">
      <p className="label">연도</p>
      <div className="chips scroll" ref={yearRow} role="radiogroup" aria-label="연도">
        {years.map((y) => (
          <button key={y} role="radio" aria-checked={y === year} className={y === year ? "chip on" : "chip"} onClick={() => pickYear(y)}>
            {y}
          </button>
        ))}
      </div>

      <p className="label">월</p>
      <div className="dp-months" role="radiogroup" aria-label="월">
        {Array.from({ length: 12 }, (_, i) => i + 1).map((m) => (
          <button key={m} role="radio" aria-checked={m === mon} className={m === mon ? "on" : ""}
            disabled={monthFuture(year, m)} onClick={() => { setMon(m); setDay(null); }}>
            {m}월
          </button>
        ))}
      </div>

      <p className="label">일 (고르지 않으면 그 달로 가요)</p>
      <div className="dp-days" role="radiogroup" aria-label="일">
        {WEEKDAYS.map((w, i) => <span key={w} className={i === 0 ? "wd sun" : "wd"} aria-hidden="true">{w}</span>)}
        {monthGrid(ym).map((d, i) =>
          d ? (
            <button key={d} role="radio" aria-checked={d === day} aria-label={`${Number(d.slice(8))}일`}
              className={d === day ? "on" : ""} disabled={d > today} onClick={() => setDay(d === day ? null : d)}>
              {Number(d.slice(8))}
            </button>
          ) : <span key={`e${i}`} aria-hidden="true" />,
        )}
      </div>

      <div className="row dp-actions">
        <button className="btn ghost" onClick={onClose}>닫기</button>
        <button className="btn ghost" onClick={() => onMonth(today.slice(0, 7))}>오늘</button>
        <button className="btn" onClick={() => (day ? onDay(day) : onMonth(ym))}>{day ? "그날 보기" : "이 달 보기"}</button>
      </div>
    </div>
  );
}
