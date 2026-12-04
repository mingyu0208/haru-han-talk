import { expect, test } from "@playwright/test";
import { kstToday, newUser, PHOTO } from "./helpers";

test("탭은 아이콘만, 올리기는 달력에, 모아보기는 없다", async ({ browser }) => {
  const u = await newUser(browser, "e2enav", "탭확인");
  const page = u.page;
  const dock = page.locator('nav[aria-label="메뉴"]');
  // 글자 없이 아이콘만(알림 숫자 배지 말고는 글자가 없다)
  expect((await dock.innerText()).replace(/\d+\+?/g, "").trim()).toBe("");

  await dock.getByRole("link", { name: "피드" }).click();
  await expect(page).toHaveURL(/\/feed$/);
  await dock.getByRole("link", { name: "프로필" }).click();
  await expect(page).toHaveURL(/\/me$/);
  await expect(page.getByRole("link", { name: "사진 올리기" })).toHaveCount(0);
  await dock.getByRole("link", { name: "알림" }).click();
  await expect(page).toHaveURL(/\/notifications$/);
  await dock.getByRole("link", { name: "달력" }).click();
  await expect(page).toHaveURL(/\/$/);
  await expect(dock.getByRole("link")).toHaveCount(4);
  await expect(page.locator('a[href="/friends"]')).toHaveCount(0);

  await expect(page.getByText("모아보기")).toHaveCount(0);
  await page.getByRole("link", { name: "사진 올리기" }).click();
  await expect(page).toHaveURL(/\/(camera|upload)$/); // 휴대폰은 카메라, 컴퓨터는 올리기
  expect(u.problems).toEqual([]);
});

test("기록한 날 칸 → 스토리 → 그날 기록 보기, 빈 날 칸은 그날 화면으로", async ({ browser }) => {
  const u = await newUser(browser, "e2enav", "날스토리");
  const today = kstToday();
  // 빈 날: 그날 화면(그날로 올리기)
  await u.page.locator(`[data-date="${today}"]`).click();
  await expect(u.page).toHaveURL(new RegExp(`/day/${today}$`));

  await u.page.goto("/upload");
  await u.page.getByTestId("file-input").setInputFiles(PHOTO);
  await u.page.getByRole("button", { name: "올리기" }).click();
  await u.page.getByLabel("이름").fill("아침 산책");
  await u.page.getByRole("button", { name: "기록하기" }).click();
  await expect(u.page).toHaveURL(/(\/streak|\/day\/)/);

  await u.page.goto("/");
  await u.page.locator(`[data-date="${today}"]`).click();
  await expect(u.page).toHaveURL(new RegExp(`/u/${u.handle}/story/${today}$`));
  await expect(u.page.getByTestId("day-story-stage")).toBeVisible();
  await expect(u.page.getByText("아침 산책")).toBeVisible();
  await u.page.getByRole("link", { name: "그날 기록 보기" }).click();
  await expect(u.page).toHaveURL(new RegExp(`/day/${today}$`));
  expect(u.problems).toEqual([]);
});
