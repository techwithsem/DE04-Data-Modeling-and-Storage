#!/usr/bin/env bash
# load_scaled.sh: create one database per scale factor and load the scaled csv files into it.
# usage: bash load_scaled.sh 4      (loads scaled/x4 into database healthtech_x4)
#        bash load_scaled.sh 12     (loads scaled/x12 into database healthtech_x12)
# run python scale_up.py --factor N first.
set -euo pipefail

factor="${1:?give a scale factor, for example 4}"
db="healthtech_x${factor}"
export MSYS_NO_PATHCONV=1   # stops git bash on windows from rewriting /work paths

# helper: run psql inside the container as the user from .env
run_psql() {
  docker exec -w "/work/scaled/x${factor}" healthtech-pg \
    sh -c 'psql -U "$POSTGRES_USER" -v ON_ERROR_STOP=1 "$@"' psql "$@"
}

echo "creating database $db (dropping it first if it exists)"
run_psql -d postgres -c "drop database if exists $db;"
run_psql -d postgres -c "create database $db;"

echo "loading scale factor $factor into $db"
run_psql -d "$db" -f /work/M04_Resources/schema.sql
run_psql -d "$db" -f /work/M04_Resources/load.sql
echo "finished loading $db"
