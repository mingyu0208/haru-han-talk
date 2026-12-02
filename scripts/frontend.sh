#!/usr/bin/env bash
# 프론트엔드 명령을 Node 컨테이너 안에서 실행한다(PC에 Node 설치 불필요).
# 사용: ./scripts/frontend.sh npm test   /   ./scripts/frontend.sh npm run build
# node_modules는 이름 있는 볼륨에 둔다(Windows 폴더 공유가 느리고, 리눅스용 바이너리가 섞이지 않게).
set -euo pipefail
cd "$(dirname "$0")/../frontend"
SRC=$(pwd); command -v cygpath >/dev/null && SRC=$(cygpath -m "$SRC")
IMAGE=node:22.23.5-alpine
MSYS_NO_PATHCONV=1 docker run --rm \
  -v "$SRC:/work" -v haru-frontend-node-modules:/work/node_modules -w /work \
  "$IMAGE" sh -c '[ -d node_modules/.bin ] && [ node_modules/.package-lock.json -nt package-lock.json ] || npm install --no-audit --no-fund; "$@"' sh "$@"
