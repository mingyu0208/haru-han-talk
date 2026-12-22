/**
 * API 클라이언트.
 *
 * 보안 설계 (SECURITY.md 10단계):
 * - 액세스 토큰은 이 모듈의 변수(메모리)에만 둔다. localStorage·sessionStorage·쿠키에 쓰지 않는다.
 *   → XSS가 생겨도 저장소를 뒤져 토큰을 오래 가져갈 수 없다. 새로고침하면 사라지므로
 *     httpOnly 리프레시 쿠키로 다시 받는다(JS는 그 쿠키를 읽을 수 없다).
 * - 401이면 /auth/refresh 로 한 번만 재발급받고 원래 요청을 한 번만 다시 보낸다.
 * - 재발급은 동시에 하나만 한다. 리프레시 토큰은 한 번 쓰면 폐기되므로(교체),
 *   두 요청이 같은 토큰으로 재발급하면 서버가 "재사용 = 탈취"로 보고 세션을 끊는다.
 */

export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly code: string,
    message: string,
    /** 오류 본문의 추가 필드(예: WEAK_PASSWORD의 reason) */
    readonly detail: Record<string, unknown> = {},
  ) {
    super(message);
  }
}

type Options = {
  fetch?: typeof fetch;
  base?: string;
  onAuthLost?: () => void;
  /** 재발급을 다른 탭과 겹치지 않게 하는 잠금. 기본은 잠금 없음(테스트·지원하지 않는 브라우저) */
  lock?: <T>(run: () => Promise<T>) => Promise<T>;
};

// 액세스 토큰을 붙여 보내는 /auth/ 요청: 토큰이 만료됐으면 재발급하고 다시 보낸다
const AUTHED = ["/auth/logout", "/auth/password"];

// csrf: 쿠키로 인증되는 요청(refresh, 소셜 가입)에 붙이는 헤더. 서버는 없으면 403
type Body = { json?: unknown; form?: FormData; csrf?: boolean };

const GENERIC = "요청을 처리하지 못했어요. 잠시 후 다시 시도해 주세요.";

async function toError(res: Response): Promise<ApiError> {
  try {
    const data = await res.json();
    const e = data?.error;
    if (e && typeof e.code === "string") {
      return new ApiError(res.status, e.code, typeof e.message === "string" && e.message ? e.message : GENERIC, e);
    }
  } catch {
    // JSON이 아닌 오류(nginx 413 등)
  }
  if (res.status === 413) return new ApiError(413, "HTTP_413", "사진 용량이 너무 커요.");
  return new ApiError(res.status, `HTTP_${res.status}`, GENERIC);
}

async function parse(res: Response): Promise<unknown> {
  if (res.status === 204) return null;
  const text = await res.text();
  return text ? JSON.parse(text) : null;
}

