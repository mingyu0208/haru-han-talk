# 01. 시스템 구조

## 1. 전체 구조도

```mermaid
flowchart LR
    subgraph Client["클라이언트"]
        Web["React 웹 / PWA<br/>(모바일 브라우저)"]
        RN["React Native 앱<br/>(2단계)"]
    end

    subgraph Server["Docker Compose"]
        Nginx["Nginx<br/>TLS 종료 · 정적 파일<br/>요청 크기 제한 · 보안 헤더"]
        API["FastAPI<br/>인증 · 인가 · 업로드 처리"]
        Worker["백그라운드 작업<br/>AI 분석"]
        PG[("PostgreSQL<br/>사용자·사진 메타데이터")]
        Redis[("Redis<br/>Rate limit")]
        S3[("SeaweedFS (S3 호환)<br/>비공개 버킷<br/>재인코딩된 이미지")]
    end

    Claude["Claude 비전 API<br/>(외부)"]

    Web -- HTTPS --> Nginx
    RN -. HTTPS .-> Nginx
    Nginx --> API
    API --> PG
    API --> Redis
    API -- 업로드/서명URL 발급 --> S3
    API --> Worker
    Worker -- 축소 이미지 + 프롬프트 --> Claude
    Worker --> PG
    Web -- 서명 URL(5분 유효)로 이미지 조회 --> S3
```

**핵심 원칙**
- 이미지 버킷은 **비공개**다. 클라이언트는 API가 권한 검사 후 발급한 **5분짜리 서명 URL**로만 이미지를 본다. URL이 유출돼도 5분 뒤 무효.
- AI API 키는 백엔드 환경변수에만 있다. 클라이언트는 Claude API를 직접 호출하지 않는다.
- 클라이언트가 보낸 `user_id`로 "나"를 판단하지 않는다. "나"는 항상 액세스 토큰에서 꺼낸다.

## 2. 업로드 → AI → 확정 흐름

```mermaid
sequenceDiagram
    participant U as 사용자(웹)
    participant A as FastAPI
    participant S as SeaweedFS
    participant W as 백그라운드 작업
    participant C as Claude API
    participant D as PostgreSQL

    U->>A: POST /photos (multipart, 최대 5장)
    A->>A: 매직바이트·용량·픽셀수 검증
    A->>A: EXIF 촬영일 추출 → 회전 보정 → 메타데이터 제거 재인코딩
    A->>S: 랜덤 UUID 키로 원본·썸네일 저장
    A->>D: photos(status=draft, ai_status=pending)
    A-->>U: 201 draft 목록
    A->>W: AI 분석 예약
    W->>C: 1024px 축소 이미지 + 사용자 카테고리 목록
    C-->>W: JSON {label, confidence, categories}
    W->>W: 스키마 검증 (라벨 길이, 카테고리는 사용자 목록 안에서만)
    W->>D: ai_label, ai_confidence, ai_status 저장
    U->>A: GET /photos/{id} (폴링)
    A-->>U: AI 추천 결과
    U->>A: POST /photos/{id}/confirm (라벨·카테고리·날짜·공개범위 확정)
    A->>D: status=published
```

- draft 상태 사진은 주인만 볼 수 있고, 24시간 안에 확정되지 않으면 삭제한다.
- AI 응답은 **신뢰할 수 없는 데이터**로 취급한다. 이미지 안의 글씨로 AI에게 지시를 넣는 공격(프롬프트 인젝션)이 가능하기 때문이다. 그래서 정해진 JSON 형식이 아니면 버리고, 카테고리는 사용자 본인 카테고리 목록에 있는 것만 받는다.

## 3. 인가(권한) 규칙

모든 사진 접근은 서버의 함수 하나(`authz.can_view_photo`, `authz.can_interact`)를 거친다. 라우터마다 권한 검사를 따로 짜면 하나만 빠뜨려도 IDOR가 생기기 때문이다.

### 3.1 사진 보기 권한 매트릭스

| 보는 사람 \ 사진 공개범위 | public | followers | private | draft |
|---|---|---|---|---|
| 주인 | O | O | O | O |
| 수락된 팔로워(친구) | O | O | X | X |
| 팔로우 요청 대기 중 | O | X | X | X |
| 관계 없는 사용자 | O | X | X | X |
| 차단 관계(어느 쪽이든) | X | X | X | X |
| 비로그인 | X | X | X | X |

- X는 **404**로 응답한다.

### 3.2 좋아요·댓글 권한

`can_interact = can_view_photo AND (주인 OR 수락된 팔로워)`

| 보는 사람 \ 공개범위 | public | followers |
|---|---|---|
| 주인 | O | O |
| 친구 | O | O |
| 관계 없는 사용자 | **보기만** (403) | X (404) |

### 3.3 기타 권한

| 동작 | 허용 대상 |
|---|---|
| 사진 수정·삭제·숨김 | 주인만 |
| 카테고리 조회·수정 | 주인만 (DB 복합 외래키로도 강제) |
| 댓글 삭제 | 댓글 작성자 또는 사진 주인 |
| 팔로우 요청 수락·거절 | 요청 받은 사람만 |
| 남의 달력 조회 | 가능. 단, 결과에는 3.1에서 O인 사진만 포함 |
| 알림 조회 | 본인 것만 |

## 4. 디렉터리 구조 (예정)

```
haru-han-talk/
├── docker-compose.yml
├── .env.example
├── SECURITY.md
├── docs/
├── nginx/
│   └── nginx.conf
├── backend/
│   ├── pyproject.toml
│   ├── alembic/
│   ├── app/
│   │   ├── main.py
│   │   ├── config.py          # 환경변수 (pydantic-settings)
│   │   ├── db.py
│   │   ├── models/            # SQLAlchemy 모델
│   │   ├── schemas/           # 요청/응답 검증 (pydantic)
│   │   ├── api/               # 라우터 (auth, users, photos, categories, social, notifications)
│   │   ├── services/
│   │   │   ├── authz.py       # ★ 권한 검사의 단일 출처
│   │   │   ├── images.py      # 검증·재인코딩·EXIF 처리
│   │   │   ├── ai.py          # Claude 호출 + 응답 검증
│   │   │   └── storage.py     # S3(SeaweedFS), 서명 URL
│   │   └── core/
│   │       ├── security.py    # argon2, JWT
│   │       └── ratelimit.py
│   └── tests/
│       ├── test_authz_matrix.py   # ★ 권한 매트릭스 전수 테스트
│       ├── test_upload_security.py
│       └── ...
└── frontend/
    ├── package.json
    └── src/
        ├── api/               # API 클라이언트, 토큰 재발급
        ├── pages/             # Splash, Login, Calendar, DayDetail, Upload, Friends, Feed, Notifications
        ├── components/
        └── styles/            # 사이다 테마 토큰
```
