import { useCallback, useEffect, useRef, useState, type PointerEvent } from "react";
import { Link, useLocation, useNavigate, useParams } from "react-router";
import { api } from "../api/client";
import type { Recap, RecapItem } from "../api/types";
import { useAuth, useMe } from "../auth";
import { Icon } from "../components/Icon";
import { ErrorBox, Loading } from "../components/ui";
import { formatDay, formatMonth } from "../lib/date";
import { errorText, useLoad } from "../lib/hooks";
import { saveSeen, slideMs, step, tapSide } from "../lib/recap";
import { reducedMotion } from "../lib/streak";

const TAP_MS = 250; // 이보다 오래 누르면 '꾹 누르기(멈춤)'로 본다

/**
 * 월말 모아보기: 그달 기록을 화면 가득 한 장씩 자동으로 넘긴다.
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
  const [idx, setIdx] = useState(0);
  const [paused, setPaused] = useState(false);
  const calm = reducedMotion();
  const ended = total > 0 && idx >= total;

  const go = useCallback((dir: 1 | -1) => setIdx((i) => step(i, total, dir)), [total]);

  // 자동 넘김: 멈췄다 다시 가면 남은 시간만큼만 기다린다
  const left = useRef(0);
  const startedAt = useRef(0);
  useEffect(() => {
    left.current = idx < total ? slideMs(items[idx]) : 0;
  }, [idx, total, items]);
  useEffect(() => {
    if (ended || !total || paused) return;
    startedAt.current = Date.now();
    const t = window.setTimeout(() => go(1), left.current);
    return () => {
      window.clearTimeout(t);
      left.current = Math.max(0, left.current - (Date.now() - startedAt.current));
    };
  }, [idx, total, paused, ended, go]);

  useEffect(() => {
    if (ended) void saveSeen(month, setMe);
  }, [ended, month, setMe]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "ArrowRight") go(1);
      else if (e.key === "ArrowLeft") go(-1);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [go]);

  const downAt = useRef(0);
  function onDown(e: PointerEvent<HTMLDivElement>) {
    // 누른 채 화면 밖으로 나가 떼도 pointerup을 받아 멈춤이 풀리게
    e.currentTarget.setPointerCapture?.(e.pointerId);
    downAt.current = Date.now();
    setPaused(true);
  }
  function onUp(e: PointerEvent<HTMLDivElement>) {
    setPaused(false);
    if (Date.now() - downAt.current > TAP_MS) return;
    const r = e.currentTarget.getBoundingClientRect();
    const side = tapSide(e.clientX - r.left, r.width);
    if (side !== "none") go(side === "next" ? 1 : -1);
  }

  function close() {
    if (loc.key === "default") nav("/", { replace: true });
    else nav(-1);
  }

  const cur = items[Math.min(idx, total - 1)];
  const next = items[idx + 1];
  return (
    <div className={calm ? "recap-screen calm" : "recap-screen"} data-testid="recap-screen">
      <div className="recap-top">
        {total > 0 && !ended && (
          <div className="recap-bars" aria-hidden>
            {items.map((it, i) => (
              <span key={it.id} className="recap-bar" data-testid="recap-bar">
                <i
                  key={i === idx ? `on-${idx}` : "off"}
                  className={i < idx ? "full" : i === idx ? "run" : ""}
                  style={i === idx ? { animationDuration: `${slideMs(it)}ms`, animationPlayState: paused ? "paused" : "running" } : undefined}
                />
              </span>
            ))}
          </div>
        )}
        <div className="recap-head">
          <p className="recap-date" data-testid={ended ? undefined : "recap-date"}>
            {cur && !ended ? formatDay(cur.date) : valid ? `${formatMonth(month)} 모아보기` : ""}
          </p>
          <button className="recap-close" aria-label="닫기" onClick={close}><Icon name="x" size={26} /></button>
        </div>
      </div>

      {data.loading && !data.data && <Loading />}
      {data.error && <ErrorBox text={errorText(data.error)} />}
      {(!valid || (data.data && !total)) && (
        <div className="recap-end" data-testid="recap-end">
          <p className="recap-big">이달은 기록이 없어요</p>
          {valid && <Link className="btn pop wide" to={`/?month=${month}`} replace>그달 달력 보기</Link>}
        </div>
      )}

      {cur && !ended && (
        <div className="recap-stage" data-testid="recap-stage" onPointerDown={onDown} onPointerUp={onUp}
          onPointerCancel={() => setPaused(false)} onContextMenu={(e) => e.preventDefault()}>
          <Slide key={cur.id} item={cur} paused={paused} />
          {cur.label && <p className="recap-label">{cur.label}</p>}
          {next && <Preload item={next} />}
        </div>
      )}

      {ended && data.data && (
        <div className="recap-end" data-testid="recap-end">
          <p className="recap-big">
            {Number(month.slice(5))}월, {data.data.days}일을 기록했어요
          </p>
          <p className="recap-sub">
            {items.every((i) => i.media_type === "image") ? `사진 ${total}장` : `기록 ${total}개`}
          </p>
          <button className="btn pop wide" onClick={() => setIdx(0)}>다시 보기</button>
          <button className="btn ghost wide" onClick={() => nav(`/?month=${month}`, { replace: true })}>그달 달력 보기</button>
        </div>
      )}
    </div>
  );
}

function Slide({ item, paused }: { item: RecapItem; paused: boolean }) {
  const v = useRef<HTMLVideoElement>(null);
  useEffect(() => {
    const el = v.current;
    if (!el) return;
    if (paused) el.pause();
    else el.play().catch(() => {}); // 자동 재생이 막혀도 시간이 되면 넘어간다
  }, [paused]);
  if (item.media_type === "video" && item.video_url) {
    return (
      <video ref={v} className="recap-media" src={item.video_url} poster={item.image_url} muted autoPlay playsInline
        aria-label={item.label ?? "영상"} />
    );
  }
  return <img className="recap-media" src={item.image_url} alt={item.label ?? "사진"} draggable={false} />;
}

/** 다음 1장만 미리 받아 둔다(한 달치를 한꺼번에 받지 않게) */
function Preload({ item }: { item: RecapItem }) {
  if (item.media_type === "video" && item.video_url) {
    return <video className="recap-preload" src={item.video_url} preload="auto" muted aria-hidden />;
  }
  return <img className="recap-preload" src={item.image_url} alt="" aria-hidden />;
}
