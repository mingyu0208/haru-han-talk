import { expect, test, type Page } from "@playwright/test";
import { newUser, PHOTO } from "./helpers";

async function postOne(page: Page, label: string) {
  await page.getByRole("link", { name: "사진 올리기" }).click();
  await page.getByRole("link", { name: "앨범에서 고르기" }).click();
  await page.getByTestId("file-input").setInputFiles(PHOTO);
  await page.getByRole("button", { name: "올리기" }).click();
  await page.getByLabel("이름").fill(label);
  await page.getByRole("button", { name: "기록하기" }).click();
}

test("그날 첫 기록 → 축하 화면(1일) → 확인 → 원래 화면(달력)과 연속 기록 배지", async ({ browser }) => {
  const a = await newUser(browser, "e2es", "불꽃");
  await expect(a.page.getByTestId("streak-badge")).toContainText("오늘 올리면 1일째");
  await postOne(a.page, "첫 사진");
  await expect(a.page).toHaveURL(/\/streak$/);
  await expect(a.page.getByTestId("streak-count")).toHaveText("1");
  await expect(a.page.getByText("첫 기록! 내일도 만나요")).toBeVisible();
  await expect(a.page.getByTestId("streak-week").locator("li")).toHaveCount(7);
  await a.page.getByTestId("streak-ok").click();
  await expect(a.page).toHaveURL(/\/$/);
  await expect(a.page.getByTestId("streak-badge")).toContainText("1일째");

  // 같은 날 두 번째 기록은 축하 화면 없이 그날 상세로
  await postOne(a.page, "두 번째");
  await expect(a.page).toHaveURL(/\/day\//);
  await expect(a.page.getByRole("img", { name: "두 번째", exact: true })).toBeVisible();
  expect(a.problems).toEqual([]);
});

test("여러 장을 한 번에 올려도 축하 화면은 마지막에 한 번만", async ({ browser }) => {
  const a = await newUser(browser, "e2es", "여러장");
  await a.page.getByRole("link", { name: "사진 올리기" }).click();
  await a.page.getByRole("link", { name: "앨범에서 고르기" }).click();
  await a.page.getByTestId("file-input").setInputFiles([PHOTO, PHOTO]);
  await a.page.getByRole("button", { name: "2개 올리기" }).click();
  await a.page.getByLabel("이름").fill("하나");
  await a.page.getByRole("button", { name: "기록하고 다음 사진" }).click();
  await expect(a.page).toHaveURL(/\/upload$/);
  await a.page.getByLabel("이름").fill("둘");
  await a.page.getByRole("button", { name: "기록하기" }).click();
  await expect(a.page.getByTestId("streak-count")).toHaveText("1");
  await a.page.getByTestId("streak-ok").click();
  await expect(a.page).toHaveURL(/\/$/);
  expect(a.problems).toEqual([]);
});

test("/streak 를 직접 열어도 서버 값으로 보이고, 확인은 달력으로", async ({ browser }) => {
  const a = await newUser(browser, "e2es", "직접");
  await a.page.goto("/streak");
  await expect(a.page.getByTestId("streak-count")).toHaveText("0");
  await a.page.getByTestId("streak-ok").click();
  await expect(a.page).toHaveURL(/\/$/);
  await expect(a.page.getByTestId("month")).toBeVisible();
  expect(a.problems).toEqual([]);
});
