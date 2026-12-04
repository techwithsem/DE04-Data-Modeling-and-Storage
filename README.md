# DE04-Data-Modeling-and-Storage

## HealthTech reporting layer

A separate reporting layer in PostgreSQL that answers four leadership questions in under a second, without touching the clinical database.

## What is where

| Path | What it is |
|---|---|
| `main.py` | Runs every step below in order with one command |
| `scale_up.py` | Makes the bigger copies of the data (4× and 12×) |
| `scripts/` | The individual steps: load a copy, build the reporting layer, refresh it, time the queries |
| `docs/findings.md` | Deliverable 1: the four questions on the clinical tables as they are, and every data problem ranked by risk |
| `docs/reporting_layer.md` | Deliverable 2: the design, how the refresh works, and the before/after timings |
| `docs/erd.md`, `docs/erd/` | Diagrams of the clinical system and the reporting layer (PNG images, with their Mermaid source) |
| `docs/adr/` | Deliverable 3: six decision notes |
| `docs/memo.md` | Deliverable 3: the storage memo (MongoDB or not) |
| `docs/memo_dr_mensah.md` | Deliverable 4: the one-page memo |
| `docs/improvement.md` | Deliverable 5: the health check |
| `sql/before/` | The four questions on the raw clinical tables |
| `sql/reporting/` | The reporting layer: tables, history backfill, nightly refresh, health check |
| `sql/after/` | The four questions on the reporting layer |
| `sql/indexes_only/` | Builds a copy of the clinical tables with indexes, for the "just add indexes" test |
| `tests/check_refresh.py` | Six checks that prove the refresh and health check behave as documented |
| `results/` | Timings (`timings.csv`), query plans, and the output of the checks |
| `M04_Resources/` | The shipped schema, load script and extract |

## How to run it

You need **Docker Desktop** and **Python 3.9 or newer**; it was tested with Python 3.14.0 (see `.python-version`). The scripts use only Python's built-in modules, so there is nothing to install, and they work the same on Windows, macOS and Linux. Run every command from this folder.

**The quick way:** copy `.env.example` to `.env`, set `POSTGRES_PASSWORD`, then run `python main.py`. It starts the server, loads the extract, makes and loads the 4× and 12× copies, builds the reporting layer in each database, and prints the health check. Steps that are already done are skipped, so running it again is safe. Add `--bench` to time the queries as well, or `--factors 4` to build only the 4× copy. The table below shows the same steps one at a time.

| Step | Command | Takes about |
|---|---|---|
| 1. Set a password | Copy `.env.example` to `.env` and set `POSTGRES_PASSWORD`. Never commit `.env`. | — |
| 2. Start the server (PostgreSQL 16.15, 1 CPU, 1 GB, as in the brief) | `docker compose up -d` | 1 minute |
| 3. Load the extract into the default database | see the command below | 30 seconds |
| 4a. Make the scaled data | `python scale_up.py` (factor 4) and `python scale_up.py --factor 12` | 25 s and 70 s |
| 4b. Load each size into its own database | `python scripts/load_scaled.py 4` and `python scripts/load_scaled.py 12` (add `--replace` to rebuild one that exists) | 2½ min and 12 min |
| 5. Build the reporting layer | `python scripts/setup_reporting.py healthtech_x4` | SETUP_TIMES |
| 6. Refresh it every night at 02:00 (see ADR-005) | `python scripts/refresh.py healthtech_x4` | REFRESH_TIMES |
| 7. Check it each morning | see the command below | 1 second |
| 8. Prove the refresh is safe (6 checks) | `python tests/check_refresh.py healthtech` | 4 minutes |
| 9. Time the queries | `python scripts/bench.py --db healthtech_x4 --label after --scale 4 --schema reporting sql/after/q*.sql` | a few minutes |

Step 3, load the extract:
```bash
docker exec -w /work/M04_Resources healthtech-pg sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -f schema.sql && psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -f load.sql'
```

Step 7, the morning health check, for the `healthtech_x4` database:
```bash
docker exec healthtech-pg sh -c 'psql -U "$POSTGRES_USER" -d healthtech_x4 -c "select item, status, detail from reporting.health"'
```

To test the "just add indexes" idea on a copy of the clinical tables, build the copy, then run the unchanged "before" queries against it:
```bash
docker exec -i healthtech-pg sh -c 'psql -U "$POSTGRES_USER" -d healthtech_x4' < sql/indexes_only/build_indexed_copy.sql
python scripts/bench.py --db healthtech_x4 --label indexes_only --scale 4 --schema indexed_copy sql/before/q*.sql
```

## How timings are measured
Each query gets one cold run and then five warm runs, and I report the median of the warm runs. Before the cold run, the server is restarted and Docker's file cache is cleared. The scale factor is shown next to every number. Each query is run in full with its output thrown away; I never wrap it in `count(*)` or add `LIMIT`, because both can change what the database actually does.
