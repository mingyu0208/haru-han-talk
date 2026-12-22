import { expect, type Browser, type Page } from "@playwright/test";

export const PHOTO = "e2e/fixtures/photo.jpg"; // 작업 폴더(frontend) 기준

const rand = () => Math.random().toString(36).slice(2, 8);
export const newHandle = (p: string) => `${p}_${rand()}`;
export const PASSWORD = `cider-pass-${rand()}-${rand()}`;

export function kstToday(): string {
  return new Date(Date.now() + 9 * 3600 * 1000).toISOString().slice(0, 10);
}

/**
 * 보안 감시: CSP·Trusted Types 위반, 처리되지 않은 JS 오류, alert 같은 대화상자가 뜨면 테스트를 실패시킨다.
 * (XSS가 실행되면 alert가 뜨거나, Trusted Types가 막으면서 콘솔에 위반이 찍힌다)
 */
export function watch(page: Page): string[] {
  const problems: string[] = [];
  page.on("console", (m) => {
    const t = m.text();
    if (/Content Security Policy|Trusted Type/i.test(t)) problems.push(`CSP: ${t}`);
  });
  page.on("pageerror", (e) => problems.push(`JS 오류: ${e.message}`));
  page.on("dialog", (d) => {
    problems.push(`대화상자(스크립트 실행 의심): ${d.message()}`);
    d.dismiss().catch(() => {});
  });
  return problems;
}

export async function newUser(browser: Browser, prefix: string, name: string) {
  const ctx = await browser.newContext();
  const page = await ctx.newPage();
  const problems = watch(page);
  const handle = newHandle(prefix);
  await page.goto("/signup");
  await page.getByLabel("아이디").fill(handle);
  await page.getByLabel("이름").fill(name);
  await page.getByLabel("비밀번호").fill(PASSWORD);
  await page.getByRole("button", { name: "가입하기" }).click();
  await expect(page.getByTestId("month")).toBeVisible(); // 가입 후 자동 로그인 → 내 달력
  return { ctx, page, handle, name, problems };
}

/** 달력의 + 로 사진 한 장을 올리고 그날 상세까지 간다 */
export async function post(page: Page, label: string, visibility: "전체 공개" | "친구 공개" | "나만 보기" = "나만 보기") {
  await page.goto("/");
  await page.getByRole("link", { name: "사진 올리기" }).click();
  await page.getByTestId("file-input").setInputFiles(PHOTO);
  await page.getByRole("button", { name: "올리기" }).click();
  await page.getByLabel("이름").fill(label);
  await page.getByRole("radio", { name: visibility }).click();
  await page.getByRole("button", { name: "기록하기" }).click();
  await expect(page).toHaveURL(/\/day\//);
}
