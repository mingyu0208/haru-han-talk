import { useCallback, useEffect, useRef, useState, type PointerEvent, type ReactNode } from "react";
import { slideMs, tapSide } from "../lib/recap";
import { swipeDir } from "../lib/stories";
import { Icon } from "./Icon";

export type StoryItem = {
  id: string;
  media_type: string;
  image_url: string;
  video_url: string | null;
  duration_ms: number | null;
  label: string | null;
};

const TAP_MS = 250; // 이보다 오래 누르면 '꾹 누르기(멈춤)'로 본다

type Props = {
  items: StoryItem[];
  /** data-testid 접두("recap" → recap-bar, recap-stage) */
  prefix: string;
  /** 진행 막대 아래 왼쪽(날짜·이름 등) */
  top: (item: StoryItem, idx: number) => ReactNode;
  /** 화면 아래(설명·링크). 없으면 label */
  bottom?: (item: StoryItem) => ReactNode;
  onDone: () => void;
  onBackAtStart?: () => void;
  onSwipe?: (dir: 1 | -1) => void;
  /** 없으면 닫기(X)를 숨긴다(피드처럼 탭 자체인 화면) */
  onClose?: () => void;
  /** 이 장을 보여 주기 시작할 때(본 기록 저장 등) */
  onShow?: (item: StoryItem, idx: number) => void;
};

/**
 * 화면 가득 한 장씩 자동으로 넘기는 부분(달력 날짜·친구 스토리·피드 공용).
 * 사진 2.5초·영상 최대 4초, 오른쪽 1/3 다음·왼쪽 1/3 이전, 꾹 누르면 멈춤, 옆으로 쓸기는 onSwipe.
 * 처음부터 다시 보려면 부모가 key를 바꾼다.
 */
export function StoryPlayer({ items, prefix, top, bottom, onDone, onBackAtStart, onSwipe, onClose, onShow }: Props) {
  const [idx, setIdx] = useState(0);
  const [paused, setPaused] = useState(false);
  const total = items.length;
  const cur = items[Math.min(idx, total - 1)];

  const at = useRef(0);
  at.current = idx;
  const go = useCallback((dir: 1 | -1) => {
    const j = at.current + dir;
    if (j >= total) onDone();
    else if (j < 0) onBackAtStart?.();
    else setIdx(j);
  }, [total, onDone, onBackAtStart]);

  // 자동 넘김: 멈췄다 다시 가면 남은 시간만큼만 기다린다
  const left = useRef(0);
  const startedAt = useRef(0);
  useEffect(() => {
    left.current = cur ? slideMs(cur) : 0;
    if (cur) onShow?.(cur, idx);
    // onShow는 장이 바뀔 때만 부른다
  }, [idx, cur?.id]);
  useEffect(() => {
    if (!total || paused) return;
    startedAt.current = Date.now();
    const t = window.setTimeout(() => go(1), left.current);
    return () => {
      window.clearTimeout(t);
      left.current = Math.max(0, left.current - (Date.now() - startedAt.current));
    };
  }, [idx, total, paused, go]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "ArrowRight") go(1);
      else if (e.key === "ArrowLeft") go(-1);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [go]);

  const down = useRef({ t: 0, x: 0, y: 0 });
  function onDown(e: PointerEvent<HTMLDivElement>) {
    // 누른 채 화면 밖으로 나가 떼도 pointerup을 받아 멈춤이 풀리게
    e.currentTarget.setPointerCapture?.(e.pointerId);
    down.current = { t: Date.now(), x: e.clientX, y: e.clientY };
    setPaused(true);
  }
  function onUp(e: PointerEvent<HTMLDivElement>) {
    setPaused(false);
    const dir = swipeDir(e.clientX - down.current.x, e.clientY - down.current.y);
    if (dir !== 0) { onSwipe?.(dir); return; }
    if (Date.now() - down.current.t > TAP_MS) return;
    const r = e.currentTarget.getBoundingClientRect();
    const side = tapSide(e.clientX - r.left, r.width);
    if (side !== "none") go(side === "next" ? 1 : -1);
  }

  if (!cur) return null;
  const next = items[idx + 1];
  return (
    <>
      <div className="recap-top">
        <div className="recap-bars" aria-hidden>
          {items.map((it, i) => (
            <span key={it.id} className="recap-bar" data-testid={`${prefix}-bar`}>
              <i
                key={i === idx ? `on-${idx}` : "off"}
                className={i < idx ? "full" : i === idx ? "run" : ""}
                style={i === idx ? { animationDuration: `${slideMs(it)}ms`, animationPlayState: paused ? "paused" : "running" } : undefined}
              />
            </span>
          ))}
        </div>
        <div className="recap-head">
          <div className="grow">{top(cur, idx)}</div>
          {onClose && <button className="recap-close" aria-label="닫기" onClick={onClose}><Icon name="x" size={26} /></button>}
        </div>
      </div>
      <div className="recap-stage" data-testid={`${prefix}-stage`} onPointerDown={onDown} onPointerUp={onUp}
        onPointerCancel={() => setPaused(false)} onContextMenu={(e) => e.preventDefault()}>
        <Slide key={cur.id} item={cur} paused={paused} />
        {bottom ? bottom(cur) : cur.label && <p className="recap-label">{cur.label}</p>}
        {next && <Preload item={next} />}
      </div>
    </>
  );
}

function Slide({ item, paused }: { item: StoryItem; paused: boolean }) {
  const v = useRef<HTMLVideoElement>(null);
  useEffect(() => {
    const el = v.current;
    if (!el) return;
    if (paused) el.pause();
    else el.play().catch(() => {}); // 자동 재생이 막혀도 시간이 되면 넘어간다
  }, [paused]);
  return (
    <>
      {/* 화면과 비율이 달라 남는 자리는 같은 사진을 흐리게 깔아 채운다 */}
      <img className="recap-back" src={item.image_url} alt="" aria-hidden draggable={false} />
      {item.media_type === "video" && item.video_url ? (
        <video ref={v} className="recap-media" src={item.video_url} poster={item.image_url} muted autoPlay playsInline
          aria-label={item.label ?? "영상"} />
      ) : (
        <img className="recap-media" src={item.image_url} alt={item.label ?? "사진"} draggable={false} />
      )}
    </>
  );
}

/** 다음 1장만 미리 받아 둔다(한꺼번에 받지 않게) */
function Preload({ item }: { item: StoryItem }) {
  if (item.media_type === "video" && item.video_url) {
    return <video className="recap-preload" src={item.video_url} preload="auto" muted aria-hidden />;
  }
  return <img className="recap-preload" src={item.image_url} alt="" aria-hidden />;
}
