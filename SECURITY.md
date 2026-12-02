# SECURITY.md — 하루한톡! 보안 설계 기록

이 문서는 "어떤 위협을, 무엇으로 막았고, 어떻게 확인했는가"를 기록한다.
단계가 진행될 때마다 추가한다. 확인 방법이 없는 조치는 "검증 안 됨"으로 표시한다.

## 0. 보호 대상

| 자산 | 왜 중요한가 |
|---|---|
| 사용자 사진 | 사생활. 위치정보(EXIF GPS)가 들어 있으면 집 위치 노출 |
| 공개 범위 설정 | 친구 공개 / 나만 보기 사진이 남에게 보이면 신뢰가 무너짐 |
| 계정(비밀번호, 토큰) | 탈취 시 사진·친구 관계 전부 노출 |
| 비밀값(DB·저장소·AI 키, JWT 서명 키) | 유출 시 시스템 전체 장악 또는 요금 폭탄 |

## 1단계: 기반 구성

| # | 위협 | 대응 | 확인 방법 |
|---|---|---|---|
| 1-1 | DB·Redis·저장소에 외부에서 직접 접속 | 외부 포트는 nginx 하나만. 나머지는 내부 Docker 네트워크에만 존재. nginx도 `127.0.0.1`에만 바인딩 | `smoke-stage1.sh` "외부에 열린 포트는 nginx 하나뿐" |
| 1-2 | 앱에 SQL Injection 등 취약점이 생겼을 때 DB 전체 파괴 | **DB 계정 3개로 분리**: 슈퍼유저(초기화 전용) / `haru_owner`(마이그레이션 전용) / `haru_app`(데이터 읽기·쓰기만). 앱은 `haru_app`으로만 접속하므로 테이블 생성·삭제 불가. `public` 스키마 권한 회수 | `smoke-stage1.sh` "앱 계정은 테이블 생성 불가" |
| 1-3 | 백엔드 컨테이너 탈취 시 상위 권한 비밀번호 유출 | 마이그레이션을 별도 1회성 컨테이너(`migrate`)로 분리. 소유자 비밀번호는 그 컨테이너에만 전달 | `smoke-stage1.sh` "백엔드 컨테이너에 소유자/슈퍼유저 비밀번호 없음" |
| 1-4 | 컨테이너 탈출 시 피해 확대 | 백엔드를 root가 아닌 전용 사용자(uid 10001)로 실행 | `smoke-stage1.sh` "root가 아닌 사용자" |
| 1-5 | 비밀값이 GitHub에 커밋됨 | `.env`는 `.gitignore`. 예시 파일(`.env.example`)에는 `change-me` 값만. `init-env.sh`가 무작위 값 생성, 파일 권한 600 | `smoke-stage1.sh` ".env는 git 무시 대상/추적 안 됨" |
| 1-6 | 예시 비밀번호 그대로 운영 배포 | 운영(`APP_ENV=prod`)에서 `change-me`가 들어간 비밀값이면 **서버가 시작을 거부**. JWT 키 32자 미만이면 항상 거부 | `test_config.py` |
| 1-7 | 로그·에러에 비밀값이 찍힘 | 설정의 비밀값은 `SecretStr`(출력 시 `**********`) | `test_secrets_not_exposed_in_repr` |
| 1-8 | 에러 응답으로 내부 정보 노출(스택트레이스, SQL, 내부 IP) | 모든 에러를 `{"error": {code, message, request_id}}` 형식으로 통일. 예상 못 한 예외는 로그에만 기록하고 응답에는 `request_id`만 | `test_unhandled_exception_hides_internal_detail` |
| 1-9 | 입력값 검증 에러가 사용자가 보낸 값을 그대로 되돌려줌(반사형 XSS 재료) | pydantic 기본 응답의 `input` 필드를 제거하고 위치·이유만 반환 | `test_validation_error_does_not_echo_user_input` |
| 1-10 | 브라우저 측 공격(MIME 스니핑, 클릭재킹), 개인 데이터 캐시 | 모든 API 응답에 `nosniff`, `X-Frame-Options: DENY`, `CSP default-src 'none'`, `Cache-Control: no-store`. **500 응답에도** 적용 | `test_security_headers_on_every_response`, 500 테스트 |
| 1-11 | 요청 ID 헤더를 이용한 로그 위조 | 외부에서 온 `X-Request-ID`는 영숫자·하이픈 8~64자일 때만 사용, 아니면 새로 생성 | `test_forged_request_id_is_replaced` |
| 1-12 | 다른 사이트에서 사용자 브라우저로 API 호출(CORS 남용) | 허용 출처를 설정 목록으로 제한. `*`이면 서버가 시작을 거부 | `test_cors_allows_only_configured_origin`, `test_wildcard_cors_rejected` |
| 1-13 | 공격자가 API 문서로 전체 엔드포인트 파악 | 운영에서 `/docs`, `/openapi.json` 비활성화 | `test_api_docs_disabled_in_prod` |
| 1-14 | 거대한 요청으로 서버 자원 고갈 | nginx `client_max_body_size 55m`(사진 5장×10MB + 여유), 본문 수신 30초 제한 | `smoke-stage1.sh` "60MB 요청은 413" |
| 1-15 | 상태 확인 API로 내부 구성 파악 | `/health/ready`는 운영에서 어떤 구성요소가 실패했는지 숨기고 `unavailable`만 반환 | `test_ready_hides_component_detail_in_prod` |
| 1-16 | 의존 서비스 장애를 정상으로 오판 | 상태 확인 실패는 예외 종류와 관계없이 모두 "사용 불가"(fail closed) | `test_real_checks_fail_closed_without_leaking_errors`, Redis 중단 시 503 수동 확인 |
| 1-17 | 클라이언트가 `X-Forwarded-For`를 위조해 IP 기반 제한 우회 | nginx가 클라이언트가 보낸 값을 버리고 자신이 본 주소로 덮어씀. 백엔드는 내부망의 nginx만 접근 가능 | 2단계 rate limit 테스트에서 검증 예정 |
| 1-18 | Redis·저장소 무단 접근 | Redis `requirepass`, 저장소 S3 인증 키 필수 | `smoke-stage1.sh` "비밀번호 없이 접근 불가", "잘못된 키로 접근 불가" |
| 1-19 | 유지보수 중단된 구성요소의 패치되지 않는 취약점 | MinIO 커뮤니티판이 2026년 유지보수 중단·보관 처리 → **SeaweedFS로 교체**. 모든 이미지를 정확한 버전으로 고정 | 의존성 점검은 11단계 |

