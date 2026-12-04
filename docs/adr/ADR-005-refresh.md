# ADR-005: How the refresh stays safe, and where the layer lives

## Where the layer lives: a separate schema, read-only access to clinical
The reporting layer is the schema `reporting`, in the same PostgreSQL server as the clinical extract. It is loaded by a role, `reporting_loader`, that may only **read** the clinical schema. The refresh therefore can't change clinical data even by mistake. Report users get the `report_reader` role, which sees `reporting` only.

I chose a separate schema over a separate database because the refresh has to read clinical tables. Within one database that is a plain query. Across databases it would need an extra connector to set up, secure and maintain, and the brief asks for no new products. **In production, the refresh should read from a copy of the clinical database (a read replica or the nightly extract), never from the live system.** One 02:00 read is light, but it shouldn't share a server with bedside systems.

I checked that the clinical schema was untouched: it has the same 8 primary-key indexes it shipped with, and the same row counts before and after every refresh.

## How the refresh works
`refresh.py` runs `sql/reporting/03_refresh.sql` every night at **02:00**. It is safe in four ways:

| Risk | What I do | What it costs |
|---|---|---|
| A refresh fails halfway | Everything runs in **one transaction**. If any step fails, nothing changes and reports keep last night's numbers. `refresh.py` marks the run as failed in `refresh_log`. | Reports show old numbers until someone fixes the cause and re-runs it. |
| Someone re-runs it | Facts and summary tables are emptied and rebuilt, so a second run gives exactly the same result (tested: identical row fingerprints). Provider history only changes when the clinical data changes. | A full rebuild every night: about **1 minute** for the extract and longer at the scaled sizes (see the measurement report). That is fine at night. |
| Two refreshes start at once (a scheduled run plus a manual one) | The first run takes a lock. The second finds the lock taken, writes `skipped` to the log and stops (tested). | The second run is lost rather than queued. I prefer a late number to a doubled one. |
| People read while it runs | Readers see last night's numbers until the refresh commits. Emptying the tables locks them briefly, so a report started at 02:00 waits until the refresh finishes rather than seeing half-loaded data. | A report run during the refresh waits a few minutes. That is why it runs at 02:00. |

## The refresh as a picture

```mermaid
flowchart TD
    start([02:00: the scheduler runs scripts/refresh.py]) --> lock{Is another refresh<br/>already running?}
    lock -- yes --> skip[Write 'skipped' to the log and stop.<br/>Nothing changes.]
    lock -- no --> log[Write 'running' to the log]
    log --> tx[Start one transaction]
    tx --> hist[Update provider history:<br/>close old rows, open new ones]
    hist --> empty[Empty the tables that are rebuilt each night]
    empty --> clean[Read the clinical tables and clean them:<br/>merge duplicate patients, drop copied encounters,<br/>fix diagnosis codes, duplicate bills and negative charges]
    clean --> facts[Fill the encounter, link and bill tables,<br/>and work out the readmission flags]
    facts --> answers[Build the four ready-made answer tables]
    answers --> checks[Count tonight's data problems for the health check]
    checks --> ok{Did every step work?}
    ok -- yes --> commit[Write 'succeeded' and save everything at once.<br/>Readers now see tonight's numbers.]
    ok -- no --> undo[Undo everything. Readers keep last night's numbers.<br/>refresh.py writes 'failed' to the log.]
    commit --> done([Release the lock])
    undo --> done
```

## Why a full rebuild and not loading only new rows
Loading only new rows is faster, but it can miss rows. For example, an encounter discharged late would have to be updated, and a patient merged later would change older counts. Each night's full rebuild fixes every past row with today's rules. At 1.66 million encounters it still fits easily in the night. If the volume grows ten times, I would switch to reloading only the last 60 days, using the same delete-and-insert transaction.

## Schedule
- **Linux or macOS:** a cron entry `0 2 * * * cd /path/to/DE04 && python3 scripts/refresh.py healthtech`
- **Windows:** Task Scheduler, daily at 02:00, running `python scripts/refresh.py healthtech` in this folder

Each morning, `select * from reporting.health;` shows whether it worked.
