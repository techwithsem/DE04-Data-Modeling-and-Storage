"""
load_scaled.py: create one database per scale factor and load the scaled csv files into it.

usage:
  python load_scaled.py 4     loads scaled/x4  into database healthtech_x4
  python load_scaled.py 12    loads scaled/x12 into database healthtech_x12

run "python scale_up.py --factor N" first. the database is dropped and rebuilt,
so running it twice gives the same result.
"""
import sys
from pathlib import Path

from db import run_psql

# this is the project folder, which holds the scaled data.
ROOT = Path(__file__).resolve().parent


def main():
    """drops and recreates the database for one scale factor, then loads the scaled csv files into it."""
    # this checks that a scale factor was given.
    if len(sys.argv) != 2 or not sys.argv[1].isdigit():
        raise SystemExit("give a scale factor, for example: python load_scaled.py 4")
    factor = sys.argv[1]
    db = f"healthtech_x{factor}"

    # this stops early if the scaled data has not been generated yet.
    if not (ROOT / "scaled" / f"x{factor}" / "data").is_dir():
        raise SystemExit(f"scaled/x{factor}/data not found, run: python scale_up.py --factor {factor}")

    # this drops the old database and creates an empty one, so a re-run starts clean.
    print(f"creating database {db} (dropping it first if it exists)")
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
