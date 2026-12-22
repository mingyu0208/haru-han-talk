import { useEffect, useState } from "react";
import { useNavigate } from "react-router";
import { api } from "../api/client";
import type { Look, PartSlot, Room, RoomItems } from "../api/types";
import { useMe } from "../auth";
import { Icon } from "../components/Icon";
import { LeaveDialog } from "../components/LeaveDialog";
import { ErrorBox, Loading } from "../components/ui";
import { errorText, useLoad } from "../lib/hooks";
import { CharacterSprite } from "../room/CharacterSprite";
import { COLORS, DEFAULT_LOOK, randomLook, type ColorKey } from "../room/character";
import { FriendUnlock, lockText } from "../room/locks";

const TABS: { slot: PartSlot; label: string; color?: ColorKey; colorLabel?: string; none?: string }[] = [
  { slot: "face", label: "얼굴", color: "skin", colorLabel: "피부색" },
  { slot: "hair", label: "머리", color: "hair_color", colorLabel: "머리색" },
  { slot: "top", label: "윗옷", color: "top_color", colorLabel: "윗옷 색" },
  { slot: "bottom", label: "아래옷", color: "bottom_color", colorLabel: "아래옷 색" },
  { slot: "shoes", label: "신발", color: "shoes_color", colorLabel: "신발 색" },
  { slot: "hat", label: "모자", none: "모자 없음" },
  { slot: "glasses", label: "안경", none: "안경 없음" },
];

/** 내 캐릭터 만들기(/me/character). 저장을 누르기 전에는 서버에 보내지 않는다. */
export function CharacterPage() {
  const me = useMe();
  const nav = useNavigate();
  const defs = useLoad(() => api.get<RoomItems>("/me/room/items"), []);
  const saved = useLoad(() => api.get<Room>(`/users/${encodeURIComponent(me.handle)}/room`), [me.handle]);
  const [look, setLook] = useState<Look | null>(null);
  const [slot, setSlot] = useState<PartSlot>("face");
  const [dirty, setDirty] = useState(false);
  const [busy, setBusy] = useState(false);
  const [leaveTo, setLeaveTo] = useState<string | null>(null);
  const [msg, setMsg] = useState("");
  const [step, setStep] = useState<0 | 1 | 2>(0);

  useEffect(() => {
    if (saved.data) setLook((l) => l ?? saved.data!.character ?? DEFAULT_LOOK);
  }, [saved.data]);

  // 바꿀 때마다 제자리에서 두 걸음
  useEffect(() => {
    if (!dirty || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    setStep(1);
    const t = [window.setTimeout(() => setStep(2), 160), window.setTimeout(() => setStep(0), 320)];
    return () => t.forEach((x) => window.clearTimeout(x));
  }, [look, dirty]);

  function change(part: Partial<Look>) {
    setLook((l) => (l ? { ...l, ...part } : l));
    setDirty(true);
    setMsg("");
  }

  async function save() {
    if (!look) return;
    setBusy(true);
    try {
      await api.put<Look>("/me/character", look);
      nav("/me/room", { replace: true });
    } catch (e) {
      setMsg(errorText(e));
      setBusy(false);
    }
  }

  const go = (to: string) => (dirty ? setLeaveTo(to) : nav(to, { replace: to === "/me/room" }));
  const tab = TABS.find((t) => t.slot === slot)!;
  const error = defs.error ?? saved.error;
  return (
    <div className="screen bare studio">
      <div className="bar">
        <button className="icon-btn" aria-label="뒤로" onClick={() => go("/me/room")}><Icon name="chevron-left" size={26} /></button>
        <h1 className="lead grow">캐릭터 만들기</h1>
        <button className="btn pop small" onClick={save} disabled={!look || !defs.data || busy}>저장</button>
      </div>
      {error && <ErrorBox text={errorText(error)} onRetry={() => { defs.reload(); saved.reload(); }} />}
      {!error && (!look || !defs.data) && <Loading />}
      {msg && <p className="error" role="alert">{msg}</p>}
      {look && defs.data && (
        <>
          <div className="stage">
            <div className="stage-body" data-testid="character-preview"><CharacterSprite look={look} step={step} /></div>
            <button className="pill" onClick={() => change(randomLook(defs.data!.parts))}><Icon name="sparkles" size={18} />아무거나</button>
          </div>
          <div className="chips scroll room-tabs" role="tablist" aria-label="바꿀 곳">
            {TABS.map((t) => (
              <button key={t.slot} role="tab" aria-selected={slot === t.slot} className={slot === t.slot ? "chip on" : "chip"} onClick={() => setSlot(t.slot)}>{t.label}</button>
            ))}
          </div>
          <div className="studio-drawer">
            {tab.color && (
              <div className="swatches" role="radiogroup" aria-label={tab.colorLabel}>
                {Object.entries(COLORS[tab.color]).map(([id, c]) => (
                  <button key={id} role="radio" aria-checked={look[tab.color!] === id} aria-label={c.name}
                    className={look[tab.color!] === id ? "swatch on" : "swatch"} style={{ background: c.tones[1] }} onClick={() => change({ [tab.color!]: id })} />
                ))}
              </div>
            )}
            <ul className="room-drawer">
              {tab.none && (
                <li><button className={look[slot] === null ? "room-thing on" : "room-thing"} aria-pressed={look[slot] === null} onClick={() => change({ [slot]: null })}>
                  <span className={`part-pic ${slot}`}><CharacterSprite look={{ ...look, [slot]: null }} /></span>
                  <span className="room-thing-name">{tab.none}</span>
                </button></li>
              )}
              {defs.data.parts.filter((p) => p.slot === slot).map((p) => (
                <li key={p.id}>
                  <button className={look[slot] === p.id ? "room-thing on" : "room-thing"} aria-pressed={look[slot] === p.id} disabled={!p.unlocked} onClick={() => change({ [slot]: p.id })}>
                    <span className={`part-pic ${slot}`}><CharacterSprite look={{ ...look, [slot]: p.id }} /></span>
                    <span className="room-thing-name">{!p.unlocked && <Icon name="lock" size={12} />}{p.name}</span>
                    {!p.unlocked && <small className="room-lock">{lockText(p.unlock, defs.data!.best_streak, defs.data!.posts)}</small>}
                  </button>
                </li>
              ))}
            </ul>
            <FriendUnlock defs={defs.data} onGo={() => go("/friends")} />
          </div>
        </>
      )}
      {leaveTo && <LeaveDialog stay="계속 만들기" onStay={() => setLeaveTo(null)} onLeave={() => nav(leaveTo, { replace: true })} />}
    </div>
  );
}
