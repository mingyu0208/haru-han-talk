#!/usr/bin/env bash
# 10단계 E2E: 전체 스택을 띄우고 Playwright(공식 컨테이너)로 실제 브라우저 흐름을 검사한다.
# 사용: ./scripts/e2e.sh [playwright 인자...]     예) ./scripts/e2e.sh -g "로그인"
#
# Playwright 컨테이너는 nginx 컨테이너의 네트워크를 같이 쓴다(--network container:...).
# 그래야 브라우저가 http://localhost:8080 으로 접속하고, Secure 리프레시 쿠키가 저장된다
# (Secure 쿠키는 http에서는 localhost에만 허용됨). 서명 URL의 호스트도 localhost:8080 이다.
set -euo pipefail
cd "$(dirname "$0")/.."
PW_IMAGE=mcr.microsoft.com/playwright:v1.65.2-noble   # frontend/package.json 의 @playwright/test 와 같은 버전

docker compose up -d --build --wait >/dev/null
# 이전 실행의 rate limit 기록 삭제(E2E는 가입을 5번 한다: 같은 IP 시간당 5회 한도)
docker compose exec -T redis sh -c 'redis-cli -a "$REDIS_PASSWORD" --no-auth-warning --scan --pattern "rl:*" | xargs -r redis-cli -a "$REDIS_PASSWORD" --no-auth-warning del' >/dev/null

NGINX=$(docker compose ps -q nginx)
SRC=$(pwd)/frontend; command -v cygpath >/dev/null && SRC=$(cygpath -m "$SRC")
MSYS_NO_PATHCONV=1 docker run --rm --network "container:$NGINX" --ipc=host \
  -v "$SRC:/work" -v haru-e2e-node-modules:/work/node_modules -w /work \
  "$PW_IMAGE" sh -c 'npm ci --no-audit --no-fund --loglevel=error && npx playwright test "$@"' sh "$@"
