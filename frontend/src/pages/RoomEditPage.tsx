import { useEffect, useMemo, useRef, useState, type PointerEvent } from "react";
import { useNavigate } from "react-router";
import { api } from "../api/client";
import type { ListPhoto, Page, Room, RoomItemDef, RoomItems, RoomKind, RoomLayout } from "../api/types";
import { useMe } from "../auth";
import { Icon } from "../components/Icon";
import { LeaveDialog } from "../components/LeaveDialog";
import { ErrorBox, Loading } from "../components/ui";
import { errorText, useLoad } from "../lib/hooks";
import { clampInto, firstFree, GRID_W, type PlaceKind } from "../room/geometry";
import { PixelSprite } from "../room/PixelSprite";
import { FriendUnlock, lockText } from "../room/locks";
import { RoomView } from "../room/RoomView";

const enc = encodeURIComponent;
const MAX_ITEMS = 40;
const TABS: { kind: RoomKind; label: string }[] = [
  { kind: "furniture", label: "가구" },
  { kind: "wall", label: "벽 소품" },
  { kind: "frame", label: "액자" },
  { kind: "wallpaper", label: "벽지" },
  { kind: "floor", label: "바닥" },
];

/** 내 방 꾸미기(/me/room/edit). 저장 버튼을 누르기 전에는 서버에 보내지 않는다. */
export function RoomEditPage() {
  const me = useMe();
  const nav = useNavigate();
  const defs = useLoad(() => api.get<RoomItems>("/me/room/items"), []);
  const saved = useLoad(() => api.get<Room>(`/users/${enc(me.handle)}/room`), [me.handle]);
  const [layout, setLayout] = useState<RoomLayout | null>(null);
  const [photos, setPhotos] = useState<Record<string, string>>({});
  const [tab, setTab] = useState<RoomKind>("furniture");
  const [sel, setSel] = useState<number | null>(null);
  const [dirty, setDirty] = useState(false);
  const [leaveTo, setLeaveTo] = useState<string | null>(null);
  const [picking, setPicking] = useState(false);
  const [msg, setMsg] = useState("");
  const roomBox = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (saved.data && !layout) { setLayout(saved.data.layout); setPhotos(saved.data.photos); }
  }, [saved.data, layout]);

  const byId = useMemo(() => new Map((defs.data?.items ?? []).map((d) => [d.id, d])), [defs.data]);
  const names = useMemo(() => Object.fromEntries([...byId].map(([k, d]) => [k, d.name])), [byId]);

  function change(fn: (l: RoomLayout) => RoomLayout) {
    setLayout((l) => (l ? fn(l) : l));
    setDirty(true);
    setMsg("");
  }

  function add(d: RoomItemDef) {
    if (!layout) return;
    if (d.kind === "wallpaper" || d.kind === "floor") { change((l) => ({ ...l, [d.kind]: d.id })); return; }
    if (layout.items.length >= MAX_ITEMS) { setMsg(`아이템은 ${MAX_ITEMS}개까지 놓을 수 있어요`); return; }
    const p = firstFree(d.kind as PlaceKind, d.w, d.h, layout.items.filter((x) => x.id === d.id));
    change((l) => ({ ...l, items: [...l.items, { id: d.id, ...p, flip: false, photo_id: null }] }));
    setSel(layout.items.length);
    setPicking(false);
  }

  // 끌어서 옮기기: 누른 곳에서 움직인 만큼 칸 단위로, 판 밖으로는 못 나가게
  function onItemDown(i: number, e: PointerEvent<HTMLButtonElement>) {
    if (!layout || !roomBox.current) return;
    e.preventDefault();
    setSel(i);
    setPicking(false);
    const item = layout.items[i];
    const d = byId.get(item.id);
    if (!d) return;
    const cell = roomBox.current.getBoundingClientRect().width / GRID_W;
    const sx = e.clientX, sy = e.clientY;
    const move = (ev: globalThis.PointerEvent) => {
      const p = clampInto(d.kind as PlaceKind, item.x + Math.round((ev.clientX - sx) / cell), item.y + Math.round((ev.clientY - sy) / cell), d.w, d.h);
      setLayout((l) => {
        if (!l) return l;
        const cur = l.items[i];
        if (cur.x === p.x && cur.y === p.y) return l;
        setDirty(true);
        return { ...l, items: l.items.map((x, n) => (n === i ? { ...x, ...p } : x)) };
      });
    };
    const up = () => { window.removeEventListener("pointermove", move); window.removeEventListener("pointerup", up); };
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", up);
  }

  async function save() {
    if (!layout) return;
    try {
      const r = await api.put<Room>("/me/room", layout);
      setLayout(r.layout);
      setPhotos(r.photos);
      setDirty(false);
      setMsg("저장했어요");
    } catch (e) {
      setMsg(errorText(e));
    }
  }

  const go = (to: string) => (dirty ? setLeaveTo(to) : nav(to, { replace: to === "/me/room" }));

  const chosen = sel !== null && layout ? layout.items[sel] : undefined;
  const chosenDef = chosen ? byId.get(chosen.id) : undefined;
  const list = (defs.data?.items ?? []).filter((d) => d.kind === tab);
  return (
    <div className="screen bare studio room-edit">
      <div className="bar">
        <button className="icon-btn" aria-label="뒤로" onClick={() => go("/me/room")}>
          <Icon name="chevron-left" size={26} />
        </button>
        <h1 className="lead grow">방 꾸미기</h1>
        <button className="btn pop small" onClick={save} disabled={!layout}>저장</button>
      </div>
      {(defs.error || saved.error) && <ErrorBox text={errorText(defs.error ?? saved.error)} />}
      {(!layout || !defs.data) && !defs.error && !saved.error && <Loading />}
      {msg && <p className="room-msg" role="status">{msg}</p>}

      {layout && defs.data && (
        <>
          <div ref={roomBox} onPointerDown={(e) => { if (!(e.target as Element).closest(".room-item")) { setSel(null); setPicking(false); } }}>
            <RoomView layout={layout} photos={photos} title="내 방" selected={sel} names={names} onItemDown={onItemDown} />
          </div>

          {chosen && chosenDef && (
            <div className="room-actions">
              <b className="grow">{chosenDef.name}</b>
              {chosenDef.kind === "frame" && <button className="chip" onClick={() => setPicking(!picking)}>사진 고르기</button>}
              <button className="chip" onClick={() => change((l) => ({ ...l, items: l.items.map((x, n) => (n === sel ? { ...x, flip: !x.flip } : x)) }))}>뒤집기</button>
              <button className="chip" onClick={() => { change((l) => ({ ...l, items: l.items.filter((_, n) => n !== sel) })); setSel(null); setPicking(false); }}>빼기</button>
            </div>
          )}

          {picking && chosen && (
            <PhotoPicker handle={me.handle} onPick={(p) => {
              if (p) setPhotos((m) => ({ ...m, [p.id]: p.thumb_url }));
              change((l) => ({ ...l, items: l.items.map((x, n) => (n === sel ? { ...x, photo_id: p?.id ?? null } : x)) }));
              setPicking(false);
            }} />
          )}

          <div className="chips scroll room-tabs" role="tablist" aria-label="아이템 종류">
            {TABS.map((t) => (
              <button key={t.kind} role="tab" aria-selected={tab === t.kind} className={tab === t.kind ? "chip on" : "chip"} onClick={() => setTab(t.kind)}>{t.label}</button>
            ))}
          </div>
          <div className="studio-drawer">
          <ul className="room-drawer">
            {list.map((d) => {
              const on = (d.kind === "wallpaper" || d.kind === "floor") && layout[d.kind] === d.id;
              return (
                <li key={d.id}>
                  <button className={on ? "room-thing on" : "room-thing"} disabled={!d.unlocked} onClick={() => add(d)}
                    aria-label={`${d.name} ${d.kind === "wallpaper" || d.kind === "floor" ? "고르기" : "놓기"}`}>
                    <span className="room-thing-pic"><PixelSprite id={d.id} /></span>
                    <span className="room-thing-name">{!d.unlocked && <Icon name="lock" size={12} />}{d.name}</span>
                    {!d.unlocked && <small className="room-lock">{lockText(d.unlock, defs.data!.best_streak, defs.data!.posts)}</small>}
                  </button>
                </li>
              );
            })}
          </ul>
          <FriendUnlock defs={defs.data} onGo={() => go("/friends")} />
          </div>
        </>
      )}

      {leaveTo && <LeaveDialog stay="계속 꾸미기" onStay={() => setLeaveTo(null)} onLeave={() => nav(leaveTo, { replace: true })} />}
    </div>
  );
}

/** 액자에 걸 내 사진 고르기(최근 50장) */
function PhotoPicker({ handle, onPick }: { handle: string; onPick: (p: ListPhoto | null) => void }) {
  const list = useLoad(() => api.get<Page<"photos", ListPhoto>>(`/users/${enc(handle)}/photos?limit=50`), [handle]);
  return (
    <div className="room-picker">
      {list.loading && <Loading />}
      {list.data && !list.data.photos.length && <p className="meta">아직 올린 사진이 없어요.</p>}
      <div className="room-picker-grid">
        {list.data?.photos.map((p) => (
          <button key={p.id} aria-label={`${p.label ?? "사진"} 걸기`} onClick={() => onPick(p)}>
            <img src={p.thumb_url} alt="" />
          </button>
        ))}
      </div>
      <button className="link" onClick={() => onPick(null)}>액자 비우기</button>
    </div>
  );
}
