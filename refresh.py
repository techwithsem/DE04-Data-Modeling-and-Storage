"""
refresh.py: run the nightly refresh of the reporting layer for one database.

usage:
  python refresh.py healthtech_x4

schedule it every night at 02:00 (see docs/adr/ADR-005-refresh.md).
if the refresh fails, it changes nothing (reports keep last night's numbers)
and the run is marked 'failed' in reporting.refresh_log.
"""
import sys

from db import run_psql


def main():
    """runs the refresh for one database and records a failure in the refresh log if it goes wrong."""
    # this uses the database named on the command line, or healthtech if none is given.
    db = sys.argv[1] if len(sys.argv) > 1 else "healthtech"

    # this runs the refresh and keeps going on failure, so the failure can be logged.
    result = run_psql(db, "-f", "/work/sql/reporting/03_refresh.sql", check=False)
    if result.returncode == 0:
        print(f"refresh of {db} finished")
        return

    # the refresh rolled back, so this records the failure for the health check.
    run_psql(db, "-c",
             "update reporting.refresh_log set status = 'failed', finished_at = clock_timestamp(), "
             "message = 'refresh stopped with an error, see the job output' "
             "where status = 'running';")
    raise SystemExit(f"refresh of {db} failed, reports still show the previous refresh")


# this runs main() only when the file is run as a script, not when it is imported.
if __name__ == "__main__":
    main()
