#!/usr/bin/env bash
# 3단계 통합 점검: nginx 경유로 카테고리 권한을 확인한다.
# 사용: ./scripts/smoke-stage3.sh
set -uo pipefail
cd "$(dirname "$0")/.."
set -a; . ./.env; set +a

PASS=0; FAIL=0
check() { # 이름, 명령
  if eval "$2" >/dev/null 2>&1; then echo "  [통과] $1"; PASS=$((PASS+1));
  else echo "  [실패] $1"; FAIL=$((FAIL+1)); fi
}

docker compose up -d --build --wait >/dev/null 2>&1 || { docker compose ps; docker compose logs --tail 30; exit 1; }
docker compose exec -T redis sh -c 'redis-cli -a "$REDIS_PASSWORD" --no-auth-warning --scan --pattern "rl:*" | xargs -r redis-cli -a "$REDIS_PASSWORD" --no-auth-warning del' >/dev/null

API=http://127.0.0.1:8080/api/v1
PW="smoke-test-pass-$RANDOM-$RANDOM"
TS=$(date +%s | tail -c 7)
token() { # 아이디 → 액세스 토큰
  curl -s -X POST "$API/auth/signup" -H 'Content-Type: application/json' \
    --data "{\"handle\":\"$1\",\"display_name\":\"점검\",\"password\":\"$PW\"}" >/dev/null
  curl -s -X POST "$API/auth/login" -H 'Content-Type: application/json' \
    --data "{\"handle\":\"$1\",\"password\":\"$PW\"}" | sed -E 's/.*"access_token":"([^"]+)".*/\1/'
}
A=$(token "sm3a_$TS"); B=$(token "sm3b_$TS")
list() { curl -s "$API/me/categories" -H "Authorization: Bearer $1"; }
id_of() { list "$1" | tr '{' '\n' | grep "\"name\":\"$2\"" | sed -E 's/.*"id":"([^"]+)".*/\1/'; }
code() { curl -s -o /dev/null -w '%{http_code}' "$@"; }

echo "1) 기본 카테고리"
check "가입하면 카테고리 7개" "[ \"\$(list $A | grep -o '\"id\"' | wc -l)\" = 7 ]"
PIZZA=$(id_of "$A" 피자); SYS=$(id_of "$A" 미분류)

echo "2) 권한"
check "남의 카테고리 삭제 → 404" "[ \"\$(code -X DELETE $API/me/categories/$PIZZA -H 'Authorization: Bearer $B')\" = 404 ]"
check "남의 카테고리 이름 변경 → 404" \
  "[ \"\$(code -X PATCH $API/me/categories/$PIZZA -H 'Authorization: Bearer $B' -H 'Content-Type: application/json' --data '{\"name\":\"x\"}')\" = 404 ]"
check "토큰 없이 목록 → 401" "[ \"\$(code $API/me/categories)\" = 401 ]"
check "미분류 삭제 → 400" "[ \"\$(code -X DELETE $API/me/categories/$SYS -H 'Authorization: Bearer $A')\" = 400 ]"
check "내 카테고리 삭제 → 204" "[ \"\$(code -X DELETE $API/me/categories/$PIZZA -H 'Authorization: Bearer $A')\" = 204 ]"

echo "결과: 통과 $PASS / 실패 $FAIL"
[ "$FAIL" -eq 0 ]
