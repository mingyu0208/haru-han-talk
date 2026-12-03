# 연속 기록·축하 화면·기록 알림 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 달력 위 🔥 연속 기록, 그날 첫 게시 때 진동과 함께 숫자가 올라가는 축하 화면, 기록이 없는 날 저녁 웹 푸시 알림.

**Architecture:** 연속 기록은 `photos.published_at`(KST 날짜)로부터 매번 계산하는 순수 함수다. 알림은 같은 백엔드 이미지로 띄우는 `reminder` 컨테이너가 1분마다 대상을 찾아 `pywebpush`로 보낸다. 중복은 `reminder_log`의 unique 키로 막는다. 프론트는 올리기 전과 후의 `today_done`을 비교해 `/streak` 화면을 띄운다.

**Tech Stack:** FastAPI·SQLAlchemy·Alembic·pytest(실제 PostgreSQL `haru_test`), pywebpush, React 19·react-router·Vitest·Playwright 1.65.2, 서비스 워커 Push API.

**Spec:** `docs/superpowers/specs/2026-12-03-streak-reminder-design.md`

## Global Constraints

- 모든 날짜 판정은 KST(`app/core/time.py`의 `KST`, `kst_today`). 프론트는 `lib/date.ts`의 `kstToday`.
- API 접두사는 `/api/v1`. 오류는 `AppError(status, CODE, 한국어 메시지)`.
- 알림은 하루 최대 2번(21시·23시 KST). 기록 없는 지난 날이 3일 이상이면 21시만, 7일 이상이면 보내지 않는다.
- 알림 내용에는 일수만 넣는다. 사진·글·이름 같은 개인 내용은 넣지 않는다.
- 구독 endpoint는 `https://`이면서 허용 도메인(`fcm.googleapis.com`, `updates.push.services.mozilla.com`, `*.notify.windows.com`, `web.push.apple.com`)만 받는다. 한 사람당 최대 5개까지 두고, 넘으면 가장 오래된 것을 지운다.
- VAPID 키 값은 출력하지도 커밋하지도 않는다. 키가 없으면 푸시만 꺼지고 나머지는 동작한다.
- 새 프론트 라이브러리는 쓰지 않는다. CSS 애니메이션만 쓰고, CSP는 바꾸지 않는다. `prefers-reduced-motion`이면 최종 상태만 보여 준다.
- 진동은 `navigator.vibrate`가 있을 때만 쓴다(아이폰은 없음).
- 듀오링고 캐릭터·그림·소리는 쓰지 않는다.
- 커밋 작성자는 Kim Mingyu(repo-local)이고, 진행 안내와 문서는 한국어로 쓴다.

## Review Focus

1. **KST 자정 경계.** 23:59:59 KST에 게시하면 그날이고, 00:00:00에 게시하면 다음 날이다. UTC로 날짜를 자르면 오전 9시 이전 게시가 전날로 잘못 들어간다. → Task 1·2 테스트.
2. **업로드를 여러 장 한 번에 확정.** 축하 화면은 마지막 확정 뒤 1번만 떠야 하고, 그날 두 번째 올리기에서는 뜨지 않아야 한다. → Task 5 E2E.
3. **reminder 컨테이너 재시작이나 같은 시간대 반복 실행.** 같은 사람·같은 날·같은 시각 알림은 1번만 가야 한다. → Task 4 `test_no_duplicate_send`.
4. **기기 구독 만료(404·410).** 구독을 지우고 다른 사람 전송은 계속돼야 한다. 다른 오류에도 루프가 죽으면 안 된다. → Task 4.
5. **직접 주소로 `/streak`에 들어오거나 새로고침한 경우.** 넘겨받은 상태가 없으면 서버 값으로 그리고, [확인]은 돌아갈 곳이 없으면 `/`로 간다. 화면이 깨지면 안 된다. → Task 5 E2E.

---

### Task 1: 연속 기록 계산 함수

**Files:**
- Create: `backend/app/streak.py`
- Test: `backend/tests/test_streak_units.py`

