"""
check_refresh.py: proves the refresh and the health check behave as the docs say.

usage (run from the project folder, after scripts/setup_reporting.py):
  python tests/check_refresh.py healthtech

it runs six checks against one database and prints pass or fail for each:
  1. running the refresh twice changes nothing
  2. a second refresh started during the first one is skipped, not run
  3. a refresh that fails changes nothing and is logged as failed
  4. a refresh that never finished shows as a problem in the health check
  5. a data problem that suddenly grows shows as a warning in the health check
  6. the clinical tables are never changed
the database is left as it was found, apart from extra rows in the refresh log.
"""
import subprocess
import sys
import time
from pathlib import Path

# this lets the script use db.py and refresh.py from the scripts folder.
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from db import database_from_args, run_psql  # noqa: E402

# this query gives a fingerprint of the main tables, so two refreshes can be compared exactly.
FINGERPRINT = """
select md5(string_agg(x, ',')) from (
  select count(*)::text || md5(string_agg(provider_id || '|' || department_id || '|' || valid_from || '|' || valid_to, ',' order by provider_key)) as x from reporting.dim_provider
  union all
  select count(*)::text || md5(string_agg(encounter_id || '|' || specialty_id || '|' || readmitted_30d || '|' || readmitted_strict_30d, ',' order by encounter_id)) from reporting.fact_encounter
  union all
  select count(*)::text || md5(string_agg(specialty_id || '|' || month || '|' || revenue, ',' order by specialty_id, month)) from reporting.agg_revenue_month
) t;
"""

# this query describes the clinical schema: its row counts and its number of indexes.
CLINICAL_STATE = """
select (select count(*) from clinical.encounters) || '|' || (select count(*) from clinical.billing) || '|' ||
       (select count(*) from clinical.diagnoses)  || '|' || (select count(*) from pg_indexes where schemaname = 'clinical');
"""

results = []


def ask(db, sql):
    """runs one query and returns its single text answer."""
    return run_psql(db, "-Atc", sql, capture=True).stdout.strip()


def refresh(db):
    """runs refresh.py as the scheduler would and returns its exit code and printed output."""
    p = subprocess.run([sys.executable, str(ROOT / "scripts" / "refresh.py"), db], capture_output=True, text=True)
    return p.returncode, p.stdout + p.stderr


def report(name, ok, detail):
    """prints and remembers the result of one check."""
    results.append(ok)
    print(f"{'PASS' if ok else 'FAIL'}  {name}: {detail}", flush=True)


def main():
    """runs the six checks in order and exits with an error if any of them failed."""
    db = database_from_args()
    clinical_before = ask(db, CLINICAL_STATE)

    # check 1: a second refresh with the same source data must give exactly the same tables.
    before = ask(db, FINGERPRINT)
    code, _ = refresh(db)
    after = ask(db, FINGERPRINT)
    report("1 refresh twice", code == 0 and before == after, "same fingerprint after a second run" if before == after else "tables changed")

    # check 2: start one refresh, then a second one while the first is still running.
    first = subprocess.Popen([sys.executable, str(ROOT / "scripts" / "refresh.py"), db], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    # this waits until the first refresh has written 'running' to the log, so it surely holds the lock.
    for _ in range(120):
        if ask(db, "select count(*) from reporting.refresh_log where status = 'running';") == "1":
            break
        time.sleep(1)
    _, second_output = refresh(db)
    first.wait()
    # the second run logs its row after the first run started, so it is the newest row in the log.
    skipped = ask(db, "select status from reporting.refresh_log order by run_id desc limit 1;")
    report("2 two refreshes at once", "already running" in second_output and skipped == "skipped" and first.returncode == 0,
           f"second run said 'already running' and was logged as '{skipped}'")

    # check 3: take away the loader's right to read billing, so the refresh fails halfway, then give it back.
    good = ask(db, FINGERPRINT)
    run_psql(db, "-qc", "revoke select on clinical.billing from reporting_loader;")
    code, _ = refresh(db)
    run_psql(db, "-qc", "grant select on clinical.billing to reporting_loader;")
    status = ask(db, "select status from reporting.refresh_log order by run_id desc limit 1;")
    unchanged = ask(db, FINGERPRINT) == good
    report("3 failed refresh", code != 0 and status == "failed" and unchanged,
           f"logged as '{status}', reports {'still show the previous refresh' if unchanged else 'CHANGED'}")
    refresh(db)  # this puts a successful run back on top of the log.

    # check 4: pretend a refresh started three hours ago and never finished.
    run_psql(db, "-qc", "insert into reporting.refresh_log (started_at, status) values (now() - interval '3 hours', 'running');")
    stuck = ask(db, "select status || ' - ' || detail from reporting.health where item = 'last refresh';")
    run_psql(db, "-qc", "delete from reporting.refresh_log where status = 'running' and started_at < now() - interval '2 hours';")
    report("4 stuck refresh", stuck.startswith("problem"), stuck)

    # check 5: double one problem count in the latest run, read the health check, then put it back.
    latest = ask(db, "select max(run_id) from reporting.refresh_log where status = 'succeeded';")
    run_psql(db, "-qc", f"update reporting.dq_check set rows_found = rows_found * 2 where run_id = {latest} and check_name = 'duplicate bills removed';")
    grown = ask(db, "select status || ' - ' || detail from reporting.health where item = 'check: duplicate bills removed';")
    run_psql(db, "-qc", f"update reporting.dq_check set rows_found = rows_found / 2 where run_id = {latest} and check_name = 'duplicate bills removed';")
    report("5 growing data problem", grown.startswith("warning"), grown)

    # check 6: the clinical tables must have the same rows and indexes as at the start.
    clinical_after = ask(db, CLINICAL_STATE)
    report("6 clinical untouched", clinical_before == clinical_after,
           f"encounters|bills|diagnoses|indexes = {clinical_after}")

    # this ends with an error code if anything failed, so a scheduler or reviewer notices.
    if not all(results):
        raise SystemExit("some checks failed")
    print("all checks passed")


# this runs the checks only when the file is run as a script, not when it is imported.
if __name__ == "__main__":
    main()
