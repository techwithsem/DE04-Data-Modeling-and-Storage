# Storage memo: should HealthTech move reporting to MongoDB?

**To:** Dr Efua Mensah · **Re:** the "indexes or MongoDB" debate

## Recommendation
Keep clinical data and reporting in PostgreSQL. Moving to MongoDB would not make the four reports faster. It would make readmissions and revenue harder to get right, and it would add a product the brief rules out this year. Two smaller jobs, listed below, would suit a document or key-value store if HealthTech ever wants one.

## What the data and the questions are like
The records are closely linked. A patient has encounters, an encounter has diagnoses, procedures and bills, and a provider belongs to a department that changes over time. Every one of the four questions crosses those links. Readmissions compare one patient's visits across time, and revenue joins bills to encounters to specialties. New questions keep arriving, and nobody can list them in advance.

## Why that points to relational
- A document store is fast when you read one whole document, such as "everything about encounter 1041". The four questions read across thousands of documents and join them. That is what a relational database is built for.
- The slow reports were not caused by PostgreSQL. They came from asking a system built for recording care to do analysis on the fly. My reporting layer, still in PostgreSQL, answers all four questions in milliseconds (see the measurement report).
- The data problems I found need rules that check one table against another: orphan records, duplicate bills, a missing department. A schemaless store would accept even more of them silently.
- A star schema is already "shape the data for the question". That is the same idea document stores sell, done inside the database you already run.

**What would have to be true for MongoDB to be right:** the main workload would be fetching one patient's or one encounter's whole record by its id, at very high volume, with few questions across patients. That isn't HealthTech's reporting workload.

## Where a document or key-value store does fit
- **Cached report output.** Each morning's finished answers, such as the Q1 table as a single file for a dashboard, fit a key-value cache well. The key is the report and month, and the value is the result. A stale value just means a re-fetch.
- **An append-only audit log, or documents with no fixed shape,** such as free-text referral letters or device readings. A document store handles these well because the shape varies and nobody joins them.

Neither is needed today. PostgreSQL can hold both, using its JSON column type, until volume says otherwise.

## The "just add indexes" idea
This was tested on a copy of the clinical tables (see the measurement report). Indexes help some of the queries, but they leave the answers **wrong**, because duplicates, code spellings and copied encounters are still counted. They also add write work to the bedside system. Adding them to the clinical database is the one thing the brief rules out.

## What I could not verify
- I haven't tested MongoDB itself. The argument rests on how the questions access the data, not on a benchmark.
- I tested up to 12 times the extract size, which is about three years of growth at 20% a year. I haven't tested beyond that.
