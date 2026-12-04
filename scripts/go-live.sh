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
for k, v in {"APP_ENV": "prod", "AI_PROVIDER": "disabled", "GEMINI_API_KEY": "", "GEMINI_MODEL": "",
             "GOOGLE_CLIENT_ID": "", "GOOGLE_CLIENT_SECRET": "", "KAKAO_REST_API_KEY": "",
             "KAKAO_CLIENT_SECRET": "", "VAPID_PRIVATE_KEY": "", "VAPID_PUBLIC_KEY": ""}.items():
    out = put(out, k, v)
open(".env.live", "w", encoding="utf-8").write(out)
PY
  echo ".env.live 를 새로 만들었어요(비밀값 자동 생성, AI 꺼짐)."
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

# 주소가 바뀌었으면 앱 설정(로그인 주소·사진 서명 주소·CORS)을 새 주소로
"$PY" - "$URL" <<'PY'
import re, sys
url = sys.argv[1]
s = open(".env.live", encoding="utf-8").read()
for k in ("PUBLIC_BASE_URL", "S3_PUBLIC_ENDPOINT", "CORS_ORIGINS"):
    pat = re.compile(rf"^{k}=.*$", re.M)
    s = pat.sub(f"{k}={url}", s) if pat.search(s) else s + f"\n{k}={url}\n"
open(".env.live", "w", encoding="utf-8").write(s)
PY

echo "앱을 켜는 중(처음엔 몇 분 걸려요)..."
"${LIVE[@]}" up -d --build --wait >/dev/null
echo
echo "공개 주소: $URL"
echo "  - 컴퓨터를 끄거나 재시작하면 주소가 바뀌어요. 그때 이 스크립트를 다시 실행하세요."
echo "  - 시험용 주소라 구글·카카오 로그인은 꺼져 있어요(아이디·비밀번호 가입만)."
