# 인수인계: 하루한톡! (2026-12-02 기준)

> 다음 세션은 이 파일을 **처음부터 끝까지** 읽고 시작한다. 이전 대화 내용은 넘어오지 않는다.
> 상태는 2026-12-02 기준이다. "Next action"의 확인 명령으로 현재 상태를 먼저 다시 확인할 것.

## 0. 프로젝트 한 줄 요약

사진을 올리면 AI가 인식해 달력에 기록하고, 친구(승인제 팔로우)와 좋아요·댓글을 주고받는 사진 일기 앱.
개인 프로젝트이자 **정보보안 포트폴리오**다. 기능만큼 "보안 설계 근거와 검증"이 산출물이다(`SECURITY.md`).

- 저장소: https://github.com/mingyu0208/haru-han-talk
- 요구사항·설계 문서: `docs/00~05` (확정 결정은 전부 `docs/00-requirements.md`에 있음, 다시 묻지 말 것)
- Figma 시안: https://www.figma.com/design/83xjDD7hZZv0zQDvTIUCOW ("web" 팀, 9개 화면)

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
| **1. 기반 구성** | ✅ 구현 완료, **아직 main에 merge 안 됨** | 아래 3절 |
| 2. 인증 | ⬜ 시작 안 함 | |
| 3~11단계 | ⬜ | `docs/04-plan.md` |

### 1단계 브랜치
- 브랜치 `feat/stage1-foundation`, 커밋 `aebee00` (이 인수인계 파일 커밋이 그 위에 추가됨)
- PR은 **아직 만들지 않음** (이 클라우드 환경의 `gh` 토큰이 유효하지 않아 PR 생성 불가 → 사용자가 직접 생성)
- PR 생성 링크: https://github.com/mingyu0208/haru-han-talk/pull/new/feat/stage1-foundation

## 3. 검증 결과 (이번 세션에서 직접 실행한 것)

- `cd backend && uv run pytest` → **17 passed** (2026-12-02)
- `uv run ruff check . && uv run ruff format --check .` → 통과
- `./scripts/smoke-stage1.sh` → **16/16 통과** (깨끗한 볼륨에서 `docker compose down -v` 후 재실행)
- 수동 확인: Redis 중지 시 `/api/v1/health/ready` → 503, 재시작 후 200
- **검증 안 됨**: 사용자 PC(Windows/Mac)에서의 실행. Linux 클라우드 컨테이너에서만 확인함.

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

## 5. 환경 주의사항 (클라우드 세션에서 다시 겪을 것)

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
- `X-Forwarded-For` 위조 방지는 nginx 설정만 있고 테스트 없음 → 2단계 rate limit 테스트에서 검증
- Figma 사진 자리표시자를 실제 이미지로 바꿀지 사용자 결정 대기(Figma AI 크레딧 사용)
- 사용자가 PC 터미널에서 이어가려 함: `claude --teleport` 안내 완료. PC 운영체제 미확인

## 7. Next action (다음 세션이 가장 먼저 할 일)

1. 상태 재확인:

   ```bash
   git fetch origin && git log --oneline -5 origin/main && git branch -r
   ```

   - `origin/main`에 1단계(`feat: 1단계 기반 구성`)가 **없으면**: 사용자에게 위 PR 링크로 PR 생성 → Merge를 요청한다(방법은 이미 알고 있음).
   - **있으면**: `git checkout main && git pull --ff-only && git checkout -b feat/stage2-auth`

2. **2단계 인증 구현** (`docs/04-plan.md` 2단계 행, `docs/03-api.md` 1절, `docs/02-erd.md`의 users·refresh_tokens)
   - 마이그레이션 `0002`: `app.users`, `app.refresh_tokens` (ERD 제약 그대로)
   - argon2id(`argon2-cffi`), JWT 액세스 15분(`PyJWT`), 리프레시 14일: httpOnly·Secure·SameSite=Strict 쿠키, Path `/api/v1/auth`, DB에는 SHA-256 해시만, 재발급마다 교체, **재사용 탐지 시 family 전체 폐기**
   - `/auth/refresh`는 `X-Requested-With` 헤더 필수(CSRF)
   - Redis rate limit: 로그인 아이디+IP 분당 5회·시간당 20회, 가입 IP 시간당 5회 → 429
   - 로그인 실패 응답 통일(`INVALID_CREDENTIALS`), 존재하지 않는 아이디도 해시 비교 시간 맞추기(타이밍 공격)
   - 테스트 먼저(TDD): 계획표의 완료 기준 5개 + X-Forwarded-For 위조로 rate limit 우회 불가
   - `SECURITY.md`에 2단계 표 추가, `smoke` 스크립트에 인증 항목 추가 검토

## 8. Skills Review (이번 세션)

- ✅ 보안 설계: 위협→대응→검증을 SECURITY.md 19항목으로 기록, 대부분 자동 테스트로 확인
- ✅ TDD: 테스트가 실제 결함(500 응답 보안 헤더 누락)을 잡음
- ⚠️ git: 기본 브랜치 직접 커밋 대신 브랜치+PR 사용. 단, PR 생성을 사용자 손에 의존(`gh` 토큰 문제)
- ⚠️ 환경: 프록시 때문에 Docker 빌드 우회 설정이 필요 → 5절에 기록
- ⚠️ 사실 확인: MinIO 중단 정보는 블로그·커뮤니티 출처(공식 공지 직접 확인은 못 함)
