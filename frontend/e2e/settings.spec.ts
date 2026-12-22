import { expect, test } from "@playwright/test";
import { newUser, PASSWORD, watch } from "./helpers";

test("비밀번호 바꾸기: 이 기기는 그대로, 다른 기기는 로그아웃, 새 비밀번호로만 로그인", async ({ browser }) => {
  const a = await newUser(browser, "e2eset", "설정이");
  // 같은 계정으로 로그인한 다른 기기
  const other = await browser.newContext();
  const phone = await other.newPage();
  const problems = watch(phone);
  const login = async (pw: string) => {
    await phone.goto("/login");
    await phone.getByLabel("아이디").fill(a.handle);
    await phone.getByLabel("비밀번호").fill(pw);
    await phone.getByRole("button", { name: "로그인", exact: true }).click();
  };
  await login(PASSWORD);
  await expect(phone.getByTestId("month")).toBeVisible();

  await a.page.goto("/me");
  await a.page.getByRole("link", { name: "설정" }).click();
  await a.page.getByRole("button", { name: "비밀번호 바꾸기" }).click();
  const next = `${PASSWORD}-new`;
  await a.page.getByLabel("현재 비밀번호").fill("틀린-비밀번호-입니다");
  await a.page.getByLabel("새 비밀번호").fill(next);
  await a.page.getByRole("button", { name: "바꾸기", exact: true }).click();
  await expect(a.page.getByRole("alert")).toContainText("현재 비밀번호가 올바르지 않습니다");
  await a.page.getByLabel("현재 비밀번호").fill(PASSWORD);
  await a.page.getByRole("button", { name: "바꾸기", exact: true }).click();
  await expect(a.page.getByRole("status")).toContainText("비밀번호를 바꿨어요");

  await a.page.reload();
  await expect(a.page.getByRole("heading", { name: "설정" })).toBeVisible(); // 이 기기는 로그인 유지
  await phone.reload();
  await expect(phone).toHaveURL(/\/login/); // 다른 기기는 끊김
  await login(PASSWORD);
  await expect(phone.getByRole("alert")).toBeVisible();
  await login(next);
  await expect(phone.getByTestId("month")).toBeVisible();
  expect(a.problems).toEqual([]);
  expect(problems).toEqual([]);
});

test("카테고리 이름 바꾸기와 지우기", async ({ browser }) => {
  const a = await newUser(browser, "e2eset", "분류");
  await a.page.goto("/settings");
  await a.page.getByRole("button", { name: "치킨" }).click();
  await a.page.getByLabel("카테고리 이름").fill("야식");
  await a.page.getByRole("button", { name: "이름 바꾸기" }).click();
  await expect(a.page.getByRole("button", { name: "야식" })).toBeVisible();
  await expect(a.page.getByRole("button", { name: "치킨" })).toHaveCount(0);
  await a.page.getByRole("button", { name: "야식" }).click();
  await a.page.getByRole("button", { name: "지우기", exact: true }).click();
  await a.page.getByRole("button", { name: "정말 지우기" }).click();
  await expect(a.page.getByRole("button", { name: "야식" })).toHaveCount(0);
  await expect(a.page.getByRole("button", { name: "미분류" })).toHaveCount(0); // 바꿀 수 없는 것은 안 보인다
  expect(a.problems).toEqual([]);
});

test("서버에 잠깐 닿지 못해도 로그아웃되지 않는다", async ({ browser }) => {
  const a = await newUser(browser, "e2eset", "끊김");
  await a.page.route("**/api/v1/auth/refresh", (r) => r.abort());
  await a.page.reload();
  await expect(a.page.getByRole("heading", { name: "연결이 안 돼요" })).toBeVisible();
  await a.page.unroute("**/api/v1/auth/refresh");
  await a.page.getByRole("button", { name: "다시 연결하기" }).click();
  await expect(a.page.getByTestId("month")).toBeVisible();
});

test("재발급 응답을 못 받고 새로고침해도 로그인이 유지된다", async ({ browser }) => {
  const a = await newUser(browser, "e2eset", "새로");
  const before = await a.ctx.cookies();
  await a.page.reload();
  await expect(a.page.getByTestId("month")).toBeVisible();
  // 서버는 쿠키를 교체했지만 브라우저는 새 쿠키를 못 받은 상황을 만든다
  await a.ctx.clearCookies();
  await a.ctx.addCookies(before);
  await a.page.reload();
  await expect(a.page.getByTestId("month")).toBeVisible();
});

test("개인정보 안내는 로그인 없이 열린다", async ({ page }) => {
  await page.goto("/signup");
  await page.getByRole("link", { name: "개인정보 안내" }).click();
  await expect(page.getByRole("heading", { name: "개인정보 안내" })).toBeVisible();
  await expect(page.getByText("앱에는 운영자가 회원의 기록을 보는 화면이 없어요")).toBeVisible();
});

test("화면 모드: 기기 설정을 따르고, 고르면 새로고침해도 유지되며, 이상한 쿠키 값은 무시한다", async ({ browser }) => {
  const a = await newUser(browser, "e2etheme", "밤이");
  const p = a.page;
  const bg = () => p.evaluate(() => getComputedStyle(document.body).backgroundColor);
  const [light, dark] = ["rgb(255, 255, 255)", "rgb(18, 24, 29)"];
  await p.emulateMedia({ colorScheme: "dark" });
  await p.goto("/settings");
  await expect.poll(bg).toBe(dark);
  await p.getByRole("radio", { name: "라이트" }).click();
  await expect.poll(bg).toBe(light);
  await p.reload();
  await expect(p.getByRole("radio", { name: "라이트" })).toHaveAttribute("aria-checked", "true");
  expect(await bg()).toBe(light);
  await p.emulateMedia({ colorScheme: "light" });
  await p.getByRole("radio", { name: "다크" }).click();
  await expect.poll(bg).toBe(dark);
  await p.getByRole("radio", { name: "기기 설정" }).click();
  await expect.poll(bg).toBe(light);
  await p.evaluate(() => { document.cookie = "theme=\"><img src=x>; Path=/"; });
  await p.reload();
  await expect(p.getByRole("radio", { name: "기기 설정" })).toHaveAttribute("aria-checked", "true");
  expect(await p.evaluate(() => document.documentElement.dataset.theme)).toBeUndefined();
  expect(a.problems).toEqual([]);
});

test("계정 삭제는 비밀번호가 맞아야 되고, 끝나면 로그인할 수 없다", async ({ browser }) => {
  const a = await newUser(browser, "e2eset", "떠남");
  await a.page.goto("/settings");
  await a.page.getByRole("button", { name: "계정 삭제" }).click();
  const box = a.page.getByRole("dialog");
  await box.getByLabel("비밀번호").fill("틀린-비밀번호-입니다");
  await box.getByRole("button", { name: "삭제하기" }).click();
  await expect(box.getByRole("alert")).toBeVisible();
  await box.getByLabel("비밀번호").fill(PASSWORD);
  await box.getByRole("button", { name: "삭제하기" }).click();
  await expect(a.page).toHaveURL(/\/login$/);
  await a.page.getByLabel("아이디").fill(a.handle);
  await a.page.getByLabel("비밀번호").fill(PASSWORD);
  await a.page.getByRole("button", { name: "로그인", exact: true }).click();
  await expect(a.page.getByRole("alert")).toBeVisible();
  expect(a.problems).toEqual([]);
});
