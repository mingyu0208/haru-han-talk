# 인수인계: 하루한톡! (2026-12-22, 기능 축소 완료 시점)

> 다음 세션은 이 파일을 **처음부터 끝까지** 읽고 시작한다. 이전 대화 내용은 넘어오지 않는다.
> 상태는 2026-12-22 기준이다. "Next action"의 확인 명령으로 현재 상태를 먼저 다시 확인할 것.

## 0. 프로젝트 한 줄 요약

하루 한 장 사진으로 달력을 채우고, 친구(승인제 팔로우)와 서로의 달력을 보는 사진 일기 앱.
개인 프로젝트이자 **정보보안 포트폴리오**다. 기능만큼 "보안 설계 근거와 검증"이 산출물이다(`SECURITY.md`).

- 저장소: https://github.com/mingyu0208/haru-han-talk
- 요구사항·설계 문서: `docs/00~05` (확정 결정은 전부 `docs/00-requirements.md`에 있음, 다시 묻지 말 것)
- Figma 시안: https://www.figma.com/design/83xjDD7hZZv0zQDvTIUCOW ("web" 팀, 9개 화면)

## 가장 최신 (2026-12-22, 기능 축소) — 아래 모든 내용보다 이 절이 맞다

- 사용자 결정: **사진 달력, 친구 달력, 내 방** 세 가지만 남긴다. 무엇을 왜 뺐는지는 `docs/00-requirements.md` 4.2절, 보안 쪽은 `SECURITY.md` 마지막 절.
- 브랜치 `feat/simplify`(`feat/complete-redesign` 위에 쌓음). 줄이기 전 전체 버전은 커밋 `a6da137`.
- 메신저·피드·스토리·연속 기록·푸시·AI·소셜 로그인·관리자·카메라·영상 올리기를 다시 넣지 말 것(사용자가 요청하면 예외).
- DB 표는 지우지 않았다. 지우는 것은 백업한 뒤 사용자에게 물어보고 한다.
- 검증: 백엔드 389, Vitest 41, E2E 21, smoke 2·3·4·6·7·8·10 통과. smoke-stage1은 샌드박스가 DB 포트를 열어 1개 실패. 실제 휴대폰과 운영용 이미지 빌드는 확인 못 함.
- 사용자 PC에서 Docker Desktop이 켜지지 않아 공개 서버 갱신이 멈춰 있다.

## 최신 상태 (2026-12-22, 실제 사용자 준비) — 아래 내용과 다르면 이 절이 맞다

- 브랜치 `feat/complete-redesign`. 사용자 요청: 완성 단계까지, 디자인 재개편, 재점검, 실제 사용자가 쓸 수 있게, 화면 공유.
- 디자인 기준은 `docs/05-design.md` 마지막 절. "토큰 갱신이 끊기면 로그아웃" 문제는 해결(10초 허용, `SECURITY.md` 마지막 절).
- 검증(클라우드): 백엔드 587, ruff, Vitest 58, E2E 34, smoke 전부(1단계의 포트 검사만 샌드박스가 DB 포트를 열어 실패), npm audit·pip-audit 0건.
- 확인 못 한 것: 운영용 Docker 이미지 빌드(Docker Hub 제한으로 대체 이미지 사용), 실제 휴대폰, 실제 구글·카카오 로그인, 사용자 PC의 업로드.
- 사용자에게 받을 것: 개인정보 안내의 연락처, 관리자 열람 문구 확인. 신고 기능은 널리 공개하기 전에 필요.
- 방·캐릭터(16단계에 해당)도 이 브랜치에서 완료. 마이그레이션 0017. 해석한 것: "친구 추가" = 수락된 팔로우 한 건(방향 상관없음), "따로 창" = 앱 안의 별도 화면.
- 방은 아이소메트릭(손가락 확대·이동), 앱 전체 라이트·다크 모드. 기준은 `docs/05-design.md`.
- 다음: 사용자 PC에서 `go-live.sh` 재실행 → 휴대폰 확인. 게임처럼의 미션·튜토리얼·효과음(17~19)은 여전히 승인 대기.

## 1. 사용자와 일하는 방식 (중요)

- 사용자: 김민규. 한국어로 답한다. 개발 학습 중(Git PR/Merge 개념을 이번에 처음 배움). 용어는 비유와 함께 짧게 설명.
- 무조건 동의하지 말고 문제점·위험을 먼저 말한다. 확인한 사실과 추정을 구분한다. 성과를 부풀리지 않는다.
- 사용자는 "알아서 진행해" 스타일. 큰 결정만 묻고, 기본값이 분명하면 진행 후 알린다.
- 디자인: **"사이다 느낌"(청량, 기포, 민트~하늘색)**, **흰 테두리 둥근 아이콘 금지**.

## 2. 상태

