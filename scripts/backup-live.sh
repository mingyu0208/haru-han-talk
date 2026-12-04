#!/usr/bin/env bash
# 공개 서버(haru-live) 백업: DB 전체 + 사진 저장소를 backups/ 에 날짜별로 남긴다. 14일 지난 것은 지운다.
#   ./scripts/backup-live.sh
# 백업에는 개인 정보(사진·글)가 들어 있다. backups/ 는 git에서 빠져 있고, 다른 곳에 올리지 말 것.
set -euo pipefail
cd "$(dirname "$0")/.."
LIVE=(docker compose -p haru-live --env-file .env.live -f docker-compose.yml -f docker-compose.live.yml)
KEEP_DAYS=14
STAMP=$(date +%Y%m%d-%H%M)
mkdir -p backups
umask 077

"${LIVE[@]}" exec -T db pg_dump -U postgres -d haru --format=custom > "backups/live-db-$STAMP.dump"
MSYS_NO_PATHCONV=1 "${LIVE[@]}" exec -T storage tar czf - -C /data . > "backups/live-photos-$STAMP.tgz"

# 빈 파일이면 실패로 본다(컨테이너가 꺼져 있었다든지)
for f in "backups/live-db-$STAMP.dump" "backups/live-photos-$STAMP.tgz"; do
  [ -s "$f" ] || { echo "백업 실패: $f 가 비어 있어요" >&2; exit 1; }
done
find backups -name 'live-*' -mtime +"$KEEP_DAYS" -delete
echo "백업 완료: backups/live-db-$STAMP.dump, backups/live-photos-$STAMP.tgz"
