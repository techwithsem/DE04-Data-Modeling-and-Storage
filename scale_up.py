#!/usr/bin/env python3
"""
scale_up.py: grow the HealthTech clinical extract to a size where a slow design shows.

How it scales
-------------
The shipped CSVs are copy 0. The script writes FACTOR copies of every
*transactional* table (patients, encounters, diagnoses, procedures, billing).
Copy k shifts every id by k * OFFSET[table], so it is a disjoint
"parallel hospital population" that has exactly the same structure and the
same problems as the original:

  * orphan foreign keys stay orphans (the shifted id still has no parent),
  * NULLs, free-text codes, mixed sex coding, missing department_id before the
    upgrade, unclosed encounters, multiple bills per encounter, and so on, are
    copied as-is, so every problem rate is preserved,
  * patients' date_of_birth is moved back k days in copy k, so the
    duplicate-patient groups that exist *inside* the sample stay duplicates
    within their copy, while copies do not create false duplicates of each other,
  * dates of care are NOT shifted. The two-year window stays the same and
    volume per month grows, which matches "20% more activity a year".

Reference tables (specialties, departments, providers) are copied unchanged.
The network still has a few hundred providers, and provider ids, including the
orphan ones, are left alone.

The output is deterministic (no randomness), so anyone re-running it gets
byte-identical files and comparable timings.

Usage
-----
    python scale_up.py                 # default factor (4), writes scaled/x4/data/
    python scale_up.py --factor 12     # 3x the default, writes scaled/x12/data/

Then load with M04_Resources/load.sql, run from the output folder (see README.md).
"""
from __future__ import annotations

import argparse
import csv
import shutil
import sys
import time
from datetime import date, timedelta
from pathlib import Path

# the default factor turns the 138,688 sample encounters into about 555,000, the brief's "about half a million".
DEFAULT_FACTOR = 4

# these are the project folder, the shipped csv files and where the scaled files are written.
ROOT = Path(__file__).resolve().parent
DEFAULT_SRC = ROOT / "M04_Resources" / "data"
DEFAULT_OUT = ROOT / "scaled"

# each copy moves its ids up by these amounts, which are bigger than any id in the sample, so copies never clash.
# patient ids run from 700,001 to 999,996, so each copy adds 1,000,000.
# encounter, diagnosis, procedure and billing ids all stay below 10,000,000, so each copy adds 10,000,000.
# at factor 200 the largest id is about 2 billion, just under postgresql's integer limit of 2,147,483,647.
PATIENT_OFFSET = 1_000_000
ROW_OFFSET = 10_000_000
MAX_FACTOR = 200

# these small lookup tables are copied as they are, because the network keeps the same providers and departments.
REFERENCE_TABLES = ["specialties.csv", "departments.csv", "providers.csv"]

# this lists, for each table that grows, which id columns move up in each copy; other columns are copied unchanged.
TRANSACTIONAL = {
    "patients.csv":   {"patient_id": PATIENT_OFFSET},
    "encounters.csv": {"encounter_id": ROW_OFFSET, "patient_id": PATIENT_OFFSET},
    "diagnoses.csv":  {"diagnosis_id": ROW_OFFSET, "encounter_id": ROW_OFFSET},
    "procedures.csv": {"procedure_id": ROW_OFFSET, "encounter_id": ROW_OFFSET},
    "billing.csv":    {"billing_id": ROW_OFFSET, "encounter_id": ROW_OFFSET},
}


def shift_id(value: str, offset: int) -> str:
    """moves a numeric id up by the offset, and keeps empty or non-numeric values exactly as they are."""
    v = value.strip()
    # an empty id stays empty, so missing values are copied as missing values.
    if not v:
        return value
    try:
        return str(int(v) + offset)
    except ValueError:
        # a broken id stays broken, so the data problem is copied instead of repaired.
        return value


def shift_dob(value: str, days_back: int) -> str:
    """moves a date of birth back by a number of days, and keeps empty or broken dates as they are."""
    # the first copy and empty dates are left alone.
    if not value or days_back == 0:
        return value
    try:
        return (date.fromisoformat(value.strip()) - timedelta(days=days_back)).isoformat()
    except ValueError:
        # a broken date stays broken, so the data problem is copied instead of repaired.
        return value


def scale_table(src: Path, dst: Path, offsets: dict[str, int], factor: int) -> int:
    """writes the table factor times into a new file, moving the ids in each copy, and returns the rows written."""
    # this reads the whole sample table into memory; the largest one is only about 20 mb.
    with src.open(newline="", encoding="utf-8") as f:
        reader = csv.reader(f)
        header = next(reader)
        rows = list(reader)

    # this stops with a clear message if the csv does not have the id columns we expect.
    missing = set(offsets) - set(header)
    if missing:
        sys.exit(f"{src.name}: expected columns {sorted(missing)} not found in header {header}")

    # this finds the position of each id column, and of the birth date column in the patients table.
    idx = {header.index(col): off for col, off in offsets.items()}
    dob_idx = header.index("date_of_birth") if src.name == "patients.csv" else None

    written = 0
    with dst.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(header)
        # this writes copy 0 (the original rows) and then each moved copy.
        for k in range(factor):
            for row in rows:
                # copy 0 is written unchanged, and every later copy gets its ids and birth dates moved.
                if k:
                    row = list(row)
                    for i, off in idx.items():
                        row[i] = shift_id(row[i], off * k)
                    if dob_idx is not None:
                        row[dob_idx] = shift_dob(row[dob_idx], k)
                writer.writerow(row)
                written += 1
    return written


def main() -> None:
    """reads the scale factor, then copies the lookup tables and scales the five growing tables."""
    # this reads the options typed on the command line.
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--factor", type=int, default=DEFAULT_FACTOR,
                    help=f"copies of the transactional tables (default {DEFAULT_FACTOR}; 3x = {DEFAULT_FACTOR * 3})")
    ap.add_argument("--src", type=Path, default=DEFAULT_SRC, help="folder holding the shipped CSVs")
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT, help="output root; files go to OUT/x<factor>/data/")
    args = ap.parse_args()

    # this refuses factors that would push ids past postgresql's integer limit.
    if not 1 <= args.factor <= MAX_FACTOR:
        sys.exit(f"--factor must be between 1 and {MAX_FACTOR}")

    # this creates the output folder, for example scaled/x4/data.
    out = args.out / f"x{args.factor}" / "data"
    out.mkdir(parents=True, exist_ok=True)
    t0 = time.perf_counter()

    print(f"Scaling {args.src} by factor {args.factor} -> {out}")
    # this copies the lookup tables unchanged.
    for name in REFERENCE_TABLES:
        shutil.copyfile(args.src / name, out / name)
        print(f"  {name:<16} copied unchanged")
    # this scales each growing table and prints how many rows it wrote.
    for name, offsets in TRANSACTIONAL.items():
        n = scale_table(args.src / name, out / name, offsets, args.factor)
        print(f"  {name:<16} {n:>12,} rows")

    print(f"Done in {time.perf_counter() - t0:.1f}s. Scale factor: {args.factor}")


# this runs main() only when the file is run as a script, not when it is imported.
if __name__ == "__main__":
    main()
