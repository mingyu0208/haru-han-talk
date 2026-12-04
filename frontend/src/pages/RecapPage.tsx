import { useEffect, useState } from "react";
import { Link, useLocation, useNavigate, useParams } from "react-router";
import { api } from "../api/client";
import type { Recap, RecapItem } from "../api/types";
import { useAuth, useMe } from "../auth";
import { Icon } from "../components/Icon";
import { StoryPlayer } from "../components/StoryPlayer";
import { ErrorBox, Loading } from "../components/ui";
import { formatDay, formatMonth } from "../lib/date";
import { errorText, useLoad } from "../lib/hooks";
import { saveSeen } from "../lib/recap";
import { reducedMotion } from "../lib/streak";

/**
 * 월말 모아보기: 그달 기록을 화면 가득 한 장씩 자동으로 넘긴다(넘김은 StoryPlayer).
 * 오른쪽 누르기 = 다음, 왼쪽 = 이전, 꾹 누르기 = 멈춤, ✕ = 들어온 화면으로.
 */
export function RecapPage() {
  const me = useMe();
  const { setMe } = useAuth();
  const nav = useNavigate();
  const loc = useLocation();
  const { month = "" } = useParams();
  const valid = /^\d{4}-(0[1-9]|1[0-2])$/.test(month);
  const data = useLoad(
    () => (valid ? api.get<Recap>(`/users/${encodeURIComponent(me.handle)}/recap?month=${month}`) : Promise.resolve(null)),
    [me.handle, month, valid],
  );
  const items = data.data?.items ?? [];
  const total = items.length;
  const [ended, setEnded] = useState(false);
  const [round, setRound] = useState(0); // 다시 보기 = 새 판
  const calm = reducedMotion();

  useEffect(() => {
    if (ended) void saveSeen(month, setMe);
  }, [ended, month, setMe]);

  function close() {
    if (loc.key === "default") nav("/", { replace: true });
    else nav(-1);
  }

  const title = valid ? `${formatMonth(month)} 모아보기` : "";
  const header = (
    <div className="recap-top">
      <div className="recap-head">
        <p className="recap-date grow">{title}</p>
        <button className="recap-close" aria-label="닫기" onClick={close}><Icon name="x" size={26} /></button>
      </div>
    </div>
  );
  return (
    <div className={calm ? "recap-screen calm" : "recap-screen"} data-testid="recap-screen">
      {data.loading && !data.data && <>{header}<Loading /></>}
      {data.error && <>{header}<ErrorBox text={errorText(data.error)} /></>}
      {(!valid || (data.data && !total)) && (
        <>
          {header}
          <div className="recap-end" data-testid="recap-end">
            <p className="recap-big">이달은 기록이 없어요</p>
            {valid && <Link className="btn pop wide" to={`/?month=${month}`} replace>그달 달력 보기</Link>}
          </div>
        </>
      )}

      {total > 0 && !ended && (
        <StoryPlayer key={round} items={items} prefix="recap" onClose={close} onDone={() => setEnded(true)}
          top={(it) => <p className="recap-date" data-testid="recap-date">{formatDay((it as RecapItem).date)}</p>} />
      )}

      {ended && data.data && (
        <>
          {header}
          <div className="recap-end" data-testid="recap-end">
            <p className="recap-big">
              {Number(month.slice(5))}월, {data.data.days}일을 기록했어요
            </p>
            <p className="recap-sub">
              {items.every((i) => i.media_type === "image") ? `사진 ${total}장` : `기록 ${total}개`}
            </p>
            <button className="btn pop wide" onClick={() => { setEnded(false); setRound((r) => r + 1); }}>다시 보기</button>
            <button className="btn ghost wide" onClick={() => nav(`/?month=${month}`, { replace: true })}>그달 달력 보기</button>
          </div>
        </>
      )}
    </div>
  );
}
