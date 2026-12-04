# 1단계 화면 정리 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 탭 줄을 아이콘만 남기고 정리하고 친구 탭을 프로필에 합친다. 올리기 버튼은 달력으로, 스토리는 달력 칸과 달력 위 줄로 옮기고, 피드는 화면 가득 넘겨 보게 한다.

**Architecture:**
- 기존 `StoryPlayer`를 세 곳에서 다시 쓴다: 달력 날짜 스토리, 친구 스토리, 피드.
- 서버 변경은 피드 사진에 원본·영상 주소를 더하는 것 하나뿐이다.
- 모아보기는 화면 진입점과 페이지만 지운다. 서버 API는 남긴다.

**Tech Stack:** React 19 + react-router, Vite, Vitest, Playwright E2E, FastAPI(pytest)

**Spec:** `docs/superpowers/specs/2026-12-04-nav-messenger-design.md` (1단계만)

## Global Constraints

- 브라우저 저장소(localStorage·sessionStorage)를 쓰지 않는다.
- alert·confirm을 쓰지 않는다.
- 문구는 "~해요" 말투로 쓴다.
- 탭 버튼에는 글자가 없고, `aria-label`에 이름을 둔다(달력·피드·프로필·알림).
- 올리기 버튼의 접근 이름은 기존처럼 "사진 올리기"로 둔다. E2E가 이 이름을 쓴다.
- 휴대폰(`pointer: coarse`)이면 `/camera`, 아니면 `/upload`로 간다.

## Review Focus

1. 기록이 없는 날 칸을 누르면 스토리가 아니라 그날 화면(올리기)으로 간다. → Task 3 E2E
2. 피드 끝에서 더 불러올 게 없으면 마지막 묶음에서 멈추고 오류가 나지 않는다. → Task 4 Vitest(`feedAdvance`)
3. 비공개 계정의 남의 달력에서 날짜 스토리는 서버가 허용한 사진만 보여 준다. 날짜 API를 그대로 쓰므로 새 권한 코드가 없다. → Task 3에서 날짜 API만 쓴다
4. 남의 프로필의 팔로워·팔로잉 숫자는 누를 수 없다. → Task 5 E2E
5. 탭 줄 위에 뜨는 + 버튼이 탭 버튼을 가리지 않는다. → Task 2 E2E에서 탭 4개를 모두 누른다

---

### Task 1: 피드 사진에 원본·영상 주소 더하기

**Files:**
- Modify: `backend/app/api/feed.py` (`FeedItem`과 그 생성부)
- Test: `backend/tests/test_feed_api.py`

**Interfaces:**
- Produces: `FeedItem`에 `image_url: str`, `video_url: str | None`, `duration_ms: int | None`

- [ ] 테스트를 쓴다. 기존 피드 테스트 옆에 `test_feed_items_carry_full_media_urls`를 둔다.
  - 공개 사진 한 장의 `photos[0]["image_url"]`이 `"signed://"`로 시작한다.
  - 같은 사진의 `video_url is None`이다.
- [ ] 테스트를 돌려 KeyError로 실패하는 것을 확인한다.
- [ ] 구현한다. 생성부에서 다음을 넣는다.
  - `image_url=storage.presign(p.storage_key)`
  - `video_url=storage.presign(p.video_key) if p.video_key else None`
  - `duration_ms=p.duration_ms`
- [ ] 테스트를 돌려 통과를 확인하고, `frontend/src/api/types.ts`의 `FeedPost.photos` 항목에 같은 세 필드를 더한 뒤 커밋한다.

### Task 2: 아이콘만 남긴 탭 줄, 프로필 탭, 달력의 + 버튼, 모아보기 삭제

**Files:**
- Modify: `frontend/src/components/TabBar.tsx`, `frontend/src/components/Icon.tsx`(`user` 아이콘 추가), `frontend/src/pages/CalendarPage.tsx`, `frontend/src/App.tsx`, `frontend/src/styles/app.css`
- Delete: `frontend/src/pages/RecapPage.tsx`, `frontend/e2e/recap.spec.ts`. `lib/recap.ts`에서는 `recapCardMonth`와 `saveSeen`만 지운다(`slideMs`·`tapSide`는 StoryPlayer가 씀). 관련 Vitest도 함께 정리한다.
- Test: `frontend/e2e/nav.spec.ts` (새 파일)

**Interfaces:**
- Produces: `export function UploadFab()`(CalendarPage 안). 탭 순서는 `/`, `/feed`, `/me`, `/notifications`.

