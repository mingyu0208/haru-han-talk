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
| 1-17 | 클라이언트가 `X-Forwarded-For`를 위조해 IP 기반 제한 우회 | nginx가 클라이언트가 보낸 값을 버리고 자신이 본 주소로 덮어씀. 백엔드는 내부망의 nginx만 접근 가능 | 2단계에서 검증: `test_forged_x_forwarded_for_does_not_bypass_limit`(앱), `smoke-stage2.sh` "XFF를 위조해도 429"(nginx 경유 실제 경로) |
| 1-18 | Redis·저장소 무단 접근 | Redis `requirepass`, 저장소 S3 인증 키 필수 | `smoke-stage1.sh` "비밀번호 없이 접근 불가", "잘못된 키로 접근 불가" |
| 1-19 | 유지보수 중단된 구성요소의 패치되지 않는 취약점 | MinIO 커뮤니티판이 2026년 유지보수 중단·보관 처리 → **SeaweedFS로 교체**. 모든 이미지를 정확한 버전으로 고정 | 11단계 점검(11-1~11-4) |

### 1단계에서 남은 위험

| 위험 | 이유 | 대응 계획 |
|---|---|---|
| 개발 환경은 HTTP(평문) | 로컬 전용(`127.0.0.1`) | 배포 시 TLS 종료 + HSTS 추가 |
| ~~컨테이너 이미지 취약점 점검 안 함~~ | — | **11단계에서 해결**: Trivy 스캔 + 기반 이미지 갱신(11-3) |
| DB·Redis 내부 통신 평문 | 같은 호스트 내부 네트워크 | 여러 서버로 나눠 배포할 때 TLS 적용 |
| 저장소 계정 권한이 넓음(Admin 포함) | 버킷 생성을 앱이 함 | 4단계에서 버킷 생성 후 Read/Write/List만 남기는 방안 검토 |

## 2단계: 인증

| # | 위협 | 대응 | 확인 방법 |
|---|---|---|---|
| 2-1 | DB 유출 시 비밀번호 노출 | argon2id 해시만 저장(솔트 자동). DB 제약으로 `$argon2id$`로 시작하지 않는 값은 저장 불가 | `test_no_plaintext_password_in_db`, `smoke-stage2.sh` "argon2id 해시만 저장" |
| 2-2 | 쉬운 비밀번호로 가입 | 10~72자, 흔한 비밀번호 목록(64개) 거부, 아이디 포함 거부. 거부 응답에 입력값을 되돌려주지 않음 | `test_password_policy_rejects`, `test_signup_weak_password_422_with_reason` |
| 2-3 | 로그인 응답 차이로 가입된 아이디 알아내기 | 없는 아이디·틀린 비밀번호 모두 같은 `401 INVALID_CREDENTIALS`. 없는 아이디도 더미 해시로 검증해 응답 시간을 맞춤 | `test_unknown_handle_and_wrong_password_look_identical`, `test_verify_without_user_hash_returns_false_but_still_does_the_work` |
| 2-4 | 비밀번호 무차별 대입 | Redis rate limit: 로그인 아이디+IP 기준 분당 5회·시간당 20회, 가입 IP당 시간당 5회 → 429. 아이디 대소문자를 바꿔도 같은 키 | `test_sixth_login_attempt_in_a_minute_is_429`, `test_login_hourly_limit_20`, `test_login_handle_case_does_not_bypass_limit`, `test_signup_rate_limited_per_ip`, `smoke-stage2.sh` |
| 2-4a | 한 IP가 아이디를 바꿔 가며 흔한 비밀번호 대입(password spraying) | 로그인 IP 단독 기준 분당 30회·시간당 100회 추가. 공유 IP(학교·회사)를 고려해 넉넉히 잡음. 자동 보안 검토 지적으로 추가(2026-12-02) | `test_one_ip_spraying_many_handles_is_limited`, `test_ip_hourly_limit_100` |
| 2-5 | `X-Forwarded-For` 위조로 제한 우회 | 앱은 헤더를 직접 읽지 않고 uvicorn `--proxy-headers`가 채운 주소만 사용. 그 값은 nginx가 덮어쓴 것(1-17) | `test_forged_x_forwarded_for_does_not_bypass_limit`, `smoke-stage2.sh` |
| 2-6 | Redis 장애 시 제한이 꺼진 채 로그인 허용 | Redis 오류면 로그인·가입을 503으로 거부(fail closed) | `test_login_fails_closed_when_redis_down`, `test_rate_limiter_fails_closed_when_redis_down` |
| 2-7 | XSS로 리프레시 토큰 탈취 | 리프레시 토큰은 응답 본문에 없고 `HttpOnly; Secure; SameSite=Strict; Path=/api/v1/auth` 쿠키로만 전달 | `test_login_sets_secure_refresh_cookie`, `smoke-stage2.sh` 쿠키 속성 |
| 2-8 | DB 유출 시 리프레시 토큰으로 세션 탈취 | DB에는 토큰의 SHA-256만 저장 | `test_login_sets_secure_refresh_cookie`, `test_refresh_token_is_random_and_hashed_with_sha256` |
| 2-9 | 탈취된 리프레시 토큰 재사용 | 재발급마다 새 토큰으로 교체하고 옛 토큰 폐기. 폐기된 토큰이 다시 오면 **같은 가족(로그인 1회분) 전체 폐기**. 동시 요청은 행 잠금(`FOR UPDATE`)으로 직렬화. 예외: 교체된 지 10초 안의 재시도는 한 번 더 교체해 준다(아래 "재사용 허용 10초"). 로그아웃은 가족 전체를 폐기 | `test_refresh_rotates_token`, `test_reused_refresh_token_revokes_whole_family`, `test_reuse_detection_does_not_touch_other_sessions`, `test_lost_refresh_response_can_be_retried`, `test_theft_inside_grace_is_still_detected`, `test_logged_out_session_is_not_revived_by_grace`, `smoke-stage2.sh` |
| 2-10 | CSRF로 재발급 요청 | SameSite=Strict + `X-Requested-With` 헤더 필수(다른 사이트의 폼은 이 헤더를 못 붙임) | `test_refresh_requires_x_requested_with`, `smoke-stage2.sh` "없으면 403" |
| 2-11 | JWT 위조(`alg=none`, 다른 키, 다른 용도 토큰) | 알고리즘 HS256 고정, `exp`·`iat`·`sub` 필수, `typ=access` 확인 | `test_alg_none_token_rejected`, `test_token_signed_with_other_key_rejected`, `test_token_with_wrong_type_rejected`, `test_garbage_token_rejected` |
| 2-12 | 만료·탈퇴 후 토큰 사용 | 액세스 15분, 리프레시 14일. 탈퇴(`deleted_at`) 사용자의 토큰은 만료 전이라도 401, 로그인 불가 | `test_expired_access_token_401`, `test_expired_refresh_token_401`, `test_access_token_of_deleted_user_401`, `test_deleted_user_cannot_login` |

테스트가 실제로 결함을 잡는지 확인: 가족 폐기·분당 제한·토큰 교체·CSRF 검사를 각각 일부러 망가뜨렸을 때 해당 테스트가 실패함을 확인했다(2026-12-02, 수동 변이 테스트).

### 2단계에서 남은 위험

| 위험 | 이유 | 대응 계획 |
|---|---|---|
| 로그아웃해도 액세스 토큰은 최대 15분 유효 | 서명만 검사하는 방식(DB 조회 없음)의 한계 | 짧은 수명으로 감수. 필요하면 `jti` 차단 목록 |
| 가입 시 `409 HANDLE_TAKEN`으로 아이디 존재 확인 가능 | 가입 화면에서 아이디 중복을 알려야 함 | 가입 rate limit(IP당 시간당 5회)으로 대량 조회 억제 |
| 여러 IP를 쓰는 분산 대입은 아이디+IP·IP 제한으로 못 막음 | 아이디 단독 제한은 남이 일부러 실패해 계정을 잠그는 공격(DoS)에 악용됨 | 강한 비밀번호 정책으로 완화. 필요 시 아이디 단위 지연·알림 검토 |
| 흔한 비밀번호 목록이 64개로 작음 | 저장소에 큰 목록을 넣지 않음 | 필요 시 유출 비밀번호 목록 확대 |
| 같은 공유 IP 사용자가 많으면 IP 제한(분당 30회)에 함께 걸릴 수 있음 | 사용 규모가 작아 넉넉한 값으로 시작 | 실제 사용 로그를 보고 조정 |
| 실제 브라우저에서 쿠키 동작 미확인 | 프론트엔드가 아직 없음 | 10단계에서 확인 |

## 3단계: 카테고리

