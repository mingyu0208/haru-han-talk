#!/usr/bin/env bash
# 9단계 통합 점검: 전체 공개 피드에 public만 나오고, 차단 관계 사진은 빠지는지 (nginx 경유).
# 사용: ./scripts/smoke-stage9.sh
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
O="sm9o_$TS"; V="sm9v_$TS"
TO=$(token $O); TV=$(token $V)

docker compose exec -T backend python - > "$TMP/p.jpg" <<'PY'
import io, sys
from PIL import Image
buf = io.BytesIO(); Image.new("RGB", (16, 16), (1, 200, 90)).save(buf, "JPEG"); sys.stdout.buffer.write(buf.getvalue())
PY
CAT=$(curl -s "$API/me/categories" -H "Authorization: Bearer $TO" | tr '{' '\n' | grep '"name":"등산"' | json id)
post() { # 공개범위 → 사진 id
  local id; id=$(curl -s -X POST "$API/photos" -H "Authorization: Bearer $TO" -F "files=@$FTMP/p.jpg;type=image/jpeg" | json id)
  curl -s -X POST "$API/photos/$id/confirm" -H "Authorization: Bearer $TO" -H 'Content-Type: application/json' \
    --data "{\"label\":\"$1\",\"category_ids\":[\"$CAT\"],\"taken_date\":\"2026-11-22\",\"visibility\":\"$1\"}" >/dev/null
  echo "$id"
}
PUB=$(post public); FOL=$(post followers)
feed() { curl -s "$API/feed/public?limit=50" -H "Authorization: Bearer $TV"; }

check "전체 공개 사진은 피드에 있음" "feed | grep -q $PUB"
check "친구 공개 사진은 피드에 없음" "! feed | grep -q $FOL"
check "잘못된 커서 → 400" "[ \"\$(curl -s -o /dev/null -w '%{http_code}' '$API/feed/public?cursor=garbage' -H 'Authorization: Bearer $TV')\" = 400 ]"
curl -s -X POST "$API/users/$V/block" -H "Authorization: Bearer $TO" >/dev/null
check "차단하면 상대 피드에서 내 사진이 빠짐" "! feed | grep -q $PUB"

echo "결과: 통과 $PASS / 실패 $FAIL"
[ "$FAIL" -eq 0 ]
