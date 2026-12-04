# ADR-003: What I pre-computed

**Status:** accepted

## Context
The answers must come back fast enough to pull up during a meeting. I set the budget at **under one second**. The server is small (one CPU, 1 GB of memory). Reading 1.66 million encounters takes several seconds even when the tables are well designed.

## Decision
The refresh works out the answers once a night and stores them in four small tables. Reports read those tables.

| Table | Answers | Rows | Why it is safe to store |
|---|---|---|---|
| `agg_volume_month` | Q1 | 1,152 | Distinct patients are counted at refresh time. Distinct counts can't be added up, so there is also an `all` visit-type row with the true distinct patients for the month. |
| `agg_dx_px_pair` | Q2 | 300 | Encounter counts per pair, worked out from the link tables (ADR-002). |
| `agg_readmission_month` | Q3 | 288 | I store counts (discharges and readmissions), never rates. A rate for any period or group is the sum of readmissions divided by the sum of discharges. Averaging monthly rates would be wrong. |
| `agg_revenue_month` | Q4 | 312 | Sums of cleaned bills. These add up safely. |

The row counts are the same at every scale, because they depend only on the number of months and specialties, not on the number of encounters. A report therefore reads a few hundred rows whether the hospital has 140 thousand encounters or 1.7 million.

The expensive part of question 3, checking each discharge for a return visit within 30 days, is done once per refresh. Its results are stored as two yes/no columns on `fact_encounter`.

## Why plain tables and not materialised views
- The refresh rebuilds them inside the same transaction as the facts. Reports therefore never see new facts with old totals.
- A plain `REFRESH MATERIALIZED VIEW` would block readers during the rebuild, and the version that doesn't block needs extra setup. My tables are rebuilt at 02:00, inside one transaction, so readers see either last night's numbers or tonight's, never a mix.

## Cost
- Numbers are as fresh as the last refresh, which runs nightly. This is fine for monthly reports, but not for live operations.
- A new question needs either a new summary table or a query against `fact_encounter`, which takes a few seconds rather than milliseconds.
