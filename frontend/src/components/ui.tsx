import { useState, type ReactNode } from "react";
import { Link, useNavigate } from "react-router";
import { api } from "../api/client";
import { errorText, useLoad } from "../lib/hooks";
import { Icon } from "./Icon";

export function Avatar({ name, url, size }: { name: string; url?: string | null; size?: "sm" | "lg" | "xl" }) {
  // 프로필 사진이 없으면 이름 첫 글자. 글자로 렌더링되므로 이스케이프는 React가 한다.
  // 바탕색은 이름마다 정해진 네 가지 중 하나 → 목록에서 사람을 색으로도 구별할 수 있다.
  // 한글은 받침이 없으면 글자 번호가 4의 배수로 몰려서, 섞은 뒤에 나눈다.
  const tone = [...name].reduce((h, c) => (h * 31 + (c.codePointAt(0) ?? 0)) % 1009, 7) % 4;
  const cls = `avatar tone-${tone}${size ? ` ${size}` : ""}`;
  if (url) return <img className={cls} src={url} alt="" />;
  return <span className={cls}>{Array.from(name)[0] ?? "?"}</span>;
}

/** 달력·친구·나 화면의 오른쪽 위: 알림. 화면을 열 때마다 안 읽은 개수를 새로 받는다. */
export function BellButton() {
  const unread = useLoad(() => api.get<{ count: number }>("/me/notifications/unread-count"), []);
  const n = unread.data?.count ?? 0;
  return (
    <Link className="icon-btn bell" to="/notifications" aria-label={n ? `알림, 안 읽은 알림 ${n}개` : "알림"}>
      <Icon name="bell" size={25} />
      {n > 0 && <span className="badge" aria-hidden>{n > 99 ? "99+" : n}</span>}
    </Link>
  );
}

export function BackBar({ children, right }: { children?: ReactNode; right?: ReactNode }) {
  const nav = useNavigate();
  return (
    <div className="bar">
      <button className="icon-btn" aria-label="뒤로" onClick={() => nav(-1)}>
        <Icon name="chevron-left" size={26} />
      </button>
      <div className="grow">{children}</div>
      {right}
    </div>
  );
}

export function Loading() {
  return <p className="meta" role="status">불러오는 중…</p>;
}

export function ErrorBox({ text, onRetry }: { text: string; onRetry?: () => void }) {
  return (
    <div className="error" role="alert">
      {text}
      {onRetry && <button className="link" onClick={onRetry}>다시 불러오기</button>}
    </div>
  );
}

export function Section({ title, count, action, children }: { title: string; count?: number; action?: ReactNode; children: ReactNode }) {
  return (
    <section className="section">
      <div className="section-head">
        <h2>{title}{count != null && count > 0 && <span className="count">{count}</span>}</h2>
        {action}
      </div>
      {children}
    </section>
  );
}

/** 목록 이어 보기. 받는 동안 두 번 눌리지 않게 하고, 실패하면 알려 준다. */
export function MoreButton({ children = "더 보기", onMore }: { children?: ReactNode; onMore: () => Promise<void> }) {
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  return (
    <div className="more">
      {err && <p className="error" role="alert">{err}</p>}
      <button className="link" disabled={busy} onClick={() => {
        setBusy(true);
        setErr("");
        onMore().catch((e) => setErr(errorText(e))).finally(() => setBusy(false));
      }}>{children}</button>
    </div>
  );
}

/** 켜고 끄는 스위치. 누를 수 있는 곳은 줄 전체. */
export function Switch({ title, note, checked, disabled, onChange }: {
  title: string; note: string; checked: boolean; disabled?: boolean; onChange: (on: boolean) => void;
}) {
  return (
    <label className="check-row">
      <span className="grow">
        <b>{title}</b>
        <small className="meta">{note}</small>
      </span>
      <input type="checkbox" role="switch" checked={checked} disabled={disabled} onChange={(e) => onChange(e.target.checked)} />
      <span className="check" aria-hidden />
    </label>
  );
}
