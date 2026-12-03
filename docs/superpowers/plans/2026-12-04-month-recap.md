# 월말 모아보기 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 한 달 기록을 화면 가득 자동으로 넘겨 보는 "모아보기"(스토리 방식)를 만든다. (설계 1번. 2번 N년 전 오늘은 다음 계획)

**Architecture:** 백엔드는 달력과 같은 보이는 범위 규칙(`_shown`, `_owner`)으로 한 달 사진 목록을 주는 API 하나. 프론트는 순수 진행 로직(`lib/recap.ts`)과 전체 화면 페이지(`RecapPage`), 달력의 ▶ 버튼, 새 달 첫 7일 카드.

**Tech Stack:** FastAPI·SQLAlchemy·pytest(PostgreSQL), React 19·react-router·Vitest·Playwright

**Spec:** `docs/superpowers/specs/2026-12-04-look-back-design.md` (1. 월말 모아보기)

## Global Constraints

- 날짜는 촬영일(`taken_date`) 기준, 보이는 범위는 달력과 같은 `_shown(viewer, owner)`.
- 최대 200개, 촬영일 → 올린 순서(`created_at`, `id`).
- 사진 2.5초(`PHOTO_MS = 2500`), 영상 소리 끔·최대 4초(`VIDEO_MAX_MS = 4000`).
- 오른쪽 1/3 다음, 왼쪽 1/3 이전, 꾹 누르기 멈춤, ✕ 닫기(`loc.key === "default"`면 `/`로, 아니면 `nav(-1)`).
- 지금 장 + 다음 1장만 미리 불러오기.
- 마무리 화면: "{M}월, {days}일을 기록했어요 · 사진 {n}장"(영상 포함 개수는 "기록 {n}개"로), [다시 보기] [그달 달력 보기].
- `prefers-reduced-motion`이면 장 바뀜 효과 없음(자동 넘김은 유지).
- 새 달 1~7일, 지난달 기록이 있고 `localStorage["haru.recap.seen.YYYY-MM"]`이 없을 때만 홈 카드. 보거나 ✕하면 기록.
- 문구는 "~해요" 말투, 한국어.

## Review Focus

1. 남의 비공개(나만 보기)·지운·임시(draft) 사진이 모아보기에 섞임 → 빠져야 함. (Task 1 테스트)
2. 월 경계: 11/30과 12/1 사진 → 11월 모아보기엔 11/30만. (Task 1)
3. 영상이 4초보다 길거나 재생 실패 → 4초 뒤엔 반드시 넘어감(타이머 기준). (Task 2 로직 테스트: 영상 길이 반영)
4. 첫 장에서 "이전" → 첫 장에 머묾, 마지막 장에서 "다음" → 마무리 화면. (Task 2)
5. 기록 없는 달을 주소로 직접 열기 → 빈 화면이 아니라 "이달은 기록이 없어요" + 달력 보기. (Task 3)

---

### Task 1: recap API

**Files:**
- Modify: `backend/app/api/users.py` (달력 API 아래에 추가)
- Test: `backend/tests/test_recap_api.py`
- Docs: `docs/03-api.md`에 엔드포인트 추가

**Interfaces:**
- Produces: `GET /api/v1/users/{handle}/recap?month=YYYY-MM` → `RecapOut{month: str, days: int, items: list[RecapItem{id, date, label, media_type, image_url, video_url, duration_ms}]}`. `RECAP_LIMIT = 200`.

- [ ] **Step 1: 실패하는 테스트** (`published(c, h, taken_date=..., visibility=...)` 도우미 재사용)
  - `test_recap_requires_login` → 401
  - `test_recap_orders_by_date_then_upload`: 11/3, 11/1, 11/1(두 번째) 게시 → items 날짜 `["2026-11-01","2026-11-01","2026-11-03"]`, `days == 2`, 첫 item에 `image_url`·`label` 있음
  - `test_recap_month_boundary`: 11/30, 12/1 → 11월 items 1개
  - `test_recap_excludes_draft_and_deleted`: draft 1개, 삭제 1개, 게시 1개 → 1개
  - `test_recap_hides_others_private`: B가 `visibility="private"`로 올림, A가 B를 조회 → 0개(또는 비공개 계정이면 `_owner` 규칙대로 403/404 — 달력과 같은 상태코드)
  - `test_recap_bad_month` → `month=2026-13` 422
  - `test_recap_limit`: `RECAP_LIMIT`를 monkeypatch로 2로 → 3개 중 2개
- [ ] **Step 2: 실행해 실패 확인** — `pytest tests/test_recap_api.py -q` → 404/AttributeError로 FAIL
- [ ] **Step 3: 구현** — `month_calendar`와 같은 `_owner`·월 범위·`_shown`, `order_by(taken_date, created_at, id).limit(RECAP_LIMIT)`, `days`는 items의 고유 날짜 수(상한 안), URL은 `storage.presign`.
- [ ] **Step 4: 통과 확인** — 같은 명령 PASS, 전체 `pytest -q` 통과, `ruff check` 통과
- [ ] **Step 5: 커밋** `feat: 월말 모아보기 API`

### Task 2: 진행 로직 (`lib/recap.ts`)

