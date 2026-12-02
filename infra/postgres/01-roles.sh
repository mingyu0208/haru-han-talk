#!/bin/sh
# 최초 DB 생성 시 1회 실행된다 (postgres 이미지의 /docker-entrypoint-initdb.d).
# 최소 권한 원칙: 슈퍼유저 / 소유자(마이그레이션) / 앱(DML 전용) 세 역할로 분리한다.
set -eu

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
  -v owner_pw="$DB_OWNER_PASSWORD" -v app_pw="$DB_APP_PASSWORD" <<'SQL'
CREATE ROLE haru_owner LOGIN PASSWORD :'owner_pw';
CREATE ROLE haru_app   LOGIN PASSWORD :'app_pw';

-- 기본 public 스키마에 아무나 객체를 만들지 못하게 한다.
REVOKE ALL ON SCHEMA public FROM PUBLIC;
REVOKE ALL ON DATABASE haru FROM PUBLIC;

CREATE SCHEMA app AUTHORIZATION haru_owner;
GRANT CONNECT ON DATABASE haru TO haru_owner, haru_app;
GRANT USAGE ON SCHEMA app TO haru_app;

-- 소유자가 앞으로 만드는 테이블/시퀀스에 앱 계정은 DML 권한만 자동으로 받는다.
ALTER DEFAULT PRIVILEGES FOR ROLE haru_owner IN SCHEMA app
  GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO haru_app;
ALTER DEFAULT PRIVILEGES FOR ROLE haru_owner IN SCHEMA app
  GRANT USAGE, SELECT ON SEQUENCES TO haru_app;

ALTER ROLE haru_owner SET search_path = app;
ALTER ROLE haru_app   SET search_path = app;
SQL