- [ ] E2E `nav.spec.ts`를 쓴다. 테스트 이름은 "탭은 아이콘만, 올리기는 달력에, 모아보기는 없다".
  - 탭 줄 `nav[aria-label="메뉴"]`의 `textContent`가 숫자 배지 말고는 비어 있다.
  - `getByRole("link", {name:"피드"})`를 누르면 `/feed`, `"프로필"`을 누르면 `/me`, `"알림"`을 누르면 `/notifications`, `"달력"`을 누르면 `/`로 간다.
  - `/`에서 `getByRole("link",{name:"사진 올리기"})`가 보이고, 누르면 `/upload`로 간다(데스크톱 프로젝트).
  - `/me`에는 "사진 올리기"가 없다(개수 0).
  - `/`에 "모아보기"라는 글자가 없다(개수 0).
  - `/friends`로 가는 탭 링크가 없다(개수 0).
- [ ] `AI_PROVIDER=disabled ./scripts/e2e.sh nav.spec.ts`를 돌려 실패를 확인한다.
- [ ] 구현한다.
  - TabBar: 링크 4개에서 글자를 빼고 `aria-label`을 단다. 가운데 + 버튼을 지운다.
  - CalendarPage: `UploadFab`을 `position: fixed`로 탭 줄 위 오른쪽에 둔다. 클래스는 `fab`, 접근 이름은 "사진 올리기".
  - 모아보기 버튼, `RecapCard`, `/recap/:month` 라우트를 지운다.
  - 빈 달 안내 문구를 "오른쪽 아래 + 로 첫 장을 올려 보세요."로 바꾼다.
- [ ] 기존 E2E 중 "사진 올리기"를 누르는 곳이 `/`에서 시작하는지 확인한다. 아니면 먼저 `page.goto("/")`를 넣는다. 그다음 nav.spec과 vitest를 통과시키고 커밋한다.

### Task 3: 달력 날짜 칸 스토리, 달력 위 친구 스토리

**Files:**
- Create: `frontend/src/pages/DayStoryPage.tsx`
- Modify: `frontend/src/pages/CalendarPage.tsx`(`CalendarView`의 onPick, `FriendStories` 추가), `frontend/src/pages/StoriesPage.tsx`(scope는 following으로 고정, 닫으면 `/`로), `frontend/src/pages/FeedPage.tsx`(StoryRow 제거), `frontend/src/App.tsx`
- Test: `frontend/e2e/stories.spec.ts`(새 흐름으로 다시 씀), `frontend/e2e/nav.spec.ts`(날짜 칸 테스트 추가)

**Interfaces:**
- Produces: 라우트 `/u/:handle/story/:date`, 그리고 `DayStoryPage`
  - `GET /users/{h}/days/{d}`의 `photos`를 `StoryItem`으로 바꿔 보여 준다.
  - 아래쪽에 "그날 기록 보기" 링크(`/u/{h}/day/{d}`)를 둔다.
  - 닫으면 `nav(-1)`, 직접 들어온 경우(`loc.key==="default"`)에는 `/`로 간다.
- Produces: `FriendStories()`
  - `GET /feed/stories?scope=following`을 쓴다. 사람이 없으면 `null`을 돌려준다.
  - 동그라미 링크는 `/stories?start={handle}`이고, testid는 `story-row`와 `story-{handle}`로 기존과 같다.

- [ ] E2E를 쓴다.
  - nav.spec "기록한 날 칸 → 스토리 → 그날 기록 보기":
    - 사진을 올리고 `[data-date=오늘]`를 누르면 URL이 `/story/{오늘}$`가 된다.
    - testid `day-story-stage`가 보인다.
    - "그날 기록 보기"를 누르면 `/day/{오늘}$`로 간다.
  - nav.spec "빈 날 칸은 그날 화면으로": 새 사용자가 오늘 칸을 누르면 `/day/{오늘}$`로 간다.
  - stories.spec: 기존 befriend 흐름을 그대로 쓰고 `goto("/")`로 바꾼다.
    - 첫 테스트 이름은 "달력 위 친구 스토리: 동그라미 → 넘겨 보기 → 다음 사람 → 끝나면 달력, 둘 다 봤음"이다. 마지막 기대값은 `/$` URL이다.
    - 두 번째 테스트는 쓸기 확인만 남기고 [팔로우만] 라디오 확인은 지운다.
- [ ] 돌려서 실패를 확인한다.
- [ ] 구현한다.
  - `CalendarView`의 onPick: `days`에 그 날짜가 있으면 `/u/{h}/story/{d}`, 없으면 지금처럼 `/u/{h}/day/{d}`로 간다.
  - 문구를 "사진을 누르면 그날 기록이 넘어가요."로 바꾼다.
  - `CalendarPage`에서 `StreakBadge` 아래에 `<FriendStories />`를 둔다.
- [ ] 통과하면 커밋한다. 새 경로는 flow.spec의 칸 클릭 기대값과 부딪칠 수 있으니, 날짜 고르기 경로(`/day/`)는 그대로인지 확인한다.

### Task 4: 피드를 화면 가득 넘겨 보기

