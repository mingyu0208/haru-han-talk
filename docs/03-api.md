# 03. API 명세

- Base URL: `/api/v1`
- 인증: `Authorization: Bearer <access_token>` (표시 🔒). 리프레시 토큰은 httpOnly 쿠키.
- 권한 없는 리소스는 존재 여부를 숨기기 위해 **404**로 응답한다. (볼 수는 있지만 상호작용이 금지된 경우만 403)
- 에러 형식: `{"error": {"code": "PHOTO_NOT_FOUND", "message": "..."}}` (스택트레이스·SQL 노출 금지)
- 목록은 커서 기반 페이지네이션: `?cursor=...&limit=20` (limit 최대 50)
- 📏 = Rate limit 적용

## 1. 인증

| 메서드 | 경로 | 설명 | 권한 / 제한 |
|---|---|---|---|
| POST | `/auth/signup` | 회원가입 | 📏 IP당 시간당 5회 |
| POST | `/auth/login` | 로그인 | 📏 아이디+IP당 분당 5회, 시간당 20회 + IP당 분당 30회, 시간당 100회 |
| POST | `/auth/refresh` | 액세스 토큰 재발급 + 리프레시 교체 | 쿠키 + `X-Requested-With` 헤더 필수(CSRF 방어) |
| POST | `/auth/logout` | 이 기기 로그인의 리프레시 토큰 모두 폐기 | 🔒 |
| POST | `/auth/password` | 비밀번호 바꾸기 `{current, new}`. 다른 기기 로그인은 모두 종료, 새 토큰 반환. 틀리면 400 `WRONG_PASSWORD` | 🔒 📏 회원당 15분에 5회 |

```jsonc
// POST /auth/signup
{ "handle": "mingyu_01", "display_name": "민규", "password": "..." }
// 201
{ "user": { "id": "uuid", "handle": "mingyu_01", "display_name": "민규" } }
// 비밀번호: 10~72자, 유출 비밀번호 상위 목록에 있으면 거부

// POST /auth/login
{ "handle": "mingyu_01", "password": "..." }
// 200 + Set-Cookie: refresh_token=...; HttpOnly; Secure; SameSite=Strict; Path=/api/v1/auth
{ "access_token": "jwt", "expires_in": 900 }
// 401 (아이디가 없든 비밀번호가 틀리든 같은 메시지): {"error":{"code":"INVALID_CREDENTIALS"}}
```

### 소셜 로그인 (구글·카카오)

서버 키가 설정된 제공자만 동작한다(없으면 목록에서 빠지고 시작 주소는 404). 이메일은 받지 않고 제공자의 고유 번호(구글 `sub`, 카카오 `id`)로만 계정을 찾는다. 소셜로 가입한 계정은 비밀번호가 없어 비밀번호 로그인은 늘 실패한다.

| 메서드 | 경로 | 설명 | 권한 / 제한 |
|---|---|---|---|
| GET | `/auth/oauth/providers` | 켜진 제공자 목록 `{"providers":["google","kakao"]}` | 공개 |
| GET | `/auth/oauth/{p}/start` | 제공자 로그인 화면으로 302. `oauth_state` 쿠키(HttpOnly, Lax, 10분) | 📏 IP당 분당 30회 |
| GET | `/auth/oauth/{p}/callback` | 제공자가 돌려보내는 주소. 결과에 따라 303 이동 | 📏 IP당 분당 30회 |
| GET | `/auth/oauth/signup` | 가입 중인 표의 제공자·추천 이름 | `oauth_signup` 쿠키 |
| POST | `/auth/oauth/signup` | 아이디·이름을 정해 가입 완료 → 토큰 + 리프레시 쿠키 | 쿠키 + `X-Requested-With`, 📏 일반 가입과 같은 한도 |

```jsonc
// callback 결과(돌아갈 주소는 서버 고정값만 씀)
//   기존 사용자 → 303 /  + refresh_token 쿠키
//   처음 온 사람 → 303 /signup/social + oauth_signup 쿠키(HttpOnly, Strict, 15분, 한 번만 사용)
//   실패 → 303 /login?oauth_error=state|cancelled|failed|busy
// POST /auth/oauth/signup
{ "handle": "minji_k", "display_name": "민지" }
// 200 { "access_token": "jwt", "expires_in": 900 }
// 401 SIGNUP_EXPIRED, 409 HANDLE_TAKEN(표는 유지되어 다른 아이디로 재시도 가능), 409 ALREADY_SIGNED_UP
```

