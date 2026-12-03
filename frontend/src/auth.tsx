import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { api } from "./api/client";
import type { Me } from "./api/types";
import { disablePush } from "./lib/push";

type AuthState =
  | { status: "loading" }
  | { status: "out" }
  | { status: "in"; me: Me };

type AuthApi = {
  state: AuthState;
  login: (handle: string, password: string) => Promise<void>;
  socialSignup: (handle: string, displayName: string) => Promise<void>;
  logout: () => Promise<void>;
  setMe: (me: Me) => void;
};

const Ctx = createContext<AuthApi | null>(null);
const SPLASH_MIN_MS = 1100; // '톡!' 애니메이션이 끝까지 보이는 시간

export function AuthProvider({ children }: { children: ReactNode }) {
  const [state, setState] = useState<AuthState>({ status: "loading" });

  useEffect(() => {
    // 새로고침하면 메모리의 액세스 토큰은 사라진다 → httpOnly 리프레시 쿠키로 다시 받는다.
    const started = Date.now();
    let alive = true;
    (async () => {
      let next: AuthState = { status: "out" };
      if (await api.refresh()) {
        try {
          next = { status: "in", me: await api.get<Me>("/me") };
        } catch {
          // 아래에서 로그아웃 상태로
        }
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
  }, []);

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

  return <Ctx.Provider value={{ state, login, socialSignup, logout, setMe }}>{children}</Ctx.Provider>;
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
