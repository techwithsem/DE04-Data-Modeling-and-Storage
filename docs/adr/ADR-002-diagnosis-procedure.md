# ADR-002: Diagnoses and procedures together (the many-to-many problem)

**Status:** accepted

## Context
An encounter can have many diagnoses and many procedures. If you join diagnoses to procedures directly, an encounter with 3 diagnoses and 2 procedures makes 6 rows. Any total taken over those rows counts the encounter 6 times.

The source makes this worse in two ways:
- The same code is written two ways, for example `I50.9` and `I509`. This happens in 15,114 diagnosis rows (5.9%), so 20 real codes appear as 37.
- The same code is entered twice on one encounter in 2,100 cases.

## Decision
- Two link tables hold the relationship: `encounter_diagnosis` and `encounter_procedure`. Each has one row per encounter and code, which the primary key enforces. Codes are cleaned to one spelling first.
- The answer to question 2 is a **count of encounters that had both** the diagnosis and the procedure. It is stored in `agg_dx_px_pair`, and the column is named `encounters_with_both`, so nobody mistakes it for money or patients.
- We do not split money across diagnoses. That would need weights (for example, is a visit with three diagnoses one third each?), and those weights are a clinical and finance decision nobody has made yet.

## Why
The question asks which conditions and treatments go together. A count of encounters answers that directly and needs no made-up weights.

## Alternatives rejected
- **Joining the raw tables:** this gives the wrong counts, because the code spelling splits pairs and repeated codes inflate them.
- **Weighting the bridge:** this gives correct totals only if someone agrees on the weights. Without an agreed rule, it produces a number nobody can defend.

## Cost
The pair counts can't be added up. One encounter is counted once in every pair it contains, so the sum of all pairs is larger than the number of encounters. The report says so.