제공자 콘솔에 등록할 redirect URI: `{PUBLIC_BASE_URL}/api/v1/auth/oauth/{google|kakao}/callback`

## 2. 사용자

| 메서드 | 경로 | 설명 | 권한 |
|---|---|---|---|
| GET | `/me` | 내 정보(`is_admin`: 관리자 아이디인지, `has_password`: 소셜 전용이면 false) | 🔒 |
| DELETE | `/me` `{password}` 또는 `{handle}` | 회원 탈퇴: 사진·영상·프로필 사진 파일 삭제 후 사용자 행 삭제(나머지는 CASCADE), 아이디 다시 쓸 수 있음. 본인 확인 실패 401 `WITHDRAW_CONFIRM_FAILED`, 시간당 5회 | 🔒 |
| PATCH | `/me` | 보낸 값만 변경: `display_name`(1~20자), `bio`(150자·5줄, 제어문자 금지), `is_private`·`reminders_enabled`(true/false만) | 🔒 |
| PUT | `/me/avatar` | 프로필 사진(multipart `file`). 사진 업로드와 같은 검사·재인코딩(메타데이터 제거), 작은 크기만 저장, 예전 파일 즉시 삭제 | 🔒 📏 시간당 20회 |
| DELETE | `/me/avatar` | 프로필 사진 지우기(파일 즉시 삭제) | 🔒 |
| GET | `/me/streak` | 연속 기록 🔥: `{current, best, today_done, freeze_used_this_week, week[7]}`. 게시한 순간(KST)으로 셈, 주 1회 빈 날 자동 메움 | 🔒 |
| GET | `/push/key` | 웹 푸시 공개키(VAPID). 서버에 키가 없으면 404 `PUSH_DISABLED` | 🔒 |
| POST | `/me/push-subscriptions` | 이 기기 알림 받기 `{endpoint, keys:{p256dh, auth}}` → 204. endpoint는 https + 허용 푸시 서비스만, 1인 최대 5개(넘으면 오래된 것 삭제) | 🔒 |
| DELETE | `/me/push-subscriptions` | 이 기기 알림 끄기 `{endpoint}` → 204(본인 것만) | 🔒 |
| GET | `/users/{handle}` | 프로필 + 내 관계 상태 | 🔒 차단 관계면 404 |
| GET | `/users/search?handle=xxx` | 아이디 **정확히 일치** 검색 | 🔒 📏 분당 30회 |

```jsonc
// GET /users/minji
{ "handle": "minji", "display_name": "민지", "bio": "하루 한 끼", "is_private": false,
  "avatar_url": "서명 URL 또는 null",
  "can_view_posts": true,          // 본인, 공개 계정, 또는 비공개 계정의 수락된 팔로워
  "relation": { "i_follow": "accepted|pending|none", "follows_me": "accepted|pending|none" },
  "counts": { "posts": 4, "followers": 12, "following": 8 } }  // posts = 보는 사람이 볼 수 있는 기록 수
```

**비공개 계정**(`is_private: true`): 수락된 팔로워가 아니면 전체 공개 사진도 보이지 않는다(사진·달력·날짜·목록·피드·좋아요·댓글 모두). 판단은 `app/authz.py` 한 곳, 검증은 `tests/test_profile_api.py`의 관계 7종 × 공개범위 4종 매트릭스.

## 2-1. 관리자 (`ADMIN_USER_IDS` 회원 고유번호만, 아니면 모두 404)

| 메서드 | 경로 | 설명 | 권한 |
|---|---|---|---|
| GET | `/admin/summary` | 전체 회원, 오늘 가입, 오늘 기록한 사람(한국 시간) | 🔒 관리자 |
| GET | `/admin/users?q=&cursor=` | 회원 목록(최근 가입 순, 20명), 아이디·이름 앞부분 검색. 기록 수, 마지막 접속(최근 토큰 발급) | 🔒 관리자 |
| GET | `/admin/users/{handle}` | 회원 상세 + 모든 기록(나만 보기·친구 공개·숨김 포함, 삭제 제외, 최대 500). **볼 때마다 `admin_audit`에 남김** | 🔒 관리자 |
| GET | `/admin/audit` | 최근 90일 열람 기록(최대 200) | 🔒 관리자 |

