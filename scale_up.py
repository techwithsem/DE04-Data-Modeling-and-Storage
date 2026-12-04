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

DEFAULT_FACTOR = 4  # 138,688 sample encounters x 4 ≈ 555k, the brief's "about half a million"

ROOT = Path(__file__).resolve().parent
DEFAULT_SRC = ROOT / "M04_Resources" / "data"
DEFAULT_OUT = ROOT / "scaled"

# Per-copy id offsets. Each is larger than the full id range seen in the
# sample, orphans included, so copies can never collide:
#   patient_id   700,001 - 999,996      -> offset 1,000,000
#   encounter_id 1,000,001 - 2,099,463  -> offset 10,000,000 (billing has orphans up to 2.1M)
#   diagnosis/procedure/billing ids < 9M -> offset 10,000,000
# At factor 200, 10M * 200 = 2e9, which is just under PostgreSQL's integer max of 2,147,483,647.
PATIENT_OFFSET = 1_000_000
ROW_OFFSET = 10_000_000
MAX_FACTOR = 200

REFERENCE_TABLES = ["specialties.csv", "departments.csv", "providers.csv"]

# table -> {column: offset}. A column not listed is copied verbatim.
TRANSACTIONAL = {
    "patients.csv":   {"patient_id": PATIENT_OFFSET},
    "encounters.csv": {"encounter_id": ROW_OFFSET, "patient_id": PATIENT_OFFSET},
    "diagnoses.csv":  {"diagnosis_id": ROW_OFFSET, "encounter_id": ROW_OFFSET},
    "procedures.csv": {"procedure_id": ROW_OFFSET, "encounter_id": ROW_OFFSET},
    "billing.csv":    {"billing_id": ROW_OFFSET, "encounter_id": ROW_OFFSET},
}


def shift_id(value: str, offset: int) -> str:
    """Shift a numeric id. Empty (NULL) and non-numeric values are kept as-is,
    so data problems survive scaling instead of being repaired by it."""
    v = value.strip()
    if not v:
        return value
    try:
        return str(int(v) + offset)
    except ValueError:
        return value


def shift_dob(value: str, days_back: int) -> str:
    if not value or days_back == 0:
        return value
    try:
        return (date.fromisoformat(value.strip()) - timedelta(days=days_back)).isoformat()
    except ValueError:
        return value  # malformed dates stay malformed


def scale_table(src: Path, dst: Path, offsets: dict[str, int], factor: int) -> int:
    with src.open(newline="", encoding="utf-8") as f:
        reader = csv.reader(f)
        header = next(reader)
        rows = list(reader)

    missing = set(offsets) - set(header)
    if missing:
        sys.exit(f"{src.name}: expected columns {sorted(missing)} not found in header {header}")
    idx = {header.index(col): off for col, off in offsets.items()}
    dob_idx = header.index("date_of_birth") if src.name == "patients.csv" else None

    written = 0
    with dst.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(header)
        for k in range(factor):
            for row in rows:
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
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--factor", type=int, default=DEFAULT_FACTOR,
                    help=f"copies of the transactional tables (default {DEFAULT_FACTOR}; 3x = {DEFAULT_FACTOR * 3})")
    ap.add_argument("--src", type=Path, default=DEFAULT_SRC, help="folder holding the shipped CSVs")
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT, help="output root; files go to OUT/x<factor>/data/")
    args = ap.parse_args()

    if not 1 <= args.factor <= MAX_FACTOR:
        sys.exit(f"--factor must be between 1 and {MAX_FACTOR}")

    out = args.out / f"x{args.factor}" / "data"
    out.mkdir(parents=True, exist_ok=True)
    t0 = time.perf_counter()

    print(f"Scaling {args.src} by factor {args.factor} -> {out}")
    for name in REFERENCE_TABLES:
        shutil.copyfile(args.src / name, out / name)
        print(f"  {name:<16} copied unchanged")
    for name, offsets in TRANSACTIONAL.items():
        n = scale_table(args.src / name, out / name, offsets, args.factor)
        print(f"  {name:<16} {n:>12,} rows")

    print(f"Done in {time.perf_counter() - t0:.1f}s. Scale factor: {args.factor}")


if __name__ == "__main__":
    main()
