# 02. ERD

> **2026-12-22 기능 축소**: `social_accounts`, `push_subscriptions`, `reminder_log`, `room_unlocks`, `story_views`, `chat_messages`, `admin_audit` 표와 `users.reminders_enabled`·`recap_seen_month`, `photos.ai_*` 칸은 DB에 남아 있지만 앱이 쓰지 않는다. 예외로 `chat_messages`는 탈퇴 때 남은 사진 파일을 지우려고만 읽는다. 표를 지우는 마이그레이션은 백업 뒤 따로 한다.

요구 테이블(users, friendships, photos, categories, photo_categories, likes, comments)에 보안·기능상 필요한 `blocks`, `refresh_tokens`, `notifications`를 추가했다.
- `friendships`는 승인제 단방향 팔로우이므로 의미상 "follows"다. 이름은 요구사항대로 `friendships`를 유지한다.

```mermaid
erDiagram
    users ||--o{ friendships : "follower"
    users ||--o{ friendships : "followee"
    users ||--o{ blocks : ""
    users ||--o{ refresh_tokens : ""
    users ||--o{ categories : "owns"
    users ||--o{ photos : "owns"
    photos ||--o{ photo_categories : ""
    categories ||--o{ photo_categories : ""
    photos ||--o{ likes : ""
    users ||--o{ likes : ""
    photos ||--o{ comments : ""
    users ||--o{ comments : "writes"
    users ||--o{ notifications : "receives"
    users ||--o{ push_subscriptions : "기기"
    users ||--o{ reminder_log : "보낸 알림"
    users ||--o| rooms : "내 방"
    users ||--o{ room_unlocks : "열린 아이템"
    users ||--o{ story_views : "스토리 본 기록"
    users |o--o{ admin_audit : "관리자 열람(SET NULL)"
    users ||--o{ chat_messages : "보낸·받은 메시지(CASCADE)"

    users {
        uuid id PK
        varchar handle UK "4~20자, 소문자·숫자·_"
        varchar display_name "1~20자"
        text password_hash "argon2id"
        timestamptz created_at
        boolean reminders_enabled "저녁 기록 알림(기본 켜짐)"
        varchar recap_seen_month "모아보기 새 달 카드를 본 달 YYYY-MM(앞으로만 감)"
        timestamptz deleted_at "탈퇴(소프트 삭제)"
    }
    push_subscriptions {
        uuid id PK
        uuid user_id FK "CASCADE"
        varchar endpoint UK "https + 허용 푸시 서비스만(SSRF 방지)"
        varchar p256dh
        varchar auth
        timestamptz last_success_at
    }
    reminder_log {
        uuid user_id PK "FK CASCADE"
        date day PK "KST"
        smallint slot PK "21 | 23 — 같은 알림 1번만"
    }
    rooms {
        uuid user_id PK "FK CASCADE"
        jsonb layout "벽지·바닥·아이템 — 저장 전 서버가 검사(app/room/catalog.py)"
        timestamptz updated_at
    }
    chat_messages {
        uuid id PK
        uuid sender_id FK
        uuid recipient_id FK
        string body "1~1000자, 사진이면 NULL 가능"
        string photo_key "chat/ 무작위"
        string thumb_key
        timestamptz created_at
        timestamptz read_at
    }
    admin_audit {
        bigint id PK
        uuid admin_id "FK SET NULL"
        string admin_handle "탈퇴 뒤에도 남게 글자로"
        string action "view_user"
        uuid target_user_id "FK SET NULL"
        string target_handle
        timestamptz at
    }
    story_views {
        uuid viewer_id PK "FK CASCADE"
        uuid owner_id PK "FK CASCADE"
        timestamptz seen_until "이때까지 게시된 것은 봤음(앞으로만)"
    }
    room_unlocks {
        uuid user_id PK "FK CASCADE"
        varchar item_id PK "한번 열리면 다시 잠기지 않음"
        timestamptz unlocked_at
    }
    refresh_tokens {
        uuid id PK
        uuid user_id FK
        char token_hash "SHA-256, 원문 저장 안 함"
        uuid family_id "재사용 탐지 시 가족 전체 폐기"
        timestamptz expires_at
        timestamptz revoked_at
    }
    friendships {
        uuid id PK
        uuid follower_id FK "팔로우 하는 사람"
        uuid followee_id FK "팔로우 받는 사람"
        varchar status "pending | accepted"
        timestamptz created_at
        timestamptz accepted_at
    }
    blocks {
        uuid blocker_id PK,FK
        uuid blocked_id PK,FK
        timestamptz created_at
    }
    categories {
        uuid id PK
        uuid owner_id FK
        varchar name "1~20자"
        boolean is_system "미분류 = true, 삭제 불가"
        timestamptz created_at
    }
    photos {
        uuid id PK
        uuid owner_id FK
        varchar storage_key "랜덤 UUID, 원본 파일명 미사용"
        varchar thumb_key
        int width
        int height
        date taken_date "KST 기준 달력 날짜"
        varchar date_source "exif | upload | manual"
        varchar label "사용자가 확정한 이름"
        varchar memo "최대 500자"
        varchar ai_status "pending | done | low_confidence | failed | disabled"
        timestamptz published_at "게시한 순간 — 연속 기록 기준(KST 날짜)"
        varchar ai_label
        real ai_confidence
        varchar visibility "public | followers | private"
        varchar visibility_before_hide "숨김 해제 시 복원용"
        varchar status "draft | published"
        timestamptz created_at
        timestamptz deleted_at
    }
    photo_categories {
        uuid photo_id PK,FK
        uuid category_id PK,FK
        uuid owner_id FK "복합 FK로 주인 일치 강제"
    }
    likes {
        uuid user_id PK,FK
        uuid photo_id PK,FK
        timestamptz created_at
    }
    comments {
        uuid id PK
        uuid photo_id FK
        uuid author_id FK
        varchar body "1~300자, 원문 저장 · 출력 시 이스케이프"
        timestamptz created_at
        timestamptz deleted_at
    }
    notifications {
        uuid id PK
        uuid recipient_id FK
        uuid actor_id FK
        varchar type "follow_request | follow_accepted | like | comment"
        uuid photo_id "nullable"
        uuid comment_id "nullable"
        timestamptz read_at
        timestamptz created_at
    }
```