| # | 위협 | 대응 | 확인 방법 |
|---|---|---|---|
| 3-1 | 남의 카테고리 id로 수정·삭제(IDOR) | 조회 조건에 항상 `owner_id = 나`. 남의 것과 없는 것을 같은 `404 CATEGORY_NOT_FOUND`로 응답(존재 여부 숨김). 목록에도 내 것만 | `test_others_category_is_invisible_and_404`, `smoke-stage3.sh` |
| 3-2 | 남의 카테고리를 내 사진에 붙이기(IDOR) | `photo_categories`의 복합 FK `(photo_id, owner_id)`·`(category_id, owner_id)` → 사진과 카테고리 주인이 다르면 **DB가 거부**(앱 버그가 있어도) | `test_db_rejects_linking_others_category_to_my_photo` |
| 3-3 | 미분류 삭제로 사진이 카테고리 없이 남음 | 미분류(`is_system`)는 변경·삭제 400. DB 부분 UNIQUE 인덱스로 사용자당 시스템 카테고리 정확히 1개 | `test_system_category_cannot_be_deleted_or_renamed`, `test_db_allows_only_one_system_category_per_user` |
| 3-4 | 카테고리 삭제 중 사진이 어느 카테고리에도 속하지 않게 됨 | 다른 카테고리가 없는 사진을 미분류에 연결하고 삭제하는 것을 한 트랜잭션으로, 대상 행은 `FOR UPDATE` 잠금 | `test_delete_moves_orphan_photos_to_uncategorized` |
| 3-5 | 카테고리 무한 생성으로 자원 고갈 | 사용자당 50개. 사용자 행 잠금으로 동시 요청에도 초과 불가 | `test_max_50_categories` |
| 3-6 | 눈속임 이름(보이지 않는 문자, 한글 분해형으로 같은 이름 중복), 줄바꿈으로 화면·로그 깨뜨리기 | NFC 정규화 후 중복 검사, 제어·서식 문자 거부, DB에도 `[[:cntrl:]]` 금지 CHECK | `test_invalid_names_422`, `test_duplicate_name_409_including_unicode_normalization` |
| 3-7 | 테스트가 개발·운영 DB의 데이터를 지움 | 테스트 전용 DB `haru_test` 분리. DB 이름이 `_test`로 끝나지 않으면 테스트 실행 자체를 거부 | 개발 DB 주소로 실행 시 거부되는 것 확인(2026-12-02) |

테스트가 결함을 잡는지 확인: 주인 검사·미분류 보호·미분류 이동·50개 제한을 각각 일부러 제거하면 해당 테스트가 실패함(2026-12-02).

## 4단계: 사진 업로드

| # | 위협 | 대응 | 확인 방법 |
|---|---|---|---|
| 4-1 | 이미지로 위장한 스크립트(.php를 .jpg로) 업로드 | 파일명·Content-Type 무시. 매직바이트로 JPEG/PNG/WEBP/HEIC만 허용하고, Pillow가 판별한 실제 형식도 일치해야 함. GIF·BMP·TIFF·SVG 거부 | `test_php_renamed_to_jpg_rejected`, `test_formats_outside_allowlist_rejected`, `test_svg_rejected`, `smoke-stage4.sh` |
| 4-2 | 사진 EXIF의 GPS로 집 위치 노출 | 원본은 저장하지 않음. 회전 보정 후 **새 JPEG로 다시 저장**해 EXIF·GPS·ICC 등 메타데이터 전부 제거 | `test_gps_and_all_exif_removed_from_output`, `test_upload_creates_draft_and_strips_gps`, `smoke-stage4.sh` "저장본에 EXIF 없음"(실제 저장소) |
| 4-3 | 압축 폭탄(작은 파일, 거대한 해상도)으로 메모리 고갈 | 헤더만 읽고 픽셀 수 확인(4천만 초과 거부) 후에야 디코딩. Pillow 자체 한도도 같은 값으로(2겹) | `test_decompression_bomb_rejected_before_decoding`, 2겹 모두 제거 시 테스트 실패 확인 |
| 4-4 | 대용량·대량 업로드로 자원 고갈 | 장당 10MB(413), 한 번에 5장(400), 사용자당 시간당 30장(429), nginx 전체 55MB | `test_eleven_mb_413`, `test_six_files_400`, `test_upload_rate_limit_30_photos_per_hour` |
| 4-5 | 파일 경로 조작·추측으로 남의 사진 접근 | 저장 이름은 무작위 128비트(원본 파일명 미사용). 버킷 비공개, 5분짜리 서명 URL로만 접근. nginx는 `/haru-photos/<32자리 16진수>` GET만 열고 저장소 포트는 외부에 없음 | `smoke-stage4.sh` "서명 없이 403", "서명 위조 403", "PUT 403", "버킷 목록 노출 없음" |
| 4-6 | 일부만 저장되거나 DB에 없는 파일이 저장소에 남음 | 전부 검증한 뒤 저장. 저장 중 실패하면 DB 롤백 + 이미 올린 파일 삭제 후 503 | `test_one_bad_file_rejects_whole_batch`, `test_storage_failure_leaves_nothing_behind` |
| 4-7 | 남의 draft 사진 조회 | 4단계에서는 주인만 조회. 남의 것·없는 것 모두 같은 404 | `test_others_draft_photo_is_404` |

테스트가 결함을 잡는지 확인(2026-12-02): EXIF 유지·10MB 제한 제거·조회 주인 검사 제거·실패 시 정리 제거 → 각각 실패. 매직바이트 검사만 제거하거나 픽셀 사전 검사만 제거하면 다른 방어층(형식 허용 목록, Pillow 한도)이 막아 테스트가 통과함 → 두 층 모두 제거 시 실패하는 것을 확인했다.

### 4단계에서 남은 위험

| 위험 | 이유 | 대응 계획 |
|---|---|---|
| 서명 URL은 발급 후 5분간 누구나 사용 가능 | 서명 URL의 성질. 숨김·삭제 직후에도 이미 발급된 URL은 최대 5분 유효 | 짧은 만료로 감수. 6단계 삭제 시 저장소 파일 즉시 삭제로 줄임 |
| 이미지 디코더(libheif, libjpeg 등) 취약점 | 신뢰할 수 없는 파일을 서버가 디코딩함 | 11단계 pip-audit 0건(단, Pillow 같은 패키지 단위 점검이라 휠 안에 든 C 라이브러리 CVE가 모두 연결되지는 않음). 컨테이너는 root가 아닌 사용자로 실행(1-4). 의존성 갱신 시 다시 점검 |
| 디코딩·재인코딩이 요청 처리 중 CPU를 씀 | 별도 작업 큐 없음 | 픽셀·크기·횟수 제한으로 상한을 둠. 사용자가 늘면 작업 큐로 분리 |
| EXIF 시각에는 시간대가 없음 | 카메라 설정 시간을 그대로 사용 | 사용자가 6단계 확정 화면에서 날짜를 고칠 수 있게 함 |
| 저장소 계정 권한에 Admin 포함 | 앱이 첫 업로드 때 버킷을 만듦 | 1단계 남은 위험과 같음. 배포 시 버킷을 미리 만들고 권한 축소 |

## 5단계: AI 인식

> **2026-12-22 기능 축소**: 이 기능은 없앴다. 아래는 있을 때의 기록이고, 적힌 테스트·점검 스크립트도 함께 없앴다.

공급자: Gemini API 무료 등급(선택 근거·제약은 아래 "AI 공급자" 절).

| # | 위협 | 대응 | 확인 방법 |
|---|---|---|---|
| 5-1 | 사진의 위치정보(GPS)가 외부 AI 회사로 전송 | AI에는 EXIF를 지운 저장본(4-2)만 보낸다 | `test_ai_receives_only_exif_stripped_image` |
| 5-2 | AI 응답을 그대로 믿어 이상한 값 저장(형식 깨짐, 범위 밖 신뢰도, 제어문자 라벨, 거대한 응답) | AI 출력은 신뢰하지 않는 입력: 10KB 상한, JSON 객체·라벨 1~50자·제어문자 금지·신뢰도 0~1 검사. 틀리면 `failed` | `test_malformed_output_rejected`, `test_huge_output_rejected`, `test_malformed_reply_marks_failed` |
| 5-3 | AI가 남의 카테고리 id를 추천(프롬프트 조작·환각) → 남의 데이터와 연결 | 내 카테고리 id만 남기고 버림. 최대 3개. 연결 자체도 DB 복합 FK가 거부(3-2) | `test_others_category_ids_removed`, `test_non_uuid_category_ids_dropped_and_capped` |
| 5-4 | AI 장애·지연으로 업로드가 멈춤 | 업로드 응답 후 백그라운드에서 분석. 호출 20초 타임아웃, 모든 오류는 `failed` → 사용자가 직접 입력. AI 호출 중 DB 트랜잭션을 열어 두지 않음 | `test_timeout_marks_failed` |
| 5-5 | 분석이 끝나기 전에 사용자가 확정한 값을 AI 결과가 덮어씀 | 결과 저장 시 행을 잠그고 `draft`·`pending`일 때만 반영 | 코드 검토(확정 기능은 6단계에서 테스트 추가 예정) |
| 5-6 | API 키 유출(로그·URL) | 키는 서버 환경변수(SecretStr)에만. 요청 시 URL이 아닌 `x-goog-api-key` 헤더로 보냄 | `test_gemini_request_shape_and_key_in_header_not_url` |
| 5-7 | 잘못된 AI 설정으로 조용히 오동작 | `gemini`인데 키·모델이 없거나, 미구현 공급자(ollama·claude)면 서버가 시작을 거부. 기본값은 `disabled`(호출 없음) | `test_gemini_requires_key_and_model`, `test_unimplemented_providers_rejected_at_startup`, `test_disabled_by_default_makes_no_call` |

테스트가 결함을 잡는지 확인(2026-12-02): 남의 카테고리 필터·신뢰도 기준·타임아웃 처리·신뢰도 범위 검사·라벨 제어문자 검사를 각각 제거하면 해당 테스트가 실패함.

### 5단계에서 남은 위험

