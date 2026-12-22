import { useCallback, useEffect, useRef, useState, type PointerEvent, type RefObject } from "react";

const MIN = 0.7;
const MAX = 5;
const TAP_PX = 6; // 이만큼 넘게 움직이면 누르기가 아니라 끌기

export type Cam = { k: number; x: number; y: number };

/** 확대 비율과 자리를 화면 안에 머물게: 방의 가운데 쪽이 화면을 완전히 벗어나지 못한다 */
export function clampCam(c: Cam, w: number, h: number): Cam {
  const k = Math.max(MIN, Math.min(MAX, c.k));
  const lim = (v: number, size: number) => Math.max(size * (0.35 - k * 0.85), Math.min(v, size * (0.65 - k * 0.15)));
  return { k, x: lim(c.x, w), y: lim(c.y, h) };
}

/** (px, py)를 붙잡은 채 k배로 */
export function zoomAt(c: Cam, k: number, px: number, py: number): Cam {
  const kk = Math.max(MIN, Math.min(MAX, k));
  return { k: kk, x: px - ((px - c.x) * kk) / c.k, y: py - ((py - c.y) * kk) / c.k };
}

type Drag = { begin: (e: PointerEvent) => boolean; move: (dx: number, dy: number) => void; end: (cancelled: boolean) => void };

/**
 * 손으로 방 둘러보기: 한 손가락 끌기 = 이동, 두 손가락 = 확대·이동, 두 번 톡 = 확대/처음으로, 마우스 휠 = 확대.
 * drag.begin이 참이면(가구를 눌렀으면) 한 손가락 끌기는 가구 옮기기가 되고, 두 번째 손가락이 닿으면 취소하고 확대로 바뀐다.
 * 움직일 때마다 다시 그리지 않도록 cam 요소의 style만 직접 바꾼다.
 */
