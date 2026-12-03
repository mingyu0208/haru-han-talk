import type { StreakDay } from "../api/types";
import { WEEKDAYS } from "../lib/streak";

const MARK: Record<StreakDay, string> = { done: "✔", frozen: "❄️", today: "●", future: "·", missed: "" };
const LABEL: Record<StreakDay, string> = { done: "기록함", frozen: "쉬는 날", today: "오늘", future: "아직", missed: "기록 없음" };

/** 이번 주 월~일 7칸 */
export function StreakWeek({ week, pop }: { week: StreakDay[]; pop?: boolean }) {
  const today = week.filter((d) => d !== "future").length - 1;
  return (
    <ol className="streak-week" data-testid="streak-week">
      {week.map((d, i) => (
        <li key={i} className={`sw-${d}${pop && i === today && d === "done" ? " pop" : ""}`}>
          <small>{WEEKDAYS[i]}</small>
          <span aria-label={`${WEEKDAYS[i]}요일 ${LABEL[d]}`}>{MARK[d]}</span>
        </li>
      ))}
    </ol>
  );
}
