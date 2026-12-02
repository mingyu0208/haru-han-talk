#!/usr/bin/env bash
# 테스트 전용 DB(haru_test)를 개발 DB와 같은 권한 구조로 만든다. 이미 있으면 아무것도 하지 않는다.
# 테스트는 데이터를 지우므로 개발 DB(haru)를 쓰면 안 된다(tests/conftest.py가 이름이 _test로 끝나는지 확인).
# 사용: ./scripts/create-test-db.sh   (docker compose의 db가 떠 있어야 함)
set -euo pipefail
cd "$(dirname "$0")/.."

if docker compose exec -T db psql -U postgres -tAc "select 1 from pg_database where datname='haru_test'" | grep -q 1; then
  echo "haru_test 이미 있음"; exit 0
fi
docker compose exec -T db psql -v ON_ERROR_STOP=1 -U postgres <<'SQL'
CREATE DATABASE haru_test;
REVOKE ALL ON DATABASE haru_test FROM PUBLIC;
GRANT CONNECT ON DATABASE haru_test TO haru_owner, haru_app;
\c haru_test
REVOKE ALL ON SCHEMA public FROM PUBLIC;
CREATE SCHEMA app AUTHORIZATION haru_owner;
GRANT USAGE ON SCHEMA app TO haru_app;
ALTER DEFAULT PRIVILEGES FOR ROLE haru_owner IN SCHEMA app
  GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO haru_app;
ALTER DEFAULT PRIVILEGES FOR ROLE haru_owner IN SCHEMA app
  GRANT USAGE, SELECT ON SEQUENCES TO haru_app;
SQL
echo "haru_test 생성 완료"