export function usePanZoom(box: RefObject<HTMLDivElement | null>, cam: RefObject<HTMLDivElement | null>, drag?: Drag, onTapEmpty?: () => void) {
  const view = useRef<Cam>({ k: 1, x: 0, y: 0 });
  const [moved, setMoved] = useState(false); // '처음 크기로' 버튼을 보일지
  const fingers = useRef(new Map<number, { x: number; y: number }>());
  const g = useRef<{ mode: "idle" | "pan" | "drag" | "pinch"; from: Cam; sx: number; sy: number; dist: number; far: boolean }>(
    { mode: "idle", from: view.current, sx: 0, sy: 0, dist: 1, far: false });
  const lastTap = useRef({ t: 0, x: 0, y: 0 });
  const cb = useRef({ drag, onTapEmpty });
  useEffect(() => { cb.current = { drag, onTapEmpty }; });

  const apply = useCallback((c: Cam, smooth = false) => {
    const r = box.current?.getBoundingClientRect();
    if (!r || !cam.current) return;
    view.current = clampCam(c, r.width, r.height);
    const { k, x, y } = view.current;
    cam.current.style.transition = smooth && !window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "transform .22s ease-out" : "none";
    cam.current.style.transform = `translate(${x}px, ${y}px) scale(${k})`;
    cam.current.style.setProperty("--k", String(k));
    setMoved(Math.abs(k - 1) > 0.02 || Math.hypot(x, y) > 8);
  }, [box, cam]);

  const reset = useCallback(() => apply({ k: 1, x: 0, y: 0 }, true), [apply]);
  const zoom = useCallback((f: number) => {
    const r = box.current?.getBoundingClientRect();
    if (r) apply(zoomAt(view.current, view.current.k * f, r.width / 2, r.height / 2), true);
  }, [apply, box]);

  /** 지금 닿아 있는 손가락 기준으로 시작점을 다시 잡는다 */
  const rebase = useCallback(() => {
    const [a, b] = [...fingers.current.values()];
    const s = g.current;
    s.from = view.current;
    if (a) { s.sx = b ? (a.x + b.x) / 2 : a.x; s.sy = b ? (a.y + b.y) / 2 : a.y; }
    s.dist = b ? Math.max(20, Math.hypot(a.x - b.x, a.y - b.y)) : 1;
  }, []);

  useEffect(() => {
    const el = box.current;
    if (!el) return;
    const move = (e: globalThis.PointerEvent) => {
      if (!fingers.current.has(e.pointerId)) return;
      fingers.current.set(e.pointerId, { x: e.clientX, y: e.clientY });
      const s = g.current;
      const [a, b] = [...fingers.current.values()];
      const mx = b ? (a.x + b.x) / 2 : a.x, my = b ? (a.y + b.y) / 2 : a.y;
      if (!s.far && s.mode !== "pinch" && Math.hypot(mx - s.sx, my - s.sy) < TAP_PX) return;
      s.far = true;
      if (s.mode === "drag") { cb.current.drag?.move(mx - s.sx, my - s.sy); return; }
      if (s.mode === "pan") { apply({ ...s.from, x: s.from.x + mx - s.sx, y: s.from.y + my - s.sy }); return; }
      if (s.mode === "pinch" && b) {
        const r = el.getBoundingClientRect();
        const c = zoomAt(s.from, (s.from.k * Math.hypot(a.x - b.x, a.y - b.y)) / s.dist, s.sx - r.left, s.sy - r.top);
        apply({ ...c, x: c.x + mx - s.sx, y: c.y + my - s.sy });
      }
    };
    const up = (e: globalThis.PointerEvent) => {
      if (!fingers.current.delete(e.pointerId)) return;
      const s = g.current;
      if (s.mode === "drag") { cb.current.drag?.end(e.type === "pointercancel"); s.mode = "idle"; return; }
      if (fingers.current.size) { s.mode = "pan"; rebase(); return; } // 두 손가락 중 하나를 떼면 이동으로 이어진다
      if (s.mode === "pan" && !s.far && e.type === "pointerup") {
        const t = lastTap.current;
        const r = el.getBoundingClientRect();
        if (e.timeStamp - t.t < 320 && Math.hypot(e.clientX - t.x, e.clientY - t.y) < 30) {
          if (view.current.k > 1.05) reset();
          else apply(zoomAt(view.current, 2.2, e.clientX - r.left, e.clientY - r.top), true);
          lastTap.current = { t: 0, x: 0, y: 0 };
        } else {
          lastTap.current = { t: e.timeStamp, x: e.clientX, y: e.clientY };
          cb.current.onTapEmpty?.();
        }
      }
      s.mode = "idle";
    };
    const wheel = (e: WheelEvent) => {
      e.preventDefault();
      const r = el.getBoundingClientRect();
      apply(zoomAt(view.current, view.current.k * Math.exp(-e.deltaY * 0.0016), e.clientX - r.left, e.clientY - r.top));
    };
    // 끌고 나서 손을 뗄 때 생기는 click이 캐릭터를 누른 것으로 처리되지 않게
    const click = (e: MouseEvent) => { if (g.current.far && e.detail > 0) { e.stopPropagation(); e.preventDefault(); } };
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", up);
    window.addEventListener("pointercancel", up);
    el.addEventListener("wheel", wheel, { passive: false });
    el.addEventListener("click", click, true);
    return () => {
      window.removeEventListener("pointermove", move);
      window.removeEventListener("pointerup", up);
      window.removeEventListener("pointercancel", up);
      el.removeEventListener("wheel", wheel);
      el.removeEventListener("click", click, true);
    };
  }, [apply, box, rebase, reset]);

  const onPointerDown = (e: PointerEvent) => {
    const s = g.current;
    if ((e.target as Element).closest(".room-zoom")) { s.far = false; return; } // 앞선 끌기 때문에 버튼 누르기가 막히지 않게
    if (e.button !== 0) return;
    if (fingers.current.size >= 2) return;
    fingers.current.set(e.pointerId, { x: e.clientX, y: e.clientY });
    if (fingers.current.size === 2) {
      if (s.mode === "drag") cb.current.drag?.end(true);
      s.mode = "pinch";
      s.far = true;
    } else {
      s.far = false;
      s.mode = cb.current.drag?.begin(e) ? "drag" : "pan";
    }
    rebase();
  };
  return { onPointerDown, moved, reset, zoom };
}