## 2-2. 친구 메신저 (서로 팔로우만, 차단 관계면 404)

| 메서드 | 경로 | 설명 | 권한 |
|---|---|---|---|
| GET | `/chats` | 대화한 사람(최근 순) + 아직 대화 안 한 맞팔 친구. `last`·`unread`·`can_send` | 🔒 |
| GET | `/chats/unread-count` | 안 읽은 메시지 수(탭 배지) | 🔒 |
| GET | `/chats/{handle}/messages?before=&after=` | 오래된 것부터 50개. `before`·`after`는 메시지 id. 맞팔이 풀려도 예전 대화는 읽기 가능(`can_send=false`) | 🔒 |
| POST | `/chats/{handle}/messages` `{body}` | 글 1~1000자(앞뒤 공백 제거). 맞팔 아니면 403 `CHAT_NOT_ALLOWED`. 분당 30회 | 🔒 |
| POST | `/chats/{handle}/photo` (multipart `file`) | 사진(EXIF·GPS 제거 재인코딩, `chat/` 무작위 이름). 규칙 같음 | 🔒 |
| POST | `/chats/{handle}/read` | 상대가 보낸 메시지 읽음 처리 | 🔒 |

화면은 대화방이 보이는 동안 3초마다 최근 50개를 다시 받아 합친다(새 메시지·읽음 표시). 실시간 연결 없음.

## 3. 카테고리 (모두 본인 것만)

| 메서드 | 경로 | 설명 | 권한 |
|---|---|---|---|
| GET | `/me/categories` | 내 카테고리 목록 | 🔒 |
| POST | `/me/categories` | 추가 `{name}` | 🔒 최대 50개 |
| PATCH | `/me/categories/{id}` | 이름 변경 | 🔒 주인만, 미분류 불가 |
| DELETE | `/me/categories/{id}` | 삭제 → 사진은 미분류로 | 🔒 주인만, 미분류 불가 |

- 남의 카테고리 id를 넣으면 404 `CATEGORY_NOT_FOUND`(없는 id와 같은 응답).
- 미분류 변경·삭제: 400 `SYSTEM_CATEGORY_IMMUTABLE` / 같은 이름: 409 `CATEGORY_NAME_TAKEN` / 50개 초과: 409 `CATEGORY_LIMIT_REACHED`
- 이름: 앞뒤 공백 제거, 유니코드 NFC 정규화 후 1~20자, 제어·서식 문자(줄바꿈·널·보이지 않는 공백) 거부 → 422

## 4. 사진

| 메서드 | 경로 | 설명 | 권한 / 제한 |
|---|---|---|---|
| POST | `/photos` | 업로드 (multipart 필드 `files`, 최대 5장) → draft 생성 | 🔒 📏 사용자당 시간당 30장 |
| GET | `/photos/{id}` | 사진 상세 (AI 결과, 서명 URL 포함) | 🔒 `can_view` |
| POST | `/photos/{id}/confirm` | AI 결과 확인·수정 후 게시 | 🔒 주인, draft만 |
| PATCH | `/photos/{id}` | 라벨·메모·날짜·카테고리·공개범위 수정 | 🔒 주인 |
| POST | `/photos/{id}/hide` | 숨김 (= 나만 보기로 전환) | 🔒 주인 |
| POST | `/photos/{id}/unhide` | 숨김 해제 (이전 공개범위 복원) | 🔒 주인 |
| DELETE | `/photos/{id}` | 삭제 (소프트 삭제 + 저장소 파일 즉시 삭제) | 🔒 주인 |

