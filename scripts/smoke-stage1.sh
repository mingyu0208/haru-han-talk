#!/usr/bin/env bash
# 1단계 통합 점검: 실제 컨테이너를 띄우고 보안 기본값을 확인한다.
# 사용: ./scripts/smoke-stage1.sh   (먼저 ./scripts/init-env.sh 로 .env 생성)
set -uo pipefail
cd "$(dirname "$0")/.."
set -a; . ./.env; set +a

PASS=0; FAIL=0
check() { # 이름, 명령
  if eval "$2" >/dev/null 2>&1; then echo "  [통과] $1"; PASS=$((PASS+1));
  else echo "  [실패] $1"; FAIL=$((FAIL+1)); fi
}

echo "컨테이너 시작..."
docker compose up -d --build --wait >/dev/null 2>&1 || { docker compose ps; docker compose logs --tail 30; exit 1; }

BASE=http://127.0.0.1:8080
echo "1) 동작"
check "GET /api/v1/health → 200"        "curl -fsS $BASE/api/v1/health"
check "GET /api/v1/health/ready → 200 (DB·Redis·저장소 연결)" "curl -fsS $BASE/api/v1/health/ready"
check "마이그레이션 완료(app.alembic_version=0001)" \
  "docker compose exec -T db psql -U postgres -d haru -tAc 'select version_num from app.alembic_version' | grep -qx 0001"

echo "2) 네트워크 노출"
check "외부(호스트)에 열린 포트는 nginx 8080 하나뿐" \
  "[ \"\$(docker compose ps --format '{{.Service}} {{.Ports}}' | grep -- '->' | awk '{print \$1}')\" = nginx ]"
check "nginx 포트는 127.0.0.1 에만 바인딩" "docker compose ps --format '{{.Ports}}' | grep -q '127.0.0.1:8080->'"
check "nginx 버전 숨김(server_tokens off)" "! curl -sI $BASE/api/v1/health | grep -qi 'server: nginx/'"
check "60MB 요청은 nginx가 413으로 차단(한도 55MB)" \
  "[ \"\$(head -c 62914560 /dev/zero | curl -s -o /dev/null -w '%{http_code}' -X POST --data-binary @- $BASE/api/v1/health)\" = 413 ]"

echo "3) DB 최소 권한"
APP="postgresql://haru_app:${DB_APP_PASSWORD}@localhost:5432/haru"
check "앱 계정은 테이블 생성 불가" "! docker compose exec -T db psql '$APP' -c 'create table app.x(i int)'"
check "앱 계정은 public 스키마에도 생성 불가" "! docker compose exec -T db psql '$APP' -c 'create table public.x(i int)'"
check "앱 계정은 슈퍼유저가 아님" \
  "docker compose exec -T db psql -U postgres -d haru -tAc \"select rolsuper from pg_roles where rolname='haru_app'\" | grep -qx f"
check "백엔드 컨테이너에 소유자/슈퍼유저 비밀번호 없음" \
  "! docker compose exec -T backend env | grep -E 'MIGRATION_DATABASE_URL|POSTGRES_PASSWORD|DB_OWNER_PASSWORD'"
check "백엔드는 root가 아닌 사용자로 실행" "[ \"\$(docker compose exec -T backend id -u)\" != 0 ]"

echo "4) 비밀값 관리"
check ".env 는 git 무시 대상" "git check-ignore -q .env"
check ".env 는 git에 추적되지 않음" "[ -z \"\$(git ls-files .env)\" ]"
check "Redis는 비밀번호 없이 접근 불가" \
  "docker compose exec -T redis redis-cli ping 2>&1 | grep -q NOAUTH"
check "저장소(S3)는 잘못된 키로 접근 불가" \
  "docker compose exec -T backend python -c \"import boto3,sys; c=boto3.client('s3',endpoint_url='http://storage:8333',aws_access_key_id='x',aws_secret_access_key='y',region_name='us-east-1'); 
try:
    c.list_buckets(); sys.exit(1)
except Exception: sys.exit(0)\""

echo "결과: 통과 $PASS / 실패 $FAIL"
[ "$FAIL" -eq 0 ]
