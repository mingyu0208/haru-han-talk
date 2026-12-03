import { expect, test, type Page } from "@playwright/test";
import { kstToday, newUser, PHOTO } from "./helpers";

/** 지난달(항상 다 지난 달이라 날짜를 마음대로 고를 수 있다) */
function lastMonth(): { month: string; m: number } {
  const [y, mo] = kstToday().split("-").map(Number);
  const i = y * 12 + (mo - 1) - 1;
  const m = (i % 12) + 1;
  return { month: `${Math.floor(i / 12)}-${String(m).padStart(2, "0")}`, m };
}

async function postOn(page: Page, date: string, label: string) {
  await page.goto(`/upload?date=${date}`);
  await page.getByTestId("file-input").setInputFiles(PHOTO);
  await page.getByRole("button", { name: "올리기" }).click();
  await page.getByLabel("이름").fill(label);
  await page.getByRole("button", { name: "기록하기" }).click();
  // 오늘 첫 기록이면 축하 화면이 먼저 뜬다
  await expect(page).toHaveURL(new RegExp(`(/streak|/day/${date})$`));
  if (page.url().endsWith("/streak")) await page.getByTestId("streak-ok").click();
}

test("달력 ▶ 모아보기 → 넘겨 보기 → 마무리 화면 → 그달 달력", async ({ browser }) => {
  const a = await newUser(browser, "e2er", "모아");
  const { month, m } = lastMonth();
  await postOn(a.page, `${month}-02`, "둘째 날");
  await postOn(a.page, `${month}-01`, "첫째 날");

  await a.page.goto(`/?month=${month}`);
  await a.page.getByRole("button", { name: `${m}월 모아보기` }).click();
  await expect(a.page).toHaveURL(new RegExp(`/recap/${month}$`));
  await expect(a.page.getByTestId("recap-bar")).toHaveCount(2);
  await expect(a.page.getByTestId("recap-date")).toContainText(`${m}월 1일`);
  await expect(a.page.getByText("첫째 날")).toBeVisible();

  const box = (await a.page.getByTestId("recap-screen").boundingBox())!;
  const right = { position: { x: box.width - 20, y: box.height / 2 } };
  await a.page.getByTestId("recap-stage").click(right);
  await expect(a.page.getByTestId("recap-date")).toContainText(`${m}월 2일`);
  // 왼쪽을 누르면 이전 장
  await a.page.getByTestId("recap-stage").click({ position: { x: 20, y: box.height / 2 } });
  await expect(a.page.getByTestId("recap-date")).toContainText(`${m}월 1일`);
  // 자동으로도 넘어간다(사진 2.5초)
  await expect(a.page.getByTestId("recap-date")).toContainText(`${m}월 2일`, { timeout: 6000 });
  await a.page.getByTestId("recap-stage").click(right);

  await expect(a.page.getByTestId("recap-end")).toContainText("2일을 기록했어요");
  await expect(a.page.getByTestId("recap-end")).toContainText("사진 2장");
  await a.page.getByRole("button", { name: "다시 보기" }).click();
  await expect(a.page.getByTestId("recap-date")).toContainText(`${m}월 1일`);
  await a.page.goto(`/recap/${month}`);
  await a.page.getByTestId("recap-stage").click(right);
  await a.page.getByTestId("recap-stage").click(right);
  await a.page.getByRole("button", { name: "그달 달력 보기" }).click();
  await expect(a.page).toHaveURL(new RegExp(`/\\?month=${month}$`));
  expect(a.problems).toEqual([]);
});

test("닫기는 들어온 화면으로, 기록 없는 달은 안내", async ({ browser }) => {
  const a = await newUser(browser, "e2er", "빈달");
  // 기록이 없으면 달력에 모아보기 버튼이 없다
  await expect(a.page.getByTestId("month")).toBeVisible();
  await expect(a.page.getByRole("button", { name: /모아보기$/ })).toHaveCount(0);

  await a.page.goto("/recap/2020-01");
  await expect(a.page.getByText("이달은 기록이 없어요")).toBeVisible();
  await a.page.getByRole("button", { name: "닫기" }).click();
  await expect(a.page).toHaveURL(/\/$/); // 직접 들어왔으면 홈 달력
  expect(a.problems).toEqual([]);
});

test("새 달 첫 7일: 홈에 지난달 모아보기 카드, 닫으면 계정에 기억돼 다시 안 뜸", async ({ browser }) => {
  test.skip(Number(kstToday().slice(8, 10)) > 7, "매달 1~7일에만 뜨는 카드");
  const a = await newUser(browser, "e2er", "카드");
  const { month, m } = lastMonth();
  await expect(a.page.getByTestId("recap-card")).toHaveCount(0); // 지난달 기록이 없으면 안 뜸
  await postOn(a.page, `${month}-03`, "지난달");
  await a.page.goto("/");
  const card = a.page.getByTestId("recap-card");
  await expect(card).toContainText(`${m}월 모아보기`);
  await card.getByRole("button", { name: "모아보기 카드 닫기" }).click();
  await expect(card).toHaveCount(0);
  await a.page.reload();
  await expect(a.page.getByTestId("month")).toBeVisible();
  await expect(a.page.getByTestId("recap-card")).toHaveCount(0);
  expect(a.problems).toEqual([]);
});
