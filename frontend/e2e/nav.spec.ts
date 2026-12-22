import { expect, test } from "@playwright/test";
import { kstToday, newUser, PHOTO, post } from "./helpers";

test("메뉴는 달력·친구·나 셋, 올리기는 달력에, 알림은 위쪽 종", async ({ browser }) => {
  const u = await newUser(browser, "e2enav", "탭확인");
  const page = u.page;
  const dock = page.locator('nav[aria-label="메뉴"]');
  await expect(dock.getByRole("link")).toHaveCount(3);
  expect((await dock.innerText()).trim()).toBe(""); // 글자 없이 아이콘만

  await dock.getByRole("link", { name: "친구" }).click();
  await expect(page).toHaveURL(/\/friends$/);
  await dock.getByRole("link", { name: "나", exact: true }).click();
  await expect(page).toHaveURL(/\/me$/);
  await expect(page.getByRole("link", { name: "사진 올리기" })).toHaveCount(0);
  await dock.getByRole("link", { name: "달력" }).click();
  await expect(page).toHaveURL(/\/$/);
  for (const path of ["/", "/friends", "/me"]) {
    await page.goto(path);
    await expect(page.getByRole("link", { name: "알림" })).toHaveAttribute("href", "/notifications");
  }
  await page.getByRole("link", { name: "알림" }).click();
  await expect(page.getByRole("heading", { name: "알림" })).toBeVisible();

  await page.goto("/");
  await page.getByRole("link", { name: "사진 올리기" }).click();
  await expect(page).toHaveURL(/\/upload$/);
  expect(u.problems).toEqual([]);
});

test("없앤 화면의 예전 주소로 들어오면 달력으로 간다", async ({ browser }) => {
  const u = await newUser(browser, "e2enav", "옛주소");
  for (const path of ["/feed", "/stories", "/chats", "/chats/someone", "/streak", "/camera", "/admin"]) {
    await u.page.goto(path);
    await expect(u.page).toHaveURL(/:\d+\/$/);
  }
  await expect(u.page.getByTestId("month")).toBeVisible();
  expect(u.problems).toEqual([]);
});

test("달력의 날 칸을 누르면 그날 화면으로(빈 날도)", async ({ browser }) => {
  const u = await newUser(browser, "e2enav", "날칸");
  const day = new RegExp(`/u/${u.handle}/day/${kstToday()}$`);
  await u.page.locator(`[data-date="${kstToday()}"]`).click();
  await expect(u.page).toHaveURL(day);
  await post(u.page, "아침 산책");
  await u.page.goto("/");
  await u.page.locator(`[data-date="${kstToday()}"]`).click();
  await expect(u.page).toHaveURL(day);
  await expect(u.page.getByTestId("photo-label")).toHaveText("아침 산책");
  expect(u.problems).toEqual([]);
});

test("올리기: 5장까지, 여러 장은 한 장씩 이름을 정한다", async ({ browser }) => {
  const u = await newUser(browser, "e2enav", "여러장");
  await u.page.goto("/upload");
  await u.page.getByTestId("file-input").setInputFiles(Array(6).fill(PHOTO));
  await expect(u.page.getByRole("alert")).toHaveText("한 번에 5장까지 올릴 수 있어요.");
  await u.page.getByTestId("file-input").setInputFiles([PHOTO, PHOTO]);
  await u.page.getByRole("button", { name: "2장 올리기" }).click();
  await u.page.getByLabel("이름").fill("하나");
  await u.page.getByRole("button", { name: "기록하고 다음 사진" }).click();
  await expect(u.page.getByLabel("이름")).toHaveValue("");
  await u.page.getByLabel("이름").fill("둘");
  await u.page.getByRole("button", { name: "기록하기" }).click();
  await expect(u.page.getByRole("img", { name: "하나", exact: true })).toBeVisible();
  await expect(u.page.getByRole("img", { name: "둘", exact: true })).toHaveCount(1);
  expect(u.problems).toEqual([]);
});

test("프로필 숫자로 팔로워·팔로잉 목록을 연다", async ({ browser }) => {
  const u = await newUser(browser, "e2enav", "숫자확인");
  const o = await newUser(browser, "e2enav", "남의프로필");
  await u.page.goto("/me");
  await u.page.getByRole("link", { name: /팔로워/ }).click();
  await expect(u.page).toHaveURL(/\/friends\?tab=followers$/);
  await expect(u.page.getByRole("tab", { name: "팔로워" })).toHaveAttribute("aria-selected", "true");
  await u.page.goto("/me");
  await u.page.getByRole("link", { name: /팔로잉/ }).click();
  await expect(u.page).toHaveURL(/\/friends\?tab=following$/);
  await expect(u.page.getByRole("tab", { name: "팔로잉" })).toHaveAttribute("aria-selected", "true");
  // 친구가 없으면 내 아이디를 알려 준다
  await expect(u.page.getByText(`내 아이디 ${u.handle}를 알려 주세요`)).toBeVisible();
  // 남의 프로필 숫자는 누를 수 없다(남의 목록은 보여 주지 않음)
  await u.page.goto(`/u/${o.handle}`);
  await expect(u.page.getByTestId("profile-name")).toHaveText("남의프로필");
  await expect(u.page.getByRole("link", { name: /팔로워/ })).toHaveCount(0);
  expect(u.problems).toEqual([]);
});
