# Improvement beyond the brief: a morning health check

## The problem it solves
The reports only help if they are fresh and the data under them hasn't quietly got worse. Today nobody would know that last night's refresh failed until an analyst noticed odd numbers, possibly in front of the board. Nobody would know either if the front end started sending, say, twice as many duplicate bills. The last contractor's work failed because nobody could see inside it. This check makes the state of the layer visible to anyone.

## What was built
- **`reporting.refresh_log`:** one row per refresh, showing when it started and finished, whether it succeeded, failed or was skipped, how recent the data is, and how many encounters were loaded. `refresh.py` marks a crashed run as failed.
- **`reporting.dq_check`:** each refresh counts 13 known data problems, such as duplicate bills, unknown patients, copied encounters, patients registered twice, encounters missing a department since the upgrade, and provider moves found that night. These are the problems from the findings memo, now measured every night.
- **`reporting.health`:** a view that turns the two tables into a short traffic-light list. Anyone can read it with one command (README, step 7).

| Status | Meaning |
|---|---|
| ok | Nothing to do. |
| warning | Look at it today. For example, a data problem grew by more than 20% since the previous refresh or by more than 50% since the first one, or a refresh was skipped. |
| problem | Don't use the reports. For example, the last refresh failed or got stuck, or the numbers are more than 26 hours old. |

## What it looks like (the extract, after the test runs)

This is the full output, all 15 rows, saved in `results/health_sample.txt`:

```
                           item                           | status |                                  detail                                  
----------------------------------------------------------+--------+--------------------------------------------------------------------------
 last refresh                                             | ok     | run 12 succeeded, started 2026-12-04 16:07
 numbers last updated                                     | ok     | 2026-12-04 16:08 (0 hours ago), data up to 2026-08-31, 138427 encounters
 check: bills with no matching encounter                  | ok     | 310 rows (previous run 310, first run 310)
 check: copied encounters removed                         | ok     | 261 rows (previous run 261, first run 261)
 check: diagnosis codes written without the dot           | ok     | 15114 rows (previous run 15114, first run 15114)
 check: discharge before admission                        | ok     | 180 rows (previous run 180, first run 180)
 check: duplicate bills removed                           | ok     | 420 rows (previous run 420, first run 420)
 check: encounters never closed (older than 30 days)      | ok     | 312 rows (previous run 312, first run 312)
 check: encounter specialty differs from provider         | ok     | 1397 rows (previous run 1397, first run 1397)
 check: encounters without a department since the upgrade | ok     | 0 rows (previous run 0, first run 0)
 check: encounters with unknown patient                   | ok     | 95 rows (previous run 95, first run 95)
 check: encounters with unknown provider                  | ok     | 240 rows (previous run 240, first run 240)
 check: negative charges corrected                        | ok     | 140 rows (previous run 140, first run 140)
 check: patients registered twice                         | ok     | 424 rows (previous run 424, first run 424)
 check: provider department changes found tonight         | ok     | 0 rows (previous run 0, first run 0)
(15 rows)
```

## Tested
`tests/check_refresh.py` runs six checks against a real database and prints pass or fail for each. Its saved output is in `results/check_refresh_output.txt`:

```
PASS  1 refresh twice: same fingerprint after a second run
PASS  2 two refreshes at once: second run said 'already running' and was logged as 'skipped'
PASS  3 failed refresh: logged as 'failed', reports still show the previous refresh
PASS  4 stuck refresh: problem - run 27 never finished (failed or stuck), started 2026-12-04 13:19
PASS  5 growing data problem: warning - 840 rows (previous run 420, first run 420)
PASS  6 clinical untouched: encounters|bills|diagnoses|indexes = 138688|136612|255612|8
all checks passed
```

- **A failed refresh** (check 3): the loader loses access to one clinical table halfway through. The refresh rolls back, reports keep the previous numbers, and the run is logged as `failed`.
- **Two refreshes at once** (check 2): the second one is logged as `skipped` and stops. The health check shows a **warning**.
- **A refresh that never finished** (check 4): after two hours the health check shows a **problem**. A refresh that runs past two hours is also stopped by `refresh.py` and logged as `failed`.
- **A growing problem** (check 5): a problem count that doubles shows a **warning** with the old and new numbers. A count that creeps up slowly also warns once it is 50% above the first refresh.
- **The clinical data is untouched** (check 6): the row counts and the 8 original indexes are the same before and after.

Writing the test also found a real bug, which is now fixed. Two refreshes started from the same terminal waited for each other instead of the second one stopping, because both were attached to the same input.

## What it's worth to Dr Mensah
- **She knows before the meeting whether to trust the numbers.** A ten-second check replaces finding out from a board member.
- **It isn't a black box.** Any analyst can read one view and see what ran, when, and what the data looked like. The answer doesn't depend on one person.
- **Data problems are tracked, not just found once.** The findings memo lists the problems found this month. The check tells her team if one of them grows next month, for example a front-end change that starts duplicating bills.
- **It costs almost nothing:** two small tables and one view, plus a few seconds added to the nightly refresh.
