#!/usr/bin/env bash
# .env.example 을 복사해 .env 를 만들고, change-me 값들을 무작위 비밀값으로 채운다.
# 이미 .env 가 있으면 덮어쓰지 않는다.
set -euo pipefail
cd "$(dirname "$0")/.."

if [ -f .env ]; then
  echo ".env 가 이미 있습니다. 덮어쓰지 않습니다." >&2
  exit 1
fi

umask 077   # .env 는 본인만 읽을 수 있게 (권한 600)
python3 - <<'PY'
import re, secrets
src = open(".env.example", encoding="utf-8").read()
def repl(m):
    return f"{m.group(1)}={secrets.token_urlsafe(48)}"
out = re.sub(r"^([A-Z0-9_]+)=change-me\S*$", repl, src, flags=re.M)
open(".env", "w", encoding="utf-8").write(out)
PY
echo ".env 생성 완료 (권한: $(stat -c %a .env))"
./scripts/vapid-keys.sh
