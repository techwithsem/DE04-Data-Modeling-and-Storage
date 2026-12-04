# ADR-001: What one row of the central table means

**Status:** accepted

## Context
The four questions need different levels of detail. Readmissions need single encounters in date order for each patient. Specialty volumes, revenue and diagnosis–procedure pairs can all be built up from encounters. A table of monthly totals would be faster, but it could never answer a question about one patient.

## Decision
The central table is `reporting.fact_encounter`. **One row is one real encounter (one visit or one stay), with copied encounters removed.** Each row says who the patient was (merged if they were registered twice), which provider saw them and in which department, the specialty, the dates, how the visit ended, and whether a readmission followed.

Bills are kept in their own table, `fact_billing`, with one row per bill. Bills are not a column on the encounter because one encounter can have more than one bill, and a bill can arrive in a different month from the visit.

## Why
- This is the finest detail any of the four questions needs, and finer detail can always be added up into bigger totals. The reverse is impossible.
- A new question about encounters, such as "readmissions by hospital" or "visits by admission source", becomes a new query, not a rebuild.

## What it cannot answer
It cannot answer anything below the encounter. "Which diagnosis came first within a stay" and "which provider performed each procedure" are not in this table. They would need the diagnosis and procedure details, which the link tables only keep as codes.

## Cost
About one row per encounter: 1.66 million rows at the 12× scale. Reports that read it directly take a second or more, so the four questions read the small summary tables instead (see ADR-003).