**Interfaces:**
- Produces:
  - `DayState = Literal["done", "frozen", "missed", "today", "future"]`
  - `@dataclass(frozen=True) class Streak: current: int; best: int; today_done: bool; freeze_used_this_week: bool; week: list[DayState]` (`week`는 이번 주 월~일 7개)
  - `compute_streak(days: set[date], today: date) -> Streak`

**규칙 (앞에서 뒤로 한 번 시뮬레이션):**
- 가장 이른 기록일부터 `today`까지 하루씩 진행하며 `run`을 센다.
- 기록이 있는 날이면 `run += 1`.
- 기록이 없는 날은 다음과 같이 처리한다.
  - `today`면 아무것도 하지 않는다(오늘은 아직 안 끊김).
  - 그 주(월요일 시작)의 얼리기를 아직 안 썼고 `run > 0`이면, 그날을 `frozen`으로 표시하고 그 주 얼리기를 쓴 것으로 한다. `run`은 그대로다(얼린 날은 일수에 안 들어감).
  - 둘 다 아니면 `run = 0`.
- `best`는 진행 중 `run`의 최댓값이다. `current`는 끝났을 때의 `run`이다.
- `week` 각 칸의 값:
  - 미래 날짜는 `future`.
  - 오늘은 기록이 있으면 `done`, 없으면 `today`.
  - 지난날은 `done`, `frozen`, `missed` 중 하나.

- [ ] **Step 1: 실패하는 테스트 작성** (`today = date(2026,12,3)` 목요일 기준)
  - `test_empty` → `current == 0`, `best == 0`, `week == ["missed","missed","missed","today","future","future","future"]`
  - `test_three_days_including_today` (12/1·12/2·12/3) → `current == 3`, `today_done is True`, `week[1:4] == ["done"]*3`, `week[0] == "missed"`
  - `test_today_not_done_keeps_streak` (12/1·12/2) → `current == 2`, `today_done is False`, `week[3] == "today"`
  - `test_one_gap_frozen` (11/30·12/2·12/3, 12/1 빔) → `current == 3`, `week[1] == "frozen"`, `freeze_used_this_week is True`
  - `test_second_gap_same_week_breaks` (11/30 월, 12/2 수, 12/1 화와 12/3 목 빔, today는 12/4 금) → `current == 0`. 12/1에서 얼리기를 쓰고 12/3에서 끊긴다.
  - `test_freeze_resets_each_week` (11/24~11/30 중 11/26만 빔, 12/1 빔, 12/2·12/3 기록) → 두 주에 각 1번 얼려 `current == 8` (얼린 날은 안 셈)
  - `test_gap_before_any_record_not_frozen` (12/3만) → `current == 1`, `week[:3] == ["missed"]*3`
  - `test_best_kept_after_break` (11/1~11/10 연속, 그 뒤 비어 있음, 12/3) → `best == 10`, `current == 1`

- [ ] **Step 2: 실패 확인**
  - Run: `cd backend && uv run pytest tests/test_streak_units.py -q`
  - Expected: `ModuleNotFoundError: app.streak`

- [ ] **Step 3: 위 규칙대로 `compute_streak` 구현**

- [ ] **Step 4: 통과 확인**
  - 같은 명령. Expected: 8 passed

- [ ] **Step 5: 커밋**
  - 메시지: `feat(streak): 연속 기록 계산(주 1회 얼리기)`

---

### Task 2: 게시 시각 저장, 연속 기록 API, 알림 켜기 설정

**Files:**
- Create: `backend/alembic/versions/0011_streak_push.py`
- Modify:
  - `backend/app/models.py`: `Photo.published_at`, `User.reminders_enabled`, 새 모델 `PushSubscription`, `ReminderLog`
  - `backend/app/api/photos.py:399-413`: `confirm_photo`에서 `ph.published_at = func.now()`
  - `backend/app/api/me.py`: `MeOut`·`MeIn`에 `reminders_enabled: bool`, `GET /me/streak` 추가
- Test: `backend/tests/test_streak_api.py`

