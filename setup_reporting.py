"""
setup_reporting.py: build the reporting layer in one database for the first time.

usage:
  python setup_reporting.py healthtech_x4

it creates the tables and the health check, rebuilds provider history once
(only if it is still empty), and then runs the first refresh.
"""
import subprocess
import sys
from pathlib import Path

from db import run_psql

ROOT = Path(__file__).resolve().parent


def main():
    db = sys.argv[1] if len(sys.argv) > 1 else "healthtech"

    run_psql(db, "-f", "/work/sql/reporting/01_schema.sql")
    run_psql(db, "-f", "/work/sql/reporting/04_health.sql")

    # provider history is rebuilt from the encounters only once, while the table is empty
    count = run_psql(db, "-Atc", "select count(*) from reporting.dim_provider", capture=True).stdout.strip()
    if count == "0":
        run_psql(db, "-f", "/work/sql/reporting/02_provider_history_backfill.sql")
    else:
        print(f"provider history already has {count} rows, skipping the backfill")

    # the first refresh fills the facts and the ready-made answers
    subprocess.run([sys.executable, str(ROOT / "refresh.py"), db], check=True)


if __name__ == "__main__":
    main()
