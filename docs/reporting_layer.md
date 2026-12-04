# Deliverable 2: The reporting layer

## 1. What was built, in one paragraph
The reporting layer is a separate schema, `reporting`, next to the clinical data. It is built by a nightly job that only **reads** the clinical tables, and the account it runs under has no permission to change them. The job cleans the data and stores one row per real encounter. It keeps a history of where each provider worked, and works out the four answers in advance, so a report reads a few hundred ready-made rows instead of millions of raw ones. Diagrams are in `docs/erd.md`, and the reasons for each choice are in `docs/adr/`.

| Part | Files |
|---|---|
| Tables (DDL) | `sql/reporting/01_schema.sql` |
| One-off rebuild of provider history | `sql/reporting/02_provider_history_backfill.sql` |
| Nightly refresh | `sql/reporting/03_refresh.sql`, run by `scripts/refresh.py` |
| Health check (the improvement) | `sql/reporting/04_health.sql` |
| First-time setup | `scripts/setup_reporting.py` |
| The four questions | `sql/after/q1` to `q4` |

## 2. How it works, for a non-DBA
Think of the clinical system as a filing cabinet arranged for nurses: every form is filed under the patient it belongs to. That is perfect for "show me this patient", and terrible for "how many cardiology visits were there in March", which means opening every drawer.

Each night at 02:00, the refresh copies what it needs into a second cabinet arranged for managers. On the way it:
1. **Removes copies:** duplicate encounters and duplicate bills.
2. **Fixes errors that are clearly errors:** negative charges with the sign flipped, and one spelling for every diagnosis code.
3. **Joins up patients registered twice,** so each person is counted once.
4. **Takes specialty from the provider,** not from the error-prone copy on each visit.
5. **Records where each provider worked on each date,** keeping old departments instead of overwriting them.
6. **Works out the four answers** and files them in four small tables.

A report then reads one of those small tables. That is why it takes milliseconds.

The refresh is all or nothing. If it fails, reports keep showing last night's numbers, and the failure is logged. Running it twice gives the same result, and two refreshes can't run at once (ADR-005).

## 3. Timings: before and after

TIMINGS_TABLE

LATENCY_NOTE

## 4. Alternatives considered

| Option | What happens | Why not |
|---|---|---|
| **Keep querying the clinical tables** | See the "before" timings: readmissions take over 30 minutes, and the rest take seconds to tens of seconds. | Too slow, it loads the bedside system, and the answers are wrong (see the findings). |
| **Add indexes to the clinical tables** | INDEXES_RESULT | Not allowed: the brief forbids touching the clinical database. Indexes also make every bedside write slower, and they don't fix the wrong answers. |
| **Move to MongoDB** | Not tested. | The questions join patients, encounters, bills and providers across time, which a document store does poorly. It's also a new product, which the brief rules out this year. See `docs/memo.md`. |
| **Monthly totals only, no encounter table** | Fastest of all. | It could never answer a new question about individual encounters or patients, and readmissions need individual encounters (ADR-001). |
| **This design: encounter-level table plus ready-made answers** | All four questions answer in milliseconds, with corrected numbers. | It costs a nightly job, more tables (see below), and someone who owns them. |

## 5. What it costs

COSTS_TABLE

## 6. The answers

ANSWERS
