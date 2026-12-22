import { useEffect, useMemo, useRef, useState } from "react";
import type { Look } from "../api/types";
import { CharacterSprite } from "./CharacterSprite";
import { CHAR_CELLS, GRID_H, GRID_W, pathTo, standable, startCell, type Box, type Cell } from "./geometry";

const STEP_MS = 420;
const calm = () => window.matchMedia("(prefers-reduced-motion: reduce)").matches;

/** 방 안을 돌아다니는 캐릭터. 가구는 피해 가고, 누르면 멈춰서 말한다. 움직임 줄이기 설정이면 제자리에 선다. */
export function Walker({ look, blocks, name, says }: { look: Look; blocks: Box[]; name: string; says: string[] }) {
  const free = useMemo(() => standable(blocks), [blocks]);
  const [at, setAt] = useState<Cell>(() => startCell(free));
  const [left, setLeft] = useState(false);
  const [step, setStep] = useState<0 | 1 | 2>(0);
  const [blink, setBlink] = useState(false);
  const [line, setLine] = useState<number | null>(null);
  const pos = useRef(at);
  const talking = line !== null;

  useEffect(() => {
    if (talking || calm() || free.length < 2) return;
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
      if (next.x !== pos.current.x) setLeft(next.x < pos.current.x);
      pos.current = next;
      setAt(next);
      setStep(n++ % 2 ? 1 : 2);
      timer = window.setTimeout(tick, STEP_MS);
    };
    timer = window.setTimeout(tick, 1200);
    return () => { window.clearTimeout(timer); setStep(0); };
  }, [free, talking]);

  useEffect(() => {
    if (calm()) return;
    const t = window.setInterval(() => {
      setBlink(true);
      window.setTimeout(() => setBlink(false), 140);
    }, 3400);
    return () => window.clearInterval(t);
  }, []);

  useEffect(() => {
    if (line === null) return;
    const t = window.setTimeout(() => setLine(null), 3200);
    return () => window.clearTimeout(t);
  }, [line]);

  const side = at.x < 3 ? " start" : at.x > 7 ? " end" : "";
  return (
    <button type="button" className="walker" data-testid="character" aria-label={`${name} 캐릭터에게 말 걸기`}
      onClick={() => setLine((l) => ((l ?? -1) + 1) % says.length)}
      style={{
        left: `${(at.x / GRID_W) * 100}%`, top: `${((at.y + 1 - CHAR_CELLS.h) / GRID_H) * 100}%`,
        width: `${(CHAR_CELLS.w / GRID_W) * 100}%`, height: `${(CHAR_CELLS.h / GRID_H) * 100}%`, zIndex: talking ? 40 : 3 + at.y,
      }}>
      <CharacterSprite look={look} step={step} blink={blink} flip={left} />
      {line !== null && <span className={`walker-say${side}`} role="status">{says[line % says.length]}</span>}
    </button>
  );
}
