#!/usr/bin/env bash
# 4단계 통합 점검: nginx → 백엔드 → 실제 저장소(SeaweedFS)로 업로드·서명 URL·무단 접근을 확인한다.
# 사용: ./scripts/smoke-stage4.sh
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

BASE=http://localhost:8080
API=$BASE/api/v1
PW="smoke-test-pass-$RANDOM-$RANDOM"
H="sm4_$(date +%s | tail -c 7)"
TMP=$(mktemp -d); trap 'rm -rf "$TMP"' EXIT
# Windows(Git Bash)의 curl은 /tmp 경로를 못 읽으므로 -F 파일 경로만 Windows 형식으로 바꾼다.
FTMP=$TMP; command -v cygpath >/dev/null && FTMP=$(cygpath -m "$TMP")

curl -s -X POST "$API/auth/signup" -H 'Content-Type: application/json' \
  --data "{\"handle\":\"$H\",\"display_name\":\"점검\",\"password\":\"$PW\"}" >/dev/null
TOKEN=$(curl -s -X POST "$API/auth/login" -H 'Content-Type: application/json' \
  --data "{\"handle\":\"$H\",\"password\":\"$PW\"}" | sed -E 's/.*"access_token":"([^"]+)".*/\1/')
AUTH="Authorization: Bearer $TOKEN"

# GPS·촬영일이 든 테스트 사진을 백엔드 컨테이너의 Pillow로 만든다(호스트에 Python 불필요).
docker compose exec -T backend python - > "$TMP/gps.jpg" <<'PY'
import io, sys
from PIL import Image
exif = Image.Exif()
exif.get_ifd(0x8769)[0x9003] = "2026:11:30 12:00:00"
exif.get_ifd(0x8825).update({1: "N", 2: (37.0, 33.0, 59.0), 3: "E", 4: (126.0, 58.0, 41.0)})
buf = io.BytesIO(); Image.new("RGB", (64, 48), (255, 0, 0)).save(buf, "JPEG", exif=exif.tobytes())
sys.stdout.buffer.write(buf.getvalue())
PY
# 내용은 무해한 PHP(웹셸 패턴은 백신이 파일 읽기를 막아 점검이 엉뚱하게 실패함)
printf '<?php echo 1; ?>' > "$TMP/shell.jpg"

echo "1) 업로드"
check "GPS 사진 업로드 → 201" \
  "[ \"\$(curl -s -o $TMP/up.json -w '%{http_code}' -X POST $API/photos -H '$AUTH' -F 'files=@$FTMP/gps.jpg;type=image/jpeg')\" = 201 ]"
PID=$(sed -E 's/.*"id":"([^"]+)".*/\1/' "$TMP/up.json")
check ".jpg로 이름만 바꾼 PHP → 400" \
  "[ \"\$(curl -s -o /dev/null -w '%{http_code}' -X POST $API/photos -H '$AUTH' -F 'files=@$FTMP/shell.jpg;type=image/jpeg')\" = 400 ]"

echo "2) 서명 URL과 저장본"
curl -s "$API/photos/$PID" -H "$AUTH" > "$TMP/photo.json"
IMG=$(sed -E 's/.*"image_url":"([^"]+)".*/\1/' "$TMP/photo.json" | sed 's/\\u0026/\&/g')
check "서명 URL로 사진 받기 → 200 image/jpeg" \
  "curl -s -o $TMP/stored.jpg -D $TMP/h -w '%{http_code}' '$IMG' | grep -qx 200 && grep -qi '^content-type: image/jpeg' $TMP/h"
check "저장본에 EXIF(GPS) 없음" "[ -s $TMP/stored.jpg ] && ! grep -qa Exif $TMP/stored.jpg"
check "원본에는 EXIF가 있었음(점검 자체가 유효한지)" "grep -qa Exif $TMP/gps.jpg"

echo "3) 무단 접근"
KEY=$(echo "$IMG" | sed -E 's#.*/haru-photos/([0-9a-f]{32}).*#\1#')
check "서명 없이 같은 사진 → 403" "[ \"\$(curl -s -o /dev/null -w '%{http_code}' $BASE/haru-photos/$KEY)\" = 403 ]"
check "서명 위조(값 변경) → 403" \
  "[ \"\$(curl -s -o /dev/null -w '%{http_code}' \"\$(echo '$IMG' | sed -E 's/(X-Amz-Signature=)[0-9a-f]/\\10/; s/(X-Amz-Signature=)0([0-9a-f])/\\11\\2/')\")\" = 403 ]"
check "버킷 목록은 저장소까지 가지 않음(파일 목록 노출 없음)"   "! curl -s $BASE/haru-photos/ | grep -qiE 'ListBucketResult|<Key>'"
check "저장소에 PUT 시도 → 403" \
  "[ \"\$(curl -s -o /dev/null -w '%{http_code}' -X PUT --data x '$IMG')\" = 403 ]"
check "저장소 포트는 외부에 없음" "! docker compose ps --format '{{.Service}} {{.Ports}}' | grep storage | grep -q -- '->'"

echo "결과: 통과 $PASS / 실패 $FAIL"
[ "$FAIL" -eq 0 ]
