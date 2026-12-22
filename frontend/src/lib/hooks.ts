import { useCallback, useEffect, useRef, useState } from "react";
import { ApiError } from "../api/client";

export function errorText(e: unknown): string {
  if (e instanceof ApiError) return e.message;
  return "연결이 원활하지 않아요. 잠시 후 다시 시도해 주세요.";
}

/** 비동기 데이터 불러오기. deps가 바뀌면 다시 부르고, 늦게 도착한 이전 응답은 버린다. */
export function useLoad<T>(fn: () => Promise<T>, deps: unknown[]) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<Error | null>(null);
  const [loading, setLoading] = useState(true);
  const seq = useRef(0);
  const run = useCallback(() => {
    const my = ++seq.current;
    setLoading(true);
    fn().then(
      (d) => {
        if (my !== seq.current) return;
        setData(d);
        setError(null);
        setLoading(false);
      },
      (e) => {
        if (my !== seq.current) return;
        setError(e instanceof Error ? e : new Error(String(e)));
        setLoading(false);
      },
    );
  }, deps);
  useEffect(run, [run]);
  return { data, setData, error, loading, reload: run };
}

/** 기기에서 움직임 줄이기를 켰는가 */
export const reducedMotion = () => typeof matchMedia === "function" && matchMedia("(prefers-reduced-motion: reduce)").matches;
