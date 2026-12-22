import { useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router";
import { Wave } from "../components/Glass";
import { useAuth } from "../auth";
import { Icon } from "../components/Icon";
import { errorText } from "../lib/hooks";

export function Login() {
  const { login } = useAuth();
  const nav = useNavigate();
  const [handle, setHandle] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      await login(handle, password);
      nav("/", { replace: true });
    } catch (err) {
      // 서버 문구를 그대로 보여준다: 아이디 없음/비밀번호 틀림이 같은 문구(계정 존재 여부 숨김)
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="auth">
      <div className="auth-liquid" aria-hidden><Wave /></div>
      <h1 className="logo">하루한<i>톡!</i></h1>
      <p className="auth-lead">오늘 먹은 것, 간 곳, 본 것. 한 장으로 남겨요.</p>
      <form onSubmit={submit}>
        <label className="field">
          <span className="label">아이디</span>
          <div className="input">
            <input aria-label="아이디" autoComplete="username" autoCapitalize="none"
              value={handle} onChange={(e) => setHandle(e.target.value)} required maxLength={64} />
          </div>
        </label>
        <label className="field">
          <span className="label">비밀번호</span>
          <div className="input">
            <input aria-label="비밀번호" type="password" autoComplete="current-password"
              value={password} onChange={(e) => setPassword(e.target.value)} required maxLength={256} />
          </div>
        </label>
        {error && <p className="error" role="alert">{error}</p>}
        <button className="btn" disabled={busy}>{busy ? "로그인하는 중…" : "로그인"}</button>
      </form>
      <div className="foot">
        <Link to="/signup" className="link">처음이에요. 가입할게요</Link>
        <div className="note"><Icon name="lock" size={14} />비밀번호는 되돌릴 수 없는 방식으로 저장돼요</div>
        <Link to="/privacy" className="meta">개인정보 안내</Link>
      </div>
    </main>
  );
}
