#!/usr/bin/env bash
# setup_reporting.sh: build the reporting layer in one database for the first time.
# usage: bash setup_reporting.sh healthtech_x4
set -euo pipefail

db="${1:-healthtech}"
export MSYS_NO_PATHCONV=1

run_psql() {
  docker exec -i healthtech-pg sh -c 'psql -X -U "$POSTGRES_USER" -v ON_ERROR_STOP=1 "$@"' psql -d "$db" "$@"
}

run_psql -f /work/sql/reporting/01_schema.sql
run_psql -f /work/sql/reporting/04_health.sql
# rebuild provider history from the encounter data, only if it is empty
if [ "$(run_psql -Atc 'select count(*) from reporting.dim_provider')" = "0" ]; then
  run_psql -f /work/sql/reporting/02_provider_history_backfill.sql
fi
bash "$(dirname "$0")/refresh.sh" "$db"
