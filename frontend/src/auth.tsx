import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { api, ApiError } from "./api/client";
import type { Me } from "./api/types";
import { disablePush } from "./lib/push";

type AuthState =
  | { status: "loading" }
  | { status: "offline" } // 서버에 닿지 못해 로그인 여부를 모름(로그아웃이 아님)
  | { status: "out" }
  | { status: "in"; me: Me };

type AuthApi = {
  state: AuthState;
  login: (handle: string, password: string) => Promise<void>;
  socialSignup: (handle: string, displayName: string) => Promise<void>;
  logout: () => Promise<void>;
  setMe: (me: Me) => void;
  retry: () => void;
};

const Ctx = createContext<AuthApi | null>(null);
const SPLASH_MIN_MS = 1100; // '톡!' 애니메이션이 끝까지 보이는 시간

export function AuthProvider({ children }: { children: ReactNode }) {
  const [state, setState] = useState<AuthState>({ status: "loading" });
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    // 새로고침하면 메모리의 액세스 토큰은 사라진다 → httpOnly 리프레시 쿠키로 다시 받는다.
    const started = Date.now();
    let alive = true;
    (async () => {
      let next: AuthState;
      try {
        next = (await api.refresh()) ? { status: "in", me: await api.get<Me>("/me") } : { status: "out" };
      } catch (e) {
        next = { status: e instanceof ApiError && e.status === 401 ? "out" : "offline" };
      }
      const wait = Math.max(0, SPLASH_MIN_MS - (Date.now() - started));
      setTimeout(() => alive && setState(next), wait);
    })();
    const lost = () => setState({ status: "out" });
    window.addEventListener("haru:auth-lost", lost);
    return () => {
      alive = false;
      window.removeEventListener("haru:auth-lost", lost);
    };
  }, [attempt]);

  const retry = useCallback(() => {
    setState({ status: "loading" });
    setAttempt((n) => n + 1);
  }, []);
  useEffect(() => {
    if (state.status !== "offline") return;
    window.addEventListener("online", retry); // 연결이 돌아오면 저절로 다시
    return () => window.removeEventListener("online", retry);
  }, [state.status, retry]);

  const login = useCallback(async (handle: string, password: string) => {
    await api.login(handle, password);
    setState({ status: "in", me: await api.get<Me>("/me") });
  }, []);

  const socialSignup = useCallback(async (handle: string, displayName: string) => {
    await api.socialSignup(handle, displayName);
    setState({ status: "in", me: await api.get<Me>("/me") });
  }, []);

  const logout = useCallback(async () => {
    await disablePush().catch(() => {}); // 로그아웃한 기기로 알림이 가지 않게
    await api.logout();
    setState({ status: "out" });
  }, []);

  const setMe = useCallback((me: Me) => setState({ status: "in", me }), []);

  return <Ctx.Provider value={{ state, login, socialSignup, logout, setMe, retry }}>{children}</Ctx.Provider>;
}

export function useAuth(): AuthApi {
  const v = useContext(Ctx);
  if (!v) throw new Error("AuthProvider 밖");
  return v;
}

/** 로그인한 화면에서만 쓴다. */
export function useMe(): Me {
  const { state } = useAuth();
  if (state.status !== "in") throw new Error("로그인 필요");
  return state.me;
}
