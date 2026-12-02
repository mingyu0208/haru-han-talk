#!/usr/bin/env bash
# 7단계 통합 점검: 팔로우 수락 → 친구 공개 사진 열람, 모르는 사람 차단, 차단 시 서로 안 보임 (nginx 경유).
# 사용: ./scripts/smoke-stage7.sh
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

API=http://localhost:8080/api/v1
PW="smoke-test-pass-$RANDOM-$RANDOM"
TS=$(date +%s | tail -c 7)
TMP=$(mktemp -d); trap 'rm -rf "$TMP"' EXIT
FTMP=$TMP; command -v cygpath >/dev/null && FTMP=$(cygpath -m "$TMP")
json() { sed -E "s/.*\"$1\":\"([^\"]+)\".*/\1/"; }
token() {
  curl -s -X POST "$API/auth/signup" -H 'Content-Type: application/json' \
    --data "{\"handle\":\"$1\",\"display_name\":\"점검\",\"password\":\"$PW\"}" >/dev/null
  curl -s -X POST "$API/auth/login" -H 'Content-Type: application/json' \
    --data "{\"handle\":\"$1\",\"password\":\"$PW\"}" | json access_token
}
O="sm7o_$TS"; F="sm7f_$TS"; X="sm7x_$TS"
TO=$(token $O); TF=$(token $F); TX=$(token $X)
code() { curl -s -o /dev/null -w '%{http_code}' "$@"; }

docker compose exec -T backend python - > "$TMP/p.jpg" <<'PY'
import io, sys
from PIL import Image
buf = io.BytesIO(); Image.new("RGB", (16, 16), (9, 9, 9)).save(buf, "JPEG"); sys.stdout.buffer.write(buf.getvalue())
PY
PID=$(curl -s -X POST "$API/photos" -H "Authorization: Bearer $TO" -F "files=@$FTMP/p.jpg;type=image/jpeg" | json id)
CAT=$(curl -s "$API/me/categories" -H "Authorization: Bearer $TO" | tr '{' '\n' | grep '"name":"러닝"' | json id)
curl -s -X POST "$API/photos/$PID/confirm" -H "Authorization: Bearer $TO" -H 'Content-Type: application/json' \
  --data "{\"label\":\"친구만\",\"category_ids\":[\"$CAT\"],\"taken_date\":\"2026-11-20\",\"visibility\":\"followers\"}" >/dev/null

echo "1) 팔로우 요청 전"
check "친구 공개 사진: 요청 전에는 404" "[ \"\$(code $API/photos/$PID -H 'Authorization: Bearer $TF')\" = 404 ]"
curl -s -X POST "$API/users/$O/follow" -H "Authorization: Bearer $TF" >/dev/null
check "요청만 보낸 상태(pending)에서도 404" "[ \"\$(code $API/photos/$PID -H 'Authorization: Bearer $TF')\" = 404 ]"

echo "2) 수락 후"
RID=$(curl -s "$API/me/follow-requests" -H "Authorization: Bearer $TO" | json id)
check "요청 받은 사람만 수락 가능(요청한 사람이 수락 시도 → 404)" \
  "[ \"\$(code -X POST $API/me/follow-requests/$RID/accept -H 'Authorization: Bearer $TF')\" = 404 ]"
check "주인이 수락 → 200" "[ \"\$(code -X POST $API/me/follow-requests/$RID/accept -H 'Authorization: Bearer $TO')\" = 200 ]"
check "친구는 친구 공개 사진 200" "[ \"\$(code $API/photos/$PID -H 'Authorization: Bearer $TF')\" = 200 ]"
check "모르는 사람은 여전히 404" "[ \"\$(code $API/photos/$PID -H 'Authorization: Bearer $TX')\" = 404 ]"
check "친구 달력에 표시" "curl -s '$API/users/$O/calendar?month=2026-11' -H 'Authorization: Bearer $TF' | grep -q 2026-11-20"

echo "3) 차단"
check "주인이 친구를 차단 → 204" "[ \"\$(code -X POST $API/users/$F/block -H 'Authorization: Bearer $TO')\" = 204 ]"
check "차단되면 사진 404" "[ \"\$(code $API/photos/$PID -H 'Authorization: Bearer $TF')\" = 404 ]"
check "차단되면 프로필도 없는 사용자(404)" "[ \"\$(code $API/users/$O -H 'Authorization: Bearer $TF')\" = 404 ]"
check "차단되면 검색에도 안 나옴" "[ \"\$(code '$API/users/search?handle=$O' -H 'Authorization: Bearer $TF')\" = 404 ]"
check "차단당한 쪽은 다시 팔로우 요청 불가" "[ \"\$(code -X POST $API/users/$O/follow -H 'Authorization: Bearer $TF')\" = 404 ]"

echo "결과: 통과 $PASS / 실패 $FAIL"
[ "$FAIL" -eq 0 ]
