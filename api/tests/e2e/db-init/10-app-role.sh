#!/bin/sh
# Creates the runtime role used by the API (sbe_app). Runs once on a new volume (Postgres init hook).
# The owner role is POSTGRES_USER (migrations only). sbe_app gets its rights in migration 0002.
# See docs/design/database.md section 6.
set -eu

: "${APP_DB_PASSWORD:?APP_DB_PASSWORD must be set in .env}"

# Double every single quote so the password cannot end the SQL string literal early.
APP_DB_PASSWORD_SQL=$(printf '%s' "$APP_DB_PASSWORD" | sed "s/'/''/g")

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<EOSQL
DO \$\$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'sbe_app') THEN
    CREATE ROLE sbe_app LOGIN PASSWORD '${APP_DB_PASSWORD_SQL}';
  ELSE
    ALTER ROLE sbe_app LOGIN PASSWORD '${APP_DB_PASSWORD_SQL}';
  END IF;
END
\$\$;
GRANT CONNECT ON DATABASE "${POSTGRES_DB}" TO sbe_app;
EOSQL
