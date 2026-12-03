import { useEffect, useState } from "react";
import { api } from "../api/client";

const LABEL: Record<string, string> = {
  google: "Google 계정으로 계속하기",
  kakao: "카카오 로그인",
};

/** 서버에 키가 설정된 제공자만 보여준다. 누르면 페이지 전체가 서버 → 제공자 로그인 화면으로 이동한다. */
export function SocialButtons() {
  const [providers, setProviders] = useState<string[]>([]);
  useEffect(() => {
    api.get<{ providers: string[] }>("/auth/oauth/providers").then((r) => setProviders(r.providers), () => {});
  }, []);
  if (!providers.length) return null;
  return (
    <div className="social-list">
      <div className="divider"><span>또는</span></div>
      {providers.map((p) => (
        <a key={p} className={`social ${p}`} href={`/api/v1/auth/oauth/${p}/start`}>
          {p === "google" ? <GoogleMark /> : <KakaoMark />}
          {LABEL[p] ?? p}
        </a>
      ))}
    </div>
  );
}

function GoogleMark() {
  return (
    <svg width="18" height="18" viewBox="0 0 18 18" aria-hidden="true">
      <path fill="#EA4335" d="M9 3.48c1.69 0 2.83.73 3.48 1.34l2.54-2.48C13.46.89 11.43 0 9 0 5.48 0 2.44 2.02.96 4.96l2.91 2.26C4.6 5.05 6.62 3.48 9 3.48z" />
      <path fill="#4285F4" d="M17.64 9.2c0-.74-.06-1.28-.19-1.84H9v3.34h4.96c-.1.83-.64 2.08-1.84 2.92l2.84 2.2c1.7-1.57 2.68-3.88 2.68-6.62z" />
      <path fill="#FBBC05" d="M3.88 10.78A5.54 5.54 0 0 1 3.58 9c0-.62.11-1.22.29-1.78L.96 4.96A9 9 0 0 0 0 9c0 1.45.35 2.82.96 4.04l2.92-2.26z" />
      <path fill="#34A853" d="M9 18c2.43 0 4.47-.8 5.96-2.18l-2.84-2.2c-.76.53-1.78.9-3.12.9-2.38 0-4.4-1.57-5.12-3.74L.97 13.04C2.45 15.98 5.48 18 9 18z" />
    </svg>
  );
}

function KakaoMark() {
  return (
    <svg width="18" height="18" viewBox="0 0 18 18" aria-hidden="true">
      <path fill="#000" d="M9 1.5C4.58 1.5 1 4.3 1 7.75c0 2.2 1.46 4.13 3.67 5.24l-.94 3.44c-.08.3.26.54.52.37l4.1-2.72c.21.02.43.03.65.03 4.42 0 8-2.8 8-6.25S13.42 1.5 9 1.5z" />
    </svg>
  );
}
