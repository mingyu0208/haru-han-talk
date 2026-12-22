import { expect, test, type Browser, type Page } from "@playwright/test";
import { newUser, PASSWORD, PHOTO } from "./helpers";

// scripts/e2e.sh 가 e2e_admin 계정을 만들고 그 고유번호를 ADMIN_USER_IDS 로 넣어 띄운다
const ADMIN = "e2e_admin";

async function postPrivate(page: Page, label: string) {
  await page.goto("/upload");
  await page.getByTestId("file-input").setInputFiles(PHOTO);
  await page.getByRole("button", { name: "올리기" }).click();
  await page.getByLabel("이름").fill(label);
  await page.getByRole("radio", { name: "나만 보기" }).click();
  await page.getByRole("button", { name: "기록하기" }).click();
  await expect(page).toHaveURL(/(\/streak|\/day\/)/);
}

/** 관리자 계정: 처음이면 가입, 이미 있으면(이전 실행) 로그인 */
async function adminUser(browser: Browser) {
  const ctx = await browser.newContext();
  const page = await ctx.newPage();
  const pw = "e2e-admin-pass-1234";
  const r = await page.request.post("/api/v1/auth/signup", {
    data: { handle: ADMIN, display_name: "관리자", password: pw },
  });
  expect([201, 409]).toContain(r.status());
  await page.goto("/login");
  await page.getByLabel("아이디").fill(ADMIN);
  await page.getByLabel("비밀번호").fill(pw);
  await page.getByRole("button", { name: "로그인" }).click();
  await expect(page.getByTestId("month")).toBeVisible();
  return { ctx, page };
}

test("관리자: 회원 찾기 → 모든 기록 보기 → 열람 기록, 일반 회원에게는 메뉴가 없다", async ({ browser }) => {
  const m = await newUser(browser, "e2eadm", "관리대상");
  await postPrivate(m.page, "비밀 기록");
  await m.page.goto("/settings");
  await expect(m.page.getByRole("button", { name: "계정 삭제" })).toBeVisible();
  await expect(m.page.getByRole("link", { name: "관리" })).toHaveCount(0);
  await m.page.goto("/admin");
  await expect(m.page).not.toHaveURL(/\/admin/);

  const a = await adminUser(browser);
  await a.page.goto("/settings");
  await a.page.getByRole("link", { name: "관리" }).click();
  await expect(a.page).toHaveURL(/\/admin$/);
  await expect(a.page.getByTestId("admin-summary")).toContainText("전체 회원");
  await a.page.getByLabel("회원 찾기").fill(m.handle);
  await a.page.getByLabel("회원 찾기").press("Enter");
  const row = a.page.getByTestId("admin-user").filter({ hasText: m.handle });
  await expect(row).toHaveCount(1);
  await expect(row).toContainText("기록 1");
  await row.click();
  await expect(a.page).toHaveURL(new RegExp(`/admin/u/${m.handle}$`));
  // 나만 보기 기록도 보인다
  await expect(a.page.getByTestId("admin-photo")).toHaveCount(1);
  await expect(a.page.getByTestId("admin-photo")).toContainText("나만 보기");

  await a.page.goto("/admin");
  await a.page.getByRole("tab", { name: "열람 기록" }).click();
  await expect(a.page.getByTestId("audit-row").filter({ hasText: m.handle }).first()).toBeVisible();
  expect(m.problems).toEqual([]);
});

test("회원 탈퇴: 비밀번호를 확인하고 지우면 다시 로그인할 수 없다", async ({ browser }) => {
  const u = await newUser(browser, "e2ebye", "떠나요");
  await u.page.goto("/settings");
  await u.page.getByRole("button", { name: "계정 삭제" }).click();
  const dlg = u.page.getByRole("dialog");
  await expect(dlg).toContainText("모든 기록과 사진이 지워져요");
  await dlg.getByLabel("비밀번호").fill("틀린-비밀번호-입니다");
  await dlg.getByRole("button", { name: "삭제하기" }).click();
  await expect(dlg.getByRole("alert")).toContainText("본인 확인");
  await dlg.getByLabel("비밀번호").fill(PASSWORD);
  await dlg.getByRole("button", { name: "삭제하기" }).click();
  await expect(u.page).toHaveURL(/\/login/);

  await u.page.getByLabel("아이디").fill(u.handle);
  await u.page.getByLabel("비밀번호").fill(PASSWORD);
  await u.page.getByRole("button", { name: "로그인" }).click();
  await expect(u.page.getByRole("alert")).toBeVisible();
  expect(u.problems).toEqual([]);
});
