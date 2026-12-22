#!/usr/bin/env bash
# 내 컴퓨터를 서버로 켜고 공개 https 주소를 알려 준다.
#   ./scripts/go-live.sh        켜기(이미 켜져 있으면 주소를 다시 맞춤)
#   ./scripts/go-live.sh stop   끄기(데이터는 남음)
# 개발용과 분리된 haru-live 프로젝트로 뜬다. 비밀값은 .env.live(git 제외)에 처음 한 번 만든다.
set -euo pipefail
cd "$(dirname "$0")/.."
LIVE=(docker compose -p haru-live --env-file .env.live -f docker-compose.yml -f docker-compose.live.yml)
PY=$(command -v python3 || command -v python)

if [ "${1:-}" = "stop" ]; then "${LIVE[@]}" stop; echo "껐습니다(데이터는 남아 있어요)."; exit 0; fi

if [ ! -f .env.live ]; then
  umask 077
  "$PY" - <<'PY'
import re, secrets
src = open(".env.example", encoding="utf-8").read()
out = re.sub(r"^([A-Z0-9_]+)=change-me\S*$",
             lambda m: f"{m.group(1)}={secrets.token_urlsafe(48)}", src, flags=re.M)
def put(text, key, val):
    pat = re.compile(rf"^{key}=.*$", re.M)
    return pat.sub(f"{key}={val}", text) if pat.search(text) else text + f"\n{key}={val}\n"
out = put(out, "APP_ENV", "prod")
open(".env.live", "w", encoding="utf-8").write(out)
PY
  echo ".env.live 를 새로 만들었어요(비밀값 자동 생성)."
fi

echo "터널을 켜는 중..."
"${LIVE[@]}" up -d tunnel >/dev/null
URL=""
for _ in $(seq 1 60); do
  URL=$("${LIVE[@]}" logs tunnel 2>&1 | grep -oE 'https://[a-z0-9-]+\.trycloudflare\.com' | tail -1 || true)
  [ -n "$URL" ] && break
  sleep 1
done
[ -n "$URL" ] || { echo "터널 주소를 받지 못했어요. 인터넷 연결을 확인하세요." >&2; "${LIVE[@]}" logs --tail 20 tunnel; exit 1; }

# 주소가 바뀌었으면 앱 설정(사진 서명 주소·CORS)을 새 주소로
"$PY" - "$URL" <<'PY'
import re, sys
url = sys.argv[1]
s = open(".env.live", encoding="utf-8").read()
# PUBLIC_BASE_URL 은 smoke-live.sh 가 점검할 주소로 읽는다
for k in ("PUBLIC_BASE_URL", "S3_PUBLIC_ENDPOINT", "CORS_ORIGINS"):
    pat = re.compile(rf"^{k}=.*$", re.M)
    s = pat.sub(f"{k}={url}", s) if pat.search(s) else s + f"\n{k}={url}\n"
open(".env.live", "w", encoding="utf-8").write(s)
PY

echo "앱을 켜는 중(처음엔 몇 분 걸려요)..."
# --remove-orphans: 없앤 서비스(저녁 알림)의 옛 컨테이너가 계속 돌지 않게. 데이터 볼륨은 지우지 않는다
"${LIVE[@]}" up -d --build --wait --remove-orphans >/dev/null
echo
echo "공개 주소: $URL"
echo "  - 컴퓨터를 끄거나 재시작하면 주소가 바뀌어요. 그때 이 스크립트를 다시 실행하세요."
