import { expect, test } from "@playwright/test";
import { newUser, passStreak } from "./helpers";

// 크로미움의 가짜 카메라·마이크(움직이는 시험 화면 + 삐 소리)로 실제 촬영 흐름을 돌린다
test.use({ launchOptions: { args: ["--use-fake-device-for-media-stream", "--use-fake-ui-for-media-stream"] } });

test("카메라: 누르면 사진, 꾹 누르면 영상 → 왼쪽 아래 쌓임 → > 로 올리기 → 그날 영상 재생", async ({ browser }) => {
  const a = await newUser(browser, "e2ec", "찍는이");
  await a.ctx.grantPermissions(["camera", "microphone"], { origin: "http://localhost:8080" });

  // 휴대폰에서는 + 가 앱 카메라로
  await a.page.getByRole("link", { name: "사진 올리기" }).click();
  await expect(a.page).toHaveURL(/\/camera$/);
  const shutter = a.page.getByRole("button", { name: "누르면 사진, 꾹 누르면 영상" });
  await expect(shutter).toBeEnabled();

  // 짧게 누르기 = 사진
  await shutter.click();
  await expect(a.page.getByLabel("찍은 것 1개")).toBeVisible();

  // 꾹 누르기 = 영상(약 2초). 녹화 중에는 시간 표시
  const box = (await shutter.boundingBox())!;
  await a.page.mouse.move(box.x + box.width / 2, box.y + box.height / 2);
  await a.page.mouse.down();
  await expect(a.page.getByText(/초 \/ 60초/)).toBeVisible();
  await a.page.waitForTimeout(2000);
  await a.page.mouse.up();
  await expect(a.page.getByLabel("찍은 것 2개")).toBeVisible();
  await expect(a.page.locator(".shots video")).toHaveCount(1); // 마지막 것이 영상

  // > 를 누르면 바로 올리기 화면, 찍은 두 개가 들어 있다
  await a.page.getByRole("button", { name: "올리기 화면으로" }).click();
  await expect(a.page).toHaveURL(/\/upload$/);
  await expect(a.page.getByRole("img", { name: "고른 사진 1" })).toBeVisible();
  await expect(a.page.getByLabel("고른 영상 2")).toBeVisible();
  await a.page.getByRole("button", { name: "2개 올리기" }).click();

  // 사진 먼저, 그다음 영상(서버의 리눅스 ffmpeg가 MP4로 다시 만든 것)
  await a.page.getByLabel("이름").fill("찍은 사진");
  await a.page.getByRole("radio", { name: "전체 공개" }).click();
  await a.page.getByRole("button", { name: "기록하고 다음 사진" }).click();
  await expect(a.page.getByRole("img", { name: "올린 영상의 첫 화면" })).toBeVisible({ timeout: 15_000 });
  await a.page.getByLabel("이름").fill("찍은 영상");
  await a.page.getByRole("radio", { name: "전체 공개" }).click();
  await a.page.getByRole("button", { name: "기록하기" }).click();
  await passStreak(a.page, a.handle);

  // 그날 화면에서 영상이 실제로 재생 가능한 MP4로 내려온다(nginx → 저장소, Range 요청)
  await expect(a.page.getByTestId("photo-label")).toHaveText("찍은 사진");
  const video = a.page.getByTestId("day-video");
  await expect(video).toHaveCount(1);
  await expect.poll(() => video.evaluate((v: HTMLVideoElement) => v.readyState), { timeout: 15_000 }).toBeGreaterThan(0);
  const info = await video.evaluate(async (v: HTMLVideoElement) => {
    const r = await fetch(v.currentSrc, { headers: { Range: "bytes=0-15" } });
    const head = new Uint8Array(await r.arrayBuffer());
    return { status: r.status, type: r.headers.get("content-type"), ftyp: String.fromCharCode(...head.slice(4, 8)), duration: v.duration };
  });
  expect(info.status).toBe(206);
  expect(info.type).toBe("video/mp4");
  expect(info.ftyp).toBe("ftyp");
  expect(info.duration).toBeGreaterThan(1);

  // 내 프로필 격자에 영상 표시
  await a.page.goto("/me");
  await expect(a.page.getByTestId("profile-grid").getByLabel("영상", { exact: true })).toHaveCount(1);
  expect(a.problems).toEqual([]);
});

test("카메라를 쓸 수 없으면 앨범에서 고르기로 안내", async ({ browser }) => {
  const a = await newUser(browser, "e2ed", "권한없음");
  await a.ctx.clearPermissions();
  await a.page.addInitScript(() => {
    // 권한 거부 흉내
    Object.defineProperty(navigator, "mediaDevices", {
      value: { getUserMedia: () => Promise.reject(new DOMException("denied", "NotAllowedError")) },
    });
  });
  await a.page.goto("/camera");
  await expect(a.page.getByRole("alert")).toContainText("카메라를 켤 수 없어요");
  await a.page.getByRole("link", { name: "앨범에서 고르기" }).click();
  await expect(a.page).toHaveURL(/\/upload$/);
});
