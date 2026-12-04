"""
bench.py: time the report queries the way the programme template asks.

for each query file it does:
  1. one cold run: restart postgres and clear the docker vm's file cache first,
     so nothing is already in memory.
  2. several warm runs straight after, and the median of those.
it also saves the query plan (explain analyze) next to the results.

usage:
  python scripts/bench.py --db healthtech_x4 --label before --scale 4 sql/before/q1_specialty_volume.sql ...
results are appended to results/timings.csv and plans go to results/plans/.
"""
import argparse
import csv
import re
import statistics
import subprocess
import time
from datetime import datetime
from pathlib import Path

# these are the project folder, the postgres container name and where results are written.
ROOT = Path(__file__).resolve().parent.parent
CONTAINER = "healthtech-pg"
RESULTS = ROOT / "results"


def psql(db, sql, timeout_min, schema):
    """runs sql inside the container with timing on and the rows thrown away, and returns psql's text output."""
    # the schema decides which tables the queries read: clinical, indexed_copy or reporting.
    script = (f"set statement_timeout = '{timeout_min}min';\n"
              f"set search_path to {schema}, public;\n"
              "\\timing on\n"
              "\\o /dev/null\n"
              f"{sql}\n")
    cmd = ["docker", "exec", "-i", CONTAINER, "sh", "-c",
           f'psql -X -q -U "$POSTGRES_USER" -d {db} -v ON_ERROR_STOP=1']
    out = subprocess.run(cmd, input=script, capture_output=True, text=True)
    return out.stdout + out.stderr


def time_query(db, sql, timeout_min, schema):
    """runs one query and returns its time in milliseconds, or None if it hit the time limit."""
    out = psql(db, sql, timeout_min, schema)
    # a query that hit the time limit has no time to report.
    if "statement timeout" in out:
        return None
    # any other error, or no timing at all (for example a lost connection), stops the run,
    # so a broken query is never reported as fast.
    times = re.findall(r"Time: ([0-9.]+) ms", out)
    if "ERROR" in out or not times:
        raise RuntimeError(out or "psql returned nothing")
    # the last timing line belongs to the query itself, after the setup lines.
    return float(times[-1])


def make_cold():
    """restarts postgres and clears the file cache in docker's vm, so the next run reads from disk."""
    subprocess.run(["docker", "restart", CONTAINER], check=True, capture_output=True, timeout=300)
    # the cache clear has a time limit, because a stuck clear once hung docker desktop.
    subprocess.run(["docker", "run", "--rm", "--privileged", "alpine",
                    "sh", "-c", "echo 3 > /proc/sys/vm/drop_caches"],
                   check=True, capture_output=True, timeout=120)
    # this waits up to a minute for postgres to accept connections again.
    for _ in range(60):
        ok = subprocess.run(["docker", "exec", CONTAINER, "pg_isready", "-q"]).returncode == 0
        if ok:
            return
        time.sleep(1)
    raise RuntimeError("postgres did not come back after restart")


def save_plan(db, sql, path, timeout_min, schema, run_it=True):
    """saves the query plan to a file, with real timings when run_it is true and the planner's guess otherwise."""
    explain = "explain (analyze, buffers) " if run_it else "explain "
    out = psql(db, "\\o\n" + explain + sql, timeout_min, schema)
    path.write_text(out, encoding="utf-8")


def fmt(ms):
    """writes a time for the results file, or the word timeout."""
    return "timeout" if ms is None else f"{ms:.1f}"


def main():
    """times every query file given on the command line and appends the results to results/timings.csv."""
    # this reads the options typed on the command line.
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", required=True)
    ap.add_argument("--label", required=True, help="before, indexes_only or after")
    ap.add_argument("--scale", required=True, help="scale factor of the data in this database")
    ap.add_argument("--schema", default="clinical", help="schema the queries read: clinical, indexed_copy or reporting")
    ap.add_argument("--warm", type=int, default=5)
    ap.add_argument("--timeout-min", type=int, default=30)
    ap.add_argument("--no-plan", action="store_true")
    ap.add_argument("files", nargs="+")
    args = ap.parse_args()

    # this makes sure the results folders exist and notes whether the csv needs a header row.
    (RESULTS / "plans").mkdir(parents=True, exist_ok=True)
    out_csv = RESULTS / "timings.csv"
    new_file = not out_csv.exists()

    # this times each query file in turn.
    for f in args.files:
        path = Path(f)
        sql = path.read_text(encoding="utf-8")
        name = path.stem
        print(f"[{args.label} x{args.scale}] {name}", flush=True)

        # the cold run comes first, straight after a restart and cache clear.
        make_cold()
        cold = time_query(args.db, sql, args.timeout_min, args.schema)
        print(f"  cold run: {fmt(cold)} ms", flush=True)

        # a query slower than a minute gets 3 warm runs, and one that timed out gets 1,
        # so the session ends in reasonable time.
        warm_count = args.warm if (cold is None or cold < 60_000) else 3
        if cold is None:
            warm_count = 1

        # the warm runs follow straight after, with the data now in memory.
        warm = []
        for i in range(warm_count):
            t = time_query(args.db, sql, args.timeout_min, args.schema)
            print(f"  warm run {i + 1}: {fmt(t)} ms", flush=True)
            warm.append(t)

        # the median is only reported when every warm run finished.
        finished = [w for w in warm if w is not None]
        median = statistics.median(finished) if len(finished) == len(warm) else None

        # this saves the plan: a real one if the query finished, the planner's guess if it timed out.
        if not args.no_plan:
            plan_file = RESULTS / "plans" / f"{args.label}_x{args.scale}_{name}.txt"
            save_plan(args.db, sql, plan_file, args.timeout_min, args.schema, run_it=median is not None)

        # this appends one line per query to the results file.
        with out_csv.open("a", newline="") as fh:
            w = csv.writer(fh)
            if new_file:
                w.writerow(["run_at", "label", "scale", "query", "cold_ms", "warm_median_ms", "warm_runs", "timeout_min"])
                new_file = False
            w.writerow([datetime.now().isoformat(timespec="seconds"), args.label, args.scale, name,
                        fmt(cold), fmt(median), ";".join(fmt(x) for x in warm), args.timeout_min])
        print(f"  median warm: {fmt(median)} ms", flush=True)


# this runs main() only when the file is run as a script, not when it is imported.
if __name__ == "__main__":
    main()
