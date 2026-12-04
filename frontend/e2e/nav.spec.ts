import { expect, test } from "@playwright/test";
import { newUser } from "./helpers";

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