| 단계 | 상태 | 검증 |
|---|---|---|
| 요구사항·설계 문서(00~04) | ✅ main에 merge됨 (PR #1) | 사용자 검토 |
| 0. Figma 시안 9화면 | ✅ | 화면별 스크린샷 확인. 사진 자리는 그라디언트 자리표시자 |
| 1. 기반 구성 | ✅ main에 merge됨 (PR #2) | 아래 3절 |
| 2. 인증 | ✅ main에 merge됨 (PR #3) | 아래 3절 |
| 3. 카테고리 | ✅ main에 merge됨 (PR #4) | 아래 3절 |
| 4. 업로드 | ✅ main에 merge됨 (PR #5) | 아래 3절 |
| 5. AI 인식 | ✅ main에 merge됨 (PR #6, 실제 Gemini 호출은 키 없어 미확인) | 아래 3절 |
| 6. 확정·달력·상세 | ✅ main에 merge됨 (PR #7) | 아래 3절 |
| 7. 팔로우·차단 + 권한 매트릭스 | ✅ main에 merge됨 (PR #8) | 아래 3절 |
| 8. 좋아요·댓글·알림 | ✅ main에 merge됨 (PR #9) | 아래 3절 |
| 9. 전체 공개 피드 | ✅ main에 merge됨 (PR #10) | 아래 3절 |
| 10. 웹 프론트엔드(PWA) | ✅ main에 merge됨 (PR #11) | 아래 3절 |
| **10-b. 구글·카카오 로그인** (사용자 추가 요청) | ✅ 구현 완료, 실제 왕복은 키 없어 미확인 | 아래 3절 |
| **10-c. 날짜 눌러 보기·올리기, 기록 수정, 날짜 고르기, 오늘** (사용자 요청) | ✅ main에 merge됨 (PR #13) | E2E |
| **10-d. 인스타 같은 프로필**(사진·소개·기록 격자, 비공개 계정 체크) (사용자 요청) | ✅ main에 merge됨 (PR #14) | 아래 3절 |
| **10-e. 피드 같은 날 묶어 옆으로 넘기기 + 탭바 아이폰 유리 디자인 + 모든 탭 오른쪽 위 내 프로필 버튼·프로필 안 로그아웃** (사용자 요청) | ✅ PR #15 | 피드 테스트 묶음·페이지 경계, E2E 11/11 |
| **10-f. 영상 기록 + 앱 카메라(누르면 사진·꾹 누르면 영상)** (사용자 요청) | ✅ PR #16 | 백엔드 전체, 영상 테스트 21, 뮤테이션 5/5, E2E 13/13 |
| 11. 보안 점검·문서 | ✅ PR #17 | 아래 3절, `docs/security-reports/README.md` |
| **12. 연속 기록🔥·축하 화면·저녁 알림(웹 푸시)** (2026-12-03 방향 결정) | ✅ main에 merge됨 (PR #19) | 아래 3절 |
| **13. 월말 모아보기**(스토리처럼 넘겨 보기, 2026-12-04 사용자 A안 선택) | ✅ main에 merge됨 (PR #20) | 아래 3절 |
| **14. 내 방 꾸미기 ① 방**(싸이월드처럼, 픽셀 아트, 2026-12-04 사용자 요청) | ✅ main에 merge됨 (PR #21) | 아래 3절 |
| **15. 피드 스토리**(인스타 스토리처럼 옆으로 넘기기, 기본 전체·[팔로우만] 선택, 2026-12-04 사용자 결정) | ✅ 이번 PR | 아래 3절 |

### 앱 방향 (2026-12-03 사용자 결정, `docs/00-requirements.md` 4.1)
- **쌓인 기록을 돌아보는 일기장**. 기록의 벽은 "귀찮음" → 사진만 찍으면 되게.
- 먼저 연속 기록(듀오링고처럼)·축하 화면(진동, [확인]은 원래 화면으로)·저녁 알림 → 완료.
- 다음 후보: AI 하루 일기 한두 문장 추천(일기 말투, 직접 수정 가능, 하루 한 개) — 사용자가 "AI는 나중에"라고 함. 사진 설명 선택으로, 달력 썸네일·월말 모아보기·1년 전 오늘. 친구 채팅은 2단계.

### 진행 방식 (2026-12-02 사용자 "개발 끝날때까지 너가 계속 진행해")
- 단계마다 `feat/stageN-<이름>` 브랜치 → TDD → smoke → 문서 → push → **PR 생성·merge까지 Claude가** 한다.
- push: git (이 PC에 mingyu0208 로그인 저장됨). PR·merge: GitHub 커넥터(mingyu0208 계정).
- 사용자에게 묻는 것: 사용자만 줄 수 있는 것(API 키, 결제)과 요구사항에 없는 큰 방향만.

## 3. 검증 결과 (직접 실행한 것)

### 15단계 피드 스토리 (2026-12-04)
- 사용자 결정: "모두 공개로 하고 팔로우만 공개는 선택할 수 있도록" → 기본 [전체](전체 공개), [팔로우만](수락된 팔로우 대상, 친구 공개 포함)
- 최근 24시간(`published_at`), 사람 50명·사람당 최근 20개, 안 본 사람 먼저. 본 기록 `story_views`(0014)는 보는 사람 자신용(누가 봤는지 목록 없음)
- 넘김 부분을 `components/StoryPlayer.tsx`로 빼서 모아보기와 같이 씀(모아보기 E2E 그대로 통과)
- 백엔드 526 passed(새 10) + ruff, Vitest 37, E2E 23, smoke 17/17·10/10
- E2E 주의: 테스트 DB에 E2E 공개 사용자가 쌓이면 [전체] 줄이 50명을 넘어 본 사람이 밀려남 → 결정적인 확인은 [팔로우만]으로 함

### 14단계 내 방 꾸미기 ① 방 (2026-12-04)
- 사용자 결정: 싸이월드 미니홈피처럼 꾸미기(방이 제일 재미), 남녀 캐릭터·옷·장식(②), 노래(③), 픽셀 아트, 아이템은 연속 기록으로 모으기. Pinterest 그림은 저작권·약관상 앱에 넣지 않음(참고용만)
- 백엔드 516 passed(새 28: 목록 4, API 24) + ruff, Vitest 35, E2E 21(기존 16 + 모아보기 3 + 방 2), smoke 17/17·10/10
- 그림은 `src/room/sprites.ts`(이 저장소에서 새로 그림). 생성·검사 스크립트 없이 손으로 고칠 때는 줄 수=칸 높이×8, 줄 길이=칸 너비×8(`geometry.test.ts`가 검사)
- 화면 캡처로 꾸미기 화면 모양 확인함. 실제 휴대폰 터치 끌기는 수동 확인 남음

### 13단계 월말 모아보기 (2026-12-04)
- 백엔드 pytest 전체 488 passed(새 16: recap API 8, 본 달 저장 7, 마이그레이션 0012 왕복 1) + ruff 통과
- Vitest 28, E2E 기존 16 + 모아보기 3 통과(카드 E2E는 매달 1~7일에만 실행, 그 외엔 skip)
- smoke-stage10 17/17, smoke-streak 10/10
- **결정**: 새 달 카드를 '본 달'은 localStorage가 아니라 `users.recap_seen_month`에 저장. smoke-stage10이 앱 번들에 `localStorage` 문자열 자체를 금지(토큰 유출 방지 규칙)하므로 검사를 느슨하게 하지 않고 서버 저장으로 바꿈. 기기끼리 공유되는 장점
- 수동 확인 남음: 실제 휴대폰에서 꾹 누르기 멈춤·영상 자동 재생(무음) 느낌

### 12단계 연속 기록·저녁 알림 (2026-12-03)
- 백엔드 pytest 전체 472 passed(새: 계산 8, API 9, 푸시 26, 알림 작업 20) + ruff 통과
- 프론트 단위 20, E2E 기존 13 + 연속 기록 3 통과(**`AI_PROVIDER=disabled ./scripts/e2e.sh`** — `.env`가 gemini라 그대로 돌리면 AI 흐름 때문에 기존 E2E가 기다리다 실패)
- `./scripts/smoke-streak.sh` 10/10 (reminder 컨테이너, SSRF 거부, sw.js 푸시 처리, CSP 유지)
- pywebpush가 우리 키 형식으로 실제 VAPID 서명 헤더를 만드는 것 확인(네트워크 전송 없이 curl 모드)
- **수동 확인 남음**: 브라우저에서 알림 권한 허용 → 21시에 실제 알림 수신. 권한 창은 사람이 눌러야 함
- DB 테스트 실행 시 `.env`를 불러오면 `AI_PROVIDER`·`VAPID_*`도 따라 들어와 테스트 설정을 바꾼다 → `unset AI_PROVIDER GEMINI_MODEL GEMINI_API_KEY VAPID_PRIVATE_KEY VAPID_PUBLIC_KEY VAPID_SUBJECT` 후 실행

### Gemini 실제 호출 (2026-12-03)
- 키는 `.env`가 아니라 **Windows 사용자 환경 변수 `GEMINI_API_KEY`**(11-27 PAL용으로 사용자가 등록)에 있다. compose가 `${GEMINI_API_KEY:-}`로 호스트 값을 넘긴다. 키를 `.env`에 중복 저장하지 않음
- `.env`: `AI_PROVIDER=gemini`, `GEMINI_MODEL=gemini-3.5-flash-lite`(이날 200 응답. `gemini-3.8-flash`·`gemini-3.5-flash` 503, `gemini-flash-latest` 시간 초과, `gemini-2.5-flash` 404)
- 앱 경유 확인: 가입 → 코드로 그린 피자 그림 업로드 → AI `done`, 라벨 '피자', 0.99, 추천 '피자'. 개발 DB에 시험 계정 `aitest_*` 하나 남음

### 11단계 보안 점검 (2026-12-03)
- pip-audit 2.10.1 0건, npm audit 0건, bandit High·Medium 0(Low 2 = ffmpeg subprocess, 수용)
- Trivy 0.77.0(HIGH·CRITICAL): web 80→0, redis 7→0, storage 7→0, backend 55→53(전부 데비안 수정판 없음), db 39→25(gosu의 Go stdlib)
  - 조치: nginx 1.30.8-alpine, 빌드 때 `apt-get upgrade`/`apk upgrade`, 빌드 후 uv 제거, 외부 이미지는 `infra/patched/Dockerfile`(BASE 인자)로 감쌈 → 이미지 이름이 `haru-db:dev` 등으로 바뀜
- ZAP baseline(로그인 전, passive): 실패 0·경고 4 → COEP·CORP 추가 후 경고 3(정보성·의도한 캐시)
- 카메라 셔터가 영상 크기를 알기 전에 켜져 사진이 버려지던 버그 수정(E2E 약 1/7 실패 원인). 9회 반복 통과
- 회귀: 백엔드 pytest **414 passed**, 프론트 단위 16, E2E 13/13, smoke 1~4·6~10 전부 통과(smoke10은 17항목, COEP 제거 변이 잡음)
- SECURITY.md에 프로필(P-1~5)·영상(V-1~5)·11단계 절 추가(이전엔 빠져 있었음)

### 10-d 프로필 (2026-12-03)
- 백엔드 전체 pytest 종료코드 0. 새 `tests/test_profile_api.py`: 비공개 계정 × 관계 7종 × 공개범위 4종 매트릭스, 피드 제외, 좋아요·댓글 404, 프로필 사진 교체 시 예전 파일 삭제·메타데이터 제거·이미지 아닌 파일 거부·시간당 20회.
- 뮤테이션 5종(비공개 규칙 제거, 서브쿼리 별칭 제거, can_view_posts 항상 참, 예전 사진 안 지움, StrictBool 제거) 모두 테스트가 잡음.
- 프론트 단위 16, E2E 11/11(새 `e2e/profile.spec.ts`). `scripts/e2e.sh`는 이제 테스트 파일마다 rate limit 기록을 지움(가입 시간당 5회 한도는 그대로).
- 스크린샷으로 확인: 내 프로필, 프로필 편집, 남이 본 비공개 프로필, 홈 메뉴.
- 남은 것: 친구 목록·피드·알림의 작은 아바타는 아직 글자(그 API들이 사진 URL을 안 줌).

### 10-b 구글·카카오 로그인 (2026-12-03)
- 사용자 요청: "구글,카카오톡,애플로 회원가입" → 애플은 유료 개발자 등록과 https 도메인이 필요해 보류, 무료인 구글·카카오만(사용자 결정)
- 서버가 처리하는 authorization code 방식. 처음 온 사람은 `/signup/social`에서 아이디만 정함. 이메일은 받지 않음
- 마이그레이션 0008: `social_accounts` 테이블, `users.password_hash` NULL 허용
- 백엔드 pytest 전체 통과(소셜 29개 추가, 종료 코드 0), 변이 6종 모두 잡힘. 프론트 단위 16, E2E 10/10
- 가짜 키로 실제 nginx 경유 확인: 시작 → accounts.google.com 302(PKCE·state), 위조 콜백 → `/login?oauth_error=state`
- 키를 받으면: `.env`에 `GOOGLE_CLIENT_ID`/`GOOGLE_CLIENT_SECRET`, `KAKAO_REST_API_KEY`/`KAKAO_CLIENT_SECRET`. redirect URI는 `.env.example` 주석 참고

### 10단계 (2026-12-03)
- 구성: React 19 + react-router 8 + Vite 8 + TypeScript 5.9, Pretendard. PC에 Node가 없어 모두 Docker로 실행: `scripts/frontend.sh <명령>`(node:22 컨테이너), `scripts/e2e.sh`(Playwright 1.65.2, nginx 네트워크 안에서 localhost:8080), `scripts/icons.sh`(아이콘 PNG 생성)
- nginx가 프론트 이미지(`haru-web:dev`, `frontend/Dockerfile`)를 서빙. 보안 헤더는 `infra/nginx/web-headers.conf`
- 단위 테스트 15 passed(API 클라이언트 10, 날짜 5), `tsc` 통과, 백엔드 **301 passed**(사진 `hidden` 필드 추가)
- E2E **5/5 passed**(전체 흐름, 비친구 403, 로그인 문구 동일, 미로그인 차단, AI 추천 확인). AI는 키가 없어 응답을 흉내 냄
- smoke-stage10 **16/16**, smoke 1~4·6~9 통과(리디자인 전 실행)
- 변이 확인: 댓글 innerHTML 출력 → Trusted Types가 막아 E2E 실패, 토큰 localStorage 저장 → E2E·smoke 실패, 클라이언트 변이 4종 → 단위 테스트 실패
- 사용자 요청으로 디자인을 '사진이 주인공' 방향으로 다시 만듦(`docs/05-design.md` 끝 절), 앱 아이콘을 사이다 잔으로 교체. 스크린샷으로 달력·날짜 상세·업로드·로그인 확인
- GitHub 로그인(GCM)이 만료돼 이번 세션에 사용자가 다시 로그인함

### 9단계 (2026-12-02)
- `uv run pytest` (haru_test) → **300 passed** (피드 10, 보안 검토 지적 재현 4)
- 변이 확인 3종 잡힘(친구 공개 포함, 차단 조건 제거, 커서 경계)
- smoke-stage1~4·6~8 + **9(4/4)** 통과
- 커서 처리 공용화: `app/core/cursor.py` (사진 목록·댓글·피드)

### 8단계 (2026-12-02)
- `uv run pytest` (haru_test) → **286 passed** (상호작용 매트릭스 28칸, 좋아요·댓글·알림 18, 존재 탐지 방지 2)
- 변이 확인 7종 잡힘(알림 생성 차단 검사는 직접 호출 테스트 보강 후)
- smoke-stage1~4·6·7·**8(10/10)** 통과
- 자동 보안 검토 지적 2건(차단 API로 계정 존재 확인, handle 조회 rate limit 우회) 수정 → SECURITY 8-7

### 7단계 (2026-12-02)
- `uv run pytest` (haru_test) → **238 passed** (권한 매트릭스 112칸 + 차단 2 + IDOR 10, 팔로우·차단·검색 16)
- 변이 확인 6종 모두 잡힘(요청 대기=친구, 방향 뒤집기, 차단 무시 2곳, 남의 요청 수락, 차단당한 쪽 해제)
- smoke-stage1~4·6·**7(12/12)** 통과

### 6단계 (2026-12-02)
- `uv run pytest` (haru_test) → **183 passed** (사진 생애주기·달력 33개 추가)
- 변이 확인 7종 모두 잡힘(혼합 카테고리는 테스트 보강 후)
- smoke-stage1~4, **6(11/11)** 통과: 실제 저장소에서 삭제 후 서명 URL로도 파일 없음 확인
- 테스트 날짜는 과거(2026-11)로 고정: 미래 날짜는 422로 거부되므로

### 5단계 (2026-12-02)
- `uv run pytest` (haru_test) → **150 passed** (AI 단위 17 + AI API 7 추가)
- 변이 확인: 남의 카테고리 필터·신뢰도 기준·타임아웃 처리·신뢰도 범위·라벨 제어문자 검사 제거 시 각각 실패
- smoke-stage1~4 재빌드 후 모두 통과(개발 DB 0004)
- **미확인**: 실제 Gemini API 호출(키 없음). 요청 형식은 httpx MockTransport로만 검증

### 4단계 (2026-12-02)
- `uv run pytest` (haru_test) → **126 passed** (이미지 처리 단위 20 + 업로드 API 13 추가)
- 변이 확인: SECURITY.md 4단계 절 참고(방어층이 2겹인 곳은 둘 다 제거해야 실패함을 확인)
- smoke-stage1~4: 16 / 11 / 6 / **10** 모두 통과 (실제 SeaweedFS로 서명 URL 200, 무서명·위조·PUT 403, 저장본 EXIF 없음)
- Windows 주의: Git Bash의 curl은 네이티브라 `-F`에 `/tmp` 경로를 못 읽음 → smoke-stage4가 `cygpath -m`으로 변환. 웹셸 패턴 파일은 백신이 읽기를 막음

### 3단계 (2026-12-02)
- `uv run pytest` (haru_test) → **93 passed** (카테고리 22개 추가, 마이그레이션 백필 테스트 포함)
- 변이 확인: 주인 검사·미분류 보호·미분류 이동·50개 제한 제거 시 각각 테스트 실패
- smoke-stage1 16/16, stage2 11/11, **stage3 6/6**
- 마이그레이션 0003에서 `photos`·`photo_categories`도 ERD대로 생성(카테고리 삭제 규칙 검증에 필요). 4단계는 이 테이블을 쓴다.

### 2단계 (2026-12-02, 사용자 Windows 11 PC + Docker Desktop 29.10.1)
- `uv run pytest` (실제 PostgreSQL 연결) → **71 passed** (단위 38 + DB 통합 33)
- 변이 확인: 가족 폐기·분당 제한·토큰 교체·CSRF 검사를 일부러 망가뜨리면 해당 테스트가 실패함
- `./scripts/smoke-stage1.sh` → 16/16, `./scripts/smoke-stage2.sh` → **11/11** (nginx → 실제 Redis/DB 경로, XFF 위조 포함)
- `ruff check`, `ruff format --check` 통과
- DB 통합 테스트 실행법 (**테스트 DB는 `haru_test`**, 개발 DB `haru`를 가리키면 conftest가 실행을 거부함). DB 포트를 잠깐 여는 오버라이드 파일(커밋 금지)로 db만 띄우고 `./scripts/create-test-db.sh`(최초 1회, 볼륨을 지웠으면 다시) 실행 후

  ```bash
  # <임시>/db-port.yml:  services: { db: { ports: ["127.0.0.1:55432:5432"] } }
  docker compose -f docker-compose.yml -f <임시>/db-port.yml up -d --wait db
  set -a; . ./.env; set +a; cd backend
  TEST_DATABASE_URL="postgresql+psycopg://haru_app:${DB_APP_PASSWORD}@127.0.0.1:55432/haru_test" \
  TEST_MIGRATION_DATABASE_URL="postgresql+psycopg://haru_owner:${DB_OWNER_PASSWORD}@127.0.0.1:55432/haru_test" \
  uv run pytest
  ```
  둘 중 하나라도 없으면 DB 테스트는 skip(사유 출력)된다. smoke-stage1 실행 전에는 오버라이드 없이 다시 `up`해야 "포트는 nginx 하나뿐" 검사가 통과한다.

### 1단계

- `cd backend && uv run pytest` → **17 passed** (2026-12-02)
- `uv run ruff check . && uv run ruff format --check .` → 통과
- `./scripts/smoke-stage1.sh` → **16/16 통과** (깨끗한 볼륨에서 `docker compose down -v` 후 재실행)
- 수동 확인: Redis 중지 시 `/api/v1/health/ready` → 503, 재시작 후 200
- 2026-12-02 사용자 Windows PC에서도 smoke-stage1 16/16 확인(5절의 줄바꿈 문제 수정 후)

## 4. 이번 세션의 결정과 이유 (뒤집지 말 것)

| 결정 | 이유 |
|---|---|
| 승인제 단방향 팔로우. "친구" = 내가 수락한 팔로워 | 승인 없는 팔로우면 '친구 공개'가 사실상 전체 공개가 됨 |
| 숨김 버튼 = 공개범위를 '나만 보기'로 전환(원래 값 `visibility_before_hide`에 저장) | 권한 로직을 하나로 유지 |
| 전체 공개 사진도 친구 아니면 보기만(좋아요·댓글 403) | 요구사항 문구 + 스팸 방지 |
| 권한 없는 리소스는 404 | 존재 여부 노출 방지 |
| 아이디 검색은 정확히 일치만 | 회원 목록 스크래핑 방지 |
| AI = **Gemini API 무료 등급**, `AI_PROVIDER`로 교체 가능 | 비용 0. 단, 무료 등급 데이터는 Google 학습·사람 검토 대상 → **개발자 본인 사진으로만 테스트**, 실사용 전 전환 (SECURITY.md 기록) |
| 이미지 저장소 MinIO → **SeaweedFS 4.56** | MinIO 커뮤니티판 2026년 유지보수 중단·archived 보고 |
| DB 계정 3분리: postgres(초기화) / `haru_owner`(마이그레이션) / `haru_app`(DML만) | SQLi 등 발생 시 피해 축소. 스키마는 `app` |
| 마이그레이션은 1회성 `migrate` 컨테이너 | 백엔드 컨테이너에 소유자 비밀번호를 두지 않기 위해 |
| 보안 헤더는 백엔드 미들웨어가 붙이고, 500도 미들웨어 안에서 처리 | 테스트로 "500 응답에 보안 헤더 누락" 결함을 발견해 수정함 |
| nginx는 `/api/`에 헤더를 추가하지 않음 | 헤더 중복 방지 |
| 업로드 한도: 5장, 장당 10MB, nginx 55MB | 요구사항 Q6 |
| 로그인 rate limit 키 = 아이디(소문자)+IP, 그리고 IP 단독(분당 30·시간당 100). 아이디 단독 키는 두지 않음 | 아이디 단독 키는 남이 일부러 실패해 계정을 막는 DoS에 악용됨. IP 단독은 아이디를 바꿔 가며 대입하는 공격 차단(사용자 "추천대로 진행") |
| rate limit은 Redis 장애 시 503(fail closed) | 장애 중 무제한 대입 허용 방지 |
| 리프레시 재사용 탐지 시 그 가족(로그인 1회분)만 폐기, 다른 기기 세션은 유지 | 피해 범위를 탈취된 세션으로 한정 |
| 클라이언트 IP는 `request.client.host`(uvicorn `--proxy-headers`)만 사용 | 앱이 XFF를 직접 파싱하면 위조 여지 |
| 카테고리: 남의 것·없는 것 모두 404, 미분류 변경·삭제 400, 50개 제한, 이름 NFC 정규화 | 존재 여부 숨김, 눈속임 이름 방지 |
| 업로드: 원본 미보관, 새 JPEG 재저장(EXIF 제거), 무작위 키, 비공개 버킷 + nginx 경유 5분 서명 URL, 전부 검증 후 저장 | 개인정보(GPS) 보호, 경로 추측 차단, 고아 파일 방지 |
| 권한 판단은 `app/authz.py` 한 곳(`visible_photos`)에서만. 6단계는 남에게 게시된 전체 공개만 | 7단계에서 한 곳만 넓히면 됨 |
| 사진 삭제 = 소프트 삭제 + 저장소 파일 즉시 삭제 | ERD 삭제 정책(개인정보) |
| AI 결과는 주인에게만 응답 | 확정 전 추천값·내부 상태 노출 방지 |
| 친구 = 주인이 **수락한** 팔로워(방향: follower=viewer, followee=owner). 차단은 양방향으로 서로 404 | 요구사항 Q1-a, 차단 규칙 |
| `/users/search`는 `/users/{handle}`보다 먼저 등록(경로 충돌) | FastAPI 경로 매칭 순서 |
| 상호작용(좋아요·댓글)은 본인·친구만, 볼 수 있지만 친구 아니면 403 FRIENDS_ONLY | 요구사항 Q3-a |
| 차단·해제 API는 항상 204, 남의 handle 조회는 분당 60회 | 계정 존재 탐지 방지(자동 보안 검토) |
| AI는 업로드 응답 후 BackgroundTasks로 분석, 결과는 검증 후 내 카테고리만 저장(`photos.ai_category_ids`, 최대 3) | 업로드가 AI를 기다리지 않음, 남의 데이터 연결 방지 |
| `AI_PROVIDER=gemini`인데 키 없음 → 시작 거부(1단계 결정 유지). 기본값 disabled | 계획표의 "키 없음→disabled"는 기본 설정으로 해석 |
| 테스트 DB 분리(`haru_test`) + 이름 검사 | 테스트가 개발 DB 데이터를 지우던 문제를 3단계에서 발견 |
| `.gitattributes`로 `*.sh`, `*.conf`, Dockerfile은 LF 고정 | Windows git이 CRLF로 바꿔 DB 초기화 스크립트가 컨테이너에서 실행 실패(`/bin/sh^M`)한 것을 발견 |

## 5. 환경 주의사항

### 사용자 Windows PC (2026-12-02 설정 완료)
- 저장소: `C:\Users\user\Documents\repos\haru-han-talk`
- Docker Desktop 설치됨(WSL2 + 가상 머신 플랫폼 활성화, 재부팅 완료). `docker.exe`가 Git Bash PATH에 없음 →
  `export PATH="/c/Users/user/AppData/Local/Programs/DockerDesktop/resources/bin:$PATH"`
- `python3`는 Microsoft Store 별칭이라 `init-env.sh`가 동작하지 않을 수 있음. `.env`는 이미 생성되어 있음(venv의 python으로 같은 로직 실행)

### 클라우드 세션

1. **Docker 데몬이 꺼져 있다.** 시작: `(nohup dockerd > /tmp/dockerd.log 2>&1 &)` 후 `docker ps`로 확인.
2. **docker build가 PyPI에 TLS 오류로 실패한다**(에이전트 프록시). 저장소 파일은 건드리지 말고, 스크래치패드에 아래 오버라이드를 만들어 `COMPOSE_FILE`로 지정한다. Dockerfile은 이미 선택적 `extra_ca` 빌드 시크릿을 지원한다.

   ```yaml
   # <scratchpad>/compose.sandbox.yml  (저장소에 커밋 금지)
   services:
     backend:
       build:
         network: host
         args:
           HTTPS_PROXY: <echo $HTTPS_PROXY 값>
           https_proxy: <같은 값>
         secrets: [extra_ca]
   secrets:
     extra_ca:
       file: /root/.ccr/ca-bundle.crt
   ```

   그 다음: `export COMPOSE_FILE=docker-compose.yml:<scratchpad>/compose.sandbox.yml`
3. `.env`는 git에 없다. 새 환경에서는 `./scripts/init-env.sh`로 생성(무작위 비밀값, 권한 600).
4. `gh` CLI 토큰이 유효하지 않음 → PR 생성·조회 불가. push는 git으로 가능.
5. `uv` 실행 시 `UV_NATIVE_TLS deprecated` 경고는 무시해도 됨(환경 변수 문제, 코드 무관).
6. Figma: 파일 키 `83xjDD7hZZv0zQDvTIUCOW`. 컴포넌트 ID — Button `3:2`, TabBar 세트 `3:104`, DayCell `3:105`, FriendRow `3:111`, NotifRow `3:119`, CommentRow `3:126`, 아이콘 보드 `2:23`. 색 변수 컬렉션 `Cider`.

## 6. 남은 위험 / 후속 작업

- 저장소 S3 계정 권한에 Admin 포함 → 4단계에서 버킷 생성 후 축소 검토
- 컨테이너 이미지 취약점 스캔 없음 → 11단계
- 2단계 남은 위험은 `SECURITY.md` "2단계에서 남은 위험" 표 참고
- Figma 사진 자리표시자를 실제 이미지로 바꿀지 사용자 결정 대기(Figma AI 크레딧 사용)
- 사용자가 PC 터미널에서 이어가려 함: `claude --teleport` 안내 완료. PC 운영체제 미확인

## 7. Next action (다음 세션이 가장 먼저 할 일)

계획표의 11단계가 모두 끝났다. 남은 것은 사용자 몫과 시연 준비다.

1. 상태 재확인: `git fetch origin && git log --oneline -5 origin/main`
2. (친구 메신저 완료. 알려진 문제: 토큰 갱신 요청이 화면 이동으로 끊기면 재사용 감지로 로그아웃될 수 있음(E2E room.spec이 전체 실행에서 가끔 실패), 해결 방식은 사용자 확인 대기) (화면 정리 완료, 다음은 친구 메신저: `docs/superpowers/specs/2026-12-04-nav-messenger-design.md` 2단계, 새 메시지는 3초마다 확인 방식으로 사용자 결정) (회원 관리 완료: 관리자는 `.env`/`.env.live`의 `ADMIN_USER_IDS`에 사용자 회원 고유번호(UUID)를 넣어야 메뉴가 보임(아이디는 탈퇴 뒤 재사용 가능해서 고유번호로, 2026-12-04 보안 검토 반영). 회원에게 관리자 열람을 알리지 않기로 사용자 결정) (공개 시험 시작, `docs/06-go-live.md`: `./scripts/go-live.sh`로 켜고 주소는 재시작 때마다 바뀜) 다음: 게임처럼 만들기 설계(`docs/superpowers/specs/2026-12-04-game-design.md`) 승인 받고 16단계 캐릭터. 사용자 결정: AI는 도입하지 않음(나중에 필요하면), 개발자 전부 열기는 `ROOM_UNLOCK_ALL_HANDLES`. 그 뒤: 내 방 ② 캐릭터(남녀·옷·장식) → ③ 배경음악(무료 음원 내장 vs 유튜브, 사용자에게 물을 것) → 돌아보기 ② N년 전 오늘. AI 하루 일기 추천은 사용자가 원할 때
3. **사용자 요청: 직접 눌러 볼 수 있는 화면 보여 주기** — 이 PC에서 `docker compose up -d --build` → http://localhost:8080. 예시 계정 2~3개와 사진·영상·친구 관계를 넣는 시드 스크립트를 만들어 두고 계정 정보를 알려 줄 것
4. ~~Gemini 실제 호출~~ ✅ 2026-12-03 확인(아래 3절)
5. (사용자 몫) 구글·카카오 키 → `.env` 설정 후 실제 로그인 1회
6. (선택) 남은 위험 중 손댈 수 있는 것: 친구 목록·피드·알림의 작은 아바타(아직 글자), 저장소 고아 파일 정리 작업, 백엔드 기반 이미지 축소(distroless)

## 8. Skills Review (이번 세션)

- ✅ 보안 설계: 위협→대응→검증을 SECURITY.md 19항목으로 기록, 대부분 자동 테스트로 확인
- ✅ TDD: 테스트가 실제 결함(500 응답 보안 헤더 누락)을 잡음
- ⚠️ git: 기본 브랜치 직접 커밋 대신 브랜치+PR 사용. 단, PR 생성을 사용자 손에 의존(`gh` 토큰 문제)
- ⚠️ 환경: 프록시 때문에 Docker 빌드 우회 설정이 필요 → 5절에 기록
- ⚠️ 사실 확인: MinIO 중단 정보는 블로그·커뮤니티 출처(공식 공지 직접 확인은 못 함)
- (2단계) ✅ TDD: DB 테스트를 실제 DB에서 처음 돌렸을 때 바로 통과해서, 변이 테스트로 테스트가 결함을 잡는지 별도 확인
- (2단계) ✅ 이식성: Windows에서 CRLF 문제를 발견해 `.gitattributes`로 근본 수정