| 위험 | 이유 | 대응 계획 |
|---|---|---|
| ~~실제 Gemini 호출은 검증 안 됨~~ | — | **2026-12-03 확인**: `gemini-3.5-flash-lite`로 앱 업로드 → 백그라운드 분석 → 결과 저장까지 실제 호출 성공(코드로 그린 피자 그림 → 라벨 '피자', 신뢰도 0.99, 추천 카테고리 '피자'). 사람 사진은 보내지 않음 |
| 사진 속 글자·카테고리 이름을 이용한 프롬프트 조작 | AI 모델의 성질 | 결과는 추천일 뿐이고 형식·소유권 검증을 통과해야 저장. 영향은 본인 사진의 추천값에 한정 |
| 백그라운드 작업은 서버가 재시작되면 사라짐(`pending`에 머묾) | 별도 작업 큐 없음 | 사용자는 직접 입력해 확정 가능. 사용자가 늘면 작업 큐 도입 |
| AI 요청 비용·한도 | 무료 등급 한도 | 업로드 rate limit(시간당 30장)이 AI 호출 수의 상한 |
| 무료 등급 모델이 자주 바뀌거나 붐빔 | 2026-11-27에 쓰던 `gemini-3.8-flash`는 12-03에 목록에서 빠짐(503), `gemini-3.5-flash`도 503 | 모델명은 `.env`의 `GEMINI_MODEL`로만 바꿈. 실패하면 AI 상태가 failed가 되고 사용자가 직접 입력해 확정 |

## 6단계: 확정·수정·숨김·삭제·달력

| # | 위협 | 대응 | 확인 방법 |
|---|---|---|---|
| 6-1 | 남의 사진 id로 확정·수정·숨김·삭제(IDOR) | 변경은 모두 `owner_id = 나` 조건으로 행을 잠그고 찾음. 남의 것·없는 것·삭제된 것 모두 같은 404 | `test_confirm_others_photo_404`, `test_patch_others_photo_404_and_unchanged`, `test_hide_others_photo_404`, `test_delete_others_photo_404`, `smoke-stage6.sh` |
| 6-2 | 확정 시 남의 카테고리를 섞어 연결 | 보낸 id가 전부 내 카테고리인지 집합 비교, 하나라도 아니면 400(어느 것인지 알려주지 않음). DB 복합 FK가 2차 방어(3-2) | `test_confirm_with_others_category_rejected`, `test_confirm_with_mix_of_mine_and_others_category_rejected` |
| 6-3 | 숨긴 사진·친구 공개·나만 보기 사진이 남에게 보임 | 볼 수 있는지 판단을 `app/authz.py` 한 곳에 모음. 6단계 기준: 남에게는 게시된 전체 공개만. 달력·날짜 상세·사진 조회가 모두 같은 조건 사용 | `test_others_calendar_shows_only_public`, `test_day_detail_for_other_hides_non_public`, `smoke-stage6.sh` "숨기면 안 보임" |
| 6-4 | 숨김 해제 시 공개범위가 엉뚱하게 바뀜(예: 두 번 숨겨 원래 값을 잃음) | 이미 나만 보기면 숨김이 원래 값을 덮어쓰지 않음. 해제 시 저장한 값으로 복원 | `test_hide_then_unhide_restores_original_visibility` |
| 6-5 | 삭제한 사진 파일이 저장소에 남음(개인정보) | DB는 소프트 삭제, 저장소 원본·썸네일은 즉시 삭제. 이미 발급된 서명 URL도 파일이 없어 실패 | `test_delete_soft_deletes_and_removes_files`, `smoke-stage6.sh` "삭제 후 같은 서명 URL로도 파일 없음" |
| 6-6 | 확정 전(draft) 사진이 달력에 노출 | 달력·날짜 상세는 `status = published`만 | `test_draft_not_on_calendar`, `smoke-stage6.sh` |
| 6-7 | 늦게 끝난 AI 분석이 사용자가 확정한 값을 덮어씀 | AI 결과 저장 시 행 잠금 후 draft·pending일 때만 반영(5-5) | `test_ai_result_does_not_overwrite_confirmed_photo` |
| 6-8 | 입력값으로 화면·로그 깨뜨리기 | 라벨 1~50자·제어문자 금지, 메모 500자·줄바꿈 외 제어문자 금지, 날짜 1900~오늘(KST), 공개범위 3값만, month 형식 검사 | `test_confirm_validation_422`, `test_calendar_bad_month_422` |
| 6-9 | 날짜 경계 오류(KST 자정 전후) | 업로드일은 KST 기준. EXIF 23:59는 그날 | `test_kst_day_boundary`, `test_exif_2359_stays_on_that_day` |

테스트가 결함을 잡는지 확인(2026-12-02): 남에게 친구 공개 노출·달력에 draft 포함·숨김 원래값 미저장·두 번 숨김 덮어쓰기·주인 검사 제거·삭제 시 파일 유지 → 각각 실패. "남의 카테고리 섞기"는 처음에 테스트가 못 잡아(남의 것만 보내는 경우만 있었음) 혼합 테스트를 추가한 뒤 잡히는 것을 확인.

### 6단계에서 남은 위험

| 위험 | 이유 | 대응 계획 |
|---|---|---|
| 친구 공개 사진은 아직 친구에게도 안 보임 | 팔로우가 7단계 | 7단계에서 `authz.py`에 친구·차단 규칙 추가 + 권한 매트릭스 전수 테스트 |
| 저장소 파일 삭제 실패 시 파일이 남을 수 있음 | DB 삭제 후 저장소 삭제(로그만 남김) | 11단계 검토 결과 **미구현으로 남김**: 실패는 로그로 남고, 키가 무작위라 남은 파일을 추측해 받을 수 없음. 배포 단계에서 주기적 정리 작업(DB에 없는 키 삭제) 추가 |

## 7단계: 팔로우·차단 + 권한 매트릭스

| # | 위협 | 대응 | 확인 방법 |
|---|---|---|---|
| 7-1 | 친구 공개·나만 보기·숨긴 사진이 권한 없는 사람에게 노출 | 볼 수 있는지 판단은 `app/authz.py`의 `visible_photos` 한 곳. 사진 조회·달력·날짜 상세·사진 목록이 모두 같은 조건 사용 | **권한 매트릭스 전수 테스트**: 관계 7종(본인·친구·모르는 사람·요청 대기·역방향 팔로우·차단함·차단당함) × 공개범위 4종(전체·친구·나만·숨김) × 보기 동작 4종 = 112칸 (`test_matrix`), `smoke-stage7.sh` |
| 7-2 | 요청만 보내고(수락 전) 친구 공개 사진 열람 | 친구 = `status = accepted`인 경우만 | `test_matrix[pending-*]`, `smoke-stage7.sh` "pending에서도 404" |
| 7-3 | 상대가 나를 팔로우하는 것을 이용해 상대의 친구 공개 사진 열람 | 방향 고정: viewer가 owner의 팔로워(follower=viewer, followee=owner)여야 함 | `test_matrix[reverse-*]` |
| 7-4 | 차단 후에도 사진·프로필·검색·팔로우로 접근 | 차단은 어느 방향이든 서로 없는 사용자처럼 404. 차단 시 양방향 팔로우·요청 삭제(한 트랜잭션). 해제는 차단한 사람만 | `test_blocked_users_cannot_see_each_other_at_all`, `test_block_removes_both_directions_and_prevents_follow`, `test_blocked_user_cannot_unblock_themselves`, `smoke-stage7.sh` |
| 7-5 | 남에게 온 팔로우 요청을 수락(IDOR) | 수락·거절은 `followee = 나`이고 대기 중인 요청만, 아니면 404 | `test_only_recipient_can_accept`, `smoke-stage7.sh` |
| 7-6 | 친구라도 남의 사진을 수정·숨김·삭제·확정(IDOR) | 변경은 주인 조건으로만(6-1). 친구·모르는 사람 모두 404, 원본 그대로 | `test_idor_on_others_photo_is_404` (관계 2종 × 동작 5종) |
| 7-7 | 아이디 검색으로 회원 목록 수집 | 정확히 일치만(부분·와일드카드 없음), 사용자당 분당 30회 | `test_search_exact_match_only`, `test_search_rate_limit` |
| 7-8 | 팔로우 요청 남발(스팸 알림) | 사용자당 시간당 30회, 같은 요청은 멱등(행 하나) | `test_follow_rate_limit`, `test_follow_is_idempotent` |
| 7-9 | 잘못된 관계 데이터(자기 자신 팔로우·중복·수락 시각 불일치) | DB CHECK·UNIQUE: 자기 자신 금지, (팔로워, 대상) 유일, `accepted ⇔ accepted_at 있음` | `test_cannot_follow_self`, `test_cannot_block_self`, 마이그레이션 0005 |

테스트가 결함을 잡는지 확인(2026-12-02): 요청 대기를 친구로 취급·팔로우 방향 뒤집기·사진 조회에서 차단 무시·프로필에서 차단 무시·남의 요청 수락 허용·차단당한 쪽 해제 허용 → 각각 실패.

### 7단계에서 남은 위험

| 위험 | 이유 | 대응 계획 |
|---|---|---|
| 팔로우·차단 목록은 최대 500명까지만 반환 | 커서 페이지네이션 미구현(사진 목록 탭만 커서) | 사용자가 늘면 커서 추가 |
| 프로필 응답으로 팔로워 수가 노출 | 요구사항상 프로필에 표시 | 차단 관계에는 프로필 자체가 404 |
| 차단해도 이미 발급된 서명 URL은 최대 5분 유효 | 서명 URL 성질(4단계 남은 위험과 같음) | 짧은 만료로 감수 |

