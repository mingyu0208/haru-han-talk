#!/usr/bin/env bash
# 10단계 통합 점검: nginx가 웹 화면을 내보내고, 보안 헤더(CSP 등)를 붙이는지.
# 사용: ./scripts/smoke-stage10.sh
set -uo pipefail
cd "$(dirname "$0")/.."

PASS=0; FAIL=0
check() { # 이름, 명령
  if eval "$2" >/dev/null 2>&1; then echo "  [통과] $1"; PASS=$((PASS+1));
  else echo "  [실패] $1"; FAIL=$((FAIL+1)); fi
}

docker compose up -d --build --wait >/dev/null 2>&1 || { docker compose ps; docker compose logs --tail 30; exit 1; }

BASE=http://localhost:8080
H=$(mktemp); trap 'rm -f "$H"' EXIT
curl -s -D "$H" -o /dev/null "$BASE/"
JS=$(curl -s "$BASE/" | grep -o '/assets/index-[^"]*\.js' | head -1)

check "GET / → 200 HTML(웹 화면)"                   "curl -fsS $BASE/ | grep -q '<div id=\"root\">'"
check "화면 경로(/friends)도 index.html로 응답"      "curl -fsS $BASE/friends | grep -q '<div id=\"root\">'"
check "CSP: script-src 'self' (인라인 스크립트 금지)" "grep -qi \"content-security-policy:.*script-src 'self';\" $H"
check "CSP: frame-ancestors 'none'"                  "grep -qi \"content-security-policy:.*frame-ancestors 'none'\" $H"
check "CSP: object-src 'none', base-uri 'none'"      "grep -qi \"object-src 'none'; base-uri 'none'\" $H"
check "CSP: Trusted Types 강제"                       "grep -qi \"require-trusted-types-for 'script'\" $H"
check "X-Frame-Options DENY"                          "grep -qi '^x-frame-options: DENY' $H"
check "X-Content-Type-Options nosniff"                "grep -qi '^x-content-type-options: nosniff' $H"
check "COEP require-corp + CORP same-origin (11단계)"   "grep -qi '^cross-origin-embedder-policy: require-corp' $H && grep -qi '^cross-origin-resource-policy: same-origin' $H"
check "index.html은 캐시하지 않음"                    "grep -qi '^cache-control: no-cache' $H"
check "index.html에 인라인 스크립트 없음"             "! curl -s $BASE/ | grep -q '<script>'"
check "해시 붙은 JS는 오래 캐시 + CSP 유지"           "curl -sI $BASE$JS | grep -qi 'immutable' && curl -sI $BASE$JS | grep -qi 'content-security-policy'"
check "JS 번들에 소스맵 없음"                         "[ \"\$(curl -s -o /dev/null -w '%{http_code}' $BASE$JS.map)\" != 200 ] || ! curl -s $BASE$JS.map | grep -q sourcesContent"
check "매니페스트는 application/manifest+json"        "curl -sI $BASE/manifest.webmanifest | grep -qi 'content-type: application/manifest+json'"
check "API 응답에 CSP 중복 없음(백엔드 헤더 1개)"     "[ \"\$(curl -sI $BASE/api/v1/health | grep -ci '^x-content-type-options')\" = 1 ]"
check "없는 정적 파일 /assets/x.js → 404"             "[ \"\$(curl -s -o /dev/null -w '%{http_code}' $BASE/assets/x.js)\" = 404 ]"
check "토큰을 브라우저 저장소에 쓰는 코드 없음"       "! curl -s $BASE$JS | grep -Eq 'localStorage|sessionStorage'"

echo "결과: 통과 $PASS / 실패 $FAIL"
[ "$FAIL" -eq 0 ]
