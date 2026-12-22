import { describe, expect, it, vi } from "vitest";
import { ApiError, createClient } from "./client";

type Call = { url: string; init: RequestInit };

function json(status: number, body: unknown): Response {
  return new Response(body === null ? null : JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

/** 응답을 순서대로 돌려주는 가짜 fetch. 호출 기록을 남긴다. */
function fakeFetch(...responses: (Response | (() => Response))[]) {
  const calls: Call[] = [];
  const fn = vi.fn(async (url: string, init: RequestInit = {}) => {
    calls.push({ url, init });
    const r = responses.shift();
    if (!r) throw new Error(`예상하지 못한 요청: ${url}`);
    return typeof r === "function" ? r() : r;
  });
  return { fn: fn as unknown as typeof fetch, calls };
}

const header = (c: Call, name: string) => new Headers(c.init.headers).get(name);

describe("API 클라이언트", () => {
  it("소셜 가입은 CSRF 헤더를 붙여 보내고 받은 토큰을 쓴다. 일반 요청엔 그 헤더가 없다", async () => {
    const f = fakeFetch(json(200, { access_token: "S1", expires_in: 900 }), json(200, { handle: "me" }));
    const c = createClient({ fetch: f.fn });
    await c.socialSignup("me_me", "나");
    expect(f.calls[0].url).toBe("/api/v1/auth/oauth/signup");
    expect(header(f.calls[0], "X-Requested-With")).toBe("XMLHttpRequest");
    expect(JSON.parse(String(f.calls[0].init.body))).toEqual({ handle: "me_me", display_name: "나" });
    await c.get("/me");
    expect(header(f.calls[1], "Authorization")).toBe("Bearer S1");
    expect(header(f.calls[1], "X-Requested-With")).toBeNull();
  });

  it("로그인하면 액세스 토큰을 메모리에만 두고 요청에 Bearer로 붙인다", async () => {
    const f = fakeFetch(json(200, { access_token: "A1", expires_in: 900 }), json(200, { handle: "me" }));
    const c = createClient({ fetch: f.fn });
    await c.login("me", "pw");
    await c.get("/me");
    expect(header(f.calls[1], "Authorization")).toBe("Bearer A1");
    // 토큰을 브라우저 저장소에 쓰지 않는다(이 테스트 환경엔 localStorage 자체가 없음 → 썼다면 예외)
    expect(c.hasToken()).toBe(true);
  });

  it("401이면 /auth/refresh(X-Requested-With)로 재발급받고 원래 요청을 한 번 다시 보낸다", async () => {
    const f = fakeFetch(
      json(401, { error: { code: "UNAUTHORIZED", message: "" } }),
      json(200, { access_token: "A2", expires_in: 900 }),
      json(200, { ok: true }),
    );
    const c = createClient({ fetch: f.fn });
    c.setToken("OLD");
    expect(await c.get("/me")).toEqual({ ok: true });
    expect(f.calls[1].url).toBe("/api/v1/auth/refresh");
    expect(f.calls[1].init.method).toBe("POST");
    expect(header(f.calls[1], "X-Requested-With")).toBe("XMLHttpRequest");
    expect(f.calls[1].init.credentials).toBe("same-origin");
    expect(header(f.calls[2], "Authorization")).toBe("Bearer A2");
  });

  it("동시에 401이 여러 개 나도 재발급은 한 번만 한다(리프레시 토큰 재사용 탐지에 걸리지 않게)", async () => {
    let refreshes = 0;
    const fn = vi.fn(async (url: string, init: RequestInit = {}) => {
      if (url.endsWith("/auth/refresh")) {
        refreshes++;
        await new Promise((r) => setTimeout(r, 10));
        return json(200, { access_token: "NEW", expires_in: 900 });
      }
      const auth = new Headers(init.headers).get("Authorization");
      return auth === "Bearer NEW" ? json(200, { url }) : json(401, { error: { code: "UNAUTHORIZED" } });
    });
    const c = createClient({ fetch: fn as unknown as typeof fetch });
    c.setToken("OLD");
    await Promise.all([c.get("/a"), c.get("/b"), c.get("/c")]);
    expect(refreshes).toBe(1);
  });

  it("재발급도 실패하면 토큰을 버리고 onAuthLost를 부르고 401 오류를 던진다", async () => {
    const lost = vi.fn();
    const f = fakeFetch(json(401, { error: { code: "UNAUTHORIZED" } }), json(401, { error: { code: "REFRESH_TOKEN_REUSED" } }));
    const c = createClient({ fetch: f.fn, onAuthLost: lost });
    c.setToken("OLD");
    await expect(c.get("/me")).rejects.toMatchObject({ status: 401 });
    expect(c.hasToken()).toBe(false);
    expect(lost).toHaveBeenCalledOnce();
  });

  it.each([
    ["연결 끊김", () => { throw new TypeError("Failed to fetch"); }],
    ["서버 재시작(502)", () => new Response("<html>502</html>", { status: 502 })],
    ["횟수 제한(429)", () => json(429, { error: { code: "RATE_LIMITED", message: "잠시 후" } })],
  ])("재발급이 잠깐 안 되는 것(%s)은 로그아웃이 아니다: 오류만 던지고 다음에 다시 시도한다", async (_name, temporary) => {
    const lost = vi.fn();
    const f = fakeFetch(
      json(401, { error: { code: "UNAUTHORIZED" } }),
      temporary as () => Response,
      json(401, { error: { code: "UNAUTHORIZED" } }),
      json(200, { access_token: "A2", expires_in: 900 }),
      json(200, { ok: true }),
    );
    const c = createClient({ fetch: f.fn, onAuthLost: lost });
    c.setToken("OLD");
    await expect(c.get("/me")).rejects.not.toMatchObject({ status: 401 });
    expect(lost).not.toHaveBeenCalled();
    expect(await c.get("/me")).toEqual({ ok: true });
  });

  it("재발급은 잠금 안에서 한다(탭 두 개가 같은 쿠키로 동시에 재발급하지 않게)", async () => {
    const order: string[] = [];
    const lock = async <T,>(run: () => Promise<T>): Promise<T> => {
      order.push("lock");
      const r = await run();
      order.push("unlock");
      return r;
    };
    const f = fakeFetch(() => { order.push("fetch"); return json(200, { access_token: "A", expires_in: 900 }); });
    const c = createClient({ fetch: f.fn, lock });
    expect(await c.refresh()).toBe(true);
    expect(order).toEqual(["lock", "fetch", "unlock"]);
  });

  it("비밀번호를 바꾸면 새 토큰을 쓰고, 액세스 토큰이 만료됐으면 재발급 후 다시 보낸다", async () => {
    const f = fakeFetch(
      json(401, { error: { code: "UNAUTHORIZED" } }),
      json(200, { access_token: "A2", expires_in: 900 }),
      json(200, { access_token: "A3", expires_in: 900 }),
      json(200, {}),
    );
    const c = createClient({ fetch: f.fn });
    c.setToken("OLD");
    await c.changePassword("old", "new");
    expect(f.calls.map((x) => x.url.replace("/api/v1", ""))).toEqual(["/auth/password", "/auth/refresh", "/auth/password"]);
    await c.get("/me");
    expect(header(f.calls[3], "Authorization")).toBe("Bearer A3");
  });

  it("재발급 후 다시 401이면 더 반복하지 않는다(무한 루프 방지)", async () => {
    const f = fakeFetch(
      json(401, { error: { code: "UNAUTHORIZED" } }),
      json(200, { access_token: "A2", expires_in: 900 }),
      json(401, { error: { code: "UNAUTHORIZED" } }),
    );
    const c = createClient({ fetch: f.fn });
    c.setToken("OLD");
    await expect(c.get("/me")).rejects.toBeInstanceOf(ApiError);
    expect(f.calls).toHaveLength(3);
  });

  it("로그인 실패(401)는 재발급을 시도하지 않고 서버 문구를 그대로 전달한다", async () => {
    const f = fakeFetch(json(401, { error: { code: "INVALID_CREDENTIALS", message: "아이디 또는 비밀번호가 올바르지 않습니다." } }));
    const c = createClient({ fetch: f.fn });
    await expect(c.login("x", "y")).rejects.toMatchObject({ code: "INVALID_CREDENTIALS", message: "아이디 또는 비밀번호가 올바르지 않습니다." });
    expect(f.calls).toHaveLength(1);
  });

  it("오류 본문이 JSON이 아니어도(예: nginx 413) 상태 코드로 ApiError를 만든다", async () => {
    const f = fakeFetch(new Response("<html>413</html>", { status: 413 }));
    const c = createClient({ fetch: f.fn });
    c.setToken("T");
    await expect(c.get("/x")).rejects.toMatchObject({ status: 413, code: "HTTP_413" });
  });

  it("204 응답은 null을 돌려준다", async () => {
    const f = fakeFetch(new Response(null, { status: 204 }));
    const c = createClient({ fetch: f.fn });
    c.setToken("T");
    expect(await c.del("/x")).toBeNull();
  });

  it("FormData 업로드에는 Content-Type을 직접 넣지 않는다(브라우저가 boundary를 붙이도록)", async () => {
    const f = fakeFetch(json(201, { photos: [] }));
    const c = createClient({ fetch: f.fn });
    c.setToken("T");
    await c.upload("/photos", new FormData());
    expect(header(f.calls[0], "Content-Type")).toBeNull();
    expect(header(f.calls[0], "Authorization")).toBe("Bearer T");
  });

  it("로그아웃은 서버 응답과 상관없이 메모리의 토큰을 지운다", async () => {
    const f = fakeFetch(json(500, { error: { code: "INTERNAL_ERROR" } }));
    const c = createClient({ fetch: f.fn });
    c.setToken("T");
    await c.logout();
    expect(c.hasToken()).toBe(false);
  });
});
