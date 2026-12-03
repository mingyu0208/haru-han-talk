#!/usr/bin/env bash
# 연속 기록·저녁 알림 통합 점검(실제 스택: nginx → backend → DB, reminder 컨테이너).
# 사용: ./scripts/smoke-streak.sh
set -uo pipefail
cd "$(dirname "$0")/.."

PASS=0; FAIL=0
check() { # 이름, 명령
  if eval "$2" >/dev/null 2>&1; then echo "  [통과] $1"; PASS=$((PASS+1));
  else echo "  [실패] $1"; FAIL=$((FAIL+1)); fi
}

docker compose up -d --build --wait >/dev/null 2>&1 || { docker compose ps; exit 1; }
# 같은 IP 가입은 시간당 5회 제한 → 점검 전에 기록을 지운다(e2e.sh와 같은 방식)
docker compose exec -T redis sh -c 'redis-cli -a "$REDIS_PASSWORD" --no-auth-warning --scan --pattern "rl:*" | xargs -r redis-cli -a "$REDIS_PASSWORD" --no-auth-warning del' >/dev/null

API=http://localhost:8080/api/v1
U="sm_$(date +%s | tail -c 7)"; PW="smoke-pass-$RANDOM-$RANDOM-x"
curl -s -o /dev/null -X POST "$API/auth/signup" -H 'Content-Type: application/json' \
  -d "{\"handle\":\"$U\",\"display_name\":\"점검\",\"password\":\"$PW\"}"
TOKEN=$(curl -s -X POST "$API/auth/login" -H 'Content-Type: application/json' \
  -d "{\"handle\":\"$U\",\"password\":\"$PW\"}" | sed -E 's/.*"access_token":"([^"]+)".*/\1/')
AUTH="Authorization: Bearer $TOKEN"
KEY=$(curl -s "$API/push/key" -H "$AUTH" | sed -E 's/.*"public_key":"([^"]+)".*/\1/')

check "reminder 컨테이너 실행 중"                     "[ \"\$(docker compose ps reminder --format '{{.State}}')\" = running ]"
check "reminder 시작 로그(키 있음)"                    "docker compose logs reminder | grep -q '저녁 기록 알림 시작'"
check "GET /me/streak → 200, 오늘 미기록 0일"           "curl -fsS $API/me/streak -H '$AUTH' | grep -q '\"current\":0,\"best\":0,\"today_done\":false'"
check "GET /me/streak 로그인 없으면 401"                "[ \"\$(curl -s -o /dev/null -w '%{http_code}' $API/me/streak)\" = 401 ]"
check "GET /push/key → 65바이트 공개키(base64url)"      "python -c \"import base64,sys; k=sys.argv[1]; assert len(base64.urlsafe_b64decode(k+'='*(-len(k)%4)))==65\" '$KEY'"
check "구독: 허용 목록 밖 주소는 422(SSRF 방지)"         "[ \"\$(curl -s -o /dev/null -w '%{http_code}' -X POST $API/me/push-subscriptions -H '$AUTH' -H 'Content-Type: application/json' -d '{\"endpoint\":\"https://169.254.169.254/x\",\"keys\":{\"p256dh\":\"a\",\"auth\":\"b\"}}')\" = 422 ]"
check "구독: FCM 주소 204 → 해지 204"                   "[ \"\$(curl -s -o /dev/null -w '%{http_code}' -X POST $API/me/push-subscriptions -H '$AUTH' -H 'Content-Type: application/json' -d '{\"endpoint\":\"https://fcm.googleapis.com/fcm/send/smoke-$U\",\"keys\":{\"p256dh\":\"a\",\"auth\":\"b\"}}')\" = 204 ] && [ \"\$(curl -s -o /dev/null -w '%{http_code}' -X DELETE $API/me/push-subscriptions -H '$AUTH' -H 'Content-Type: application/json' -d '{\"endpoint\":\"https://fcm.googleapis.com/fcm/send/smoke-$U\"}')\" = 204 ]"
check "sw.js에 푸시 표시·알림 클릭 처리"                 "curl -fsS http://localhost:8080/sw.js | grep -q 'notificationclick' && curl -fsS http://localhost:8080/sw.js | grep -q 'showNotification'"
check "축하 화면 경로(/streak)도 index.html"             "curl -fsS http://localhost:8080/streak | grep -q '<div id=\"root\">'"
check "CSP connect-src 'self' 그대로(푸시 서버 직접 연결 없음)" "curl -sI http://localhost:8080/ | grep -qi \"connect-src 'self';\""

echo "결과: 통과 $PASS / 실패 $FAIL"
[ "$FAIL" -eq 0 ]