## 8단계: 좋아요·댓글·알림

| # | 위협 | 대응 | 확인 방법 |
|---|---|---|---|
| 8-1 | 친구가 아닌 사람이 공개 사진에 좋아요·댓글(스팸) | `can_interact`: 볼 수 있는 사진 중 본인·친구만. 볼 수 있지만 친구가 아니면 403 FRIENDS_ONLY, 볼 수 없으면 404 | **상호작용 매트릭스 28칸**(관계 7 × 공개범위 4, 좋아요·댓글 쓰기·읽기) `test_interaction_matrix`, `smoke-stage8.sh` |
| 8-2 | 저장형 XSS(`<script>` 댓글) | 원문 그대로 저장·JSON 문자열로만 반환. API 응답은 `application/json` + `nosniff` + `CSP default-src 'none'`이라 브라우저가 HTML로 해석하지 않음. 화면 출력 시 이스케이프는 10단계 E2E로 확인 | `test_script_comment_stored_and_returned_as_text`, `smoke-stage8.sh` |
| 8-3 | 남의 댓글 삭제(IDOR) | 작성자·사진 주인만. 그 밖은 존재 여부도 숨기고 404. 삭제된 댓글의 원문은 응답에서 뺌 | `test_author_and_photo_owner_can_delete_comment` |
| 8-4 | 차단한 사람에게서 알림·댓글이 계속 보임 | 알림 생성 시 차단 관계면 만들지 않음(2차 방어), 목록·개수에서도 차단 관계 제외, 댓글 목록에서 차단 관계 작성자 제외 | `test_blocked_user_notifications_hidden_and_not_created`, `test_notify_skips_blocked_pair_at_creation`, `smoke-stage8.sh` |
| 8-5 | 남의 알림 읽음 처리(IDOR) | `recipient = 나` 조건으로만 갱신, 섞인 남의 id는 무시 | `test_read_marks_only_my_notifications` |
| 8-6 | 좋아요 반복·댓글 도배 | 좋아요 PK(user, photo) + `ON CONFLICT DO NOTHING`(알림도 처음 한 번), 댓글 사용자당 분당 10회, 1~300자 | `test_like_is_idempotent_and_unlike`, `test_comment_rate_limit_10_per_minute`, `test_comment_validation_422` |
| 8-7 | 계정 존재 탐지(자동 보안 검토 지적) | 차단·해제는 대상이 없거나 나를 차단했어도 항상 204. 남의 handle을 푸는 모든 경로에 사용자당 분당 60회 제한(검색은 30회 별도) | `test_block_and_unblock_do_not_reveal_existence`, `test_handle_lookups_are_rate_limited` |

테스트가 결함을 잡는지 확인(2026-12-02): 친구 아니어도 상호작용 허용·누구나 댓글 삭제·차단한 사람 알림 목록 표시·남의 알림 읽음 처리·삭제 댓글 원문 노출·좋아요 알림 중복 → 각각 실패. "알림 생성 시 차단 검사"는 API가 앞에서 막아 처음엔 잡히지 않아, 함수를 직접 부르는 테스트를 추가한 뒤 잡히는 것을 확인.

### 8단계에서 남은 위험

| 위험 | 이유 | 대응 계획 |
|---|---|---|
| 화면에서의 이스케이프는 아직 미검증 | 프론트엔드가 10단계 | 10단계 Playwright E2E에 `<script>` 댓글이 글자로 보이는지 포함 |
| 언팔로우·차단 전에 남긴 좋아요·댓글은 그대로 남음 | 기록 보존 | 차단 관계 댓글은 목록에서 숨김. 필요하면 차단 시 정리 검토 |
| 분당 60회 handle 조회 제한은 하루 수만 건 탐지를 완전히 막지는 못함 | 정상 사용과 균형 | 이상 패턴 모니터링은 배포 후 검토 |

## 9단계: 전체 공개 피드

> **2026-12-22 기능 축소**: 이 기능은 없앴다. 아래는 있을 때의 기록이고, 적힌 테스트·점검 스크립트도 함께 없앴다.

| # | 위협 | 대응 | 확인 방법 |
|---|---|---|---|
| 9-1 | 피드로 친구 공개·나만 보기·숨김·draft·삭제 사진 노출 | 피드 조건은 `visible_photos` + `visibility = public` + `status = published`. 친구여도 친구 공개는 피드에 넣지 않음 | `test_only_public_published_photos`, `smoke-stage9.sh` |
| 9-2 | 차단한(당한) 사람의 사진이 피드에 노출 | `visible_photos`의 차단 조건(양방향) 재사용 | `test_blocked_relation_excluded[owner/viewer]`, `smoke-stage9.sh` |
| 9-3 | 페이지 경계에서 중복·누락, 조작된 커서로 오류 유발 | (created_at, id) 튜플 비교로 엄격히 다음 페이지, 커서는 공용 모듈에서 검증 후 400 | `test_cursor_pagination_covers_all_without_duplicates`, `test_bad_cursor_400` |
| 9-4 | 맞차단으로 상대 계정 존재 확인(자동 보안 검토 지적) | 이미 나를 차단한 사람·없는 사람은 차단 기록을 만들지 않음(내 목록에 안 나타남). 탈퇴한 사용자는 차단 목록에서 제외 | `test_counter_block_by_blocked_user_reveals_nothing`, `test_deleted_users_not_in_block_list` |
| 9-5 | 좋아요/취소 반복으로 알림 폭탄(자동 보안 검토 지적) | 좋아요 알림은 (사람, 사진)당 한 번, 좋아요·취소 사용자당 분당 30회 | `test_like_toggle_does_not_spam_notifications`, `test_like_rate_limit` |

테스트가 결함을 잡는지 확인(2026-12-02): 친구 공개를 피드에 포함·차단 조건 제거·커서 경계 `<=` → 각각 실패.

## 10단계: 프론트엔드(PWA)

| # | 위협 | 대응 | 확인 방법 |
|---|---|---|---|
| 10-1 | XSS로 토큰 탈취 | access 토큰은 메모리에만(localStorage·sessionStorage 사용 안 함). refresh 토큰은 httpOnly·Secure 쿠키(경로 `/api/v1/auth`)라 스크립트가 읽지 못함 | E2E: 새로고침 후에도 로그인 유지 + 두 저장소 비어 있음 + `document.cookie`에 refresh 없음. `smoke-stage10.sh`: JS 번들에 저장소 사용 없음 |
| 10-2 | 댓글·라벨·메모에 넣은 스크립트 실행 | 모두 React 텍스트로만 출력(innerHTML 계열 미사용). CSP `script-src 'self'`(인라인 스크립트 없음) + `require-trusted-types-for 'script'` | E2E: `<script>`·`<img onerror>` 댓글이 글자 그대로 보임, CSP·Trusted Types 위반 콘솔 메시지가 나오면 실패 |
| 10-3 | refresh 엔드포인트 CSRF | refresh는 `X-Requested-With` 헤더 필수(서버 검사, 2단계) + SameSite 쿠키. 화면은 같은 출처에서만 호출 | `client.test.ts` (헤더 누락 시 실패) |
| 10-4 | 401 폭주·무한 재시도 | refresh는 한 번에 하나만(single-flight, 탭끼리는 Web Locks), 요청당 재시도 1회. 서버가 401로 거절할 때만 로그아웃하고 연결 끊김·5xx·429는 "연결이 안 돼요" 화면에서 다시 시도 | `client.test.ts`, E2E `settings.spec.ts` |
| 10-5 | 서비스 워커가 남의 사진·API 응답을 캐시해 로그아웃 뒤에도 남김 | SW는 `/api/`·`/haru-photos/`를 건너뜀. 캐시는 앱 껍데기(`/assets/`, 첫 화면)만 | `public/sw.js` 코드 검토 |
| 10-6 | 클릭재킹·정보 노출 | `X-Frame-Options DENY`, `Referrer-Policy no-referrer`, nosniff, COOP, Permissions-Policy. 소스맵 배포 안 함, 이미지 `data:` URI 금지 | `smoke-stage10.sh` (16개 항목) |
| 10-7 | 화면만 막고 서버는 허용 | 친구 아님·나만 보기 등은 화면에서 안내만 하고 판단은 서버가 함 | E2E: 친구 아닌 사람이 API로 직접 좋아요 → 403 |

테스트가 결함을 잡는지 확인(2026-12-03): 댓글을 `dangerouslySetInnerHTML`로 출력 → Trusted Types가 막아 E2E 실패. 토큰을 localStorage에 저장 → E2E와 smoke 모두 실패. single-flight 제거·무한 재시도·CSRF 헤더 제거·refresh 실패 후 토큰 유지 → 단위 테스트 각각 실패.

### 10단계에서 남은 위험

| 위험 | 이유 | 대응 계획 |
|---|---|---|
| AI 인식 E2E는 AI 응답을 흉내 낸 것 | Gemini 키가 아직 없음 | 키를 받으면 실제 호출로 한 번 확인 |
| 서비스 워커 캐시 정책은 자동 테스트가 없음 | 프로덕션 빌드에서만 등록됨 | 배포 단계에서 오프라인·로그아웃 시나리오 수동 확인 |
| 탭을 새로 열 때마다 refresh 호출 | 토큰을 저장소에 두지 않은 대가 | refresh 회전·재사용 탐지(2단계)로 충분하다고 판단 |

