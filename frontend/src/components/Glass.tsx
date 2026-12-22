import { useEffect, useState, type ReactNode } from "react";
import { reducedMotion } from "../lib/streak";

/**
 * 한 달을 담는 사이다 잔. 기록한 날만큼(0~1) 사이다가 차오르고, 기록한 날의 동그란 사진이 기포가 된다.
 * 차오르는 움직임은 달이 바뀔 때 한 번만(움직임 줄이기 설정이면 바로 채워 보여 준다).
 */
export function Glass({ fill, children }: { fill: number; children: ReactNode }) {
  const [shown, setShown] = useState(reducedMotion() ? fill : 0);
  useEffect(() => {
    const t = requestAnimationFrame(() => setShown(fill));
    return () => cancelAnimationFrame(t);
  }, [fill]);
  return (
    <div className="glass">
      <div className="liquid" style={{ height: shown > 0 ? `${Math.max(9, shown * 100)}%` : 0 }} aria-hidden>
        <Wave />
      </div>
      <div className="glass-in">{children}</div>
    </div>
  );
}

/** 사이다 표면. 색은 CSS(.wave)가 정한다. */
export function Wave() {
  return (
    <svg className="wave" viewBox="0 0 400 16" preserveAspectRatio="none">
      <path d="M0 9C35 1 65 1 100 8s65 7 100 0 65-8 100 0 65 7 100 1v8H0z" />
    </svg>
  );
}
