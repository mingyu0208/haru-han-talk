import { useEffect, useMemo, useRef, useState } from "react";
import type { Look } from "../api/types";
import { CharacterSprite } from "./CharacterSprite";
import { CHAR_H, CHAR_W } from "./character.gen";
import { CHAR_CELLS, pathTo, project, standable, startCell, VIEW, type Box, type Cell } from "./geometry";
import { UNIT } from "./sprites.gen";

const STEP_MS = 300;
const calm = () => window.matchMedia("(prefers-reduced-motion: reduce)").matches;

/** 방 안을 돌아다니는 캐릭터. 가구는 피해 가고, 누르면 멈춰서 말한다. 움직임 줄이기 설정이면 제자리에 선다. */
export function Walker({ look, blocks, name, says, z, still = false, onCell }: {
  look: Look; blocks: Box[]; name: string; says: string[];
  /** 앞뒤 순서: 가구 사이에 끼어 그려진다 */
  z: number; still?: boolean; onCell: (c: Cell) => void;
}) {
  const free = useMemo(() => standable(blocks), [blocks]);
  const [at, setAt] = useState<Cell>(() => startCell(free));
  const [left, setLeft] = useState(false);
  const [step, setStep] = useState<0 | 1 | 2>(0);
  const [blink, setBlink] = useState(false);
  const [line, setLine] = useState<number | null>(null);
  const pos = useRef(at);
  const talking = line !== null;

  useEffect(() => onCell(at), [at, onCell]);

  useEffect(() => {
    if (still || talking || calm() || free.length < 2) return;
    let timer = 0;
    let path: Cell[] = [];
    let n = 0;
    const tick = () => {
      const next = path.shift();
      if (!next) {
        setStep(0);
        const target = free[Math.floor(Math.random() * free.length)];
        path = pathTo(pos.current, target, free).slice(0, 6);
        timer = window.setTimeout(tick, 1800 + Math.random() * 2600);
        return;
      }
      setLeft(next.x < pos.current.x || next.y > pos.current.y); // 화면에서 왼쪽으로 가는 걸음
      pos.current = next;
      setAt(next);
      setStep(n++ % 2 ? 1 : 2);
      timer = window.setTimeout(tick, STEP_MS);
    };
    timer = window.setTimeout(tick, 1200);
    return () => { window.clearTimeout(timer); setStep(0); };
  }, [free, talking, still]);

  useEffect(() => {
    if (still || calm()) return;
    const t = window.setInterval(() => {
      setBlink(true);
      window.setTimeout(() => setBlink(false), 140);
    }, 3400);
    return () => window.clearInterval(t);
  }, [still]);

  useEffect(() => {
    if (line === null) return;
    const t = window.setTimeout(() => setLine(null), 3200);
    return () => window.clearTimeout(t);
  }, [line]);

  const [x, y] = project((at.x + CHAR_CELLS / 2) * UNIT, (at.y + CHAR_CELLS / 2) * UNIT, 0);
  const side = x < -40 ? " start" : x > 40 ? " end" : "";
  const style = {
    left: `${((VIEW.ox + x - CHAR_W / 2) / VIEW.w) * 100}%`, top: `${((VIEW.oy + y + 3 - CHAR_H) / VIEW.h) * 100}%`,
    width: `${(CHAR_W / VIEW.w) * 100}%`, height: `${(CHAR_H / VIEW.h) * 100}%`, zIndex: talking ? 90 : z,
  };
  if (still) return <span className="walker" style={style}><CharacterSprite look={look} /></span>;
  return (
    <button type="button" className="walker" data-testid="character" aria-label={`${name} 캐릭터에게 말 걸기`}
      onClick={() => setLine((l) => ((l ?? -1) + 1) % says.length)} style={style}>
      <CharacterSprite look={look} step={step} blink={blink} flip={left} />
      {line !== null && <span className={`walker-say${side}`} role="status">{says[line % says.length]}</span>}
    </button>
  );
}