```jsonc
// POST /photos → 201
{ "photos": [ { "id": "uuid", "status": "draft", "ai_status": "pending",
                "taken_date": "2026-12-01", "date_source": "exif",
                "thumb_url": "https://.../signed?...(5분)" } ] }
// 400 INVALID_IMAGE_TYPE  : 매직바이트가 JPEG/PNG/WEBP/HEIC가 아님
// 413 FILE_TOO_LARGE      : 10MB 초과
// 400 IMAGE_TOO_MANY_PIXELS : 4천만 픽셀 초과 (압축 폭탄 방지)
// 400 TOO_MANY_FILES      : 6장 이상
// 503 STORAGE_UNAVAILABLE : 저장 실패(이미 올린 파일도 지우고 아무것도 남기지 않음)
// 한 장이라도 거부되면 전체를 저장하지 않는다.
// 저장본: 회전 보정 후 JPEG로 다시 저장(EXIF·GPS 제거), 긴 변 2048px, 썸네일 400px
// 사진 파일은 nginx `/haru-photos/<32자리 키>` 로만, 5분짜리 서명이 있어야 받을 수 있다.
// GET /photos/{id}: 볼 수 있는 사진만(app/authz.py). ai 필드는 주인에게만, 남에게는 null

// GET /photos/{id} (주인, draft 상태)
{ "id": "uuid", "status": "draft",
  "ai": { "status": "done", "label": "치즈버거", "confidence": 0.91,
          "suggested_category_ids": ["uuid-햄버거"] },
  "image_url": "...", "taken_date": "2026-12-01" }

// POST /photos/{id}/confirm
{ "label": "치즈버거", "category_ids": ["uuid"], "memo": "점심",
  "taken_date": "2026-12-01", "visibility": "followers" }
// category_ids 1개 이상 필수, 모두 내 카테고리여야 함(아니면 400 INVALID_CATEGORY)
// draft가 아니면 409 PHOTO_NOT_DRAFT. taken_date는 1900-01-01 ~ 오늘(KST), 미래 불가
// label 1~50자, memo ≤ 500자(줄바꿈 외 제어문자 금지), visibility: public|followers|private
// PATCH /photos/{id}: 같은 필드를 골라서 보냄. visibility를 직접 정하면 숨김 상태는 해제
// hide: 나만 보기로 바꾸고 원래 값 저장(두 번 숨겨도 원래 값 유지). unhide: 원래 값 복원
// 응답의 hidden: 숨김 버튼으로 나만 보기가 된 상태면 true(처음부터 나만 보기면 false). 화면은 이 값으로 "숨기기/다시 보이기"를 고른다

// AI 분석(5단계): 업로드 응답 후 백그라운드에서 실행. ai.status 는
//   disabled(AI 꺼짐) | pending(분석 중) | done | low_confidence(< 0.6) | failed(타임아웃·오류·형식 깨짐)
// suggested_category_ids 는 AI 추천 중 내 카테고리만 남긴 것(최대 3개). 추천일 뿐, 확정은 사용자가 한다.
```

## 5. 달력

| 메서드 | 경로 | 설명 | 권한 |
|---|---|---|---|
| GET | `/users/{handle}/calendar?month=2026-12&category_id=` | 월간 달력 | 🔒 결과는 `can_view`인 사진만 |
| GET | `/users/{handle}/room` | 내 방 보기: 배치(벽지·바닥·아이템)와 액자 사진 썸네일(보는 사람이 볼 수 있는 사진만). 방을 안 만들었으면 기본 방 | 🔒 기록을 볼 수 있는 사람만(아니면 404) |
| GET | `/me/room/items` | 방 아이템(`items`)·캐릭터 모양(`parts`) 목록, 열림 여부, 최고 연속·기록 수, 친구 유무(`friend`). 수락된 팔로우가 있으면 모두 열림. 조건을 채운 아이템은 이때 열림으로 남김(다시 잠기지 않음) | 🔒 본인 |
| PUT | `/me/room` | 방 저장. 서버가 다시 검사: 열린 아이템만, 종류별 자리(벽/바닥), 판 안, 40개까지, 액자 사진은 내 게시 사진만 → 아니면 422 `ROOM_INVALID` | 🔒 본인 |
| PUT | `/me/character` | 내 캐릭터 저장(모양·색 id 12개). 열린 모양·정해진 색만 → 아니면 422 `CHARACTER_INVALID`. 방 보기 응답의 `character`로 보임(없으면 null) | 🔒 본인 |
| GET | `/users/{handle}/recap?month=2026-11` | 월말 모아보기: 그달 기록을 촬영일→올린 순서로 최대 200개(`days`=기록한 날 수, 각 항목 `image_url`·`video_url`·`duration_ms`) | 🔒 동일 |
| GET | `/users/{handle}/days/{date}` | 날짜 상세 (사진 목록·라벨·카테고리·메모·좋아요 수·댓글 수) | 🔒 동일 |
| GET | `/users/{handle}/photos?cursor=&limit=20` | 사진 목록 탭 (최근 올린 순, limit 최대 50, 응답의 `next_cursor`로 다음 페이지) | 🔒 동일 |

