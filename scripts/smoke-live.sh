#!/usr/bin/env bash
# 공개 주소(터널) 점검: 바깥에서 https로 들어와 화면·API·사진 경로가 되고, 운영 모드로 켜졌는지.
# 사용: ./scripts/smoke-live.sh            (.env.live 의 PUBLIC_BASE_URL 을 점검)
set -uo pipefail
cd "$(dirname "$0")/.."

PASS=0; FAIL=0
check() { # 이름, 명령
  if eval "$2" >/dev/null 2>&1; then echo "  [통과] $1"; PASS=$((PASS+1));
  else echo "  [실패] $1"; FAIL=$((FAIL+1)); fi
}

[ -f .env.live ] || { echo ".env.live 가 없습니다. ./scripts/go-live.sh 를 먼저 실행하세요." >&2; exit 1; }
BASE=$(grep -E '^PUBLIC_BASE_URL=' .env.live | cut -d= -f2-)
echo "점검 주소: $BASE"
LIVE="docker compose -p haru-live --env-file .env.live -f docker-compose.yml -f docker-compose.live.yml"

check "공개 주소가 https"                        "[[ \"$BASE\" == https://* ]]"
check "GET / → 웹 화면"                          "curl -fsS --max-time 20 $BASE/ | grep -q '<div id=\"root\">'"
check "API 살아 있음(/api/v1/health)"            "curl -fsS --max-time 20 $BASE/api/v1/health | grep -q ok"
check "DB·Redis·저장소 준비됨(/health/ready)"     "curl -fsS --max-time 20 $BASE/api/v1/health/ready | grep -q ok"
check "운영 모드: API 문서(/api/v1/openapi.json) 닫힘" "[ \"\$(curl -s -o /dev/null -w '%{http_code}' --max-time 20 $BASE/api/v1/openapi.json)\" = 404 ]"
check "운영 모드: 준비 상태에 내부 정보 없음"     "! curl -s --max-time 20 $BASE/api/v1/health/ready | grep -q checks"
check "보안 헤더(CSP) 그대로"                     "curl -sI --max-time 20 $BASE/ | grep -qi \"content-security-policy:.*frame-ancestors 'none'\""
check "없앤 기능의 주소가 닫힘(피드·메신저)"       "[ \"\$(curl -s -o /dev/null -w '%{http_code}' --max-time 20 $BASE/api/v1/feed/public)\" = 404 ] && [ \"\$(curl -s -o /dev/null -w '%{http_code}' --max-time 20 $BASE/api/v1/chats)\" = 404 ]"
check "내 컴퓨터 포트를 바깥에 열지 않음(nginx 포트 없음)" "[ -z \"\$($LIVE port nginx 8080 2>/dev/null)\" ]"
check "개발용 DB와 분리(haru-live 전용 볼륨)"     "docker volume inspect haru-live_db-data"

echo "결과: 통과 $PASS / 실패 $FAIL"
[ "$FAIL" -eq 0 ]
