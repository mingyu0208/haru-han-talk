#!/usr/bin/env bash
# 앱 아이콘 SVG → PNG 변환(frontend/scripts/icons.mjs). public/icon.svg 를 고친 뒤 실행한다.
set -euo pipefail
cd "$(dirname "$0")/../frontend"
SRC=$(pwd); command -v cygpath >/dev/null && SRC=$(cygpath -m "$SRC")
MSYS_NO_PATHCONV=1 docker run --rm -v "$SRC:/work" -v haru-e2e-node-modules:/work/node_modules -w /work \
  mcr.microsoft.com/playwright:v1.65.2-noble sh -c 'npm ci --no-audit --no-fund --loglevel=error && node scripts/icons.mjs'
