import { useEffect, useState } from "react";
import { Link, useLocation, useNavigate } from "react-router";
import { api } from "../api/client";
import type { RoomItems, Streak } from "../api/types";
import { Icon } from "../components/Icon";
import { StreakWeek } from "../components/StreakWeek";
import { kstToday } from "../lib/date";
import { enablePush, pushSupported, serverKey } from "../lib/push";
import { headline, isMilestone, reducedMotion, vibratePattern } from "../lib/streak";

const ROLL_DELAY_MS = 500; // 불꽃이 나타난 뒤 숫자가 굴러 올라가는 시점

/**
 * 그날 첫 기록 축하 화면. 숫자가 N-1 → N 으로 굴러 올라가며 진동한다.
 * [확인] → 올리기 전에 있던 화면으로(직접 들어왔으면 달력).
 */
export function StreakPage() {
  const nav = useNavigate();
  const loc = useLocation();
  const passed = (loc.state as { streak?: Streak } | null)?.streak;
  const [s, setS] = useState<Streak | null>(passed ?? null);
  const calm = reducedMotion();
  const [rolled, setRolled] = useState(calm || !passed);

  useEffect(() => {
    if (!s) api.get<Streak>("/me/streak").then(setS, () => setS(null));
  }, [s]);

  useEffect(() => {
    if (rolled || !s) return;
    const t = window.setTimeout(() => {
      setRolled(true);
      navigator.vibrate?.(vibratePattern(s.current));
    }, ROLL_DELAY_MS);
    return () => window.clearTimeout(t);
  }, [rolled, s]);

  // 알림을 아직 정하지 않은 사람에게만 "매일 저녁 알려 드릴까요?" (권한 요청은 버튼을 누를 때만)
  const [ask, setAsk] = useState<"hidden" | "ask" | "done" | "denied">("hidden");
  useEffect(() => {
    if (!pushSupported() || Notification.permission !== "default") return;
    serverKey().then((k) => k && setAsk("ask"), () => {});
  }, []);
  async function turnOn() {
    const r = await enablePush().catch(() => "denied" as const);
    setAsk(r === "ok" ? "done" : "denied");
  }

  // 오늘 기록으로 새로 열린 방 아이템
  const [fresh, setFresh] = useState<string[]>([]);
  useEffect(() => {
    api.get<RoomItems>("/me/room/items").then((r) => {
      const today = kstToday();
      setFresh(r.items.filter((i) => i.unlocked_at && kstToday(new Date(i.unlocked_at)) === today).map((i) => i.name));
    }, () => {});
  }, []);

  function ok() {
    if (loc.key === "default") nav("/", { replace: true });
    else nav(-1);
  }

  const n = s?.current ?? 0;
  const party = rolled && !calm && isMilestone(n);
  return (
    <div className={calm ? "streak-screen calm" : "streak-screen"} data-testid="streak-screen">
      {party && (
        <div className="confetti" aria-hidden>
          {Array.from({ length: 20 }, (_, i) => <i key={i} style={{ ["--i" as string]: i }} />)}
        </div>
      )}
      <div className={n > 0 ? "big-flame lit" : "big-flame"} aria-hidden><Icon name="flame" size={64} filled /></div>
      <div className="roll" aria-live="polite">
        <span className={rolled ? "roll-track rolled" : "roll-track"}>
          <span aria-hidden={rolled}>{Math.max(0, n - 1)}</span>
          <span data-testid={rolled ? "streak-count" : undefined}>{n}</span>
        </span>
      </div>
      <p className="streak-unit">일 연속</p>
      <h1 className="streak-headline">{s ? (n === 0 ? "오늘 첫 사진을 남겨 보세요" : headline(n)) : ""}</h1>
      {s && <StreakWeek week={s.week} pop={rolled} />}
      {fresh.length > 0 && (
        <p className="streak-gift" data-testid="streak-gift"><Icon name="gift" size={18} />새 아이템 {fresh.slice(0, 3).join(", ")}{fresh.length > 3 && ` 외 ${fresh.length - 3}개`}<Link className="text-link" to="/me/room/edit" replace>방 꾸미러 가기</Link></p>
      )}
      {ask === "ask" && (
        <button className="btn ghost wide remind" onClick={turnOn}><Icon name="bell" size={18} />매일 저녁 알려 드릴까요?</button>
      )}
      {ask === "done" && <p className="remind-note" role="status">저녁 9시에 기록이 없으면 알려 드릴게요</p>}
      {ask === "denied" && <p className="remind-note" role="status">알림을 켜지 못했어요. 프로필 편집에서 다시 켤 수 있어요</p>}
      <button className="btn pop wide" data-testid="streak-ok" onClick={ok}>확인</button>
    </div>
  );
}
