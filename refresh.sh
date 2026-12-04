#!/usr/bin/env bash
# refresh.sh: run the nightly refresh of the reporting layer for one database.
# usage: bash refresh.sh healthtech_x4
# schedule it every night at 02:00 (see docs/adr/ADR-005-refresh.md).
set -uo pipefail

db="${1:-healthtech}"
export MSYS_NO_PATHCONV=1   # stops git bash on windows from rewriting /work paths

run_psql() {
  docker exec -i healthtech-pg sh -c 'psql -X -U "$POSTGRES_USER" -v ON_ERROR_STOP=1 "$@"' psql -d "$db" "$@"
}

if run_psql -f /work/sql/reporting/03_refresh.sql; then
  echo "refresh of $db finished"
else
  # the refresh rolled back, so last night's numbers are still in place. record the failure.
  run_psql -c "update reporting.refresh_log set status = 'failed', finished_at = clock_timestamp(),
               message = 'refresh stopped with an error, see the job output'
               where status = 'running';"
  echo "refresh of $db failed, reports still show the previous refresh" >&2
  exit 1
fi
