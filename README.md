# DE04-Data-Modeling-and-Storage

## HealthTech reporting layer

A separate reporting layer in PostgreSQL that answers four leadership questions in under a second, without touching the clinical database.

## What is where

| Path | What it is |
|---|---|
| `docs/findings.md` | Deliverable 1: the four questions on the clinical tables as they are, and every data problem ranked by risk |
| `docs/reporting_layer.md` | Deliverable 2: the design, how the refresh works, and the before/after timings |
| `docs/erd.md` | Diagrams of the clinical system and the reporting layer |
| `docs/adr/` | Deliverable 3: six decision notes |
| `docs/memo.md` | Deliverable 3: the storage memo (MongoDB or not) |
| `docs/memo_dr_mensah.md` | Deliverable 4: the one-page memo |
| `docs/improvement.md` | Deliverable 5: the health check |
| `sql/before/` | The four questions on the raw clinical tables |
| `sql/reporting/` | The reporting layer: tables, history backfill, nightly refresh, health check |
| `sql/after/` | The four questions on the reporting layer |
| `sql/indexes_only/` | The "just add indexes" test, on a copy of the clinical tables |
| `results/` | Timings (`timings.csv`) and query plans |
| `M04_Resources/` | The shipped schema, load script and extract |

## How to run it

You need Docker Desktop and Python 3. That is all. The scripts use only Python's built-in modules and work the same on Windows, macOS and Linux. Run every command from this folder.

1. **Set a password.** Copy `.env.example` to `.env` and set `POSTGRES_PASSWORD`. Never commit `.env`.
2. **Start the server:** `docker compose up -d`. This runs PostgreSQL 16.15 with 1 CPU and 1 GB of memory, as the brief describes.
3. **Load the extract** into the default database:
   ```bash
   docker exec -w /work/M04_Resources healthtech-pg sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -f schema.sql && psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -f load.sql'
   ```
4. **Make and load the scaled data.** Each size gets its own database. The 12× load takes about 25 minutes.
   ```bash
   python scale_up.py              # default factor 4  -> scaled/x4
   python scale_up.py --factor 12  # 3x the default    -> scaled/x12
   python load_scaled.py 4         # -> database healthtech_x4
   python load_scaled.py 12        # -> database healthtech_x12
   ```
5. **Build the reporting layer** in a database: `python setup_reporting.py healthtech_x4`
6. **Refresh it nightly:** `python refresh.py healthtech_x4`. Schedule it for 02:00 (see ADR-005).
7. **Check it each morning:** run `select * from reporting.health;`
8. **Time the queries:** `python bench.py --db healthtech_x4 --label after --scale 4 sql/after/q*.sql`

## How timings are measured
Each query gets one cold run and then five warm runs, and we report the median of the warm runs. Before the cold run, the server is restarted and Docker's file cache is cleared. The scale factor is shown next to every number. Each query is run in full with its output thrown away; we never wrap it in `count(*)` or add `LIMIT`, because both can change what the database actually does.