**Interfaces:**
- Consumes: `compute_streak` (Task 1)
- Produces:
  - DB 테이블 `push_subscriptions`
    - `id` uuid pk
    - `user_id` FK users CASCADE
    - `endpoint` varchar(1000) unique
    - `p256dh` varchar(200)
    - `auth` varchar(100)
    - `created_at`
    - `last_success_at` nullable
  - DB 테이블 `reminder_log`
    - `user_id` FK CASCADE
    - `day` date
    - `slot` smallint
    - `sent_at`
    - pk는 (`user_id`, `day`, `slot`)
  - `photos.published_at timestamptz null`, 인덱스 (`owner_id`, `published_at`)
  - `users.reminders_enabled boolean not null default true`
  - `published_days(db: Session, user_id: uuid.UUID, today: date) -> set[date]` (`app/streak.py`)
    - 최근 400일 안의 `published_at`을 KST 날짜로 바꿔 모은다.
    - `deleted_at`은 보지 않는다. 지운 사진도 그날 기록으로 친다.
  - `GET /api/v1/me/streak` → `{current, best, today_done, freeze_used_this_week, week: [7개 문자열]}`

- [ ] **Step 1: 실패하는 테스트 작성** (기존 DB 테스트 fixture와 가입 helper 사용)
  - `test_streak_requires_login` → 401
  - `test_confirm_sets_published_at_and_counts_today` → 업로드와 확정 후 `today_done is True`, `current == 1`
  - `test_backfilled_past_date_not_counted` → `taken_date`를 3일 전으로 확정해도 오늘만 셈. `published_at`을 직접 3일 전으로 바꾼 사진은 그날로 셈.
  - `test_kst_midnight_boundary` → `published_at = 2026-12-02T14:59:59Z`면 12/2, `2026-12-02T15:00:00Z`면 12/3 (`kst_today`를 monkeypatch해 today=12/3)
  - `test_deleted_photo_still_counts` → 확정 후 삭제해도 `today_done is True`
  - `test_draft_not_counted` → 확정 전에는 `today_done is False`
  - `test_reminders_enabled_toggle` → `PATCH /me {"reminders_enabled": false}` 후 `GET /me`에서 false
  - 마이그레이션 왕복 테스트가 이미 있으면 0011도 upgrade·downgrade되는지 확인

- [ ] **Step 2: 실패 확인**
  - Run: `cd backend && uv run pytest tests/test_streak_api.py -q`
  - Expected: 404 또는 컬럼 없음으로 FAIL

- [ ] **Step 3: 구현**
  - 마이그레이션은 기존 0010의 스키마·권한 부여 방식(`haru_app` DML 권한)을 그대로 따른다.
  - 백필: `UPDATE photos SET published_at = created_at WHERE status <> 'draft'`

- [ ] **Step 4: 통과 확인과 전체 회귀**
  - Run: `cd backend && uv run pytest -q`
  - Expected: 전부 통과(기존 414개 + 새 테스트)

- [ ] **Step 5: 커밋**
  - 메시지: `feat(streak): 게시 시각 기록과 /me/streak API`

---

### Task 3: 푸시 구독 API와 VAPID 설정

**Files:**
- Create: `backend/app/api/push.py`, `backend/app/push.py`(전송 함수)
- Modify:
  - `backend/app/config.py`: `vapid_private_key: SecretStr | None`, `vapid_public_key: str | None`, `vapid_subject: str = "mailto:admin@haru.invalid"`
    - 검증: 두 키는 같이 있거나 같이 없어야 한다.
    - 속성 `push_enabled`를 추가한다.
  - `backend/app/factory.py`: router 등록
  - `backend/pyproject.toml`, `uv.lock`: `uv add pywebpush`
  - `docker-compose.yml`: backend 환경변수 `VAPID_PRIVATE_KEY`, `VAPID_PUBLIC_KEY`, `VAPID_SUBJECT` (`${...:-}`)
  - `.env.example`: 빈 칸과 설명
  - `scripts/init-env.sh`: 키가 비어 있으면 생성해 `.env`에 쓴다(값은 출력하지 않음).
- Test: `backend/tests/test_push_api.py`