## 소셜 로그인 (구글·카카오, 2026-12-03)

> **2026-12-22 기능 축소**: 이 기능은 없앴다. 아래는 있을 때의 기록이고, 적힌 테스트·점검 스크립트도 함께 없앴다.

| # | 위협 | 대응 | 확인 방법 |
|---|---|---|---|
| S-1 | 로그인 CSRF(공격자 계정으로 피해자를 로그인시킴) | 무작위 state를 Redis와 브라우저 쿠키(HttpOnly, Lax) 둘 다에 두고 콜백에서 일치 확인, 한 번만 사용, 시작한 제공자와 같은지 확인 | `test_callback_requires_matching_state_cookie`, `test_state_is_single_use`, `test_state_bound_to_provider` |
| S-2 | 가로챈 인가 코드 재사용 | 구글은 PKCE(S256). 코드 교환은 서버에서 비밀값과 함께 | `test_pkce_verifier_passed_to_exchange`, `test_google_exchange_sends_secret_and_verifier` |
| S-3 | 같은 이메일로 남의 계정에 들어가기 | 이메일을 받지 않음. (제공자, 고유 번호)로만 찾고 기존 계정과 자동으로 합치지 않음 | `test_same_subject_other_provider_is_different_account` |
| S-4 | 오픈 리다이렉트 | 돌아갈 주소를 입력으로 받지 않음(`/`, `/signup/social`, `/login?oauth_error=` 고정) | `test_redirects_never_use_input` |
| S-5 | 오류 문구로 화면 조작 | 화면은 정해진 코드만 문구로 바꾸고 모르는 값은 일반 문구 | E2E `social.spec.ts` |
| S-6 | 가입 표 탈취·재사용 | 제공자 정보는 Redis에만, 브라우저엔 무작위 표(HttpOnly, Strict, 15분). 가입 성공 시 폐기. 가입 POST는 CSRF 헤더 필수 | `test_new_user_signup_flow_creates_passwordless_account`, `test_social_signup_requires_csrf_header_and_ticket` |
| S-7 | 비밀번호 없는 계정에 비밀번호 로그인 | `password_hash`가 NULL이면 같은 비용의 가짜 비교 후 실패(같은 오류 문구) | `test_passwordless_account_cannot_password_login` |
| S-8 | 제공자 응답 조작·이상값 | 고유 번호 형식 검사(구글 문자열, 카카오 양의 정수), 이름은 제어문자 제거·20자, 네트워크 오류는 일반 실패로 | `test_oauth_units.py` |
| S-9 | 키 설정 실수 | ID와 비밀값은 함께 있어야 시작. 카카오는 Client Secret 필수. 운영에서 소셜 로그인을 켜면 PUBLIC_BASE_URL은 https | `test_settings_require_pairs_and_https_in_prod`, `test_prod_with_social_login_requires_https_base_url` |

테스트가 결함을 잡는지 확인(2026-12-03): 쿠키 state 검사 제거·state 재사용 허용·제공자 바인딩 제거·탈퇴 사용자 로그인 허용·CSRF 헤더 제거·가입 표 재사용 허용 → 각각 실패. 처음엔 '표 재사용'이 잡히지 않아(응답이 쿠키를 지워서 우연히 통과) 같은 표를 다시 보내는 검사를 추가했다.

### 남은 위험

| 위험 | 이유 | 대응 계획 |
|---|---|---|
| 실제 구글·카카오 왕복은 미확인 | 키가 아직 없음 | 키를 받으면 직접 로그인 1회 확인 |
| 카카오는 PKCE를 쓰지 않음 | 지원 여부를 확인하지 못함 | state + Client Secret으로 방어. 지원이 확인되면 추가 |
| 애플 로그인 없음 | 유료 개발자 등록 + https 도메인 필요 | 배포 단계에서 검토 |

## 프로필·비공개 계정 (10-d, 2026-12-03)

| # | 위협 | 대응 | 확인 방법 |
|---|---|---|---|
| P-1 | 비공개 계정의 전체 공개 사진이 모르는 사람·피드에 노출 | 권한 판단은 계속 `authz.py` 한 곳: 주인이 비공개면 '전체 공개'도 친구에게만(`owner_is_private`) | `test_private_account_matrix`(관계 7종 × 공개범위 4종), `test_private_account_hidden_from_public_feed_but_not_friends`, `test_profile_shows_header_but_not_posts_for_private` |
| P-2 | 비공개 계정 사진에 모르는 사람이 좋아요·댓글 | 볼 수 없는 사진이므로 404(존재 숨김) | `test_stranger_cannot_like_or_comment_private_accounts_public_photo` |
| P-4 | 잠긴 아이템·없는 모양을 요청으로 직접 저장, 색 자리에 임의 값(CSS·주소) 넣기 | 서버가 목록에 있는 id만 받고 열림 여부를 다시 검사(422). 색도 id로만 저장 | `test_invalid_character_rejected`, `test_invalid_layout_rejected` |
| P-3 | 게시물 수로 비공개 사진 개수 추정 | 보는 사람이 볼 수 있는 것만 셈 | `test_profile_post_count_follows_visibility` |
| P-4 | 남의 프로필·아이디 변경, 엉뚱한 값 저장 | `PATCH /users/me`는 본인만, 아이디는 바꿀 수 없음, 보낸 필드만 바꿈, `is_private`는 엄격한 bool | `test_cannot_change_handle_or_others_profile`, `test_patch_me_only_changes_sent_fields`, `test_patch_me_rejects_bad_values` |
| P-5 | 프로필 사진으로 위치정보 노출·악성 파일 업로드 | 사진과 같은 처리(매직바이트·재인코딩·메타데이터 제거), 교체·삭제 시 예전 파일 삭제, 시간당 20회 | `test_avatar_is_reencoded_without_metadata`, `test_avatar_rejects_non_images`, `test_avatar_upload_replace_delete`, `test_avatar_rate_limited`, `test_avatar_requires_login` |

테스트가 결함을 잡는지 확인(2026-12-03): 비공개 규칙 제거·서브쿼리 별칭 제거·`can_view_posts` 항상 참·예전 사진 안 지움·StrictBool 제거 → 각각 실패.

## 영상 기록 (10-f, 2026-12-03)

> **2026-12-22 기능 축소**: 이 기능은 없앴다. 아래는 있을 때의 기록이고, 적힌 테스트·점검 스크립트도 함께 없앴다.

| # | 위협 | 대응 | 확인 방법 |
|---|---|---|---|
| V-1 | 영상 속 위치(GPS)·기기 정보 노출 | 받은 파일을 저장하지 않고 항상 MP4(H.264/AAC)로 새로 인코딩, 메타데이터 제거(`-map_metadata -1`). 첫 화면(포스터)은 사진과 같은 처리 | `test_source_clip_really_has_metadata`(시험 파일에 메타데이터가 있음을 먼저 확인), `test_phone_video_becomes_clean_upright_mp4` |
| V-2 | 영상 아닌 파일·디코더 공격 | 매직바이트로 MP4/MOV·WebM만, ffmpeg에 입력 형식(`-f`)과 `-protocol_whitelist file` 지정(파일 안 외부 URL 참조 차단). ffmpeg는 별도 프로세스(셸 없음)로 150초 제한, 리눅스에서는 CPU 180초·메모리 2GB 제한 | `test_non_videos_rejected`, `test_ffmpeg_timeout_is_rejected`, `test_chrome_webm_accepted` |
| V-3 | 큰 파일·긴 영상으로 자원 고갈 | 100MB(nginx 105MB는 이 경로만), 60초. 길이는 파일에 적힌 값을 믿지 않고 60.5초까지만 변환한 결과로 판정. 시간당 10개 | `test_size_limit`, `test_too_long_rejected_and_nothing_stored`, `test_video_rate_limit` |
| V-4 | 실패 시 고아 파일, 삭제 후 파일 잔존 | 저장 실패 시 이미 올린 조각 삭제, 기록 삭제 시 영상 파일도 삭제 | `test_storage_failure_leaves_no_orphans`, `test_delete_removes_video_file` |
| V-5 | 영상만 권한 규칙을 우회 | 영상도 사진과 같은 `photos` 행·같은 권한 함수 | `test_video_follows_visibility`, `test_video_in_feed_group`, `test_video_requires_login` |

### 영상에서 남은 위험

| 위험 | 이유 | 대응 계획 |
|---|---|---|
| ffmpeg 자체 취약점은 자동 점검 도구가 못 봄 | `imageio-ffmpeg` 안의 정적 빌드(11단계 기준 n9.0.2)라 Trivy·pip-audit이 ffmpeg CVE를 연결하지 못함 | 별도 프로세스·자원 제한·형식 제한으로 피해 축소. 패키지 갱신 때 ffmpeg 버전 확인 |
| Windows에서는 CPU·메모리 제한(rlimit)이 없음 | rlimit은 리눅스 전용 | 실제 실행은 리눅스 컨테이너. Windows 직접 실행은 개발용 |
| 변환이 요청 처리 중 CPU를 오래 씀 | 작업 큐 없음 | 시간당 10개·60초 제한. 사용자가 늘면 작업 큐로 분리 |

## 11단계: 보안 점검 (2026-12-03)

도구 원본 출력과 다시 실행하는 법: [`docs/security-reports/`](docs/security-reports/README.md)