- 내 달력도 `/users/{내handle}/calendar`를 쓴다. 서버는 handle이 무엇이든 **토큰의 사용자 기준으로** 볼 수 있는 사진만 거른다. 그래서 handle을 바꿔도 권한 밖 사진은 절대 나오지 않는다.

```jsonc
// GET /users/minji/calendar?month=2026-12
{ "month": "2026-12",
  "days": [ { "date": "2026-12-01", "cover_thumb_url": "...", "count": 3 } ] }
// 화면에서 count > 1 이면 "+{count-1}" 표시. 대표 사진 = 그날 가장 최근 올린 사진
// month 형식 YYYY-MM(아니면 422). 없는·탈퇴한 handle → 404 USER_NOT_FOUND
// 볼 수 있는 사진(app/authz.py): 주인=전부, 친구(주인이 수락한 팔로워)=public·followers, 그 밖=public, 차단=없음
// GET /users/{handle}/days/{date} → { date, photos: [ {id,label,memo,visibility,categories:[{id,name}],image_url,thumb_url,hidden,like_count,comment_count,liked_by_me} ] }
// 좋아요·댓글 수는 8단계, 사진 목록 탭(커서)은 7단계에서 추가
```

## 6. 좋아요·댓글

| 메서드 | 경로 | 설명 | 권한 / 제한 |
|---|---|---|---|
| PUT | `/photos/{id}/like` | 좋아요 (멱등) | 🔒 `can_interact` |
| DELETE | `/photos/{id}/like` | 좋아요 취소 | 🔒 `can_interact` |
| GET | `/photos/{id}/comments?cursor=` | 댓글 목록 | 🔒 `can_view` |
| POST | `/photos/{id}/comments` | 댓글 작성 `{body}` | 🔒 `can_interact` 📏 분당 10회 |
| DELETE | `/comments/{id}` | 댓글 삭제 | 🔒 작성자 또는 사진 주인 |

- 전체 공개 사진을 친구가 아닌 사람이 좋아요·댓글 하려 하면 **403 FRIENDS_ONLY**. 볼 수 없는 사진은 404.
- 좋아요 응답: `{liked, like_count}`. 같은 사람의 좋아요는 한 번만(알림도 한 번).
- 댓글: 1~300자(앞뒤 공백 제거, 줄바꿈 외 제어문자 금지), 사용자당 분당 10회. 원문 그대로 저장·반환(화면에서 글자로 출력).
- 댓글 목록: 오래된 순, 커서. 나와 차단 관계인 사람의 댓글은 제외. 삭제된 댓글은 `body: null, deleted: true`.
- 댓글 삭제: 작성자·사진 주인만, 그 밖은 404 COMMENT_NOT_FOUND. 소프트 삭제.

## 7. 팔로우·차단

| 메서드 | 경로 | 설명 | 권한 / 제한 |
|---|---|---|---|
| POST | `/users/{handle}/follow` | 팔로우 요청 (pending) | 🔒 📏 시간당 30회, 차단 관계면 404 |
| DELETE | `/users/{handle}/follow` | 언팔로우 / 요청 취소 | 🔒 |
| GET | `/me/follow-requests` | 받은 요청 목록 | 🔒 |
| POST | `/me/follow-requests/{id}/accept` | 수락 | 🔒 요청 받은 사람만 |
| POST | `/me/follow-requests/{id}/reject` | 거절 | 🔒 요청 받은 사람만 |
| GET | `/me/following` | 친구 목록 탭 (내가 팔로우 중, 수락됨) | 🔒 |
| GET | `/me/followers` | 내 팔로워 | 🔒 |
| DELETE | `/me/followers/{handle}` | 팔로워 삭제 | 🔒 |
| POST | `/users/{handle}/block` | 차단 (양방향 팔로우 해제) | 🔒 |
| DELETE | `/users/{handle}/block` | 차단 해제 | 🔒 |
| GET | `/me/blocks` | 차단 목록 | 🔒 |

