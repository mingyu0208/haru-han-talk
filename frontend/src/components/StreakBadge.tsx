import { useState } from "react";
import { api } from "../api/client";
import type { Streak } from "../api/types";
import { useLoad } from "../lib/hooks";
import { Icon } from "./Icon";
import { StreakWeek } from "./StreakWeek";

/** 달력 맨 위 줄의 연속 기록. 누르면 최고 기록과 이번 주 7칸. */
export function StreakBadge() {
  const s = useLoad(() => api.get<Streak>("/me/streak"), []);
  const [open, setOpen] = useState(false);
  if (!s.data) return null;
  const { current, best, today_done, week } = s.data;
  return (
    <>
      <button className={today_done ? "streak-badge" : "streak-badge idle"} data-testid="streak-badge"
        aria-expanded={open} onClick={() => setOpen(!open)}>
        <Icon name="flame" size={18} filled={today_done} />
        {today_done ? `${current}일째` : `오늘 올리면 ${current + 1}일째`}
      </button>
      {open && (
        <div className="streak-pop">
          <p>최고 기록 <b>{best}일</b></p>
          <StreakWeek week={week} />
          <p className="meta">일주일에 하루는 쉬어도 이어져요</p>
        </div>
      )}
    </>
  );
}