**Interfaces:**
- Produces:
  - `GET /api/v1/push/key` → `{"public_key": str}`. 로그인 필요. 키가 없으면 404 `PUSH_DISABLED`.
  - `POST /api/v1/me/push-subscriptions` body `{endpoint, keys: {p256dh, auth}}` → 204
    - 이미 있는 endpoint면 소유자를 현재 사용자로 바꾸고 키를 갱신한다.
  - `DELETE /api/v1/me/push-subscriptions` body `{endpoint}` → 204. 본인 것만 지운다(남의 것이면 아무 일도 없이 204).
  - `send_push(settings: Settings, sub: PushSubscription, payload: dict) -> Literal["ok", "gone", "error"]` (`app/push.py`)
    - pywebpush `webpush()`를 감싼다.
    - 404·410이면 `"gone"`, 그 밖의 예외는 `"error"`를 돌려준다. 예외는 밖으로 던지지 않는다.
    - 타임아웃은 10초.
- 키 형식(Claude 판단):
  - 개인키는 P-256 원시 32바이트를 base64url로 둔다. `py_vapid.Vapid.from_raw`로 읽는다.
  - 공개키는 비압축 65바이트를 base64url로 둔다. 브라우저 `applicationServerKey`에 그대로 쓴다.
  - 생성은 `cryptography`로 하는 작은 스크립트 `backend/app/vapid_keygen.py`를 둔다. stdout에 `KEY=VALUE` 두 줄을 쓰고, init-env.sh가 이를 `.env`로 리다이렉트한다.

- [ ] **Step 1: 실패하는 테스트 작성**
  - `test_key_404_when_disabled`
  - `test_key_returned_when_enabled`
  - `test_subscribe_requires_login` → 401
  - `test_subscribe_rejects_http` → 422
  - `test_subscribe_rejects_unknown_host`: `https://evil.example/x` → 422
  - `test_subscribe_accepts_fcm_and_apple`
  - `test_subscribe_limit_5_drops_oldest`: 6번째 등록 시 첫 번째가 사라짐
  - `test_resubscribe_same_endpoint_moves_owner`
  - `test_delete_only_own`
  - `test_settings_vapid_pair_required`: 한쪽만 있으면 ValueError (`test_config.py`에 추가)
  - `test_send_push_gone_on_410`: `webpush`를 monkeypatch해 `WebPushException(response.status_code=410)`이면 `"gone"`
  - `test_send_push_error_does_not_raise`

- [ ] **Step 2: 실패 확인**
  - Run: `cd backend && uv run pytest tests/test_push_api.py tests/test_config.py -q`
  - Expected: FAIL

- [ ] **Step 3: 구현**
  - 허용 도메인 검사는 `urlsplit`으로 한다. 스킴은 `https`여야 하고, 포트는 없거나 443이어야 하며, 호스트는 정확히 일치하거나 `.notify.windows.com`으로 끝나야 한다.
  - endpoint는 1000자 이하, p256dh는 200자 이하, auth는 100자 이하다.

- [ ] **Step 4: 통과 확인**
  - Run: `cd backend && uv run pytest -q`
  - Expected: 전부 통과

- [ ] **Step 5: 커밋**
  - 메시지: `feat(push): 웹 푸시 구독 API와 VAPID 설정`

---

### Task 4: 저녁 알림 작업(reminder 컨테이너)

**Files:**
- Create: `backend/app/reminders.py`
- Modify: `docker-compose.yml`
  - `reminder` 서비스: image `haru-backend:dev`, command `["python", "-m", "app.reminders"]`
  - 환경변수는 backend와 같은 DB·VAPID 값을 쓴다.
  - depends_on migrate, networks internal, healthcheck는 없다.
  - restart `unless-stopped`
- Test: `backend/tests/test_reminders.py`

