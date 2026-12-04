"""
main.py: run every step of the project in order with one command.

usage (from the project folder):
  python main.py                    starts the server, loads the extract, builds the 4x and 12x copies, builds the reporting layer in each, and prints the health check
  python main.py --factors 4        the same, but only the 4x copy
  python main.py --factors          the extract only, no scaled copies
  python main.py --bench            also times the four questions before and after (slow: the "before" queries can take an hour at 12x)

steps that are already done are skipped, so running it again is safe.
"""
import argparse
import subprocess
import sys
import time
from pathlib import Path

# this is the project folder; every command runs from here.
ROOT = Path(__file__).resolve().parent

# this lets main.py reuse the small database helpers in the scripts folder.
sys.path.insert(0, str(ROOT / "scripts"))
from db import CONTAINER, DEFAULT_DB, run_psql  # noqa: E402
from load_scaled import database_exists  # noqa: E402


def step(text):
    """prints a clear heading so you can see which step is running."""
    print(f"\n=== {time.strftime('%H:%M:%S')} {text}", flush=True)


def run(*args):
    """runs one command from the project folder and stops main.py if it fails."""
    result = subprocess.run(list(args), cwd=ROOT)
    if result.returncode != 0:
        raise SystemExit(f"step failed: {' '.join(str(a) for a in args)}")


def run_script(name, *args):
    """runs one of the project's python scripts with the same python that runs main.py."""
    run(sys.executable, str(ROOT / name), *args)


def start_server():
    """starts the postgres container and waits until it accepts connections."""
    if not (ROOT / ".env").exists():
        raise SystemExit("copy .env.example to .env and set POSTGRES_PASSWORD first")
    run("docker", "compose", "up", "-d")
    # this checks once a second for up to two minutes whether the server is ready.
    for _ in range(120):
        ready = subprocess.run(["docker", "exec", CONTAINER, "pg_isready", "-q"], capture_output=True)
        if ready.returncode == 0:
            return
        time.sleep(1)
    raise SystemExit("the database server did not start within two minutes")


def extract_loaded():
    """returns true if the shipped extract is already loaded into the default database."""
    result = run_psql(DEFAULT_DB, "-Atc", "select to_regclass('clinical.encounters') is not null",
                      capture=True, check=False)
    return result.stdout.strip() == "t"


def load_extract():
    """loads the shipped extract into the default database, unless it is already there."""
    if extract_loaded():
        print("the extract is already loaded, skipping")
        return
    run_psql(DEFAULT_DB, "-f", "/work/M04_Resources/schema.sql", workdir="/work/M04_Resources")
    run_psql(DEFAULT_DB, "-f", "/work/M04_Resources/load.sql", workdir="/work/M04_Resources")


def load_scaled_copy(factor):
    """makes the scaled csv files and loads them into their own database, skipping parts already done."""
    db = f"healthtech_x{factor}"
    if database_exists(db):
        print(f"{db} already exists, skipping (use scripts/load_scaled.py {factor} --replace to reload it)")
        return
    if not (ROOT / "scaled" / f"x{factor}" / "data").is_dir():
        run_script("scale_up.py", "--factor", str(factor))
    run_script("scripts/load_scaled.py", str(factor))


def bench(db, factor):
    """times the four questions on the clinical tables and then on the reporting layer for one database."""
    before = sorted(str(p.relative_to(ROOT)) for p in (ROOT / "sql" / "before").glob("q*.sql"))
    after = sorted(str(p.relative_to(ROOT)) for p in (ROOT / "sql" / "after").glob("q*.sql"))
    run_script("scripts/bench.py", "--db", db, "--label", "before", "--scale", str(factor), *before)
    run_script("scripts/bench.py", "--db", db, "--label", "after", "--scale", str(factor), "--schema", "reporting", *after)


def main():
    """runs every step in order: server, data, reporting layer, optional timings, then the health check."""
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--factors", type=int, nargs="*", default=[4, 12], help="scale factors to build (default: 4 12)")
    ap.add_argument("--bench", action="store_true", help="also time the four questions before and after")
    args = ap.parse_args()

    # this lists every database to build, the extract first and then each scaled copy.
    databases = [(DEFAULT_DB, 1)] + [(f"healthtech_x{f}", f) for f in args.factors]

    step("starting the database server")
    start_server()

    step("loading the extract")
    load_extract()

    # this makes and loads each scaled copy.
    for factor in args.factors:
        step(f"making and loading the {factor}x copy")
        load_scaled_copy(factor)

    # this builds the reporting layer in every database; on a database that already has it, it simply refreshes it.
    for db, _ in databases:
        step(f"building the reporting layer in {db}")
        run_script("scripts/setup_reporting.py", db)

    # this times the queries only when asked, because the slow "before" queries can take a long time.
    if args.bench:
        for db, factor in databases:
            step(f"timing the four questions in {db}")
            bench(db, factor)

    # this prints the morning health check for every database, so you can see that everything worked.
    for db, _ in databases:
        step(f"health check for {db}")
        run_psql(db, "-c", "select item, status, detail from reporting.health")

    step("all done")


# this runs main() only when the file is run as a script, not when it is imported.
if __name__ == "__main__":
    main()
