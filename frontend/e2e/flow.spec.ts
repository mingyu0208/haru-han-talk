import { expect, test } from "@playwright/test";
import { kstToday, newUser, passStreak, PHOTO } from "./helpers";

const XSS = `<script>alert("xss")</script><img src=x onerror="alert('xss2')">`;

test("가입 → 업로드 → AI 확인 → 달력 → 친구 요청·수락 → 친구 달력 → 좋아요·댓글 → 알림", async ({ browser }) => {
  const today = kstToday();

  // 1) A 가입(자동 로그인)
  const a = await newUser(browser, "e2ea", "에이");

  // 2) 업로드: AI가 꺼진 개발 환경이므로 '직접 입력' 안내가 나와야 한다
  await a.page.getByRole("link", { name: "사진 올리기" }).click();
  await a.page.getByRole("link", { name: "앨범에서 고르기" }).click(); // 휴대폰은 + 가 카메라 → 앨범으로
  await a.page.getByTestId("file-input").setInputFiles(PHOTO);
  await a.page.getByRole("button", { name: "올리기" }).click();
  await expect(a.page.getByTestId("ai-disabled")).toBeVisible();
  await a.page.getByLabel("이름").fill("치즈버거");
  await a.page.getByRole("radio", { name: "친구 공개" }).click();
  await a.page.getByRole("button", { name: "기록하기" }).click();

  // 그날 첫 기록 → 축하 화면 → 확인 후 그날 상세
  await passStreak(a.page, a.handle);
  await expect(a.page.getByTestId("photo-label")).toHaveText("치즈버거");
  await expect(a.page.getByTestId("visibility")).toHaveText("친구 공개");

  // 3) 달력: 오늘 칸에 썸네일
  await a.page.goto("/");
  const cell = a.page.locator(`[data-date="${today}"]`);
  await expect(cell.locator("img.thumb")).toBeVisible();
  // 썸네일은 서명 URL(같은 출처 /haru-photos/)로 실제로 내려받아져야 한다
  await expect.poll(() => cell.locator("img.thumb").evaluate((i: HTMLImageElement) => i.naturalWidth)).toBeGreaterThan(0);

  // 4) B 가입 → 수락 전에는 A의 친구 공개 사진이 보이지 않는다
  const b = await newUser(browser, "e2eb", "비이");
  await b.page.goto(`/u/${a.handle}`);
  await expect(b.page.getByTestId("profile-name")).toHaveText("에이");
  // 친구 공개 기록이라 아직 격자에도 숫자에도 없다
  await expect(b.page.getByTestId("count-posts")).toHaveText("0");
  await expect(b.page.getByText("볼 수 있는 기록이 아직 없어요.")).toBeVisible();

  // B → A 팔로우 요청(친구 화면의 정확히 일치 검색)
  await b.page.goto("/friends");
  await b.page.getByLabel("친구 아이디").fill(a.handle);
  await b.page.getByLabel("친구 아이디").press("Enter");
  await b.page.getByTestId("search-result").getByRole("button", { name: "팔로우 요청" }).click();
  await expect(b.page.getByTestId("search-result")).toContainText("요청 보냄");

  // 5) A가 수락
  await a.page.goto("/friends");
  const req = a.page.getByTestId("request").filter({ hasText: b.handle });
  await req.getByRole("button", { name: "수락" }).click();
  await expect(a.page.getByText("비이님의 요청을 수락했어요.")).toBeVisible();

  // 6) B가 친구 달력에서 A의 사진을 본다
  await b.page.goto("/friends");
  await b.page.getByTestId("following").filter({ hasText: a.handle }).click();
  // 프로필은 기록 격자가 먼저, '달력' 탭으로 달력을 본다
  await b.page.getByRole("tab", { name: "달력" }).click();
  const friendCell = b.page.locator(`[data-date="${today}"]`);
  await expect(friendCell.locator("img.thumb")).toBeVisible();
  await friendCell.click(); // 기록한 날 칸 → 그날 사진 스토리 → 그날 기록 보기
  await expect(b.page.getByTestId("day-story-stage")).toBeVisible();
  await b.page.getByRole("link", { name: "그날 기록 보기" }).click();
  await expect(b.page.getByTestId("photo-label")).toHaveText("치즈버거");

  // 7) 좋아요
  await b.page.getByRole("button", { name: "좋아요" }).click();
  await expect(b.page.getByTestId("like-count")).toHaveText("1");
  // 남의 기록에는 수정 버튼이 없고, 위쪽 프로필 버튼은 주인(A)의 달력으로 간다
  await expect(b.page.getByRole("button", { name: "수정" })).toHaveCount(0);
  await expect(b.page.getByTestId("owner-profile")).toHaveAttribute("href", `/u/${a.handle}`);

  // 8) 댓글: 스크립트가 든 댓글이 실행되지 않고 글자 그대로 보여야 한다
  await b.page.getByRole("textbox", { name: "댓글" }).fill(XSS);
  await b.page.getByRole("button", { name: "등록" }).click();
  const comment = b.page.getByTestId("comment").last();
  await expect(comment.locator(".body")).toHaveText(XSS);
  await expect(comment.locator("script, img[src='x']")).toHaveCount(0);

  // 새로고침해도(메모리 토큰은 사라짐) 리프레시 쿠키로 다시 로그인되고, 댓글은 여전히 글자로만 보인다
  await b.page.reload();
  await expect(b.page.getByTestId("comment").last().locator(".body")).toHaveText(XSS);
  // 토큰을 브라우저 저장소에 두지 않는다
  expect(await b.page.evaluate(() => localStorage.length + sessionStorage.length)).toBe(0);
  // 리프레시 쿠키는 JS로 읽을 수 없다(httpOnly)
  expect(await b.page.evaluate(() => document.cookie)).not.toContain("refresh_token");

  // 9) A의 알림: 팔로우 요청·좋아요·댓글
  await a.page.goto("/notifications");
  const notes = a.page.getByTestId("notification");
  await expect(notes.filter({ hasText: "좋아해요" })).toHaveCount(1);
  await expect(notes.filter({ hasText: "댓글을 남겼어요" })).toHaveCount(1);
  await expect(notes.filter({ hasText: "팔로우를 요청했어요" })).toHaveCount(1);
  // 댓글 알림을 누르면 그날 상세로 가고, A(사진 주인)도 그 댓글을 글자로 본다
  await notes.filter({ hasText: "댓글을 남겼어요" }).click();
  await expect(a.page.getByTestId("comment").last().locator(".body")).toHaveText(XSS);

  // 10) A가 자기 기록을 고친다(이름·공개 범위)
  await a.page.getByRole("button", { name: "수정" }).click();
  await a.page.getByLabel("이름").fill("더블 치즈버거");
  await a.page.getByRole("radio", { name: "전체 공개" }).click();
  await a.page.getByRole("button", { name: "저장" }).click();
  await expect(a.page.getByTestId("photo-label")).toHaveText("더블 치즈버거");
  await expect(a.page.getByTestId("visibility")).toHaveText("전체 공개");
  await expect(a.page.getByTestId("owner-profile")).toHaveAttribute("href", "/me");

  // 11) 기록 없는 지난 날짜를 눌러 그날 기록을 올린다(날짜가 자동으로 그날)
  const [y, m] = today.split("-").map(Number);
  const prevFirst = m === 1 ? `${y - 1}-12-01` : `${y}-${String(m - 1).padStart(2, "0")}-01`;
  await a.page.goto("/");
  await a.page.getByRole("button", { name: "이전 달" }).click();
  await a.page.locator(`[data-date="${prevFirst}"]`).click();
  await a.page.getByRole("link", { name: "이날 기록 올리기" }).click();
  await a.page.getByTestId("file-input").setInputFiles(PHOTO);
  await a.page.getByRole("button", { name: "올리기" }).click();
  await a.page.getByLabel("이름").fill("지난달 산책");
  await a.page.getByRole("button", { name: "기록하기" }).click();
  await expect(a.page).toHaveURL(new RegExp(`/day/${prevFirst}$`));
  await expect(a.page.getByTestId("photo-label")).toHaveText("지난달 산책");
  // 12) 연도 옆 버튼으로 연·월·일을 골라 바로 간다(오지 않은 달은 고를 수 없음)
  await a.page.goto("/");
  await a.page.getByRole("button", { name: "날짜 고르기" }).click();
  const picker = a.page.getByRole("dialog", { name: "연·월·일 고르기" });
  if (m < 12) await expect(picker.getByRole("radio", { name: `${m + 1}월`, exact: true })).toBeDisabled();
  await picker.getByRole("radio", { name: String(y - 1) }).click();
  await picker.getByRole("radio", { name: "3월", exact: true }).click();
  await expect(picker.getByRole("radio", { name: "12월", exact: true })).toBeEnabled();
  await picker.getByRole("button", { name: "이 달 보기" }).click();
  await expect(a.page.getByTestId("month")).toContainText(`${y - 1}`);
  await expect(a.page.getByTestId("month")).toContainText("3월");
  await a.page.getByRole("button", { name: "날짜 고르기" }).click();
  await picker.getByRole("radio", { name: "15일", exact: true }).click();
  await picker.getByRole("button", { name: "그날 보기" }).click();
  await expect(a.page).toHaveURL(new RegExp(`/day/${y - 1}-03-15$`));
  await expect(a.page.getByRole("link", { name: "이날 기록 올리기" })).toBeVisible();

  // 아직 오지 않은 날은 누를 수 없다
  await a.page.goto("/");
  await a.page.getByRole("button", { name: "다음 달" }).click();
  await expect(a.page.locator("[data-date] >> nth=0")).toBeDisabled();
  // '오늘'로 이번 달에 돌아오면 그 버튼은 사라진다
  await a.page.getByRole("button", { name: "오늘", exact: true }).click();
  await expect(a.page.locator(`[data-date="${today}"]`)).toBeVisible();
  await expect(a.page.getByRole("button", { name: "오늘", exact: true })).toHaveCount(0);

  // 보안 감시 결과: CSP 위반·스크립트 실행(대화상자)·JS 오류가 하나도 없어야 한다
  expect(a.problems).toEqual([]);
  expect(b.problems).toEqual([]);
});

