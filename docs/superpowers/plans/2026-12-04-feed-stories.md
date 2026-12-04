# 피드 스토리 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 피드 맨 위에 최근 24시간 기록을 올린 사람들의 동그라미 줄을 두고, 누르면 한 사람씩 화면 가득 넘겨 본다([전체|팔로우만]).

**Architecture:** 백엔드 `GET /feed/stories`(사람 50명·사람당 20개, 본 사람 뒤로)와 `POST /feed/stories/seen`(`story_views`, 0014). 프론트는 모아보기의 넘김 부분을 `components/StoryPlayer.tsx`로 빼서 `RecapPage`와 새 `StoriesPage`가 같이 쓴다.

**Tech Stack:** FastAPI·SQLAlchemy·pytest, React 19·Vitest·Playwright

**Spec:** `docs/superpowers/specs/2026-12-04-feed-stories-design.md`

## Global Constraints

- 기준: `published_at` 최근 24시간, 게시됨·삭제 안 됨, 내 것 제외, `visible_photos(viewer)`.
- 전체 = `visibility='public'`. 팔로우만 = 내가 팔로우(수락됨)한 사람(친구 공개 포함).
- 사람 순서: 안 본 사람 먼저 → 최근 올린 순. 최대 50명. 사람 안에서는 오래된 → 최근, 최대 20개(가장 최근 20개).
- 본 기록은 보는 사람 표시용만(올린 사람에게 안 보임). 값은 앞으로만, 미래 시각은 지금으로 자름.
- 넘김: 사진 2.5초·영상 최대 4초, 좌우 1/3 누르기, 꾹 누르면 멈춤. 옆으로 쓸기(가로 50px 이상) = 다음/이전 사람.
- 브라우저 저장소·경고창 금지. 문구 "~해요".

## Review Focus

1. 비공개 계정의 전체 공개 사진이 친구 아닌 사람의 [전체]에 나옴 → 나오면 안 됨(`visible_photos`가 거름). (Task 1)
2. 친구 공개 사진이 [전체]에 나옴 → 안 됨, [팔로우만]에는 나옴. (Task 1)
3. 24시간 경계(24시간 1초 전 포함, 지난 것 제외). (Task 1)
4. seen에 과거 값을 보내도 줄지 않음, 미래 값은 지금으로. (Task 1)
5. 마지막 사람을 다 보면 피드로 돌아감, 첫 사람 첫 장에서 오른쪽으로 쓸기는 그대로. (Task 3)

---

### Task 1: 스토리 API

**Files:** Create `backend/alembic/versions/0014_story_views.py`; Modify `backend/app/models.py`(`StoryView`), `backend/app/api/feed.py`; Test `backend/tests/test_stories_api.py`; Docs `docs/03-api.md`, `docs/02-erd.md`

**Interfaces:**
- Produces: `GET /api/v1/feed/stories?scope=all|following` → `{people: [{handle, display_name, avatar_url, seen, latest_at, items: [{id, date, label, media_type, image_url, video_url, duration_ms, published_at}]}]}`; `POST /api/v1/feed/stories/seen {handle, until}` → 204. 상수 `STORY_HOURS=24, MAX_PEOPLE=50, MAX_PER_PERSON=20`.
- [ ] **Step 1: 실패하는 테스트** — 로그인 401; scope 잘못 422; 전체: 남의 public만(followers·private·hidden·draft·삭제·내 것 제외); 비공개 계정 public은 친구 아니면 제외; 팔로우만: 수락된 팔로우 대상의 public+followers, 팔로우 안 한 사람 제외; 25시간 전 게시 제외·23시간 전 포함; 사람 안 순서(오래된→최근)와 20개 상한(최근 20개); 본 사람은 `seen` true·뒤로; seen 앞으로만·미래 자름·없는 handle 404·차단 404; 마이그레이션 왕복.
- [ ] **Step 2~4: 실패 확인 → 구현 → 통과(+전체, ruff)**
- [ ] **Step 5: 커밋** `feat: 피드 스토리 API`

### Task 2: StoryPlayer 빼기 + 사람 이동 규칙

**Files:** Create `frontend/src/components/StoryPlayer.tsx`, `frontend/src/lib/stories.ts`(+test); Modify `frontend/src/pages/RecapPage.tsx`(StoryPlayer 사용, 동작·testid 그대로), `frontend/src/lib/recap.ts`(`swipeDir` 추가)

**Interfaces:**
- `StoryPlayer` props: `items: StoryItem[]`(`id, media_type, image_url, video_url, duration_ms, label`), `prefix: "recap" | "story"`(testid 접두), `top: (item, idx) => ReactNode`, `bottom?: (item) => ReactNode`, `onDone()`, `onBackAtStart?()`, `onSwipe?(dir: 1 | -1)`, `onClose()`. 다시 시작은 부모가 `key`를 바꿔서.
- `swipeDir(dx: number, dy: number): 1 | -1 | 0` — |dx| ≥ 50이고 |dx| > |dy|면 왼쪽(dx<0) 1, 오른쪽 -1.
- `nextPerson(i: number, n: number, dir: 1 | -1): number | null` — 범위 밖이면 null(앞쪽은 0 유지: `i=0, dir=-1` → 0).
- [ ] **Step 1: 실패하는 테스트**: `swipeDir(-80,10)==1`, `(80,10)==-1`, `(30,0)==0`, `(-80,120)==0`; `nextPerson(0,3,1)==1`, `(2,3,1)==null`, `(0,3,-1)==0`.
- [ ] **Step 2~4** + 모아보기 E2E 그대로 통과
- [ ] **Step 5: 커밋** `refactor: 넘김 화면을 StoryPlayer로`

### Task 3: 피드 동그라미 줄 + 스토리 화면

**Files:** Create `frontend/src/pages/StoriesPage.tsx`, `frontend/e2e/stories.spec.ts`; Modify `FeedPage.tsx`(동그라미 줄·[전체|팔로우만], `?scope=`), `App.tsx`(`/stories`), `api/types.ts`(`StoryPerson`, `Stories`), `styles/app.css`
- 이름: 줄 `data-testid="story-row"`, 동그라미 `aria-label="{이름}님 스토리{, 봤음}"`, 고르기 `role=radio` "전체"·"팔로우만", 화면 `story-screen`/`story-stage`/`story-bar`, 이름 `story-owner`, "그날 기록 보기", 닫기 "닫기".
- [ ] **Step 1: 실패하는 E2E** — A·B가 전체 공개로 1장씩, C가 피드 → 동그라미 2개 → 첫 사람 누름 → `story-owner` 확인 → 오른쪽 누름 → 다음 사람(자동 이어짐) → 오른쪽 누름 → 피드로 → 두 동그라미 모두 "봤음". [팔로우만] → C가 아무도 팔로우 안 했으면 "팔로우한 사람의 새 기록이 없어요". 옆으로 쓸기(마우스 끌기 -120px)로 다음 사람.
- [ ] **Step 2~4** + 전체 E2E·Vitest·build
- [ ] **Step 5: 커밋** `feat: 피드 스토리 화면`

### Task 4: 마무리 — 문서(04-plan·HANDOFF·SECURITY·작업 기록), 전체 검증, 자체 검토, PR·merge