### 1단계에서 남은 위험

| 위험 | 이유 | 대응 계획 |
|---|---|---|
| 개발 환경은 HTTP(평문) | 로컬 전용(`127.0.0.1`) | 배포 시 TLS 종료 + HSTS 추가 |
| 컨테이너 이미지 취약점 점검 안 함 | 도구 미도입 | 11단계에서 이미지 스캔(예: Trivy) |
| DB·Redis 내부 통신 평문 | 같은 호스트 내부 네트워크 | 여러 서버로 나눠 배포할 때 TLS 적용 |
| 저장소 계정 권한이 넓음(Admin 포함) | 버킷 생성을 앱이 함 | 4단계에서 버킷 생성 후 Read/Write/List만 남기는 방안 검토 |

## AI 공급자 (5단계 예정)

- 선택: Gemini API 무료 등급
- 위험: 무료 등급의 입력·출력은 Google 제품 개선에 쓰이고 사람이 검토할 수 있다. 다른 사용자의 사진을 보내면 제3자 제공 문제가 된다.
- 결정: 무료 등급은 **개발자 본인 사진으로만** 사용. 실제 사용자 사진을 받기 전에 유료 등급·로컬 모델·동의 절차 중 하나로 전환.
- 키는 서버 환경변수에만 둔다. 클라이언트는 AI API를 직접 호출하지 않는다.