- 차단 관계(어느 방향이든)면 상대의 프로필·달력·사진·검색·팔로우가 모두 **404 USER_NOT_FOUND**(없는 사용자와 같음).
- 차단·해제는 상대의 존재·차단 여부와 관계없이 항상 204(존재 확인 통로 차단). 남의 handle 조회는 사용자당 분당 60회(검색은 별도 30회).
- 차단 해제는 차단한 사람만. 차단하면 양방향 팔로우·요청이 모두 삭제된다.
- 팔로우 요청은 멱등(이미 있으면 현재 상태 반환). 자기 자신 팔로우·차단은 400.
- 수락·거절은 요청 받은 사람만(남의 요청 id는 404 REQUEST_NOT_FOUND).
- 목록(받은 요청·팔로잉·팔로워·차단)은 현재 최대 500명까지 한 번에 반환(커서는 사용자 증가 시 추가).

## 8. 피드·알림

| 메서드 | 경로 | 설명 | 권한 |
|---|---|---|---|
| GET | `/feed/public?cursor=` | 전체 공개 피드 (차단 관계 제외) | 🔒 |
| GET | `/feed/stories?scope=all\|following` | 스토리: 최근 24시간 게시, 사람 50명·사람당 최근 20개(오래된→최근), 안 본 사람 먼저. all=전체 공개, following=수락된 팔로우 대상(친구 공개 포함) | 🔒 `visible_photos` 그대로 |
| POST | `/feed/stories/seen` `{handle, until}` | 그 사람 스토리를 `until`까지 봤음(앞으로만, 미래는 지금으로). 보는 사람 자신의 표시용, 올린 사람에게 안 보임 | 🔒 없는·차단 handle 404 |
| GET | `/me/notifications?cursor=` | 알림 목록 | 🔒 본인 |
| POST | `/me/notifications/read` | 읽음 처리 `{ids}` 또는 전체 | 🔒 본인 것만 |
| GET | `/me/notifications/unread-count` | 안 읽은 수 | 🔒 |

- 알림 종류: follow_request, follow_accepted, like, comment. 내 행동은 나에게 알리지 않음.
- 차단 관계인 사람의 알림은 만들지 않고, 이미 있던 것도 목록·개수에서 제외. 삭제된 사진에 대한 알림도 제외.
- 읽음 처리 `{ids: [...]}`(최대 200) 또는 `{}`(전체). 남의 알림 id는 무시 → `{updated: n}`.
- 피드 `GET /feed/public?cursor=&limit=20`(최대 50): 사진마다 `thumb_url`·`image_url`·`video_url`·`duration_ms`(화면 가득 넘겨 보기용). 게시된 **public만**(친구여도 친구 공개는 제외), 차단 관계 제외, 최근 올린 순.
  - 응답은 **묶음(사람 + 날짜) 단위**: `{ "posts": [{ "owner": {...}, "taken_date": "2026-12-03", "photos": [{ "id", "label", "thumb_url" }], "count": 3 }], "next_cursor" }`. 한 사람이 같은 날 여러 장을 올리면 한 칸에 묶여 화면에서 옆으로 넘긴다. 묶음 안 사진은 올린 순서, 최대 20장(`count`는 볼 수 있는 전체 장수).
  - `limit`·`cursor`도 묶음 단위라 같은 날 사진이 두 페이지로 갈라지지 않는다. 묶음 순서는 그 안에서 가장 최근에 올린 사진 기준(예전 날짜에 한 장 더 올리면 그 묶음이 위로).
  응답 `{photos:[{id, owner:{handle,display_name}, label, taken_date, thumb_url}], next_cursor}`. 잘못된 커서 400 INVALID_CURSOR.
- 좋아요·취소는 사용자당 분당 30회, 좋아요 알림은 (사람, 사진)당 한 번.
