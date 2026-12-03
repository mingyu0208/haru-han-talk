import type { ReactNode } from "react";
import { Link, useNavigate } from "react-router";
import { useMe } from "../auth";
import { Icon } from "./Icon";

export function Avatar({ name, url, size }: { name: string; url?: string | null; size?: "sm" | "lg" | "xl" }) {
  // 프로필 사진이 없으면 이름 첫 글자. 글자로 렌더링되므로 이스케이프는 React가 한다.
  const cls = size ? `avatar ${size}` : "avatar";
  if (url) return <img className={cls} src={url} alt="" />;
  return <span className={cls}>{Array.from(name)[0] ?? "?"}</span>;
}

/** 모든 탭 오른쪽 위: 누르면 바로 내 프로필. */
export function MeButton() {
  const me = useMe();
  return (
    <Link className="icon-btn me-btn" to="/me" aria-label="내 프로필" data-testid="me-button">
      <Avatar name={me.display_name} url={me.avatar_url} size="sm" />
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

export function ErrorBox({ text }: { text: string }) {
  return <p className="error" role="alert">{text}</p>;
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
