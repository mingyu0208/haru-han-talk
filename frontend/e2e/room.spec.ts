import { expect, test, type Page } from "@playwright/test";
import { newUser, PHOTO } from "./helpers";

async function postPublic(page: Page, label: string) {
  await page.goto("/upload");
  await page.getByTestId("file-input").setInputFiles(PHOTO);
  await page.getByRole("button", { name: "올리기" }).click();
  await page.getByLabel("이름").fill(label);
  await page.getByRole("radio", { name: "전체 공개" }).click();
  await page.getByRole("button", { name: "기록하기" }).click();
  await expect(page).toHaveURL(/(\/streak|\/day\/)/);
  if (page.url().endsWith("/streak")) await page.getByTestId("streak-ok").click();
}

test("내 방 꾸미기: 가구 놓고 옮기기, 액자에 사진, 저장 → 친구가 내 방을 본다", async ({ browser }) => {
  const a = await newUser(browser, "e2eroom", "방주인");
  await postPublic(a.page, "바다");

  await a.page.goto("/me?tab=room");
  await expect(a.page.getByTestId("room")).toBeVisible();
  await a.page.getByRole("link", { name: "방 꾸미기" }).click();
  await expect(a.page).toHaveURL(/\/me\/room$/);
  const room = a.page.getByTestId("room");
  await expect(room).toBeVisible();

  // 가구 놓기
  await a.page.getByRole("tab", { name: "가구" }).click();
  const beds = room.getByTestId("room-item-bed");
  const before = await beds.count();
  await a.page.getByRole("button", { name: "침대 놓기" }).click();
  await expect(beds).toHaveCount(before + 1);
  // 잠긴 아이템은 놓을 수 없다
  await expect(a.page.getByRole("button", { name: "화분 놓기" })).toBeDisabled();
  await expect(a.page.getByText(/연속 3일 기록하면 열려요/)).toBeVisible();

  // 끌어서 옮기기(왼쪽으로 2칸)
  const chair = room.getByTestId("room-item-chair").first();
  const b0 = (await chair.boundingBox())!;
  const cell = (await room.boundingBox())!.width / 12;
  await a.page.mouse.move(b0.x + b0.width / 2, b0.y + b0.height / 2);
  await a.page.mouse.down();
  await a.page.mouse.move(b0.x + b0.width / 2 - cell * 2, b0.y + b0.height / 2, { steps: 5 });
  await a.page.mouse.up();
  const b1 = (await chair.boundingBox())!;
  expect(Math.round((b0.x - b1.x) / cell)).toBe(2);

  // 액자에 사진 걸기
  await a.page.getByRole("tab", { name: "액자" }).click();
  await a.page.getByRole("button", { name: "작은 액자 놓기" }).click();
  await a.page.getByRole("button", { name: "사진 고르기" }).click();
  await a.page.getByRole("button", { name: "바다 걸기" }).click();
  await expect(room.getByTestId("room-item-frame_s").locator("img")).toHaveCount(1);

  await a.page.getByRole("button", { name: "저장" }).click();
  await expect(a.page.getByRole("status")).toContainText("저장했어요");

  // 저장 후 프로필에서 그대로 보인다
  await a.page.goto("/me?tab=room");
  await expect(a.page.getByTestId("room").getByTestId("room-item-frame_s").locator("img")).toHaveCount(1);

  // 다른 사람이 공개 계정의 방을 본다(전체 공개 사진이라 액자도 보임)
  const b = await newUser(browser, "e2eroom", "손님");
  await b.page.goto(`/u/${a.handle}?tab=room`);
  await expect(b.page.getByTestId("room")).toBeVisible();
  await expect(b.page.getByTestId("room").getByTestId("room-item-frame_s").locator("img")).toHaveCount(1);
  await expect(b.page.getByRole("link", { name: "방 꾸미기" })).toHaveCount(0);
  expect(a.problems).toEqual([]);
  expect(b.problems).toEqual([]);
});

test("저장하지 않고 나가면 화면 안에서 한 번 묻는다", async ({ browser }) => {
  const a = await newUser(browser, "e2eroom", "깜빡");
  await a.page.goto("/me?tab=room");
  await a.page.getByRole("link", { name: "방 꾸미기" }).click();
  await a.page.getByRole("tab", { name: "가구" }).click();
  await a.page.getByRole("button", { name: "의자 놓기" }).click();
  await a.page.getByRole("button", { name: "뒤로" }).click();
  await expect(a.page.getByText("저장하지 않고 나갈까요?")).toBeVisible();
  await a.page.getByRole("button", { name: "계속 꾸미기" }).click();
  await expect(a.page).toHaveURL(/\/me\/room$/);
  await a.page.getByRole("button", { name: "뒤로" }).click();
  await a.page.getByRole("button", { name: "나가기" }).click();
  await expect(a.page).toHaveURL(/\/me\?tab=room$/);
  expect(a.problems).toEqual([]);
});
