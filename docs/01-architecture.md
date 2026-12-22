# 01. 시스템 구조

## 1. 전체 구조도

```mermaid
flowchart LR
    Web["React 웹 / PWA<br/>(모바일 브라우저)"]

    subgraph Server["Docker Compose"]
        Nginx["Nginx<br/>정적 파일 · 요청 크기 제한<br/>보안 헤더"]
        API["FastAPI<br/>인증 · 인가 · 업로드 처리"]
        PG[("PostgreSQL<br/>사용자·사진 메타데이터")]
        Redis[("Redis<br/>Rate limit")]
        S3[("SeaweedFS (S3 호환)<br/>비공개 버킷<br/>재인코딩된 이미지")]
    end

    Web -- HTTPS --> Nginx
    Nginx --> API
    API --> PG
    API --> Redis
    API -- 업로드 --> S3
    Nginx -- 서명 URL(5분)로 이미지 조회 --> S3
```

외부로 나가는 연결은 없다(AI·소셜 로그인·푸시를 없앰).

**핵심 원칙**
- 이미지 버킷은 **비공개**다. 클라이언트는 API가 권한 검사 후 발급한 **5분짜리 서명 URL**로만 이미지를 본다. URL이 유출돼도 5분 뒤 무효.
- 클라이언트가 보낸 `user_id`로 "나"를 판단하지 않는다. "나"는 항상 액세스 토큰에서 꺼낸다.

## 2. 업로드 → 확정 흐름

1. `POST /photos`(최대 5장): 매직바이트·용량·픽셀 수 검증 → EXIF 촬영일 추출 → 회전 보정 → 메타데이터 제거 재인코딩 → 무작위 키로 저장 → `draft`
2. `POST /photos/{id}/confirm`: 사용자가 이름·카테고리·날짜·공개 범위를 정하면 `published`

- `draft` 사진은 주인만 볼 수 있다. 올리기 화면을 닫으면 확정하지 않은 사진은 지운다.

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
