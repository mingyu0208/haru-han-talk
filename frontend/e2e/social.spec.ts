import { expect, test } from "@playwright/test";
import { watch } from "./helpers";

// 실제 구글·카카오 왕복은 키가 있어야 해서 여기서는 화면 쪽만 확인한다.
// 서버 흐름(state·PKCE·가입 표·계정 생성)은 backend/tests/test_oauth_api.py.

test("키가 없으면 소셜 버튼이 없고 시작 주소도 404", async ({ page }) => {
  watch(page);
  await page.goto("/login");
  await expect(page.getByRole("button", { name: "로그인" })).toBeVisible();
  await expect(page.getByText("또는")).toHaveCount(0);
  const r = await page.request.get("/api/v1/auth/oauth/google/start", { maxRedirects: 0 });
  expect(r.status()).toBe(404);
});

test("설정된 제공자만 버튼으로 보이고, 서버의 시작 주소로 이동한다", async ({ page }) => {
  watch(page);
  await page.route("**/api/v1/auth/oauth/providers", (r) => r.fulfill({ json: { providers: ["google", "kakao"] } }));
  for (const path of ["/login", "/signup"]) {
    await page.goto(path);
    await expect(page.getByRole("link", { name: "Google 계정으로 계속하기" })).toHaveAttribute("href", "/api/v1/auth/oauth/google/start");
    await expect(page.getByRole("link", { name: "카카오 로그인" })).toHaveAttribute("href", "/api/v1/auth/oauth/kakao/start");
  }
});

test("제공자에서 돌아온 오류는 정해진 문구로만 보인다", async ({ page }) => {
  watch(page);
  await page.goto("/login?oauth_error=cancelled");
  await expect(page.getByRole("alert")).toHaveText("로그인을 취소했어요.");
  await page.goto(`/login?oauth_error=${encodeURIComponent("<b>가짜 안내</b>")}`);
  await expect(page.getByRole("alert")).toHaveText("로그인하지 못했어요. 잠시 후 다시 시도해 주세요.");
  await expect(page.getByText("가짜 안내")).toHaveCount(0);
});

test("가입 표가 없으면 처음부터 다시 하라고 안내한다", async ({ page }) => {
  watch(page);
  await page.goto("/signup/social");
  await expect(page.getByRole("heading", { name: "다시 시작해 주세요" })).toBeVisible();
});

test("아이디 정하기: 추천 이름을 채우고, CSRF 헤더를 붙여 보낸다", async ({ page }) => {
  watch(page);
  await page.route("**/api/v1/auth/oauth/signup", async (r) => {
    if (r.request().method() === "GET") return r.fulfill({ json: { provider: "kakao", suggested_name: "민지" } });
    expect(r.request().headers()["x-requested-with"]).toBe("XMLHttpRequest");
    expect(r.request().postDataJSON()).toEqual({ handle: "minji_k", display_name: "민지" });
    return r.fulfill({ status: 409, json: { error: { code: "HANDLE_TAKEN", message: "이미 사용 중인 아이디입니다." } } });
  });
  await page.goto("/signup/social");
  await expect(page.getByText("카카오 계정을 확인했어요.", { exact: false })).toBeVisible();
  await expect(page.getByLabel("이름")).toHaveValue("민지");
  await page.getByLabel("아이디").fill("minji_k");
  await page.getByRole("button", { name: "가입 마치기" }).click();
  await expect(page.getByRole("alert")).toHaveText("이미 사용 중인 아이디입니다.");
});