test("친구가 아니면 전체 공개 사진을 보기만 할 수 있다(좋아요는 서버가 403)", async ({ browser }) => {
  const owner = await newUser(browser, "e2ep", "공개주인");
  await owner.page.getByRole("link", { name: "사진 올리기" }).click();
  await owner.page.getByRole("link", { name: "앨범에서 고르기" }).click(); // 휴대폰은 + 가 카메라 → 앨범으로
  await owner.page.getByTestId("file-input").setInputFiles(PHOTO);
  await owner.page.getByRole("button", { name: "올리기" }).click();
  await owner.page.getByLabel("이름").fill("한강 러닝");
  await owner.page.getByRole("radio", { name: "전체 공개" }).click();
  await owner.page.getByRole("button", { name: "기록하기" }).click();
  await passStreak(owner.page, owner.handle);
  await expect(owner.page.getByTestId("photo-label")).toHaveText("한강 러닝");
  // 같은 날 한 장 더: 피드에는 따로가 아니라 한 칸에 묶여 옆으로 넘긴다
  await owner.page.getByRole("link", { name: "이날 사진 더 올리기" }).click();
  await owner.page.getByTestId("file-input").setInputFiles(PHOTO);
  await owner.page.getByRole("button", { name: "올리기" }).click();
  await owner.page.getByLabel("이름").fill("국수");
  await owner.page.getByRole("radio", { name: "전체 공개" }).click();
  await owner.page.getByRole("button", { name: "기록하기" }).click();
  await expect(owner.page.getByRole("img", { name: "국수", exact: true })).toBeVisible();

  const viewer = await newUser(browser, "e2ev", "구경꾼");
  await viewer.page.getByRole("link", { name: "피드" }).click();
  // 피드는 화면 가득 한 묶음(한 사람의 하루)씩. 이전 실행 계정이 섞여 있으니 이번 주인이 나올 때까지 넘긴다
  const owner_ = viewer.page.getByTestId("feed-owner");
  const stage = viewer.page.getByTestId("feed-stage");
  await expect(stage).toBeVisible();
  for (let n = 0; n < 30 && (await owner_.getAttribute("href")) !== `/u/${owner.handle}`; n++) {
    const box = (await stage.boundingBox())!;
    await stage.click({ position: { x: box.width - 20, y: box.height / 2 } });
  }
  await expect(owner_).toHaveAttribute("href", `/u/${owner.handle}`);
  // 같은 날 두 장은 한 묶음: 한강 러닝 → 국수
  await expect(viewer.page.getByText("한강 러닝")).toBeVisible();
  await expect(viewer.page.getByTestId("feed-bar")).toHaveCount(2);
  await viewer.page.getByRole("link", { name: "그날 기록 보기" }).click();
  await expect(viewer.page.getByTestId("photo-label")).toHaveText("한강 러닝");
  await expect(viewer.page.getByText("좋아요와 댓글은 친구만 남길 수 있어요")).toBeVisible();
  await expect(viewer.page.getByRole("button", { name: "좋아요" })).toBeDisabled();
  await expect(viewer.page.getByRole("textbox", { name: "댓글" })).toHaveCount(0);

  // 화면을 우회해 API를 직접 불러도 서버가 막는다
  const status = await viewer.page.evaluate(async () => {
    const r = await fetch("/api/v1/auth/refresh", { method: "POST", headers: { "X-Requested-With": "XMLHttpRequest" } });
    const { access_token } = await r.json();
    const feed = await (await fetch("/api/v1/feed/public", { headers: { Authorization: `Bearer ${access_token}` } })).json();
    const id = feed.posts[0].photos[0].id;
    return (await fetch(`/api/v1/photos/${id}/like`, { method: "PUT", headers: { Authorization: `Bearer ${access_token}` } })).status;
  });
  expect(status).toBe(403);

  expect(owner.problems).toEqual([]);
  expect(viewer.problems).toEqual([]);
});

test("로그인 실패 문구는 아이디 없음/비밀번호 틀림이 같다", async ({ page }) => {
  await page.goto("/login");
  await page.getByLabel("아이디").fill("no_such_user_zz");
  await page.getByLabel("비밀번호").fill("whatever-password-1");
  await page.getByRole("button", { name: "로그인" }).click();
  const msg = await page.getByRole("alert").textContent();
  expect(msg).toBe("아이디 또는 비밀번호가 올바르지 않습니다.");
});

test("로그인하지 않으면 어떤 화면도 볼 수 없다", async ({ page }) => {
  for (const path of ["/", "/feed", "/friends", "/notifications", "/upload", "/u/someone"]) {
    await page.goto(path);
    await expect(page).toHaveURL(/\/login$/);
  }
});
