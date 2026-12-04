# Improvement beyond the brief: a morning health check

## The problem it solves
The reports only help if they are fresh and the data under them hasn't quietly got worse. Today nobody would know that last night's refresh failed until an analyst noticed odd numbers, possibly in front of the board. Nobody would know either if the front end started sending, say, twice as many duplicate bills. The last contractor's work failed because nobody could see inside it. This check makes the state of the layer visible to anyone.

## What was built
- **`reporting.refresh_log`:** one row per refresh, showing when it started and finished, whether it succeeded, failed or was skipped, how recent the data is, and how many encounters were loaded. `refresh.py` marks a crashed run as failed.
- **`reporting.dq_check`:** each refresh counts 13 known data problems, such as duplicate bills, unknown patients, copied encounters, patients registered twice, encounters missing a department since the upgrade, and provider moves found that night. These are the problems from the findings memo, now measured every night.
- **`reporting.health`:** a view that turns the two tables into a short traffic-light list. Anyone can run `select * from reporting.health;`

| Status | Meaning |
|---|---|
| ok | Nothing to do. |
| warning | Look at it today. For example, a data problem grew by more than 20% since the previous refresh, or a refresh was skipped. |
| problem | Don't use the reports. For example, the last refresh failed or got stuck, or the numbers are more than 26 hours old. |

## What it looks like (extract, after the first refresh)

```
 item                                         | status | detail
----------------------------------------------+--------+------------------------------------------------
 last refresh                                 | ok     | run 1 succeeded, started 2026-12-04 14:26
 numbers last updated                         | ok     | 2026-12-04 14:26 (0 hours ago), data up to 2026-08-31, 138427 encounters
 check: bills with no matching encounter      | ok     | 310 rows
 check: copied encounters removed             | ok     | 261 rows
 check: duplicate bills removed               | ok     | 420 rows
 check: patients registered twice             | ok     | 424 rows
 check: provider department changes found ... | ok     | 0 rows
 ...
```

## Tested
- **A failed refresh:** a refresh stopped halfway leaves the run marked `running`. After two hours the check shows it as a **problem** ("never finished"). `refresh.py` marks a crash as `failed` straight away.
- **A clashing refresh:** a second refresh started during the first is logged as `skipped` and shows as a **warning**.
- **A growing problem:** if a problem count rises by more than 20%, its line shows a **warning** with the old and new numbers.

See the measurement report for the test output.

## What it's worth to Dr Mensah
- **She knows before the meeting whether to trust the numbers.** A ten-second check replaces finding out from a board member.
- **It isn't a black box.** Any analyst can read one view and see what ran, when, and what the data looked like. The answer doesn't depend on one person.
- **Data problems are tracked, not just found once.** The findings memo lists the problems found this month. The check tells her team if one of them grows next month, for example a front-end change that starts duplicating bills.
- **It costs almost nothing:** two small tables and one view, plus a few seconds added to the nightly refresh.
