import { expect, test, type Locator, type Page } from "@playwright/test";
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

  await a.page.goto("/me");
  await a.page.getByRole("link", { name: /내 방/ }).click();
  await expect(a.page.getByTestId("room")).toBeVisible();
  await a.page.getByRole("link", { name: "방 꾸미기" }).click();
  await expect(a.page).toHaveURL(/\/me\/room\/edit$/);
  const room = a.page.getByTestId("room");
  await expect(room).toBeVisible();

  // 끌어서 옮기기: 화면에서 왼쪽 위로 두 칸만큼 → x가 2 줄어든다
  const px = async () => (await a.page.getByTestId("room-world").boundingBox())!.width / 208;
  const drag = async (el: Locator, dx: number, dy: number) => {
    const b = (await el.locator("polygon").boundingBox())!;
    const [x, y, u] = [b.x + b.width / 2, b.y + b.height * 0.6, await px()];
    await a.page.mouse.move(x, y);
    await a.page.mouse.down();
    await a.page.mouse.move(x + dx * u, y + dy * u, { steps: 6 });
    await a.page.mouse.up();
  };
  const chair = room.getByTestId("room-item-chair").first();
  await expect(chair).toHaveAttribute("data-at", "7,3");
  await drag(chair, -16, -8);
  await expect(chair).toHaveAttribute("data-at", "5,3");
  // 침대와 겹치는 곳에 놓으면 제자리로 돌아온다
  await drag(chair, -24, -12);
  await expect(chair).toHaveAttribute("data-at", "5,3");
  // 확대한 뒤에도 손끝을 그대로 따라온다
  await a.page.getByRole("button", { name: "확대" }).click();
  await a.page.waitForTimeout(300);
  await drag(chair, 16, 8);
  await expect(chair).toHaveAttribute("data-at", "7,3");
  await a.page.getByRole("button", { name: "처음 크기로" }).click();

  // 가구 놓기
  await a.page.getByRole("tab", { name: "가구" }).click();
  const beds = room.getByTestId("room-item-bed");
  const before = await beds.count();
  await a.page.getByRole("button", { name: "침대 놓기" }).click();
  await expect(beds).toHaveCount(before + 1);
  // 잠긴 아이템은 놓을 수 없다
  await expect(a.page.getByRole("button", { name: "화분 놓기" })).toBeDisabled();
  await expect(a.page.getByText(/연속 3일 \(최고/)).toBeVisible();

  // 액자에 사진 걸기
  await a.page.getByRole("tab", { name: "액자" }).click();
  await a.page.getByRole("button", { name: "작은 액자 놓기" }).click();
  await a.page.getByRole("button", { name: "사진 고르기" }).click();
  await a.page.getByRole("button", { name: "바다 걸기" }).click();
  await expect(room.getByTestId("room-item-frame_s").locator("img")).toHaveCount(1);

  await a.page.getByRole("button", { name: "저장" }).click();
  await expect(a.page.getByRole("status")).toContainText("저장했어요");

  // 저장 후 내 방에서 그대로 보인다
  await a.page.goto("/me/room");
  await expect(a.page.getByTestId("room").getByTestId("room-item-frame_s").locator("img")).toHaveCount(1);

  // 다른 사람이 공개 계정의 방을 본다(전체 공개 사진이라 액자도 보임)
  const b = await newUser(browser, "e2eroom", "손님");
  await b.page.goto(`/u/${a.handle}`);
  await b.page.getByRole("link", { name: /방주인님의 방/ }).click();
  await expect(b.page.getByTestId("room")).toBeVisible();
  await expect(b.page.getByTestId("room").getByTestId("room-item-frame_s").locator("img")).toHaveCount(1);
  await expect(b.page.getByRole("link", { name: "방 꾸미기" })).toHaveCount(0);
  expect(a.problems).toEqual([]);
  expect(b.problems).toEqual([]);
});

test("저장하지 않고 나가면 화면 안에서 한 번 묻는다", async ({ browser }) => {
  const a = await newUser(browser, "e2eroom", "깜빡");
  await a.page.goto("/me/room");
  await a.page.getByRole("link", { name: "방 꾸미기" }).click();
  await a.page.getByRole("tab", { name: "가구" }).click();
  await a.page.getByRole("button", { name: "의자 놓기" }).click();
  await a.page.getByRole("button", { name: "뒤로" }).click();
  await expect(a.page.getByText("저장하지 않고 나갈까요?")).toBeVisible();
  await a.page.getByRole("button", { name: "계속 꾸미기" }).click();
  await expect(a.page).toHaveURL(/\/me\/room\/edit$/);
  await a.page.getByRole("button", { name: "뒤로" }).click();
  await a.page.getByRole("button", { name: "나가기" }).click();
  await expect(a.page).toHaveURL(/\/me\/room$/);
  expect(a.problems).toEqual([]);
});

