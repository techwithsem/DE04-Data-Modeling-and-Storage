"""
load_scaled.py: create one database per scale factor and load the scaled csv files into it.

usage:
  python scripts/load_scaled.py 4     loads scaled/x4  into database healthtech_x4
  python scripts/load_scaled.py 12    loads scaled/x12 into database healthtech_x12

run "python scale_up.py --factor N" first. the database is dropped and rebuilt,
so running it twice gives the same result.
"""
import sys
from pathlib import Path

from db import run_psql

# this is the project folder, which holds the scaled data.
ROOT = Path(__file__).resolve().parent.parent


def database_exists(db):
    """returns true if a database with this name already exists on the server."""
    result = run_psql("postgres", "-Atc", f"select 1 from pg_database where datname = '{db}';", capture=True)
    return result.stdout.strip() == "1"


def main():
    """drops and recreates the database for one scale factor, then loads the scaled csv files into it."""
    # this checks that a scale factor was given; the database name is always built from it,
    # so this script can only ever touch databases called healthtech_x<number>.
    args = [a for a in sys.argv[1:] if a != "--replace"]
    if len(args) != 1 or not args[0].isdigit():
        raise SystemExit("give a scale factor, for example: python scripts/load_scaled.py 4  (add --replace to rebuild)")
    factor = args[0]
    db = f"healthtech_x{factor}"

    # this stops early if the scaled data has not been generated yet.
    if not (ROOT / "scaled" / f"x{factor}" / "data").is_dir():
        raise SystemExit(f"scaled/x{factor}/data not found, run: python scale_up.py --factor {factor}")

    # this refuses to wipe an existing database unless --replace was given on purpose.
    if database_exists(db) and "--replace" not in sys.argv:
        raise SystemExit(f"{db} already exists. run again with --replace to drop and reload it.")

    # this drops the old database and creates an empty one, so a re-run starts clean.
    print(f"creating database {db}")
    run_psql("postgres", "-c", f"drop database if exists {db};")
    run_psql("postgres", "-c", f"create database {db};")

    # this creates the clinical tables and loads the csv files; load.sql reads from data/, so it runs from the scaled folder.
    print(f"loading scale factor {factor} into {db}")
    folder = f"/work/scaled/x{factor}"
    run_psql(db, "-f", "/work/M04_Resources/schema.sql", workdir=folder)
    run_psql(db, "-f", "/work/M04_Resources/load.sql", workdir=folder)
    print(f"finished loading {db}")


# this runs main() only when the file is run as a script, not when it is imported.
if __name__ == "__main__":
    main()
