"""
bench.py: time the report queries the way the programme template asks.

for each query file it does:
  1. one cold run: restart postgres and clear the docker vm's file cache first,
     so nothing is already in memory.
  2. several warm runs straight after, and the median of those.
it also saves the query plan (explain analyze) next to the results.

usage:
  python bench.py --db healthtech_x4 --label before --scale 4 sql/before/q1_specialty_volume.sql ...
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

ROOT = Path(__file__).resolve().parent
CONTAINER = "healthtech-pg"
RESULTS = ROOT / "results"


def psql(db, sql, timeout_min):
    # run sql inside the container and return psql's text output
    script = f"set statement_timeout = '{timeout_min}min';\n\\timing on\n\\o /dev/null\n{sql}\n"
    cmd = ["docker", "exec", "-i", CONTAINER, "sh", "-c",
           f'psql -X -q -U "$POSTGRES_USER" -d {db} -v ON_ERROR_STOP=1']
    out = subprocess.run(cmd, input=script, capture_output=True, text=True)
    return out.stdout + out.stderr


def time_query(db, sql, timeout_min):
    # returns the server time in ms, or None if the query hit the timeout
    out = psql(db, sql, timeout_min)
    if "statement timeout" in out:
        return None
    if "ERROR" in out:
        raise RuntimeError(out)
    times = re.findall(r"Time: ([0-9.]+) ms", out)
    return float(times[-1])  # the last timing line is the query itself


def make_cold():
    # restart postgres (empties its own cache) and drop the linux file cache in docker's vm
    subprocess.run(["docker", "restart", CONTAINER], check=True, capture_output=True)
    subprocess.run(["docker", "run", "--rm", "--privileged", "alpine",
                    "sh", "-c", "echo 3 > /proc/sys/vm/drop_caches"], check=True, capture_output=True)
    for _ in range(60):  # wait until postgres accepts connections again
        ok = subprocess.run(["docker", "exec", CONTAINER, "pg_isready", "-q"]).returncode == 0
        if ok:
            return
        time.sleep(1)
    raise RuntimeError("postgres did not come back after restart")


def save_plan(db, sql, path, timeout_min):
    out = psql(db, "\\o\nexplain (analyze, buffers) " + sql, timeout_min)
    path.write_text(out, encoding="utf-8")


def fmt(ms):
    return "timeout" if ms is None else f"{ms:.1f}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", required=True)
    ap.add_argument("--label", required=True, help="before, indexes_only or after")
    ap.add_argument("--scale", required=True, help="scale factor of the data in this database")
    ap.add_argument("--warm", type=int, default=5)
    ap.add_argument("--timeout-min", type=int, default=30)
    ap.add_argument("--no-plan", action="store_true")
    ap.add_argument("files", nargs="+")
    args = ap.parse_args()

    (RESULTS / "plans").mkdir(parents=True, exist_ok=True)
    out_csv = RESULTS / "timings.csv"
    new_file = not out_csv.exists()

    for f in args.files:
        path = Path(f)
        sql = path.read_text(encoding="utf-8")
        name = path.stem
        print(f"[{args.label} x{args.scale}] {name}", flush=True)

        make_cold()
        cold = time_query(args.db, sql, args.timeout_min)
        print(f"  cold run: {fmt(cold)} ms", flush=True)

        # if a query is very slow, fewer warm runs keep the session finite
        warm_count = args.warm if (cold is None or cold < 60_000) else 3
        if cold is None:
            warm_count = 1
        warm = []
        for i in range(warm_count):
            t = time_query(args.db, sql, args.timeout_min)
            print(f"  warm run {i + 1}: {fmt(t)} ms", flush=True)
            warm.append(t)
        finished = [w for w in warm if w is not None]
        median = statistics.median(finished) if len(finished) == len(warm) else None

        if not args.no_plan and median is not None:
            save_plan(args.db, sql, RESULTS / "plans" / f"{args.label}_x{args.scale}_{name}.txt", args.timeout_min)

        with out_csv.open("a", newline="") as fh:
            w = csv.writer(fh)
            if new_file:
                w.writerow(["run_at", "label", "scale", "query", "cold_ms", "warm_median_ms", "warm_runs", "timeout_min"])
                new_file = False
            w.writerow([datetime.now().isoformat(timespec="seconds"), args.label, args.scale, name,
                        fmt(cold), fmt(median), ";".join(fmt(x) for x in warm), args.timeout_min])
        print(f"  median warm: {fmt(median)} ms", flush=True)


if __name__ == "__main__":
    main()