| # | 점검 | 결과 | 조치 |
|---|---|---|---|
| 11-1 | 백엔드 의존성(pip-audit 2.10.1, 운영 의존성 136개) | 0건 | — |
| 11-2 | 프론트 의존성(npm audit) | 0건 | — |
| 11-3 | 컨테이너 이미지(Trivy 0.77.0, HIGH·CRITICAL) | 조치 전 web 80·backend 55·db 39·redis 7·storage 7 | nginx 1.27.5→1.30.8, 빌드 때 OS 보안 업데이트(`apt-get upgrade`·`apk upgrade`), 빌드 도구 uv 제거, 외부 이미지는 `infra/patched`로 업데이트만 덧입힘 → **web 0·redis 0·storage 0·backend 53·db 25** |
| 11-4 | 정적 분석(bandit 1.9.4, 3,125줄) | High 0·Medium 0·Low 2 | Low 2는 ffmpeg `subprocess`(셸 없음·고정 인자, V-2). 수용 |
| 11-5 | OWASP ZAP baseline(로그인 전 화면, passive) | 실패 0·경고 4·통과 64 | COEP·CORP 헤더 추가 → 실패 0·경고 3·통과 65. 남은 경고 3건은 정보성·의도한 캐시 정책 |
| 11-6 | 회귀 확인 | 백엔드 pytest 414 passed, 프론트 단위 16, E2E 13/13, smoke 1~4·6~10 전부 통과 | — |

점검 중 카메라 E2E가 가끔 실패하는 것을 추적해, 카메라가 영상 크기를 알기 전에 셔터가 켜져 사진이 조용히 버려지던 버그를 고쳤다(보안 문제는 아님). 수정 후 같은 테스트 9회 반복 통과.

### 11단계에서 남은 위험

| 위험 | 이유 | 대응 계획 |
|---|---|---|
| 백엔드 이미지 HIGH 53건 | 전부 데비안 13이 아직 수정판을 내지 않음(`affected` 46, `fix_deferred` 7). 대부분 앱이 쓰지 않는 OS 도구(util-linux, ncurses, login). openssl은 파이썬이 씀 | 수정판이 나오면 다시 빌드(`apt-get upgrade`가 자동 반영). 더 줄이려면 distroless 등 작은 기반 이미지로 전환 검토 |
| db 이미지 HIGH 25건(CRITICAL 1) | postgres 공식 이미지의 `gosu`(시작 때 권한을 낮추는 Go 프로그램)에 든 Go 표준 라이브러리. apk로 못 고침 | 시작 순간에만 실행, DB는 외부 포트 없음. 공식 이미지가 gosu를 갱신하면 태그 올림 |
| 로그인 후 API에 대한 능동 스캔(ZAP active scan) 안 함 | 공격 요청을 보내는 스캔은 인증 설정·시간이 필요 | 권한·입력 검증은 테스트 414개와 smoke로 확인. 배포 전 별도 스테이징에서 수행 검토 |
| 점검은 2026-12-03 취약점 DB 기준 | 새 취약점은 계속 나옴 | 보고서의 명령으로 주기적 재실행. CI 자동화는 배포 단계에서 |
| 개발 환경은 HTTP, HSTS 없음 | 로컬 전용 | 배포 시 TLS 종료 + HSTS(1단계 남은 위험과 같음) |

## 연속 기록·저녁 기록 알림 (웹 푸시, 2026-12-03)

> **2026-12-22 기능 축소**: 이 기능은 없앴다. 아래는 있을 때의 기록이고, 적힌 테스트·점검 스크립트도 함께 없앴다.

설계: `docs/superpowers/specs/2026-12-03-streak-reminder-design.md`

| # | 위협 | 대응 | 검증 |
|---|---|---|---|
| R-1 | 구독 주소(endpoint)를 이용한 SSRF: 서버가 나중에 그 주소로 요청을 보내므로, 내부망·클라우드 메타데이터 주소를 넣으면 서버가 대신 요청하게 됨 | `https` + 포트 443 + 알려진 푸시 서비스 도메인(FCM, Mozilla, Apple, `*.notify.windows.com`)만 허용. 사용자 정보가 붙은 주소(`user@host`)·다른 포트·비슷한 도메인(`fcm.googleapis.com.evil`) 거부, 1000자 제한 | `test_push_api.py` 거부 7종, smoke(169.254.169.254 → 422) |
| R-2 | 알림 내용으로 개인 정보 노출(잠금 화면·푸시 서버 경유) | 알림에는 일수만 넣음. 사진·글·이름·아이디 없음 | `test_payload_has_no_personal_content` |
| R-3 | 알림 폭탄(괴롭힘처럼 느껴져 이탈) | 하루 최대 2번(21·23시), 3일 쉬면 21시만, 7일 쉬면 중단. (사용자, 날짜, 시각) 고유 키로 재시작·반복 실행에도 1번만 | `test_reminders.py` (`test_no_duplicate_send` 등) |
| R-4 | 남의 구독을 지우거나 가로채기 | 삭제는 본인 것만(남의 endpoint면 아무 일도 없음). 같은 endpoint를 다른 계정이 등록하면 그 계정으로 옮김(같은 기기에서 계정을 바꾼 경우) | `test_delete_only_own`, `test_resubscribe_same_endpoint_moves_owner` |
| R-5 | VAPID 개인키 유출(남이 우리 이름으로 푸시를 보냄) | `.env`(git 제외)와 서버 환경변수에만, `SecretStr`로 로그·repr에 안 찍힘. `scripts/vapid-keys.sh`는 값을 출력하지 않음. 클라이언트는 공개키만 받음 | `test_config.py`, `.gitignore` |
| R-6 | 로그아웃한 기기로 계속 알림 | 로그아웃 때 브라우저 구독 해지 + 서버 구독 삭제. 만료된 구독(404·410)은 전송 때 자동 삭제 | `test_gone_deletes_subscription_and_continues` |
| R-7 | 알림 클릭으로 외부 사이트 열기(오픈 리다이렉트) | 서비스 워커는 같은 출처 경로(`/`로 시작, `//` 제외)만 염 | 코드 검토(`frontend/public/sw.js`) |

### 연속 기록·알림에서 남은 위험

| 위험 | 이유 | 대응 계획 |
|---|---|---|
| 실제 푸시 왕복(브라우저 권한 허용 → 기기에 알림 표시)은 자동 테스트하지 않음 | 권한 창은 사람이 눌러야 함 | 수동 확인 항목(HANDOFF). 전송 함수는 실제 서명 생성까지 확인 |
| 푸시 서비스(구글·애플 등)를 거침 | 웹 푸시의 구조상 불가피. 내용은 암호화(aes128gcm)되어 푸시 서비스는 못 읽음 | 내용 최소화(R-2) |
| `VAPID_SUBJECT`가 예시 주소(`admin@haru.invalid`) | 운영 연락처 미정 | 배포 때 실제 연락처로 |
| 아이폰은 진동 없음, 알림은 홈 화면 추가 시만 | iOS 사파리 제약(W3C 구현 보고서·caniuse 확인) | 화면 안내 문구 |

## 월말 모아보기·내 방 꾸미기 (2026-12-04)

> **2026-12-22 기능 축소**: 모아보기와 아이템 잠금은 없앴다. 방 배치 검사와 액자 사진 권한은 그대로다.

설계: `docs/superpowers/specs/2026-12-04-look-back-design.md`, `docs/superpowers/specs/2026-12-04-room-design.md`

| # | 위협 | 대응 | 검증 |
|---|---|---|---|
| M-1 | 모아보기·방 액자를 통해 남의 나만 보기·친구 공개·삭제 사진이 새어 나감 | 모아보기는 달력과 같은 `_shown`, 액자 사진은 `visible_photos(viewer)` + 주인 사진 + 게시됨으로 거름. 볼 수 없으면 빈 액자 | `test_recap_hides_others_private`, `test_frame_photo_filtered_by_visibility_and_deletion` |
| M-2 | 잠긴 아이템·남의 사진을 요청 조작으로 방에 놓기 | 화면이 막아도 `PUT /me/room`에서 서버가 다시 검사: 열린 아이템만, 종류별 자리, 판 안, 30개, 액자는 내 게시 사진만 → 422 | `test_invalid_layout_rejected`(13종), `test_frame_photo_rules` |
| M-3 | 비공개 계정·차단 관계의 방 엿보기 | 방 보기 권한 = 기록 보기 권한(`can_view_posts`와 같은 규칙), 아니면 404(존재 여부를 흘리지 않음) | `test_private_account_room_hidden_from_non_friend`, `test_blocked_room_404` |
| M-4 | 브라우저 저장소에 상태를 두다 토큰 보관 금지 규칙이 무너짐 | 모아보기 카드 '본 달'도 서버(`users.recap_seen_month`)에 저장. 번들에 `localStorage` 문자열이 없어야 smoke 통과 | `smoke-stage10.sh` |
| M-5 | 저장된 방 JSON이 이상한 값이어도 화면이 깨짐 | 저장 전 검사(M-2) + 읽을 때 모르는 아이템은 빼고 보여 줌 | `test_unknown_saved_item_skipped` |

### 남은 위험

