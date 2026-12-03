import { expect, test } from "@playwright/test";
import { readFileSync } from "node:fs";
import { newUser, passStreak, PHOTO } from "./helpers";

/**
 * 개발 환경은 AI_PROVIDER=disabled 라서 실제 AI 결과가 나오지 않는다.
 * 이 테스트는 "AI 결과가 왔을 때 화면이 올바로 동작하는지"만 본다:
 * 업로드 응답과 사진 조회 응답의 ai 부분만 가짜로 바꾸고, 나머지(저장·확정)는 실제 서버를 쓴다.
 * (업로드 자체는 실제 서버에 한다. 응답의 ai_status만 'pending'으로 바꿔 화면이 결과를 기다리게 함)
 * 실제 Gemini 호출은 키가 생기면 따로 확인한다(HANDOFF 참고).
 */
test("AI 추천 → '맞아요'를 누르면 추천 이름·카테고리로 기록된다", async ({ browser }) => {
  const u = await newUser(browser, "e2eai", "에이아이");
  const page = u.page;
  const cats = await page.evaluate(async () => {
    const r = await fetch("/api/v1/auth/refresh", { method: "POST", headers: { "X-Requested-With": "XMLHttpRequest" } });
    const { access_token } = await r.json();
    return (await (await fetch("/api/v1/me/categories", { headers: { Authorization: `Bearer ${access_token}` } })).json()).categories;
  });
  const pizza = cats.find((c: { name: string }) => c.name === "피자");
  expect(pizza).toBeTruthy();

  await page.route("**/api/v1/photos", async (route) => {
    if (route.request().method() !== "POST") return route.continue();
    // Chromium은 파일 업로드 본문을 가로채기에 넘겨주지 않는다 → 같은 사진을 같은 토큰으로 직접 올린다
    const res = await page.request.post("/api/v1/photos", {
      headers: { Authorization: route.request().headers()["authorization"] },
      multipart: { files: { name: "photo.jpg", mimeType: "image/jpeg", buffer: readFileSync(PHOTO) } },
    });
    const body = await res.json();
    if (!body.photos) throw new Error(`업로드 실패 ${res.status()} ${JSON.stringify(body)}`);
    body.photos.forEach((p: { ai_status: string }) => (p.ai_status = "pending"));
    await route.fulfill({ status: res.status(), json: body });
  });
  let polls = 0;
  await page.route(/\/api\/v1\/photos\/[0-9a-f-]{36}$/, async (route) => {
    if (route.request().method() !== "GET") return route.continue();
    const res = await route.fetch();
    const body = await res.json();
    // 첫 조회는 아직 분석 중, 다음 조회에서 결과가 나온 것처럼
    body.ai = ++polls < 2
      ? { status: "pending", label: null, confidence: null, suggested_category_ids: [] }
      : { status: "done", label: "페퍼로니 피자", confidence: 0.87, suggested_category_ids: [pizza.id] };
    await route.fulfill({ status: res.status(), json: body });
  });

  await page.getByRole("link", { name: "사진 올리기" }).click();

  await page.getByRole("link", { name: "앨범에서 고르기" }).click(); // 휴대폰은 + 가 카메라 → 앨범으로
  await page.getByTestId("file-input").setInputFiles(PHOTO);
  await page.getByRole("button", { name: "올리기" }).click();
  await expect(page.getByText("AI가 사진을 보고 있어요…")).toBeVisible();
  await expect(page.getByTestId("ai-label")).toHaveText("페퍼로니 피자");
  await expect(page.getByText("신뢰도 87%")).toBeVisible();
  // AI가 추천한 카테고리가 미리 선택되어 있다
  await expect(page.getByRole("button", { name: "피자" })).toHaveAttribute("aria-pressed", "true");

  await page.getByRole("button", { name: "맞아요" }).click();
  await page.getByRole("button", { name: "기록하기" }).click();
  await passStreak(page, u.handle);
  await expect(page.getByTestId("photo-label")).toHaveText("페퍼로니 피자");
  await expect(page.locator(".tag", { hasText: "#피자" })).toBeVisible();
  // 업로드 전 화면 검사: 6장은 고를 수 없다(실제 제한은 서버가 400으로 한 번 더 막음)
  await page.unrouteAll({ behavior: "ignoreErrors" }); // 처리 중인 가짜 응답이 있어도 그대로 해제
  await page.goto("/upload");
  await page.getByTestId("file-input").setInputFiles(Array(6).fill(PHOTO));
  await expect(page.getByRole("alert")).toHaveText("한 번에 5장까지 올릴 수 있어요.");

  expect(u.problems).toEqual([]);
});
