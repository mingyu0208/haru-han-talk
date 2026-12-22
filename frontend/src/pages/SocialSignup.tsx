import { useEffect, useState, type FormEvent } from "react";
import { Link } from "react-router";
import { Wave } from "../components/Glass";
import { api, ApiError } from "../api/client";
import { useAuth } from "../auth";
import { errorText } from "../lib/hooks";

const NAME: Record<string, string> = { google: "Google", kakao: "카카오" };

/** 구글·카카오로 처음 들어온 사람이 친구가 찾을 아이디와 이름을 정하는 화면. */
export function SocialSignup() {
  const { socialSignup } = useAuth();
  const [provider, setProvider] = useState<string | null>(null);
  const [expired, setExpired] = useState(false);
  const [handle, setHandle] = useState("");
  const [name, setName] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api.get<{ provider: string; suggested_name: string | null }>("/auth/oauth/signup").then(
      (r) => {
        setProvider(r.provider);
        if (r.suggested_name) setName(r.suggested_name);
      },
      () => setExpired(true),
    );
  }, []);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      await socialSignup(handle, name);
    } catch (err) {
      if (err instanceof ApiError && err.status === 422) setError("아이디는 영문 소문자, 숫자, _로 4~20자예요.");
      else if (err instanceof ApiError && (err.code === "SIGNUP_EXPIRED" || err.code === "ALREADY_SIGNED_UP")) {
        setError(err.message);
        setExpired(true);
      } else setError(errorText(err));
    } finally {
      setBusy(false);
    }
  }

  if (expired) {
    return (
      <main className="auth">
      <div className="auth-liquid" aria-hidden><Wave /></div>
        <p className="logo small" aria-hidden="true">하루한<i>톡!</i></p>
        <h1 className="display">다시 시작해 주세요</h1>
        <p className="auth-lead">{error || "가입 시간이 지났어요. 로그인 화면에서 처음부터 다시 해 주세요."}</p>
        <div className="foot"><Link to="/login" className="link">로그인 화면으로</Link></div>
      </main>
    );
  }

  return (
    <main className="auth">
      <div className="auth-liquid" aria-hidden><Wave /></div>
      <p className="logo small" aria-hidden="true">하루한<i>톡!</i></p>
      <h1 className="display">거의 다 됐어요</h1>
      <p className="auth-lead">
        {provider ? `${NAME[provider] ?? provider} 계정을 확인했어요. ` : ""}친구가 나를 찾을 아이디와 이름을 정해 주세요.
      </p>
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
        {error && <p className="error" role="alert">{error}</p>}
        <p className="meta">가입하면 <Link to="/privacy" className="text-link">개인정보 안내</Link>에 적힌 대로 정보를 다루는 데 동의하게 돼요.</p>
        <button className="btn" disabled={busy || !provider}>{busy ? "가입하는 중…" : "가입 마치기"}</button>
      </form>
      <div className="foot"><Link to="/login" className="link">취소하고 돌아가기</Link></div>
    </main>
  );
}