| 위험 | 이유 | 대응 계획 |
|---|---|---|
| `GET /me/room/items`가 열린 아이템을 기록(쓰기)함 | 조회할 때 조건을 채운 아이템을 바로 남기는 단순한 구조. 같은 요청을 반복해도 결과는 같음(중복 없음) | 아이템이 많아지면 게시(confirm) 시점으로 옮기기 |
| 방 저장에 분당 횟수 제한 없음 | 본인 방 하나를 덮어쓰는 것뿐이라 영향이 작음 | 남용이 보이면 기존 rate limit 적용 |
| `ROOM_UNLOCK_ALL_HANDLES`(개발자 전부 열기)가 아이디 기준 | 아이디를 바꾸거나 탈퇴하면 같은 아이디를 남이 가져갈 수 있음. 영향은 그 사람 방 아이템이 열리는 것뿐(다른 권한 없음) | 서버 환경변수로만 설정, 아이디를 바꾸면 값도 함께 바꾸기. 기본은 비어 있음(`test_unlock_all_off_by_default`) |

## 피드 스토리 (2026-12-04)

> **2026-12-22 기능 축소**: 이 기능은 없앴다. 아래는 있을 때의 기록이고, 적힌 테스트·점검 스크립트도 함께 없앴다.

설계: `docs/superpowers/specs/2026-12-04-feed-stories-design.md`

| # | 위협 | 대응 | 검증 |
|---|---|---|---|
| S-1 | 스토리로 친구 공개·나만 보기·비공개 계정 사진이 새어 나감 | [전체]는 `visibility='public'` + `visible_photos(viewer)`(비공개 계정은 친구만, 차단 제외), [팔로우만]은 수락된 팔로우 대상 + `visible_photos` | `test_all_scope_only_public_of_others`, `test_private_account_public_photo_needs_friendship`, `test_following_scope_includes_friends_only_posts` |
| S-2 | '누가 봤는지'로 감시·압박 | 본 기록은 보는 사람 자신의 표시용만, 올린 사람에게 보여 주는 API 없음 | 설계 결정(API 문서) |
| S-3 | 본 기록 조작(미래 시각으로 새 글까지 '봤음') | `until`은 지금으로 자르고, 값은 앞으로만 | `test_seen_only_moves_forward_and_clamps_future` |
| S-4 | 없는·차단 사용자 확인(존재 여부 탐색) | seen에 없는·차단 handle이면 404 | `test_seen_unknown_or_blocked_404` |

## 내 컴퓨터를 서버로 (Cloudflare Quick Tunnel, 2026-12-04)

안내서: `docs/06-go-live.md`

| # | 위협 | 대응 | 검증 |
|---|---|---|---|
| L-1 | 개발용 테스트 데이터·약한 비밀번호가 공개됨 | 공개용은 별도 프로젝트(`haru-live`)·별도 볼륨, `.env.live` 비밀값 자동 생성(48바이트 무작위), `APP_ENV=prod`라 예시 비밀값이면 시작 거부 | `smoke-live.sh`(전용 볼륨), `config.py` 운영 검사 |
| L-2 | 내 컴퓨터 포트가 인터넷에 열림 | nginx 포트를 열지 않음(`ports: !reset []`), 바깥 접속은 터널이 밖으로 연결해 들어오는 것만 | `smoke-live.sh`(nginx 포트 없음) |
| L-3 | 터널 뒤에서 모든 접속이 한 IP로 보여 rate limit이 전체에 걸림(한 사람이 모두를 막음) | 공개 모드에서만 `CF-Connecting-IP`를 클라이언트 IP로. 개발 모드는 그대로 접속 주소 | 실행 확인: rate limit 키 해시 ≠ 터널 컨테이너 IP 해시 |
| L-4 | 공격자에게 API 지도 제공 | 운영 모드에서 `/api/v1/openapi.json`·docs 404 | `smoke-live.sh` |
| L-5 | 다른 사람 사진이 무료 AI로 전송 | `AI_PROVIDER=disabled` 고정 | `smoke-live.sh` |
| L-6 | 백업 파일로 개인 정보 유출 | `backups/` git 제외, 권한 077로 생성, 14일 지나면 삭제 | `.gitignore`, `backup-live.sh` |

### 남은 위험

| 위험 | 이유 | 대응 계획 |
|---|---|---|
| Quick Tunnel은 가동 보장 없음·주소 바뀜 | Cloudflare가 시험용으로 제공 | 사람이 늘면 도메인 + Named Tunnel |
| 컴퓨터가 꺼지거나 디스크가 고장 나면 서비스·데이터 위험 | 집 컴퓨터 한 대 | 매일 백업, 백업을 다른 디스크에도 복사(사용자) |
| 공개 모드에서 `CF-Connecting-IP`를 믿음 | 같은 Docker 내부망의 다른 컨테이너는 위조 가능 | 내부망에는 우리 컨테이너만 있음. nginx 포트는 밖에 안 엶 |
| Cloudflare 약관(영상·사진 많이 내보내기 제한) | 무료 CDN 약관 | 사람이 늘면 사진 저장소 이전 검토 |

## 회원 관리: 관리자 메뉴·회원 탈퇴 (2026-12-04)

> **2026-12-22 기능 축소**: 관리자 메뉴는 없앴다. 탈퇴는 남아 있고 본인 확인은 비밀번호로만 한다.

설계: `docs/superpowers/specs/2026-12-04-admin-design.md`. 사용자 결정: 관리자는 모든 기록을 볼 수 있음, 회원에게 따로 알리지 않음("혼자 테스트용"), 열람 기록은 관리자가 볼 수 있게.

