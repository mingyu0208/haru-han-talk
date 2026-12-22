import { expect, test } from "@playwright/test";
import { newUser, PHOTO, post } from "./helpers";

const XSS = `<img src=x onerror="alert('bio')">`;

test("프로필: 꾸미기(사진·소개) → 내 기록 격자 → 비공개로 바꾸면 남에게는 잠김", async ({ browser }) => {
  const a = await newUser(browser, "e2ep", "피이");

  // 기록 하나 올리기(전체 공개)
  await post(a.page, "떡볶이", "전체 공개");
  await expect(a.page.getByTestId("photo-label")).toHaveText("떡볶이");

  await a.page.goto("/me");
  await expect(a.page.getByTestId("count-posts")).toHaveText("1");
  await expect(a.page.getByTestId("profile-grid").locator("img")).toHaveCount(1);

  // 프로필 편집: 사진, 소개(스크립트처럼 생긴 글도 글자로만), 비공개 체크
  await a.page.getByRole("link", { name: "프로필 편집" }).click();
  await a.page.getByLabel("프로필 사진 고르기").setInputFiles(PHOTO);
  await expect(a.page.locator(".avatar-edit img.avatar")).toBeVisible();
  await a.page.getByLabel("소개").fill(`매일 한 끼\n${XSS}`);
  await a.page.getByText("비공개 계정", { exact: true }).click();
  await a.page.getByRole("button", { name: "저장" }).click();

  await expect(a.page).toHaveURL(/\/me$/);
  await expect(a.page.getByTestId("profile-bio")).toHaveText(`매일 한 끼\n${XSS}`);
  await expect(a.page.locator(".profile-head img.avatar")).toBeVisible();
  await expect
    .poll(() => a.page.locator(".profile-head img.avatar").evaluate((i: HTMLImageElement) => i.naturalWidth))
    .toBeGreaterThan(0);

  // 다른 사람: 머리 부분(이름·소개·사진)은 보이지만 기록은 잠김
  const b = await newUser(browser, "e2eq", "큐우");
  await b.page.goto(`/u/${a.handle}`);
  await expect(b.page.getByTestId("profile-name")).toHaveText("피이");
  await expect(b.page.getByTestId("profile-bio")).toContainText("매일 한 끼");
  await expect(b.page.getByTestId("private-locked")).toBeVisible();
  await expect(b.page.getByTestId("count-posts")).toHaveText("0");
  await expect(b.page.getByTestId("profile-grid")).toHaveCount(0);
  await expect(b.page.getByRole("link", { name: "프로필 편집" })).toHaveCount(0);

  // 다시 공개로: 체크를 풀면 남에게도 격자가 보인다
  await a.page.getByRole("link", { name: "프로필 편집" }).click();
  await a.page.getByText("비공개 계정", { exact: true }).click();
  await a.page.getByRole("button", { name: "저장" }).click();
  await expect(a.page).toHaveURL(/\/me$/);
  await b.page.goto(`/u/${a.handle}`);
  await b.page.getByRole("tab", { name: "기록" }).click();
  await expect(b.page.getByTestId("profile-grid").locator("img")).toHaveCount(1);
  // 격자 사진을 누르면 그날로
  await b.page.getByTestId("profile-grid").getByRole("button").first().click();
  await expect(b.page.getByTestId("photo-label")).toHaveText("떡볶이");

  // 설정에서 로그아웃(한 번 더 확인)
  await a.page.getByRole("link", { name: "설정" }).click();
  await a.page.getByRole("button", { name: "로그아웃" }).click();
  await a.page.getByRole("button", { name: "정말 로그아웃" }).click();
  await expect(a.page).toHaveURL(/\/login$/);
  // 남의 프로필에는 로그아웃 없음
  await expect(b.page.getByRole("button", { name: "로그아웃" })).toHaveCount(0);

  // 달력이 기본 탭
  await b.page.goto(`/u/${a.handle}`);
  await expect(b.page.getByTestId("month")).toBeVisible();
});