## 무결성 제약 (DB 레벨)

애플리케이션 버그가 있어도 DB가 마지막 방어선이 되도록 한다.

| 제약 | 목적 |
|---|---|
| `friendships UNIQUE(follower_id, followee_id)`, `CHECK(follower_id <> followee_id)` | 중복 요청, 자기 자신 팔로우 방지 |
| `blocks CHECK(blocker_id <> blocked_id)` | |
| `categories UNIQUE(owner_id, name)` | 같은 이름 카테고리 중복 방지 |
| `categories UNIQUE(id, owner_id)`, `photos UNIQUE(id, owner_id)` | 복합 FK의 대상 |
| `photo_categories FOREIGN KEY(photo_id, owner_id) → photos(id, owner_id)` 와 `FOREIGN KEY(category_id, owner_id) → categories(id, owner_id)` | **남의 카테고리를 내 사진에 붙이는 IDOR를 DB가 거부** |
| `likes PK(user_id, photo_id)` | 좋아요 중복 방지 |
| `CHECK(visibility IN (...))`, `CHECK(status IN (...))` | 잘못된 상태값 방지 |
| `char_length` CHECK (memo ≤ 500, body ≤ 300 등) | 입력 검증 이중화 |

## 인덱스

| 인덱스 | 사용처 |
|---|---|
| `photos(owner_id, taken_date) WHERE deleted_at IS NULL AND status='published'` | 월간 달력 조회 |
| `photos(created_at DESC) WHERE visibility='public' AND ...` | 전체 공개 피드 (커서 페이지네이션) |
| `friendships(followee_id, status)` | 팔로워 목록, 권한 검사 |
| `comments(photo_id, created_at)` | 상세 화면 댓글 |
| `notifications(recipient_id, created_at DESC)` | 알림 목록 |

## 삭제 정책

| 대상 | 방식 |
|---|---|
| 사진 | 소프트 삭제 후 저장소 파일은 즉시 삭제 (개인정보) |
| 카테고리 | 하드 삭제. 연결이 끊겨 카테고리가 없어진 사진은 `미분류`에 연결 (트랜잭션 1개로) |
| 댓글 | 소프트 삭제 ("삭제된 댓글입니다" 표시) |
| 차단 | 차단 시 양방향 `friendships` 행 삭제 |