**Interfaces:**
- Consumes: `published_days`, `compute_streak`, `send_push`, 모델 `PushSubscription`·`ReminderLog`
- Produces:
  - `slot_for(now: datetime) -> int | None`: KST 21시대면 21, 23시대면 23, 그 외 None
  - `idle_days(last_active: date | None, created: date, today: date) -> int`
    - `(today - (last_active or created)).days - 1`, 최솟값 0
    - 오늘 이전에 기록 없이 지난 날 수
  - `message(current: int, slot: int) -> dict`: `{"title": "하루한톡", "body": ..., "url": "/camera"}`
    - 21시, current>0: `"오늘 하루, 사진 한 장 남겨 볼까요? 🔥{current}일째 이어가는 중"`
    - 23시, current>0: `"자정까지 1장이면 🔥{current+1}일째!"`
    - current==0: `"오늘 하루를 사진 한 장으로 남겨 보세요"`
  - `run_once(db: Session, settings: Settings, now: datetime, send=send_push) -> int`: 보낸 사람 수
  - `main()`: 푸시가 꺼져 있으면 로그 한 줄 남기고 대기한다. 켜져 있으면 60초마다 `run_once`를 실행한다. 예외는 로그만 남기고 계속 돈다.
- 보낼 대상(`run_once`): 다음을 모두 만족하는 사람.
  - slot이 있다.
  - `reminders_enabled`이고, 탈퇴하지 않았고, 구독이 1개 이상이다.
  - 오늘 게시가 없다.
  - `idle_days < 7`이고, slot 23이면 `idle_days < 3`이다.
  - `reminder_log`에 (user, today, slot)이 없다.
- 보내는 순서:
  1. `reminder_log`에 먼저 INSERT하고 커밋한다(중복 방지가 우선).
  2. 그 사람의 모든 구독에 전송한다.
  3. `"gone"`이면 그 구독을 지우고, `"ok"`면 `last_success_at`을 갱신한다.

- [ ] **Step 1: 실패하는 테스트 작성** (가짜 `send`가 호출 기록, `now`는 고정 시각)
  - `test_slot_for`: 20:59→None, 21:00→21, 21:59→21, 22:00→None, 23:30→23 (KST)
  - `test_idle_days`
  - `test_message_texts`: 위 문구 그대로
  - `test_sends_to_user_without_record_today`
  - `test_skips_user_who_posted_today`
  - `test_skips_disabled_and_no_subscription`
  - `test_idle_3_only_21`: idle 3이면 21시는 보내고 23시는 안 보냄
  - `test_idle_7_stops`
  - `test_no_duplicate_send`: 같은 시간대에 `run_once` 2번 → send 1번
  - `test_gone_deletes_subscription_and_continues`: 첫 사람 `"gone"`, 둘째 사람은 그래도 전송
  - `test_error_keeps_subscription`
  - `test_payload_has_no_personal_content`: body에 handle·display_name이 없음

- [ ] **Step 2: 실패 확인**
  - Run: `cd backend && uv run pytest tests/test_reminders.py -q`
  - Expected: FAIL

- [ ] **Step 3: 구현**

- [ ] **Step 4: 통과 확인과 스택 확인**
  - Run: `cd backend && uv run pytest -q`
  - 이어서 `docker compose up -d --build --wait && docker compose ps reminder`
  - Expected: 테스트 통과, reminder `running`, 로그에 시작 한 줄

- [ ] **Step 5: 커밋**
  - 메시지: `feat(push): 저녁 기록 알림 reminder 컨테이너`

---

### Task 5: 달력 🔥 배지와 축하 화면(진동, [확인]이면 원래 화면으로)

**Files:**
- Create:
  - `frontend/src/components/StreakBadge.tsx`
  - `frontend/src/pages/StreakPage.tsx`
  - `frontend/src/lib/streak.ts`
  - `frontend/src/lib/streak.test.ts`
  - `frontend/e2e/streak.spec.ts`
- Modify:
  - `frontend/src/api/types.ts`: `Streak` 타입
  - `frontend/src/App.tsx`: `/streak` 라우트
  - `frontend/src/pages/CalendarPage.tsx`: `MyHeader` 아래 `<StreakBadge />` (내 달력만)
  - `frontend/src/pages/UploadPage.tsx`: 마운트 때 `GET /me/streak`의 `today_done`을 기억한다. 마지막 확정 후 다시 조회해서, 전에는 false였는데 지금 true면 `nav("/streak", {replace: true, state: {streak: after}})` 한다. 아니면 지금처럼 그날 상세로 간다.
  - `frontend/src/styles/*`: 애니메이션 CSS