| # | 위협 | 대응 | 검증 |
|---|---|---|---|
| A-1 | 관리자가 아닌 사람이 관리 API를 쓰거나 존재를 알아냄 | 관리자 = 서버 환경변수 `ADMIN_USER_IDS`(회원 고유번호 UUID, 기본 비어 있음, 화면·API로 못 바꿈). 아이디가 아니라 고유번호라 관리자가 탈퇴한 뒤 같은 아이디로 가입해도 권한 없음. 아니면 모든 `/admin/*` 404, 화면 메뉴도 안 보임 | `test_non_admin_gets_404_everywhere`, `test_admin_off_by_default`, `test_admin_handle_reused_after_withdrawal_is_not_admin`, E2E |
| A-2 | 관리자의 비공개 기록 열람이 흔적 없이 일어남 | 회원 상세를 볼 때마다 `admin_audit`(관리자·대상·시각), 회원이 탈퇴해도 아이디 글자로 남음 | `test_admin_detail_shows_every_record_and_is_audited`, `test_audit_survives_withdrawal` |
| A-3 | 탈퇴했는데 사진 파일·기록이 남음 | 파일(사진·썸네일·영상·프로필 사진)을 저장소에서 삭제, 사용자 행 삭제로 나머지 CASCADE | `test_withdraw_removes_files_rows_and_tokens` |
| A-4 | 훔친 토큰으로 남의 계정 탈퇴 | 비밀번호 재확인(소셜 전용은 아이디 입력), 시간당 5회 | `test_wrong_password_401_and_nothing_deleted`, `test_social_only_account_confirms_with_handle` |
| A-5 | 회원 검색어로 LIKE 와일드카드 남용 | `%`·`_`·`\` 이스케이프, 20자 제한, 관리자만 | 코드 검토(`admin.py`) |

### 남은 위험

| 위험 | 이유 | 대응 계획 |
|---|---|---|
| 관리자가 모든 기록을 볼 수 있음 | 사용자 결정 | 처음 결정은 "따로 알리지 않음(혼자 테스트용)". 다른 사람이 쓰는 단계가 되어 2026-12-22 개인정보 안내(`/privacy`, 가입 화면에 연결)에 적음. 열람은 `admin_audit`에 남음 |
| 소셜 로그인 전용 계정은 탈퇴 확인을 아이디 입력으로 함(아이디는 공개 정보라 토큰을 훔친 사람도 탈퇴시킬 수 있음, 보안 검토 지적) | 비밀번호가 없어 다시 확인할 수단이 없음. 공개 시험 서버는 소셜 로그인이 꺼져 있어 이런 계정이 생기지 않음 | **소셜 로그인을 켤 때(고정 주소 전환) 함께**: 탈퇴 직전 구글·카카오 로그인을 한 번 더 거쳐 받은 짧은 확인표로 바꾸기 |
| 탈퇴 중 파일 삭제가 실패하면 고아 파일이 남음 | 계정 삭제를 먼저 끝내고 파일은 이어서 지움(로그 남김) | 기존 "저장소 고아 파일 정리 작업" 후속 과제와 함께 |

## 친구 메신저 (2026-12-04)

> **2026-12-22 기능 축소**: 이 기능은 없앴다. 아래는 있을 때의 기록이고, 적힌 테스트·점검 스크립트도 함께 없앴다.

| # | 위협 | 대응 | 검증 |
|---|---|---|---|
| C-1 | 모르는 사람이 메시지를 보냄 | 서로 팔로우(양쪽 수락)이고 차단이 없을 때만(`authz.chat_allowed`), 아니면 403 | `test_not_mutual_cannot_send`, `test_unfollow_keeps_history_but_blocks_sending` |
| C-2 | 남의 대화를 엿봄 | 모든 조회가 (나, 상대) 쌍으로만, before/after 기준도 이 대화 안의 메시지만 | `test_list_only_my_conversations` |
| C-3 | 차단한 사람과의 대화 노출 | 차단 관계면 대화방 404, 목록·안 읽은 수에서 빠짐 | `test_block_hides_conversation` |
| C-4 | 사진 위치 정보 유출 | 사진 기록과 같은 재인코딩(EXIF·GPS 제거), 무작위 파일 이름, 서명 주소 | `test_photo_message_strips_exif` |
| C-5 | 메시지로 스크립트 실행(XSS) | 글자로만 그림(React), HTML 해석 없음 | E2E `chat.spec`(`<b>` 그대로 보임) |
| C-6 | 도배 | 분당 30회 | `test_send_rate_limit` |
| C-7 | 탈퇴했는데 대화 사진이 남음 | 보낸·받은 사진 파일 모두 삭제, 행은 CASCADE | `test_withdraw_removes_chat_photos` |

### 남은 위험

| 위험 | 이유 | 대응 계획 |
|---|---|---|
| 상대가 탈퇴하면 내 쪽 대화도 사라짐 | 탈퇴 = 모든 기록 삭제 원칙 | 필요하면 나중에 |
| 관리자가 대화를 볼 수 있는가 | 볼 수 없음(관리 메뉴에 넣지 않음) | 유지 |

## AI 공급자

> **2026-12-22 기능 축소**: 이 기능은 없앴다. 아래는 있을 때의 기록이고, 적힌 테스트·점검 스크립트도 함께 없앴다.

- 선택: Gemini API 무료 등급
- 위험: 무료 등급의 입력·출력은 Google 제품 개선에 쓰이고 사람이 검토할 수 있다. 다른 사용자의 사진을 보내면 제3자 제공 문제가 된다.
- 결정: 무료 등급은 **개발자 본인 사진으로만** 사용. 실제 사용자 사진을 받기 전에 유료 등급·로컬 모델·동의 절차 중 하나로 전환.
- 키는 서버 환경변수에만 둔다. 클라이언트는 AI API를 직접 호출하지 않는다.

## 실제 사용자 준비 (2026-12-22)

### 재사용 허용 10초 (2-9의 예외)

문제: 재발급 응답이 도중에 끊기면(새로고침, 터널 끊김) 서버는 토큰을 교체했는데 브라우저에는 옛 쿠키가 남는다. 다음 요청이 "재사용"으로 보여 정상 사용자가 로그아웃됐다.

- 교체된 지 10초 안이고 그 로그인에 살아 있는 토큰이 있으면, 살아 있던 토큰을 폐기하고 새 토큰 하나를 준다. 유효한 토큰은 언제나 하나다.
- 공격자가 이 10초 안에 훔친 토큰을 쓰면 한 번은 통과한다. 하지만 진짜 사용자의 토큰이 폐기되므로 사용자가 다음에 재발급할 때 재사용으로 드러나 둘 다 끊긴다.
- 줄어든 것: 10초 안에 쓴 도난 토큰은 즉시가 아니라 다음 재발급 때(보통 15분 안, 사용자가 앱을 쓰지 않으면 더 늦게) 탐지된다.
- 로그아웃·비밀번호 변경·탐지로 끝난 로그인은 살아 있는 토큰이 없어 되살아나지 않는다.

| # | 위협 | 대응 | 검증 |
|---|---|---|---|
| P-1 | 비밀번호가 새도 바꿀 방법이 없음 | `POST /auth/password`: 현재 비밀번호 확인, 가입과 같은 정책, 성공하면 모든 기기의 리프레시 토큰 폐기 후 이 기기에만 새로 발급 | `test_change_password_ends_other_sessions_and_keeps_this_one`, E2E |
| P-2 | 훔친 액세스 토큰으로 비밀번호를 추측 | 회원당 15분에 5회, 틀리면 400 | `test_guessing_is_limited`, `test_wrong_current_password_400_and_nothing_changes` |
| P-3 | 무엇이 저장되고 누가 보는지 회원이 모름 | `/privacy`에 코드로 확인한 사실만 적음(저장 항목, 운영자 열람, 백업 보관, 쿠키). 로그인 없이 열림 | E2E |
| P-4 | 화면 모드 쿠키(`theme`)를 고쳐 화면에 무언가를 넣음 | 비밀이 아닌 값이라 스크립트가 읽는 쿠키를 쓰되 `light`·`dark`가 아니면 버림. 서버는 읽지 않음 | E2E |

### 남은 위험

| 위험 | 이유 | 대응 계획 |
|---|---|---|
| 비밀번호를 바꿔도 다른 기기의 액세스 토큰은 최대 15분 유효 | 액세스 토큰은 서버에 저장하지 않음(JWT) | 만료를 짧게 유지 |
| 비밀번호를 잊으면 찾을 수 없음 | 이메일을 받지 않음 | 받을지 정한 뒤 재설정 기능 |
| 부적절한 기록을 신고할 수 없음(차단만 있음) | 2단계 계획 | 모르는 사람에게 널리 공개하기 전에 만들 것 |
| 개인정보 안내에 운영자 연락처가 없음 | 운영자가 정해야 함 | 연락처를 정해 `/privacy`에 추가 |
| 지운 기록의 이름·메모가 DB에 남음 | 기록 삭제는 표시만(파일은 즉시 삭제) | 안내에 적음. 일정 기간 뒤 완전 삭제 작업 검토 |
| nginx 접속 기록(IP)의 보관 기간을 정하지 않음 | Docker 기본 로그 설정 | 로그 크기·기간 제한 설정 |
| `/health/ready`가 업로드 불가를 못 잡음 | 저장소 연결만 확인. 저장소 볼륨 부족으로 업로드가 503이어도 정상으로 나옴 | 볼륨 크기를 1GB로 낮춰 원인은 고침(`infra/storage/entrypoint.sh`). 쓰기 점검 추가 검토 |

## 기능 축소: 공격받을 곳 줄이기 (2026-12-22)

쓰지 않거나 꺼 둔 기능도 코드가 있으면 지켜야 할 대상이다. 핵심 세 가지(사진 달력, 친구 달력, 내 방)만 남기고 코드째 지웠다.

| 없앤 것 | 함께 사라진 위험 |
|---|---|
| 전체 공개 피드·스토리 | 모르는 사람의 사진이 저절로 퍼지는 통로, 공개 사진 수집 |
| 메신저 | 사적인 대화 보관, 전달 권한 실수 |
| 관리자 열람 | 관리자 계정 하나가 뚫리면 나만 보기 기록까지 모두 노출 |
| 소셜 로그인 | OAuth 상태값·콜백 처리 실수, 제공자 비밀키 보관 |
| 영상 올리기(ffmpeg) | 조작된 영상으로 디코더 취약점 공격, 변환을 이용한 CPU 소모 |
| 웹 푸시·AI | 사용자가 준 주소로 서버가 접속(SSRF), 외부로 사진 전송, API 키 유출 |

| # | 확인할 것 | 결과 | 검증 |
|---|---|---|---|
| R-1 | 없앤 주소가 실제로 닫혔는가 | 16개 모두 404. 남은 API 묶음은 auth, comments, health, me, photos, users 뿐 | `test_removed_features.py` |
| R-2 | 사진 올리기로 영상을 우회해 올릴 수 있는가 | 형식 검사에서 400 | `test_video_upload_is_gone` |
| R-3 | 예전 `.env`에 남은 키가 기능을 되살리는가 | 설정 항목 자체가 없어 무시됨 | `test_leftover_env_of_removed_features_is_ignored` |
| R-4 | 탈퇴하면 메신저에 남은 사진도 지워지는가 | 파일과 행 모두 삭제 | `test_withdraw_also_deletes_leftover_chat_photos` |
| R-5 | 새로 만든 친구 목록의 최근 기록이 비공개 사진을 흘리는가 | `authz.visible_photos`를 그대로 사용. 더 최근의 나만 보기 사진이 있어도 나오지 않음 | `test_following_shows_latest_visible_record_newest_friend_first` |
| R-6 | 브라우저 권한 | 카메라·마이크 허용과 `media-src blob:`를 뺌 | `web-headers.conf`, smoke-stage10 |

실행 이미지의 파이썬 패키지에서 `httpx`, `imageio-ffmpeg`(ffmpeg 실행 파일), `pywebpush`와 그에 딸린 것들이 빠졌다. nginx의 105MB 영상 업로드 예외도 없앴다(이제 모두 55MB).

### 남은 위험

| 위험 | 이유 | 대응 계획 |
|---|---|---|
| 없앤 기능의 데이터가 DB·저장소에 남음(메시지, 영상, 푸시 주소, 관리자 열람 기록) | 지우면 복구할 수 없어 사용자 확인 전에는 지우지 않음 | 개인정보 안내에 적음. 백업 뒤 표를 지우는 마이그레이션 |
| 예전에 소셜로만 가입한 계정은 로그인·탈퇴 불가 | 비밀번호가 없음 | 공개 서버에서는 소셜 로그인을 켠 적이 없어 없을 것으로 봄(운영 DB는 확인 못 함). 표를 정리할 때 확인 |
| 신고 기능 없음 | 차단만 있음 | 피드가 없어 모르는 사람의 사진을 우연히 볼 일은 줄었지만, 널리 공개하기 전에 다시 판단 |
| Pillow 13.0.0 CVE-2026-137940(2026-12-22 pip-audit, 수정판 없음) | `ImageMath`의 정수 나눗셈과 조작된 TIFF가 있어야 멈춤. 이 앱은 `ImageMath`를 쓰지 않고 TIFF를 매직바이트에서 거부 | 영향 없음으로 판단. 수정판이 나오면 올림 |