export function createClient(opts: Options = {}) {
  const doFetch = opts.fetch ?? ((...a: Parameters<typeof fetch>) => fetch(...a));
  const base = opts.base ?? "/api/v1";
  const lock = opts.lock ?? (<T>(run: () => Promise<T>) => run());
  let token: string | null = null;
  let refreshing: Promise<boolean> | null = null;

  function send(method: string, path: string, body: Body = {}): Promise<Response> {
    const headers: Record<string, string> = {};
    if (token) headers.Authorization = `Bearer ${token}`;
    if (body.csrf) headers["X-Requested-With"] = "XMLHttpRequest";
    let payload: BodyInit | undefined;
    if (body.form) payload = body.form; // Content-Type은 브라우저가 boundary와 함께 넣는다
    else if (body.json !== undefined) {
      headers["Content-Type"] = "application/json";
      payload = JSON.stringify(body.json);
    }
    return doFetch(base + path, { method, headers, body: payload, credentials: "same-origin" });
  }

  /**
   * 리프레시 쿠키로 새 액세스 토큰을 받는다. 동시에 여러 번 불려도 실제 요청은 하나.
   * - true: 받았다
   * - false: 서버가 401로 거절했다(다시 로그인해야 함)
   * - 예외: 연결 끊김·5xx·429처럼 잠깐 안 되는 것. 로그인이 풀린 게 아니므로 토큰을 버리지 않는다
   */
  function refresh(): Promise<boolean> {
    if (!refreshing) {
      refreshing = (async () => {
        try {
          return await lock(async () => {
            const res = await doFetch(`${base}/auth/refresh`, {
              method: "POST",
              // CSRF 2차 방어: 서버는 이 헤더가 없으면 403
              headers: { "X-Requested-With": "XMLHttpRequest" },
              credentials: "same-origin",
            });
            if (res.status === 401) {
              token = null;
              return false;
            }
            if (!res.ok) throw await toError(res);
            token = ((await res.json()) as { access_token: string }).access_token;
            return true;
          });
        } finally {
          refreshing = null;
        }
      })();
    }
    return refreshing;
  }

  async function request<T>(method: string, path: string, body: Body = {}): Promise<T> {
    const sentWith = token;
    let res = await send(method, path, body);
    // 로그인·가입 실패의 401은 재발급 대상이 아니다. 로그아웃·비밀번호 바꾸기는 토큰이 만료됐어도 되도록 포함.
    if (res.status === 401 && (!path.startsWith("/auth/") || AUTHED.includes(path))) {
      // 다른 요청이 이미 새 토큰을 받아 왔으면 재발급 없이 그 토큰으로 다시 보낸다
      const ok = token && token !== sentWith ? true : await refresh();
      if (!ok) {
        opts.onAuthLost?.();
        throw await toError(res);
      }
      res = await send(method, path, body); // 한 번만 다시 시도
    }
    if (!res.ok) throw await toError(res);
    return (await parse(res)) as T;
  }

  return {
    hasToken: () => token !== null,
    setToken: (t: string | null) => {
      token = t;
    },
    refresh,
    get: <T = unknown>(path: string) => request<T>("GET", path),
    post: <T = unknown>(path: string, json?: unknown) => request<T>("POST", path, { json }),
    put: <T = unknown>(path: string, json?: unknown) => request<T>("PUT", path, { json }),
    patch: <T = unknown>(path: string, json?: unknown) => request<T>("PATCH", path, { json }),
    del: <T = unknown>(path: string) => request<T>("DELETE", path),
    delJson: <T = unknown>(path: string, json: unknown) => request<T>("DELETE", path, { json }),
    upload: <T = unknown>(path: string, form: FormData) => request<T>("POST", path, { form }),
    uploadPut: <T = unknown>(path: string, form: FormData) => request<T>("PUT", path, { form }),

    async login(handle: string, password: string): Promise<void> {
      const r = await request<{ access_token: string }>("POST", "/auth/login", { json: { handle, password } });
      token = r.access_token;
    },
    /** 소셜 로그인 후 아이디를 정해 가입을 마친다. 제공자 정보는 서버가 가진 httpOnly 표(쿠키)로 확인한다. */
    async socialSignup(handle: string, displayName: string): Promise<void> {
      const r = await request<{ access_token: string }>("POST", "/auth/oauth/signup", {
        json: { handle, display_name: displayName },
        csrf: true,
      });
      token = r.access_token;
    },
    /** 서버가 다른 기기의 로그인을 모두 끊고 이 기기에만 새 토큰을 준다. */
    async changePassword(current: string, next: string): Promise<void> {
      const r = await request<{ access_token: string }>("POST", "/auth/password", { json: { current, new: next } });
      token = r.access_token;
    },
    async logout(): Promise<void> {
      try {
        await request("POST", "/auth/logout");
      } catch {
        // 서버가 실패해도 이 기기에서는 로그아웃한다
      } finally {
        token = null;
      }
    },
  };
}

export type Client = ReturnType<typeof createClient>;

/** 앱 전체가 쓰는 하나의 클라이언트. 토큰은 이 인스턴스의 클로저 안에만 있다. */
export const api = createClient({
  onAuthLost: () => window.dispatchEvent(new Event("haru:auth-lost")),
  // 탭이 여러 개여도 쿠키 교체는 한 번에 하나씩(다음 탭은 새 쿠키로 보낸다)
  lock: async (run) => (navigator.locks ? await navigator.locks.request("haru-refresh", run) : await run()),
});