**Interfaces:**
- Consumes: `GET /api/v1/me/streak` (Task 2)
- Produces:
  - `type Streak = {current: number; best: number; today_done: boolean; freeze_used_this_week: boolean; week: ("done"|"frozen"|"missed"|"today"|"future")[]}`
  - `isMilestone(n: number): boolean`: 7·30·100·365면 true
  - `vibratePattern(n: number): number[]`: 보통 `[60, 40, 60, 40, 180]`, 고비 날 `[80, 50, 80, 50, 80, 50, 400]`
  - `headline(n: number): string`: 1이면 `"첫 기록! 내일도 만나요"`, 그 외 `"🔥 {n}일 연속 기록!"`, 고비 날이면 `"🎉 {n}일 달성!"`

**StreakPage 동작:**
- 상태를 다음 순서로 정한다: `location.state.streak` → 없으면 `GET /me/streak`.
- 숫자가 `current-1`에서 `current`로 굴러 올라간다(CSS `transform: translateY`, 약 0.6초). 숫자가 바뀌는 순간에 `navigator.vibrate?.(vibratePattern(n))` 한다.
- 화면 구성:
  - 이번 주 7칸(월~일)
  - 칸 표시: done은 ✔, frozen은 ❄️, today는 ●, future는 ·, missed는 빈 원
  - 고비 날이면 색종이(CSS 조각 20개)
- `matchMedia("(prefers-reduced-motion: reduce)")`면 애니메이션과 진동 없이 최종 숫자만 보여 준다.
- [확인] 버튼(`data-testid="streak-ok"`): `location.key === "default"`면 `nav("/", {replace: true})`, 아니면 `nav(-1)`.
- 테스트용 `data-testid`: `streak-count`(최종 숫자 텍스트), `streak-week`

**StreakBadge 동작:**
- `today_done`이면 `🔥 {current}일째`를 보여 준다.
- 아니면 회색 불꽃과 `오늘 올리면 {current+1}일째`를 보여 준다.
- 누르면 펼쳐져 `최고 기록 {best}일`과 7칸이 보인다.
- `data-testid="streak-badge"`

- [ ] **Step 1: 실패하는 테스트 작성**
  - Vitest `streak.test.ts`
    - `isMilestone`: 7·30·100·365는 true, 8은 false
    - `vibratePattern`: 위 값
    - `headline`: 1·5·30의 결과 문자열
  - E2E `streak.spec.ts`
    - `첫 게시 → 축하 화면 → 확인 → 달력`
      - 새 사용자로 달력(`/`)에서 시작한다.
      - 사진 올리기에서 앨범을 골라 사진 1장을 기록한다.
      - `streak-count` 텍스트가 "1"이고, headline이 "첫 기록! 내일도 만나요"이다.
      - `streak-ok`를 누르면 URL이 `/`이고 `streak-badge`에 "1일째"가 보인다.
    - `같은 날 두 번째 게시는 축하 화면 없이 상세로`: 두 번째 업로드 후 `photo-label`이 보이고 URL에 `/day/`가 있다.
    - `/streak 직접 열기`: `page.goto("/streak")` 후 `streak-count`가 보이고, `streak-ok`를 누르면 `/`로 간다.
    - `여러 장 한 번에 올리기`: 2장 업로드 후 2장 모두 확정하면 축하 화면이 1번 뜨고, 확인하면 `/`로 간다.

- [ ] **Step 2: 실패 확인**
  - Run: `./scripts/frontend.sh npx vitest run src/lib/streak.test.ts`, `./scripts/e2e.sh streak.spec.ts`
  - Expected: FAIL

- [ ] **Step 3: 구현**

- [ ] **Step 4: 통과 확인과 회귀**
  - Run: `./scripts/frontend.sh npm run build && ./scripts/frontend.sh npx vitest run && ./scripts/e2e.sh`
  - Expected: 전부 통과. 기존 flow.spec의 "게시 후 그날 상세로 이동"은 첫 게시라 이제 축하 화면을 거친다. 그 테스트에 `streak-ok`를 누른 뒤 상세로 가는 단계를 반영해 고친다.

