import { useState, type FormEvent } from "react";
import { Link } from "react-router";
import { Wave } from "../components/Glass";
import { api, ApiError } from "../api/client";
import { useAuth } from "../auth";
import { SocialButtons } from "../components/SocialButtons";
import { errorText } from "../lib/hooks";
import { WEAK_PASSWORD } from "../lib/password";

export function Signup() {
  const { login } = useAuth();
  const [handle, setHandle] = useState("");
  const [name, setName] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      await api.post("/auth/signup", { handle, display_name: name, password });
      await login(handle, password);
    } catch (err) {
      if (err instanceof ApiError && err.code === "WEAK_PASSWORD") {
        setError(WEAK_PASSWORD[String(err.detail.reason)] ?? err.message);
      } else if (err instanceof ApiError && err.status === 422) {
        setError("아이디는 영문 소문자·숫자·밑줄(_)로 4~20자예요.");
      } else setError(errorText(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="auth">
      <div className="auth-liquid" aria-hidden><Wave /></div>
      <p className="logo small" aria-hidden="true">하루한<i>톡!</i></p>
      <h1 className="display">반가워요</h1>
      <p className="auth-lead">친구가 나를 찾을 아이디와 이름을 정해 주세요.</p>
      <form onSubmit={submit}>
        <label className="field">
          <span className="label">아이디 (영문 소문자, 숫자, _ 4~20자)</span>
          <div className="input">
            <input aria-label="아이디" autoComplete="username" autoCapitalize="none" pattern="[a-z0-9_]{4,20}"
              value={handle} onChange={(e) => setHandle(e.target.value.toLowerCase())} required />
          </div>
        </label>
        <label className="field">
          <span className="label">이름 (친구에게 보여요)</span>
          <div className="input">
            <input aria-label="이름" value={name} onChange={(e) => setName(e.target.value)} required maxLength={20} />
          </div>
        </label>
        <label className="field">
          <span className="label">비밀번호 (10자 이상)</span>
          <div className="input">
            <input aria-label="비밀번호" type="password" autoComplete="new-password" minLength={10} maxLength={72}
              value={password} onChange={(e) => setPassword(e.target.value)} required />
          </div>
        </label>
        {error && <p className="error" role="alert">{error}</p>}
        <p className="meta">가입하면 <Link to="/privacy" className="text-link">개인정보 안내</Link>에 적힌 대로 정보를 다루는 데 동의하게 돼요.</p>
        <button className="btn" disabled={busy}>{busy ? "가입하는 중…" : "가입하기"}</button>
      </form>
      <SocialButtons />
      <div className="foot">
        <Link to="/login" className="link">이미 계정이 있어요</Link>
      </div>
    </main>
  );
}