test("내 캐릭터: 골라서 저장 → 방에서 만나고, 손님도 본다. 친구가 생기면 잠긴 것이 모두 열린다", async ({ browser }) => {
  const a = await newUser(browser, "e2eroom", "나나");
  await a.page.goto("/me/room");
  await expect(a.page.getByTestId("character")).toHaveCount(0);
  await a.page.getByRole("link", { name: "캐릭터 만들기" }).click();

  await a.page.getByRole("radio", { name: "구릿빛 피부" }).click();
  await a.page.getByRole("tab", { name: "머리" }).click();
  await a.page.getByRole("button", { name: "단발" }).click();
  await a.page.getByRole("radio", { name: "분홍" }).click();
  await expect(a.page.getByRole("button", { name: "단발" })).toHaveAttribute("aria-pressed", "true");
  await a.page.getByRole("tab", { name: "모자" }).click();
  await expect(a.page.getByRole("button", { name: /왕관/ })).toBeDisabled();
  await a.page.getByRole("button", { name: "저장" }).click();

  await expect(a.page).toHaveURL(/\/me\/room$/);
  const me = a.page.getByTestId("character");
  await expect(me).toBeVisible();
  await me.click({ force: true }); // 걷는 중일 수 있어 멈추기를 기다리지 않는다
  await expect(me.getByRole("status")).toBeVisible();

  const b = await newUser(browser, "e2eroom", "손님");
  await b.page.goto(`/u/${a.handle}/room`);
  await expect(b.page.getByTestId("character")).toBeVisible();
  await expect(b.page.getByRole("link", { name: "캐릭터 바꾸기" })).toHaveCount(0);

  // 팔로우 요청 → 수락
  await b.page.goto(`/u/${a.handle}`);
  await b.page.getByRole("button", { name: "팔로우 요청" }).click();
  await expect(b.page.getByText("요청 보냄")).toBeVisible();
  await a.page.goto("/friends");
  await a.page.getByRole("button", { name: "수락" }).click();
  await expect(a.page.getByRole("button", { name: "수락" })).toHaveCount(0);
  for (const p of [a.page, b.page]) {
    await p.goto("/me/character");
    await p.getByRole("tab", { name: "모자" }).click();
    await expect(p.getByRole("button", { name: /왕관/ })).toBeEnabled();
    await expect(p.getByText("친구 한 명만 생기면 모두 열려요")).toHaveCount(0);
  }
  await a.page.getByRole("button", { name: /왕관/ }).click();
  await a.page.getByRole("button", { name: "저장" }).click();
  await expect(a.page).toHaveURL(/\/me\/room$/);
  expect(a.problems).toEqual([]);
  expect(b.problems).toEqual([]);
});

test("방 둘러보기: 두 손가락으로 확대, 한 손가락으로 이동, 두 번 톡으로 확대", async ({ browser }) => {
  const a = await newUser(browser, "e2eroom", "둘러봄");
  await a.page.goto("/me/room/edit");
  const room = a.page.getByTestId("room");
  const world = a.page.getByTestId("room-world");
  await expect(world).toBeVisible();
  const r = (await room.boundingBox())!;
  const w0 = (await world.boundingBox())!;
  const [cx, cy] = [r.x + r.width / 2, r.y + r.height / 2];
  const cdp = await a.page.context().newCDPSession(a.page);
  const touch = (type: string, ...pts: [number, number][]) =>
    cdp.send("Input.dispatchTouchEvent", { type: type as "touchStart", touchPoints: pts.map(([x, y], id) => ({ x, y, id })) });

  // 가구를 누른 채 두 번째 손가락이 닿아도 가구는 움직이지 않고 확대된다
  const bed = room.getByTestId("room-item-bed");
  const before = await bed.getAttribute("data-at");
  await touch("touchStart", [cx - 30, cy]);
  await touch("touchStart", [cx - 30, cy], [cx + 30, cy]);
  for (const d of [45, 60, 75]) await touch("touchMove", [cx - d, cy], [cx + d, cy]);
  await touch("touchEnd");
  const w1 = (await world.boundingBox())!;
  expect(w1.width / w0.width).toBeGreaterThan(2.2);
  expect(w1.width / w0.width).toBeLessThan(2.8);
  await expect(bed).toHaveAttribute("data-at", before!);

  // 빈 곳(둘레에도 가구·버튼이 없는 점)을 한 손가락으로 끌면 이동
  const corner = await room.evaluate((el): [number, number] => {
    const b = el.getBoundingClientRect();
    for (let y = b.top + 20; y < b.bottom - 60; y += 10)
      for (let x = b.left + 20; x < b.right - 60; x += 10)
        if ([[0, 0], [16, 0], [-16, 0], [0, 16], [0, -16]].every(([i, j]) => !document.elementFromPoint(x + i, y + j)?.closest("[data-i], button"))) return [x, y];
    throw new Error("빈 곳이 없음");
  });
  await touch("touchStart", corner);
  for (const d of [15, 30, 40]) await touch("touchMove", [corner[0] + d, corner[1] + d]);
  await touch("touchEnd");
  const w2 = (await world.boundingBox())!;
  expect(Math.round(w2.x - w1.x)).toBe(40);
  expect(Math.round(w2.y - w1.y)).toBe(40);

  // 이동한 직후에도 버튼이 눌린다
  await a.page.getByRole("button", { name: "처음 크기로" }).click();
  await expect.poll(async () => Math.round((await world.boundingBox())!.width)).toBe(Math.round(w0.width));

  // 빈 곳을 두 번 톡 하면 커진다
  const tap2 = async () => { for (let i = 0; i < 2; i++) { await touch("touchStart", [r.x + 24, r.y + 24]); await touch("touchEnd"); } };
  await tap2();
  await expect.poll(async () => (await world.boundingBox())!.width / w0.width).toBeGreaterThan(2);
  await a.page.waitForTimeout(400);
  await a.page.getByRole("button", { name: "처음 크기로" }).click();
  await expect.poll(async () => Math.round((await world.boundingBox())!.width)).toBe(Math.round(w0.width));
  expect(a.problems).toEqual([]);
});