**Files:**
- Modify: `frontend/src/pages/FeedPage.tsx`(전체를 다시 씀), `frontend/src/lib/stories.ts`, `frontend/src/lib/stories.test.ts`, `frontend/src/components/StoryPlayer.tsx`(`onClose`를 선택 값으로, 없으면 X 숨김), `frontend/src/styles/app.css`
- Test: `frontend/src/lib/stories.test.ts`, `frontend/e2e/flow.spec.ts`(피드 부분)

**Interfaces:**
- Produces: `export function feedAdvance(at: number, len: number, hasMore: boolean, dir: 1 | -1): { to: number } | { load: true } | null` (lib/stories.ts)
  - 앞으로 갈 다음 묶음이 있으면 `{to}`
  - 끝인데 더 불러올 게 있으면 `{load:true}`
  - 처음에서 뒤로 가거나, 끝인데 더 없으면 `null`

- [ ] Vitest를 쓴다.
  - `feedAdvance(0,3,false,1)` → `{to:1}`
  - `feedAdvance(2,3,true,1)` → `{load:true}`
  - `feedAdvance(2,3,false,1)` → `null`
  - `feedAdvance(0,3,true,-1)` → `null`
  - `feedAdvance(2,3,false,-1)` → `{to:1}`
- [ ] 실패를 확인한다.
- [ ] `feedAdvance`를 구현한다.
- [ ] FeedPage를 구현한다.
  - `/feed/public`의 posts를 이어 붙이고, 지금 묶음을 `StoryPlayer key={owner/date}`로 보여 준다. `prefix="feed"`, testid는 `feed-stage`다.
  - top: 이름은 `/u/{h}` 링크(testid `feed-owner`)로, 날짜는 `shortDay`로 보여 준다.
  - bottom: 설명과 "그날 기록 보기"를 둔다.
  - `onDone`과 `onSwipe`는 `feedAdvance`를 쓴다. `{load:true}`이면 다음 페이지를 받아 붙인 뒤 다음 묶음으로 간다.
  - 화면 아래쪽은 탭 줄 높이만큼 비운다.
- [ ] flow.spec의 피드 확인 부분을 고친다. viewer가 "피드" 탭을 누르면 `feed-owner` 중 하나가 owner 이름이 될 때까지 오른쪽 탭(다음 장)을 최대 20번 누른다.
- [ ] vitest와 flow.spec을 통과시키고 커밋한다.

### Task 5: 프로필 숫자 → 친구 화면

**Files:**
- Modify: `frontend/src/pages/ProfilePage.tsx`(ProfileHead의 숫자, 버튼 2개), `frontend/src/pages/FriendsPage.tsx`(BackBar, `?tab=followers|following` 탭), `frontend/src/App.tsx`(`/friends`를 탭 없는 라우트로 옮김)
- Test: `frontend/e2e/nav.spec.ts`, `frontend/e2e/profile.spec.ts`, `frontend/e2e/flow.spec.ts`(`/friends` 경로 목록 수정)

**Interfaces:**
- Consumes: 기존 `/me/followers`, `/me/following`, `/me/follow-requests`

- [ ] E2E nav.spec "프로필 숫자로 팔로워·팔로잉"을 쓴다.
  - 내 `/me`에서 `getByRole("link",{name:/팔로워/})`를 누르면 URL이 `/friends?tab=followers`가 된다.
  - `tab "팔로워"`가 `aria-selected="true"`다.
  - "친구 찾기" 링크를 누르면 `/friends`로 간다.
  - 남의 프로필 `/u/{other}`에서는 `getByRole("link",{name:/팔로워/})`가 0개다.
- [ ] 실패를 확인한다.
- [ ] 구현한다.
  - ProfileHead: `mine`이면 숫자를 `Link`(`/friends?tab=followers|following`)로 감싼다.
  - "친구 찾기" pill을 둔다. 받은 요청이 1개 이상이면 "팔로우 요청 N" pill(`/friends`)도 둔다.
  - FriendsPage: 순서는 찾기 → 요청 → [팔로워|팔로잉] 탭 → 차단이다. 탭 기본값은 팔로잉이다.
- [ ] profile.spec과 flow.spec의 탭 경로 목록에서 `/friends`를 빼거나 옮긴다. 통과시키고 커밋한다.

### Task 6: 전체 검증과 문서

- [ ] 백엔드 전체, ruff, vitest, build, E2E 전체, smoke-stage10·smoke-streak를 돌린다.
- [ ] 문서를 고친다.
  - `docs/03-api.md`: 피드 항목 필드
  - `docs/04-plan.md`: 1단계 행
  - HANDOFF, 바탕화면 작업 기록
- [ ] push하고 PR을 만들어 merge한다. 그다음 공개 서버를 `./scripts/go-live.sh`로 갱신하고 smoke-live를 돌린다.
