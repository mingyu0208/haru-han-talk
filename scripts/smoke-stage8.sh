#!/usr/bin/env bash
# 8단계 통합 점검: 좋아요·댓글 권한(친구만), 스크립트 댓글이 JSON 글자로만 반환, 알림·차단 (nginx 경유).
# 사용: ./scripts/smoke-stage8.sh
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
O="sm8o_$TS"; F="sm8f_$TS"; X="sm8x_$TS"
TO=$(token $O); TF=$(token $F); TX=$(token $X)
code() { curl -s -o /dev/null -w '%{http_code}' "$@"; }

docker compose exec -T backend python - > "$TMP/p.jpg" <<'PY'
import io, sys
from PIL import Image
buf = io.BytesIO(); Image.new("RGB", (16, 16), (200, 9, 9)).save(buf, "JPEG"); sys.stdout.buffer.write(buf.getvalue())
PY
PID=$(curl -s -X POST "$API/photos" -H "Authorization: Bearer $TO" -F "files=@$FTMP/p.jpg;type=image/jpeg" | json id)
CAT=$(curl -s "$API/me/categories" -H "Authorization: Bearer $TO" | tr '{' '\n' | grep '"name":"피자"' | json id)
curl -s -X POST "$API/photos/$PID/confirm" -H "Authorization: Bearer $TO" -H 'Content-Type: application/json' \
  --data "{\"label\":\"공개\",\"category_ids\":[\"$CAT\"],\"taken_date\":\"2026-11-21\",\"visibility\":\"public\"}" >/dev/null
curl -s -X POST "$API/users/$O/follow" -H "Authorization: Bearer $TF" >/dev/null
RID=$(curl -s "$API/me/follow-requests" -H "Authorization: Bearer $TO" | json id)
curl -s -X POST "$API/me/follow-requests/$RID/accept" -H "Authorization: Bearer $TO" >/dev/null

echo "1) 권한"
check "모르는 사람: 공개 사진 좋아요 → 403" "[ \"\$(code -X PUT $API/photos/$PID/like -H 'Authorization: Bearer $TX')\" = 403 ]"
check "모르는 사람: 공개 사진 댓글 → 403" \
  "[ \"\$(code -X POST $API/photos/$PID/comments -H 'Authorization: Bearer $TX' -H 'Content-Type: application/json' --data '{\"body\":\"hi\"}')\" = 403 ]"
check "친구: 좋아요 → 200" "[ \"\$(code -X PUT $API/photos/$PID/like -H 'Authorization: Bearer $TF')\" = 200 ]"

echo "2) 스크립트 댓글"
printf '%s' '{"body":"<script>alert(1)</script>"}' > "$TMP/c.json"
check "친구: 스크립트 댓글 → 201" \
  "[ \"\$(code -X POST $API/photos/$PID/comments -H 'Authorization: Bearer $TF' -H 'Content-Type: application/json' --data-binary @$FTMP/c.json)\" = 201 ]"
curl -s -D "$TMP/h" "$API/photos/$PID/comments" -H "Authorization: Bearer $TO" > "$TMP/list.json"
check "댓글 목록은 JSON(Content-Type application/json)" "grep -qi '^content-type: application/json' $TMP/h"
check "nosniff + CSP default-src 'none' (브라우저가 HTML로 해석하지 않음)" \
  "grep -qi '^x-content-type-options: nosniff' $TMP/h && grep -qi \"^content-security-policy: default-src 'none'\" $TMP/h"
check "원문은 JSON 문자열 안의 글자로 그대로" "grep -qF '<script>alert(1)</script>' $TMP/list.json"

echo "3) 알림과 차단"
check "주인에게 좋아요·댓글 알림 도착" \
  "curl -s $API/me/notifications -H 'Authorization: Bearer $TO' | grep -q '\"type\":\"comment\"'"
curl -s -X POST "$API/users/$F/block" -H "Authorization: Bearer $TO" >/dev/null
check "차단하면 그 사람 알림이 목록에서 사라짐" \
  "! curl -s $API/me/notifications -H 'Authorization: Bearer $TO' | grep -q '\"type\":\"comment\"'"
check "차단당한 사람은 사진에 좋아요 불가(404)" "[ \"\$(code -X PUT $API/photos/$PID/like -H 'Authorization: Bearer $TF')\" = 404 ]"

echo "결과: 통과 $PASS / 실패 $FAIL"
[ "$FAIL" -eq 0 ]
