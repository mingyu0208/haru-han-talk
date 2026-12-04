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
# 관리자 E2E(e2e/admin.spec.ts)용: e2e_admin 계정을 만들고(있으면 그대로) 그 고유번호로 관리자 지정
curl -s -o /dev/null -X POST http://localhost:8080/api/v1/auth/signup -H 'content-type: application/json' \
  -d '{"handle":"e2e_admin","display_name":"관리자","password":"e2e-admin-pass-1234"}' || true
ADMIN_USER_IDS=$(docker compose exec -T db psql -U postgres -d haru -tAc "select id from app.users where handle='e2e_admin'" | tr -d '[:space:]')
export ADMIN_USER_IDS
docker compose up -d --wait >/dev/null
# 같은 IP의 가입은 시간당 5회로 막혀 있다(보안 설정 그대로 둠). 테스트 파일마다 앞에서
# rate limit 기록을 지워, 파일 하나가 5회를 넘지 않는 한 전체 실행에서 한도에 걸리지 않게 한다.
clear_rl() {
  docker compose exec -T redis sh -c 'redis-cli -a "$REDIS_PASSWORD" --no-auth-warning --scan --pattern "rl:*" | xargs -r redis-cli -a "$REDIS_PASSWORD" --no-auth-warning del' >/dev/null
}

NGINX=$(docker compose ps -q nginx)
SRC=$(pwd)/frontend; command -v cygpath >/dev/null && SRC=$(cygpath -m "$SRC")
pw() {
  MSYS_NO_PATHCONV=1 docker run --rm --network "container:$NGINX" --ipc=host     -v "$SRC:/work" -v haru-e2e-node-modules:/work/node_modules -w /work     "$PW_IMAGE" sh -c 'npm ci --no-audit --no-fund --loglevel=error && npx playwright test "$@"' sh "$@"
}

if [ $# -gt 0 ]; then
  clear_rl
  pw "$@"
  exit
fi

failed=0
for spec in frontend/e2e/*.spec.ts; do
  clear_rl
  echo "== ${spec#frontend/}"
  pw "${spec#frontend/}" || failed=1
done
exit $failed
