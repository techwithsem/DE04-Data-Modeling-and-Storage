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

ROOT = Path(__file__).resolve().parent


def main():
    if len(sys.argv) != 2 or not sys.argv[1].isdigit():
        raise SystemExit("give a scale factor, for example: python load_scaled.py 4")
    factor = sys.argv[1]
    db = f"healthtech_x{factor}"

    if not (ROOT / "scaled" / f"x{factor}" / "data").is_dir():
        raise SystemExit(f"scaled/x{factor}/data not found, run: python scale_up.py --factor {factor}")

    print(f"creating database {db} (dropping it first if it exists)")
    run_psql("postgres", "-c", f"drop database if exists {db};")
    run_psql("postgres", "-c", f"create database {db};")

    # load.sql reads its csv files from data/, so run it from the scaled folder
    print(f"loading scale factor {factor} into {db}")
    folder = f"/work/scaled/x{factor}"
    run_psql(db, "-f", "/work/M04_Resources/schema.sql", workdir=folder)
    run_psql(db, "-f", "/work/M04_Resources/load.sql", workdir=folder)
    print(f"finished loading {db}")


if __name__ == "__main__":
    main()
