# 하루한톡!

하루 한 장 사진으로 달력을 채우고, 친구와 서로의 달력을 보며 좋아요·댓글을 남기는 사진 일기 앱. 내 방과 캐릭터도 꾸밀 수 있다.
개인 프로젝트이자 **보안 설계 포트폴리오**다. 보안 결정과 근거는 [SECURITY.md](SECURITY.md)에 있다.

## 문서

| 문서 | 내용 |
|---|---|
| [요구사항](docs/00-requirements.md) | 확정된 결정 기록 |
| [시스템 구조](docs/01-architecture.md) | 구조도, 업로드 흐름, 권한 매트릭스 |
| [ERD](docs/02-erd.md) | 테이블, 제약조건, 인덱스 |
| [API 명세](docs/03-api.md) | 엔드포인트와 권한 조건 |
| [구현 계획](docs/04-plan.md) | 단계별 완료 기준 |
| [화면 시안](docs/05-design.md) | Figma 링크, 디자인 토큰 |

## 실행 (개발 환경)

필요: Docker (Compose 포함), Python 3.12 + [uv](https://docs.astral.sh/uv/) (테스트 실행 시)

1. 비밀값이 채워진 `.env` 만들기 (무작위 값 자동 생성, 권한 600)

   ```bash
   ./scripts/init-env.sh
   ```

2. 전체 실행

   ```bash
   docker compose up -d --build --wait
   ```

3. 확인 → `{"status":"ok", ...}`

   ```bash
   curl http://127.0.0.1:8080/api/v1/health/ready
   ```

4. 종료 (`-v`를 붙이면 DB·사진 데이터까지 삭제)

   ```bash
   docker compose down
   ```

### 예시 화면 채우기 (개발용)

회원 4명과 사진·친구·댓글·방을 넣는다. localhost에만 실행되고, 비밀번호는 끝에 한 번 출력된다.

```bash
cd backend && uv run python ../scripts/seed-demo.py <사진 폴더>
```

## 테스트

단위 테스트 (컨테이너 없이 실행):

```bash
cd backend && uv sync && uv run pytest
```

통합 점검 (컨테이너를 띄우고 포트 노출·DB 권한·비밀값 관리 확인):

```bash
./scripts/smoke-stage1.sh
```

## 구성

| 서비스 | 역할 | 외부 노출 |
|---|---|---|
| nginx | 유일한 입구, 요청 크기 제한 | `127.0.0.1:8080` |
| backend | FastAPI | 없음 |
| migrate | DB 마이그레이션 1회 실행 후 종료 | 없음 |
| db | PostgreSQL 16 | 없음 |
| redis | Rate limit 저장소 | 없음 |
| storage | SeaweedFS (S3 호환 사진 저장소) | 없음 |
