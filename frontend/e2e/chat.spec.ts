import { expect, test, type Page } from "@playwright/test";
import { newUser, PHOTO } from "./helpers";

/** follower가 owner에게 팔로우 요청 → owner가 수락 */
async function followAccepted(follower: { page: Page; handle: string }, owner: { page: Page; handle: string }) {
  await follower.page.goto("/friends");
  await follower.page.getByLabel("친구 아이디").fill(owner.handle);
  await follower.page.getByLabel("친구 아이디").press("Enter");
  await follower.page.getByTestId("search-result").getByRole("button", { name: "팔로우 요청" }).click();
  await expect(follower.page.getByTestId("search-result")).toContainText("요청 보냄");
  await owner.page.goto("/friends");
  await owner.page.getByTestId("request").filter({ hasText: follower.handle }).getByRole("button", { name: "수락" }).click();
  await expect(owner.page.getByTestId("request").filter({ hasText: follower.handle })).toHaveCount(0);
}

test("메신저: 맞팔 친구와 글·사진 주고받기, 3초마다 새 메시지, 읽음", async ({ browser }) => {
  const a = await newUser(browser, "e2echat", "채팅에이");
  const b = await newUser(browser, "e2echat", "채팅비");

  // 한쪽만 팔로우면 보낼 수 없다
  await followAccepted(a, b);
  await a.page.goto(`/chats/${b.handle}`);
  await expect(a.page.getByText("서로 팔로우해야 보낼 수 있어요")).toBeVisible();
  await expect(a.page.getByRole("button", { name: "보내기" })).toHaveCount(0);

  await followAccepted(b, a);
  // 프로필의 메시지 버튼 → 대화방
  await a.page.goto(`/u/${b.handle}`);
  await a.page.getByRole("link", { name: "메시지" }).click();
  await expect(a.page).toHaveURL(new RegExp(`/chats/${b.handle}$`));
  await a.page.getByLabel("메시지").fill("안녕 <b>비</b>");
  await a.page.getByRole("button", { name: "보내기" }).click();
  await expect(a.page.getByTestId("bubble-mine").last()).toHaveText(/안녕 <b>비<\/b>/);

  // 받는 사람: 대화 탭에 안 읽은 수 → 들어가면 보이고, 보낸 사람 화면에 '읽음'(3초 확인)
  await b.page.goto("/");
  await b.page.locator('nav[aria-label="메뉴"]').getByRole("link", { name: /대화/ }).click();
  await expect(b.page).toHaveURL(/\/chats$/);
  const row = b.page.getByTestId(`chat-${a.handle}`);
  await expect(row.getByTestId("chat-unread")).toHaveText("1");
  await row.click();
  await expect(b.page.getByTestId("bubble-theirs").last()).toHaveText(/안녕 <b>비<\/b>/);
  await expect(a.page.getByText("읽음")).toBeVisible({ timeout: 8000 });

  // 답장은 열려 있는 상대 화면에 3초 안팎으로 뜬다
  await b.page.getByLabel("메시지").fill("반가워");
  await b.page.getByRole("button", { name: "보내기" }).click();
  await expect(a.page.getByTestId("bubble-theirs").last()).toHaveText(/반가워/, { timeout: 8000 });

  // 사진
  await a.page.getByTestId("chat-photo-input").setInputFiles(PHOTO);
  await expect(a.page.getByTestId("bubble-mine").last().locator("img")).toBeVisible();
  await expect(b.page.getByTestId("bubble-theirs").last().locator("img")).toBeVisible({ timeout: 8000 });
  expect(a.problems).toEqual([]);
  expect(b.problems).toEqual([]);
});
