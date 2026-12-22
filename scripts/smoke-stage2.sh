#!/usr/bin/env bash
# 2단계 통합 점검: nginx → 백엔드 → 실제 Redis/DB 경로로 인증 보안 동작을 확인한다.
# 사용: ./scripts/smoke-stage2.sh   (먼저 ./scripts/smoke-stage1.sh 가 통과해야 한다)
set -uo pipefail
cd "$(dirname "$0")/.."
set -a; . ./.env; set +a

PASS=0; FAIL=0
check() { # 이름, 명령
  if eval "$2" >/dev/null 2>&1; then echo "  [통과] $1"; PASS=$((PASS+1));
  else echo "  [실패] $1"; FAIL=$((FAIL+1)); fi
}

docker compose up -d --build --wait >/dev/null 2>&1 || { docker compose ps; docker compose logs --tail 30; exit 1; }
# 개발용 점검이라 이전 실행이 남긴 rate limit 기록을 지우고 시작한다(Redis는 영속 저장도 안 함).
docker compose exec -T redis sh -c 'redis-cli -a "$REDIS_PASSWORD" --no-auth-warning --scan --pattern "rl:*" | xargs -r redis-cli -a "$REDIS_PASSWORD" --no-auth-warning del' >/dev/null

API=http://127.0.0.1:8080/api/v1/auth
H="smoke_$(date +%s | tail -c 9)"
PW="smoke-test-pass-$RANDOM-$RANDOM"
TMP=$(mktemp -d); trap 'rm -rf "$TMP"' EXIT
post() { # 경로, json, [추가 curl 인자...] → 상태코드 출력, 헤더/본문은 $TMP/h, $TMP/b
  local path=$1 body=$2; shift 2
  curl -s -o "$TMP/b" -D "$TMP/h" -w '%{http_code}' -X POST "$API$path" \
    -H 'Content-Type: application/json' --data "$body" "$@"
}
cookie() { grep -i '^set-cookie: refresh_token=' "$TMP/h" | sed -E 's/^[^=]*=([^;]*).*/\1/' | tr -d '\r'; }
login_json="{\"handle\":\"$H\",\"password\":\"$PW\"}"

echo "1) 가입·로그인"
check "회원가입 201" "[ \"\$(post /signup '{\"handle\":\"$H\",\"display_name\":\"점검\",\"password\":\"$PW\"}')\" = 201 ]"
check "DB에는 argon2id 해시만 저장(평문 없음)" \
  "docker compose exec -T db psql -U postgres -d haru -tAc \"select password_hash from app.users where handle='$H'\" | grep -q '^\\\$argon2id\\\$' && ! docker compose exec -T db psql -U postgres -d haru -tAc \"select row_to_json(u) from app.users u where handle='$H'\" | grep -qF '$PW'"
check "로그인 200" "[ \"\$(post /login '$login_json')\" = 200 ]"
check "리프레시 쿠키: HttpOnly; Secure; SameSite=Strict; Path=/api/v1/auth" \
  "grep -i '^set-cookie: refresh_token=' $TMP/h | grep -i httponly | grep -i secure | grep -i 'samesite=strict' | grep -qi 'path=/api/v1/auth'"
RT1=$(cookie)

echo "2) 재발급"
check "X-Requested-With 없으면 403" "[ \"\$(post /refresh '' -H 'Cookie: refresh_token=$RT1')\" = 403 ]"
check "재발급 200 + 새 토큰" "[ \"\$(post /refresh '' -H 'Cookie: refresh_token=$RT1' -H 'X-Requested-With: x')\" = 200 ]"
RT2=$(cookie)
sleep 11  # 교체 직후 10초 안의 재시도는 끊긴 응답으로 보고 허용한다(SECURITY.md 2-9). 그 뒤의 재사용을 본다
check "이미 쓴 토큰 재사용 → 401 REFRESH_TOKEN_REUSED" \
  "[ \"\$(post /refresh '' -H 'Cookie: refresh_token=$RT1' -H 'X-Requested-With: x')\" = 401 ] && grep -q REFRESH_TOKEN_REUSED $TMP/b"
check "재사용 탐지 후 최신 토큰도 무효(가족 전체 폐기)" \
  "[ \"\$(post /refresh '' -H 'Cookie: refresh_token=$RT2' -H 'X-Requested-With: x')\" = 401 ]"

echo "3) 무차별 대입 방어 (실제 Redis)"
for i in 1 2 3 4 5; do  # 틀린 비밀번호 5번, 매번 X-Forwarded-For를 바꿔 다른 사람인 척한다
  post /login "{\"handle\":\"$H\",\"password\":\"wrong-$i\"}" -H "X-Forwarded-For: 10.9.9.$i" -H "X-Real-IP: 10.9.9.$i" >/dev/null
done
check "6번째는 비밀번호가 맞고 XFF를 위조해도 429" \
  "[ \"\$(post /login '$login_json' -H 'X-Forwarded-For: 203.0.113.7' -H 'X-Real-IP: 203.0.113.7')\" = 429 ]"
check "rate limit 기록이 실제 Redis에 있음" \
  "docker compose exec -T redis sh -c 'redis-cli -a \"\$REDIS_PASSWORD\" --no-auth-warning --scan --pattern \"rl:login:*\"' | grep -q ."
check "없는 아이디와 틀린 비밀번호의 응답 코드가 같음(401)" \
  "[ \"\$(post /login '{\"handle\":\"nobody_x1\",\"password\":\"wrong-pass-1\"}')\" = 401 ] && grep -q INVALID_CREDENTIALS $TMP/b"

echo "결과: 통과 $PASS / 실패 $FAIL"
[ "$FAIL" -eq 0 ]
