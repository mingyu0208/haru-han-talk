#!/usr/bin/env bash
# .env 에 웹 푸시용 VAPID 키 쌍을 넣는다. 이미 값이 있으면 아무것도 하지 않는다.
# 키 값은 화면에 출력하지 않는다.
set -euo pipefail
cd "$(dirname "$0")/.."
[ -f .env ] || { echo ".env 가 없습니다. 먼저 ./scripts/init-env.sh" >&2; exit 1; }
if grep -qE '^VAPID_PRIVATE_KEY=.+' .env; then
  echo "VAPID 키가 이미 있습니다. 그대로 둡니다."
  exit 0
fi
keys=$(cd backend && uv run --quiet python -m app.vapid_keygen)
# 빈 줄로 남아 있는 항목은 지우고 새 값을 붙인다
sed -i -E '/^VAPID_(PRIVATE|PUBLIC)_KEY=$/d' .env
printf '%s\n' "$keys" >> .env
grep -q '^VAPID_SUBJECT=' .env || echo 'VAPID_SUBJECT=mailto:admin@haru.invalid' >> .env
echo "VAPID 키를 .env 에 넣었습니다(값은 출력하지 않음)."
