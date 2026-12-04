"""
setup_reporting.py: build the reporting layer in one database for the first time.

usage:
  python scripts/setup_reporting.py healthtech_x4

it creates the tables and the health check, rebuilds provider history once
(only if it is still empty), and then runs the first refresh.
"""
from db import database_from_args, run_psql
from refresh import run_refresh


def main():
    """builds the reporting layer in one database, fills provider history once, then runs the first refresh."""
    db = database_from_args()

    # this creates the reporting tables and then the health check view that reads them.
    run_psql(db, "-f", "/work/sql/reporting/01_schema.sql")
    run_psql(db, "-f", "/work/sql/reporting/04_health.sql")

    # provider history is rebuilt from the encounters only once, while the table is still empty.
    # the backfill runs as one transaction, so the table is either empty or fully loaded, never half loaded.
    count = run_psql(db, "-Atc", "select count(*) from reporting.dim_provider", capture=True).stdout.strip()
    if count == "0":
        run_psql(db, "-f", "/work/sql/reporting/02_provider_history_backfill.sql")
    else:
        print(f"provider history already has {count} rows, skipping the backfill")

    # the first refresh uses the same code as the nightly job, so the two can never drift apart.
    run_refresh(db)


# this runs main() only when the file is run as a script, not when it is imported.
if __name__ == "__main__":
    main()
