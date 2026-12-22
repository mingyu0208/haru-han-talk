/** 화면 모드. 이 기기에만 저장한다: 비밀이 아니라서 쿠키면 충분하고, 토큰이 들어가지 않는 저장 방식 하나만 쓴다. */
export type Theme = "auto" | "light" | "dark";
const NAME = "theme";

export function savedTheme(): Theme {
  const v = document.cookie.split("; ").find((c) => c.startsWith(`${NAME}=`))?.slice(NAME.length + 1);
  return v === "light" || v === "dark" ? v : "auto"; // 그 밖의 값은 버린다
}

export function applyTheme(t: Theme) {
  const root = document.documentElement;
  if (t === "auto") delete root.dataset.theme;
  else root.dataset.theme = t;
  // 주소창·상태 표시줄 색
  for (const m of document.querySelectorAll<HTMLMetaElement>('meta[name="theme-color"]')) {
    const dark = t === "auto" ? m.media.includes("dark") : t === "dark";
    m.content = dark ? "#12181d" : "#ffffff";
  }
}

export function saveTheme(t: Theme) {
  const secure = location.protocol === "https:" ? "; Secure" : "";
  document.cookie = `${NAME}=${t}; Path=/; Max-Age=${t === "auto" ? 0 : 31_536_000}; SameSite=Lax${secure}`;
  applyTheme(t);
}