- [ ] **Step 5: 커밋**
  - 메시지: `feat(streak): 달력 🔥 배지와 진동 축하 화면`

---

### Task 6: 알림 켜기(서비스 워커·구독·설정), 문서, smoke

**Files:**
- Create: `frontend/src/lib/push.ts`, `scripts/smoke-streak.sh`
- Modify:
  - `frontend/public/sw.js`
    - `push` 이벤트: `event.data.json()`의 title·body로 `showNotification`, icon은 `/icon-192.png`, data.url
    - `notificationclick`: 열린 창이 있으면 focus하고 navigate, 없으면 `clients.openWindow(url)`. url은 같은 출처 경로(`/`로 시작)만 쓰고, 아니면 `/`.
  - `frontend/src/pages/StreakPage.tsx`: [확인] 위에 "매일 저녁 알려 드릴까요?" 버튼. 보이는 조건은 `pushSupported()`이고, 권한이 `default`이고, 서버 키가 있을 때.
  - `frontend/src/pages/ProfileEditPage.tsx`: "저녁 기록 알림" 스위치. 켜면 `enablePush()`와 `PATCH reminders_enabled: true`, 끄면 `PATCH false`와 `disablePush()`. 아이폰 안내 문구는 "아이폰은 홈 화면에 추가한 뒤에 알림을 받을 수 있어요".
  - `docs/03-api.md`, `docs/02-erd.md`, `docs/04-plan.md`(이 작업 행 추가), `SECURITY.md`(푸시 섹션: SSRF 허용 목록, 개인 내용 없음, 키 관리, 남는 위험), `.ai/handoffs/HANDOFF.md`, 데스크톱 작업 기록
- Test: E2E는 권한 팝업 때문에 실제 구독을 시험하지 않는다. `lib/push.ts`는 Vitest로 `urlBase64ToUint8Array`만 시험한다.

**Interfaces:**
- Consumes: `/push/key`, `/me/push-subscriptions` (Task 3), `reminders_enabled` (Task 2)
- Produces:
  - `pushSupported(): boolean`: `serviceWorker`, `PushManager`, `Notification`이 모두 있는지
  - `enablePush(): Promise<"ok" | "denied" | "unsupported" | "disabled">`: 사용자 클릭에서만 호출한다. 권한 요청, `pushManager.subscribe({userVisibleOnly: true, applicationServerKey})`, POST 순서다.
  - `disablePush(): Promise<void>`: unsubscribe 후 DELETE
  - `urlBase64ToUint8Array(s: string): Uint8Array`

- [ ] **Step 1: 실패하는 테스트 작성**
  - Vitest: `urlBase64ToUint8Array("AQID")`가 `[1,2,3]`과 같고, `-`·`_`·패딩 없는 입력도 처리한다.
  - smoke-streak.sh 확인 항목:
    - reminder 컨테이너가 running이다.
    - `GET /api/v1/push/key`가 키가 있으면 200이고 65바이트 base64url이다.
    - sw.js 응답에 `notificationclick`이 들어 있다.
    - 웹 헤더 CSP가 바뀌지 않았다.

- [ ] **Step 2: 실패 확인**

- [ ] **Step 3: 구현과 문서 갱신**

- [ ] **Step 4: 전체 검증**
  - Run:
    - `cd backend && uv run pytest -q`
    - `./scripts/frontend.sh npx vitest run`
    - `./scripts/e2e.sh`
    - `./scripts/smoke-stage10.sh`
    - `./scripts/smoke-streak.sh`
  - Expected: 전부 통과
  - Chrome에서 localhost:8080 실제 구독은 사용자 권한 허용이 필요하다. 그래서 수동 확인 항목으로 HANDOFF에 적는다.

- [ ] **Step 5: 커밋, PR, merge** (자율 진행 규칙)
  - 메시지: `feat(push): 알림 켜기 화면과 서비스 워커 푸시 처리`