**Files:** Create `frontend/src/lib/recap.ts`, `frontend/src/lib/recap.test.ts`

**Interfaces:**
- Produces:
  - `PHOTO_MS = 2500`, `VIDEO_MAX_MS = 4000`
  - `slideMs(item: {media_type: string; duration_ms: number | null}): number` — 사진 2500, 영상 `min(duration_ms ?? 4000, 4000)`, 최소 1000
  - `step(index: number, total: number, dir: 1 | -1): number` — 0 미만이면 0, `total` 이상이면 `total`(= 마무리 화면 번호)
  - `tapSide(x: number, width: number): "prev" | "next" | "none"` — 왼쪽 1/3 prev, 오른쪽 1/3 next, 가운데 none
  - `recapCardMonth(today: string, seen: (m: string) => boolean): string | null` — 오늘 일(day) ≤ 7이고 지난달을 아직 안 봤으면 지난달 `YYYY-MM`, 아니면 null (기록 유무는 화면이 API로 확인)
  - `markSeen(month: string): void`, `isSeen(month: string): boolean` — localStorage `haru.recap.seen.{month}`

- [ ] **Step 1: 실패하는 테스트** — 위 각 함수: `slideMs` 사진 2500 / 영상 3000ms→3000 / 9000ms→4000 / null→4000 / 200→1000; `step(0,5,-1)==0`, `step(4,5,1)==5`, `step(5,5,1)==5`; `tapSide(10,300)=="prev"`, `(290,300)=="next"`, `(150,300)=="none"`; `recapCardMonth("2026-12-04", ()=>false)=="2026-11"`, `("2026-12-08",…)==null`, `("2027-01-02",…)=="2026-12"`, 본 달이면 null.
- [ ] **Step 2: 실패 확인** — `npx vitest run src/lib/recap.test.ts` → 모듈 없음 FAIL
- [ ] **Step 3: 구현** (`addMonths` 재사용)
- [ ] **Step 4: 통과 확인**
- [ ] **Step 5: 커밋** `feat: 모아보기 진행 로직`

### Task 3: 모아보기 화면 + 들어가는 길

**Files:**
- Create: `frontend/src/pages/RecapPage.tsx`
- Modify: `frontend/src/App.tsx`(`/recap/:month`, RequireAuth 안·탭 없음), `frontend/src/api/types.ts`(`RecapItem`, `Recap`), `frontend/src/pages/CalendarPage.tsx`(▶ 버튼: `mine && cal.data?.days.length`; 홈 카드 `RecapCard`), `frontend/src/styles/app.css`
- Test: `frontend/e2e/recap.spec.ts`

**Interfaces:**
- Consumes: Task 1 API, Task 2 함수.
- 화면 요소 이름(E2E가 씀): 화면 `data-testid="recap-screen"`, 진행 막대 `data-testid="recap-bar"`(장 수만큼), 날짜 `data-testid="recap-date"`, 닫기 `aria-label="닫기"`, 마무리 `data-testid="recap-end"`, 버튼 "다시 보기"·"그달 달력 보기", 달력 버튼 `aria-label="{M}월 모아보기"`, 홈 카드 `data-testid="recap-card"`.

- [ ] **Step 1: 실패하는 E2E** — 기존 `helpers.ts`로 가입 → 사진 2장(다른 날짜) 올림 → 달력에서 "{M}월 모아보기" 클릭 → `recap-bar` 2개, 첫 `recap-date` 확인 → 화면 오른쪽 클릭 → 두 번째 날짜 → 오른쪽 클릭 → `recap-end`에 "2일을 기록했어요" → "그달 달력 보기" → 달력. 별도 테스트: 기록 없는 달 `/recap/2020-01` → "이달은 기록이 없어요". 닫기 → 들어온 화면(달력).
- [ ] **Step 2: 실패 확인** — `AI_PROVIDER=disabled ./scripts/e2e.sh recap` FAIL
- [ ] **Step 3: 구현** — 타이머는 `setTimeout(slideMs)`로, 꾹 누르기는 `pointerdown`에서 멈춤·`pointerup`에서 재개(짧은 탭이면 `tapSide`). 영상 `muted autoPlay playsInline`. 다음 장은 숨긴 `<img>`/`<video preload="auto">`로 미리 불러오기. 진행 막대는 지금 장만 CSS 애니메이션(`animation-duration: slideMs`, 멈추면 `animation-play-state: paused`). 마무리 화면에 들어가면 `markSeen(month)`. 홈 카드: `recapCardMonth`가 달을 주고 그달 달력 API에 days가 있을 때만, ✕는 `markSeen`.
- [ ] **Step 4: 통과 확인** — E2E recap PASS, 전체 E2E·Vitest·`npm run build`(tsc 포함) 통과
- [ ] **Step 5: 커밋** `feat: 월말 모아보기 화면`

### Task 4: 마무리

- [ ] `docs/04-plan.md` 단계 추가, `.ai/handoffs/HANDOFF.md`, 데스크톱 작업 기록 갱신
- [ ] 전체 검증: 백엔드 pytest, Vitest, E2E, 스모크(stage10, streak)
- [ ] 리뷰 → PR → merge
