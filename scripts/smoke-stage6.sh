#!/usr/bin/env bash
# 6단계 통합 점검: 확정 → 달력 → 숨김/해제 → 삭제(실제 저장소 파일까지 사라지는지) 를 nginx 경유로 확인한다.
# 사용: ./scripts/smoke-stage6.sh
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
OWNER="sm6o_$TS"; A=$(token "$OWNER"); B=$(token "sm6v_$TS")

docker compose exec -T backend python - > "$TMP/p.jpg" <<'PY'
import io, sys
from PIL import Image
exif = Image.Exif(); exif.get_ifd(0x8769)[0x9003] = "2026:11:15 12:00:00"
buf = io.BytesIO(); Image.new("RGB", (32, 32), (0, 128, 255)).save(buf, "JPEG", exif=exif.tobytes())
sys.stdout.buffer.write(buf.getvalue())
PY
PID=$(curl -s -X POST "$API/photos" -H "Authorization: Bearer $A" -F "files=@$FTMP/p.jpg;type=image/jpeg" | json id)
CAT=$(curl -s "$API/me/categories" -H "Authorization: Bearer $A" | tr '{' '\n' | grep '"name":"햄버거"' | json id)
cal() { curl -s "$API/users/$OWNER/calendar?month=2026-11" -H "Authorization: Bearer $1"; }

echo "1) 확정과 달력"
check "확정 전(draft)은 달력에 없음" "cal $A | grep -q '\"days\":\[\]'"
check "확정 → 200" "[ \"\$(curl -s -o /dev/null -w '%{http_code}' -X POST $API/photos/$PID/confirm -H 'Authorization: Bearer $A' -H 'Content-Type: application/json' --data '{\"label\":\"점검\",\"category_ids\":[\"$CAT\"],\"taken_date\":\"2026-11-15\",\"visibility\":\"public\"}')\" = 200 ]"
check "확정 후 내 달력 11-15에 표시" "cal $A | grep -q '2026-11-15'"
check "전체 공개라 다른 사람 달력에도 표시" "cal $B | grep -q '2026-11-15'"

echo "2) 숨김"
curl -s -X POST "$API/photos/$PID/hide" -H "Authorization: Bearer $A" >/dev/null
check "숨기면 다른 사람에게 안 보임(달력)" "cal $B | grep -q '\"days\":\[\]'"
check "숨기면 다른 사람이 사진 id로 조회해도 404" "[ \"\$(curl -s -o /dev/null -w '%{http_code}' $API/photos/$PID -H 'Authorization: Bearer $B')\" = 404 ]"
check "해제하면 원래 공개범위(public) 복원" "curl -s -X POST $API/photos/$PID/unhide -H 'Authorization: Bearer $A' | grep -q '\"visibility\":\"public\"'"

echo "3) 삭제"
IMG=$(curl -s "$API/photos/$PID" -H "Authorization: Bearer $A" | json image_url | sed 's/\\u0026/\&/g')
check "삭제 전 서명 URL로 파일 받기 200" "[ \"\$(curl -s -o /dev/null -w '%{http_code}' '$IMG')\" = 200 ]"
check "남이 삭제 시도 → 404" "[ \"\$(curl -s -o /dev/null -w '%{http_code}' -X DELETE $API/photos/$PID -H 'Authorization: Bearer $B')\" = 404 ]"
check "주인이 삭제 → 204" "[ \"\$(curl -s -o /dev/null -w '%{http_code}' -X DELETE $API/photos/$PID -H 'Authorization: Bearer $A')\" = 204 ]"
check "삭제 후 같은 서명 URL로도 파일 없음(저장소에서 즉시 삭제)" "[ \"\$(curl -s -o /dev/null -w '%{http_code}' '$IMG')\" != 200 ]"

echo "결과: 통과 $PASS / 실패 $FAIL"
[ "$FAIL" -eq 0 ]
