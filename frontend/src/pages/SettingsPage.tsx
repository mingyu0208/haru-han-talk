import { useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router";
import { api, ApiError } from "../api/client";
import type { Category } from "../api/types";
import { useAuth, useMe } from "../auth";
import { Icon } from "../components/Icon";
import { BackBar, ErrorBox, Loading, Section } from "../components/ui";
import { errorText, useLoad } from "../lib/hooks";
import { disablePush } from "../lib/push";
import { WEAK_PASSWORD } from "../lib/password";
import { savedTheme, saveTheme, type Theme } from "../lib/theme";

/** 설정(내 프로필 오른쪽 위): 화면 모드, 카테고리, 비밀번호, 개인정보 안내, 로그아웃, 계정 삭제. */
export function SettingsPage() {
  const me = useMe();
  const { logout } = useAuth();
  const [ask, setAsk] = useState(false);
  const [bye, setBye] = useState(false);
  return (
    <div className="screen bare">
      <BackBar><h1 className="lead">설정</h1></BackBar>
      <ThemePicker />
      <Categories />
      {me.has_password && <PasswordForm handle={me.handle} />}
      <Section title="계정">
        <div className="menu-list">
          {me.is_admin && <Link to="/admin"><Icon name="shield" size={20} /><span className="grow">관리</span><Icon name="chevron-right" size={18} /></Link>}
          <Link to="/privacy"><Icon name="lock" size={20} /><span className="grow">개인정보 안내</span><Icon name="chevron-right" size={18} /></Link>
          {/* 실수로 누르는 것을 막으려고 한 번 더 묻는다 */}
          {ask
            ? <button onClick={() => void logout()}><b>정말 로그아웃</b></button>
            : <button onClick={() => setAsk(true)}>로그아웃</button>}
          <button className="danger-text" onClick={() => setBye(true)}>계정 삭제</button>
        </div>
      </Section>
      {bye && <WithdrawDialog onClose={() => setBye(false)} />}
    </div>
  );
}

const THEMES: [Theme, string][] = [["auto", "기기 설정"], ["light", "라이트"], ["dark", "다크"]];

function ThemePicker() {
  const [theme, setTheme] = useState(savedTheme);
  return (
    <Section title="화면 모드">
      <div className="segment" role="radiogroup" aria-label="화면 모드">
        {THEMES.map(([id, label]) => (
          <button key={id} type="button" role="radio" aria-checked={theme === id} className={theme === id ? "on" : ""}
            onClick={() => { saveTheme(id); setTheme(id); }}>{label}</button>
        ))}
      </div>
    </Section>
  );
}

function Categories() {
  const list = useLoad(() => api.get<{ categories: Category[] }>("/me/categories"), []);
  const [edit, setEdit] = useState<string | null>(null);
  const [name, setName] = useState("");
  const [removing, setRemoving] = useState(false);
  const [err, setErr] = useState("");
  const cur = list.data?.categories.find((c) => c.id === edit);

  function open(c: Category) {
    setEdit(edit === c.id ? null : c.id);
    setName(c.name);
    setRemoving(false);
    setErr("");
  }
  async function run(fn: () => Promise<unknown>) {
    setErr("");
    try {
      await fn();
      setEdit(null);
      list.reload();
    } catch (e) {
      setErr(e instanceof ApiError && e.status === 422 ? "이름은 1~20자로 적어 주세요." : errorText(e));
    }
  }

  return (
    <Section title="카테고리">
      {list.loading && !list.data && <Loading />}
      {list.error && <ErrorBox text={errorText(list.error)} onRetry={list.reload} />}
      <div className="chips">
        {/* 미분류는 지우거나 바꿀 수 없다(카테고리를 지우면 기록이 옮겨 가는 곳) */}
        {list.data?.categories.filter((c) => !c.is_system).map((c) => (
          <button key={c.id} className={edit === c.id ? "chip on" : "chip"} aria-expanded={edit === c.id} onClick={() => open(c)}>{c.name}</button>
        ))}
      </div>
      {cur ? (
        <form className="sub-form" onSubmit={(e: FormEvent) => { e.preventDefault(); void run(() => api.patch(`/me/categories/${cur.id}`, { name })); }}>
          <div className="input"><input aria-label="카테고리 이름" value={name} maxLength={20} required onChange={(e) => setName(e.target.value)} /></div>
          {removing && <p className="meta">지워도 사진은 남아요. 이 카테고리에만 있던 기록은 미분류로 옮겨져요.</p>}
          <div className="row">
            <button className="pill" disabled={!name.trim() || name.trim() === cur.name}>이름 바꾸기</button>
            {removing
              ? <button type="button" className="pill warn" onClick={() => void run(() => api.del(`/me/categories/${cur.id}`))}>정말 지우기</button>
              : <button type="button" className="pill soft" onClick={() => setRemoving(true)}>지우기</button>}
          </div>
        </form>
      ) : <p className="meta">누르면 이름을 바꾸거나 지울 수 있어요. 새 카테고리는 기록을 올릴 때 만들어요.</p>}
      {err && <ErrorBox text={err} />}
    </Section>
  );
}

function PasswordForm({ handle }: { handle: string }) {
  const [open, setOpen] = useState(false);
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [err, setErr] = useState("");
  const [done, setDone] = useState(false);
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setErr("");
    try {
      await api.changePassword(current, next);
      setCurrent("");
      setNext("");
      setOpen(false);
      setDone(true);
    } catch (e2) {
      setErr(e2 instanceof ApiError && e2.code === "WEAK_PASSWORD" ? WEAK_PASSWORD[String(e2.detail.reason)] ?? e2.message : errorText(e2));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Section title="비밀번호">
      {done && <p className="notice" role="status">비밀번호를 바꿨어요. 다른 기기에서는 로그아웃돼요.</p>}
      {!open ? (
        <button className="pill soft" onClick={() => { setOpen(true); setDone(false); }}>비밀번호 바꾸기</button>
      ) : (
        <form className="sub-form" onSubmit={submit}>
          {/* 비밀번호 관리자가 어느 계정인지 알 수 있게 */}
          <input type="text" autoComplete="username" value={handle} readOnly hidden />
          <label className="field">
            <span className="label">현재 비밀번호</span>
            <div className="input"><input aria-label="현재 비밀번호" type="password" autoComplete="current-password" maxLength={256} required
              value={current} onChange={(e) => setCurrent(e.target.value)} /></div>
          </label>
          <label className="field">
            <span className="label">새 비밀번호 (10자 이상)</span>
            <div className="input"><input aria-label="새 비밀번호" type="password" autoComplete="new-password" minLength={10} maxLength={72} required
              value={next} onChange={(e) => setNext(e.target.value)} /></div>
          </label>
          {err && <ErrorBox text={err} />}
          <div className="row">
            <button className="pill" disabled={busy}>{busy ? "바꾸는 중…" : "바꾸기"}</button>
            <button type="button" className="pill soft" onClick={() => { setOpen(false); setErr(""); }}>취소</button>
          </div>
        </form>
      )}
    </Section>
  );
}

/** 계정 삭제 확인(브라우저 경고창 대신 화면 안 상자). 비밀번호, 소셜 전용 계정은 아이디로 본인 확인. */
function WithdrawDialog({ onClose }: { onClose: () => void }) {
  const me = useMe();
  const nav = useNavigate();
  const [value, setValue] = useState("");
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const label = me.has_password ? "비밀번호" : "아이디";

  async function go() {
    setBusy(true);
    setErr("");
    try {
      await api.delJson("/me", me.has_password ? { password: value } : { handle: value.trim() });
      await disablePush().catch(() => {});
      window.dispatchEvent(new Event("haru:auth-lost"));
      nav("/login", { replace: true });
    } catch (e) {
      setErr(errorText(e));
      setBusy(false);
    }
  }

  return (
    <div className="room-dialog-back" onClick={onClose}>
      <div className="room-dialog" role="dialog" aria-modal="true" aria-labelledby="bye-title" onClick={(e) => e.stopPropagation()}>
        <p id="bye-title" className="lead">계정을 삭제할까요?</p>
        <p className="meta">모든 기록과 사진이 지워져요. 댓글·좋아요·팔로우·방도 함께 지워지고 되돌릴 수 없어요.</p>
        <label className="field">
          <span className="label">{me.has_password ? "비밀번호를 입력해 주세요" : `아이디(${me.handle})를 입력해 주세요`}</span>
          <div className="input">
            <input aria-label={label} type={me.has_password ? "password" : "text"} autoComplete={me.has_password ? "current-password" : "off"}
              value={value} maxLength={256} onChange={(e) => setValue(e.target.value)} />
          </div>
        </label>
        {err && <p className="error" role="alert">{err}</p>}
        <button className="btn danger wide" disabled={busy || !value} onClick={go}>{busy ? "삭제하는 중…" : "삭제하기"}</button>
        <button className="btn ghost wide" disabled={busy} onClick={onClose}>취소</button>
      </div>
    </div>
  );
}
