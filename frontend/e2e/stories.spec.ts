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

/** 피드 동그라미 줄의 순서(아이디) */
async function rowOrder(page: Page): Promise<string[]> {
  const ids = await page.getByTestId("story-row").locator("[data-testid^='story-']").evaluateAll(
    (els) => els.map((e) => e.getAttribute("data-testid")!.slice("story-".length)),
  );
  return ids;
}

/** follower가 owner에게 팔로우 요청 → owner가 수락 */
async function befriend(follower: { page: Page }, owner: { page: Page; handle: string }, followerHandle: string) {
  await follower.page.goto("/friends");
  await follower.page.getByLabel("친구 아이디").fill(owner.handle);
  await follower.page.getByLabel("친구 아이디").press("Enter");
  await follower.page.getByTestId("search-result").getByRole("button", { name: "팔로우 요청" }).click();
  await expect(follower.page.getByTestId("search-result")).toContainText("요청 보냄");
  await owner.page.goto("/friends");
  await owner.page.getByTestId("request").filter({ hasText: followerHandle }).getByRole("button", { name: "수락" }).click();
  await expect(owner.page.getByTestId("request").filter({ hasText: followerHandle })).toHaveCount(0);
}

test("피드 스토리: 동그라미 → 넘겨 보기 → 다음 사람으로 이어짐 → 끝나면 피드, 둘 다 봤음", async ({ browser }) => {
  const a = await newUser(browser, "e2est", "스토리에이");
  await postPublic(a.page, "아침");
  const b = await newUser(browser, "e2est", "스토리비");
  await postPublic(b.page, "점심");
  const c = await newUser(browser, "e2est", "구경꾼");
  await befriend(c, a, c.handle);
  await befriend(c, b, c.handle);

  // [팔로우만]: 팔로우한 두 사람만, 최근 올린 사람(B) 먼저
  await c.page.goto("/feed?scope=following");
  await expect(c.page.getByRole("radio", { name: "팔로우만" })).toHaveAttribute("aria-checked", "true");
  expect(await rowOrder(c.page)).toEqual([b.handle, a.handle]);

  await c.page.getByTestId(`story-${b.handle}`).click();
  await expect(c.page).toHaveURL(/\/stories\?/);
  await expect(c.page.getByTestId("story-owner")).toHaveText("스토리비");
  await expect(c.page.getByText("점심")).toBeVisible();
  await expect(c.page.getByRole("link", { name: "그날 기록 보기" })).toBeVisible();

  // 오른쪽을 누르면(B는 1장) 다음 사람 A로 이어지고, A 뒤에는 피드로 돌아간다
  const stage = c.page.getByTestId("story-stage");
  const box = (await stage.boundingBox())!;
  await stage.click({ position: { x: box.width - 20, y: box.height / 2 } });
  await expect(c.page.getByTestId("story-owner")).toHaveText("스토리에이");
  await stage.click({ position: { x: box.width - 20, y: box.height / 2 } });
  await expect(c.page).toHaveURL(/\/feed\?scope=following/);
  await expect(c.page.getByTestId(`story-${b.handle}`)).toHaveAttribute("aria-label", /봤음/);
  await expect(c.page.getByTestId(`story-${a.handle}`)).toHaveAttribute("aria-label", /봤음/);
  expect(c.problems).toEqual([]);
});

test("옆으로 쓸면 다음 사람, [팔로우만]은 팔로우한 사람만", async ({ browser }) => {
  const a = await newUser(browser, "e2est", "쓸기에이");
  await postPublic(a.page, "저녁");
  const c = await newUser(browser, "e2est", "쓸기구경");
  await c.page.goto("/feed");
  await expect(c.page.getByTestId(`story-${a.handle}`)).toBeVisible();
  const order = await rowOrder(c.page);
  const after = order[order.indexOf(a.handle) + 1];

  await c.page.getByTestId(`story-${a.handle}`).click();
  await expect(c.page.getByTestId("story-owner")).toHaveText("쓸기에이");
  const box = (await c.page.getByTestId("story-stage").boundingBox())!;
  const y = box.y + box.height / 2;
  await c.page.mouse.move(box.x + box.width * 0.7, y);
  await c.page.mouse.down();
  await c.page.mouse.move(box.x + box.width * 0.7 - 140, y, { steps: 6 });
  await c.page.mouse.up();
  if (after) await expect(c.page.getByTestId("story-owner-handle")).toHaveText(after);
  else await expect(c.page).toHaveURL(/\/feed/);

  await c.page.goto("/feed");
  await c.page.getByRole("radio", { name: "팔로우만" }).click();
  await expect(c.page).toHaveURL(/scope=following/);
  await expect(c.page.getByText("팔로우한 사람의 새 기록이 없어요")).toBeVisible();
  expect(c.problems).toEqual([]);
});
