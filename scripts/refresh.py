"""
refresh.py: run the nightly refresh of the reporting layer for one database.

usage:
  python scripts/refresh.py healthtech_x4

schedule it every night at 02:00 (see docs/adr/ADR-005-refresh.md).
if the refresh fails, it changes nothing (reports keep last night's numbers)
and the run is marked 'failed' in reporting.refresh_log.
"""
import subprocess

from db import database_from_args, run_psql

# a refresh that runs longer than this is stopped and marked as failed (the 12x refresh takes minutes).
TIME_LIMIT_SECONDS = 2 * 60 * 60


def stop_hung_refresh(db):
    """stops the refresh's own database session, so a hung refresh does not keep running on the server."""
    run_psql(db, "-c",
             "select pg_terminate_backend(pid) from pg_stat_activity "
             "where application_name = 'reporting_refresh' and pid <> pg_backend_pid();",
             check=False)


def mark_failed(db, reason):
    """writes 'failed' to the refresh log and returns an error message if even that could not be done."""
    result = run_psql(db, "-c",
                      "update reporting.refresh_log set status = 'failed', finished_at = clock_timestamp(), "
                      f"message = '{reason}' where status = 'running';",
                      check=False)
    if result.returncode != 0:
        return "and the failure could not be written to reporting.refresh_log either"
    return ""


def run_refresh(db):
    """runs the refresh for one database and records a failure in the refresh log if it goes wrong."""
    # this runs the refresh with a time limit and keeps going on failure, so the failure can be logged.
    try:
        result = run_psql(db, "-f", "/work/sql/reporting/03_refresh.sql", check=False, timeout=TIME_LIMIT_SECONDS)
        if result.returncode == 0:
            print(f"refresh of {db} finished")
            return
        reason = "refresh stopped with an error, see the job output"
    except subprocess.TimeoutExpired:
        # the refresh took too long, so this stops it on the server before logging it.
        stop_hung_refresh(db)
        reason = f"refresh stopped after {TIME_LIMIT_SECONDS // 60} minutes"

    # the refresh rolled back, so this records the failure for the health check and reports both problems.
    log_problem = mark_failed(db, reason)
    raise SystemExit(f"refresh of {db} failed ({reason}), reports still show the previous refresh {log_problem}".strip())


# this runs the refresh only when the file is run as a script, not when it is imported.
if __name__ == "__main__":
    run_refresh(database_from_args())
