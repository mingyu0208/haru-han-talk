import { useEffect, useMemo, useRef, useState } from "react";
import { useNavigate } from "react-router";
import { api } from "../api/client";
import type { ListPhoto, Page, Room, RoomItemDef, RoomItems, RoomKind, RoomLayout } from "../api/types";
import { useMe } from "../auth";
import { Icon } from "../components/Icon";
import { LeaveDialog } from "../components/LeaveDialog";
import { ErrorBox, Loading } from "../components/ui";
import { errorText, useLoad } from "../lib/hooks";
import { collides, dragged, firstSpot, nearestFree, onWall, ridersOf } from "../room/geometry";
import { ItemSprite } from "../room/ItemSprite";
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
  /** 끌기 시작할 때의 배치. 놓을 수 없는 곳에서 손을 떼면 여기로 돌아간다 */
  const before = useRef<RoomLayout | null>(null);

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
    const p = firstSpot(layout.items, d.id);
    if (!p) { setMsg("놓을 자리가 없어요. 다른 것을 옮기거나 빼 주세요"); return; }
    change((l) => ({ ...l, items: [...l.items, { id: d.id, ...p, photo_id: null }] }));
    setSel(layout.items.length);
    setPicking(false);
  }

  const select = (i: number | null) => { setSel(i); if (i !== sel) setPicking(false); };

  // 끌어서 옮기기: 처음 자리에서 끈 만큼 칸 단위로. 위에 올려 둔 것도 같이 간다
  function onDrag(i: number, dx: number, dy: number) {
    const from = (before.current ??= layout);
    if (!from) return;
    const p = from.items[i];
    const to = dragged(p, dx, dy);
    const riders = new Set(ridersOf(from.items, i));
    setLayout({
      ...from,
      items: from.items.map((x, n) => (n === i ? { ...x, ...to } : riders.has(n) ? { ...x, x: x.x + to.x - p.x, y: x.y + to.y - p.y } : x)),
    });
  }
  function onDrop(cancelled: boolean) {
    const from = before.current;
    before.current = null;
    if (!from) return;
    setLayout((now) => (!now || cancelled || (sel !== null && blocked(now, sel)) ? from : now));
    if (!cancelled) { setDirty(true); setMsg(""); }
  }

  /** 가구는 다른 벽 쪽으로 돌리고, 벽 소품은 반대쪽 벽으로 옮긴다. 부딪치면 가까운 빈 곳으로 */
  function turn(i: number) {
    if (!layout) return;
    const p = layout.items[i];
    const riders = new Set(ridersOf(layout.items, i));
    const rest = layout.items.filter((_, n) => n !== i && !riders.has(n));
    const to = nearestFree(rest, p.id, { x: p.x, y: p.y, flip: !p.flip });
    if (!to || to.flip === p.flip) { setMsg("돌려 놓을 자리가 없어요"); return; }
    change((l) => ({
      ...l,
      items: l.items.map((x, n) => (n === i ? { ...x, ...to } : riders.has(n) ? { ...x, x: to.x + x.y - p.y, y: to.y + x.x - p.x } : x)),
    }));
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

  const bad = sel !== null && !!layout?.items[sel] && blocked(layout, sel);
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
          <RoomView layout={layout} photos={photos} title="내 방" edit={{ selected: sel, bad, names, onSelect: select, onDrag, onDrop }} />

          {chosen && chosenDef && (
            <div className="room-actions">
              <b className="grow">{chosenDef.name}</b>
              {chosenDef.kind === "frame" && <button className="chip" onClick={() => setPicking(!picking)}>사진 고르기</button>}
              <button className="chip" onClick={() => turn(sel!)}>{onWall(chosen.id) ? "반대쪽 벽" : "돌리기"}</button>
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
                    <span className="room-thing-pic"><ItemSprite id={d.id} /></span>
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

/** 아이템 i나 그 위에 올린 것이 다른 것과 부딪치는가 */
const blocked = (l: RoomLayout, i: number) => [i, ...ridersOf(l.items, i)].some((n) => collides(l.items, n));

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
