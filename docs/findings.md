# Deliverable 1: Diagnosis of the clinical system as it is

## 1. How big the data is

Measured after loading, not taken from the brief's estimate.

| Table | Extract | Default scale (4×) | 3× default (12×) |
|---|---|---|---|
| patients | 40,520 | 162,080 | 486,240 |
| encounters | 138,688 | 554,752 | 1,664,256 |
| diagnoses | 255,612 | 1,022,448 | 3,067,344 |
| procedures | 126,377 | 505,508 | 1,516,524 |
| billing | 136,612 | 546,448 | 1,639,344 |
| providers / departments / specialties | 318 / 33 / 12 | same | same |
| size on disk | 80 MB | 319 MB | 935 MB |

The extract covers admissions from 1 September 2024 to 31 August 2026, at three hospitals: Ridge Memorial, Korle Teaching and Tema General.

## 2. The four questions, asked of the clinical tables as they are

The queries are in `sql/before/`. They are the straightforward queries an analyst would write. Times are in milliseconds. Each one is the median of 5 warm runs, plus 1 cold run after a server restart and cache clear. Queries were stopped after 30 minutes. The server has 1 CPU and 1 GB of memory, as in the brief.

| Question | 4× cold | 4× warm (median) | 12× cold | 12× warm (median) |
|---|---|---|---|---|
| Q1 specialty volume by month | 2,183 | 2,757 | X12_Q1_COLD | X12_Q1_WARM |
| Q2 diagnosis + procedure pairs | 17,558 | 13,578 | X12_Q2_COLD | X12_Q2_WARM |
| Q3 readmission rate | **over 30 minutes** | **over 30 minutes** | X12_Q3_COLD | X12_Q3_WARM |
| Q4 revenue by month | 3,965 | 2,590 | X12_Q4_COLD | X12_Q4_WARM |

**What this means:**
- **Readmissions:** the readmission rate can't be produced in a meeting, or even in half an hour. This confirms the brief: today nobody can compute it in under an hour.
- **Why it's so slow:** the plan is in `results/plans/`. For every discharge, the database searches all of the patient's encounters without an index, so the work grows with the square of the data.
- **The other three questions** take 2–20 seconds at today's size. Each run reads every row of the big tables, which is the load that slows bedside systems when analysts run it during the day.

**The answers are also wrong, not just slow.** The problems below change every one of the four answers:

| Question | What the raw query gets wrong |
|---|---|
| Q1 | It counts 261 copied encounters. It counts patients registered twice as two people. 1% of encounters carry a wrong specialty copy. |
| Q2 | One diagnosis appears under two spellings (`I50.9` and `I509`), so each pair is split in two. Repeated codes inflate counts. |
| Q3 | It counts outpatient follow-ups, planned returns, transfers and copies as readmissions. It misses readmissions split across duplicate patient ids. See ADR-006. |
| Q4 | It counts duplicate bills twice, counts negative charges as refunds, and silently drops bills that match no encounter. |

The corrected answers are in `docs/reporting_layer.md`.

## 3. Every problem found, ranked by risk

**Risk** combines how much a wrong number could cost Dr Mensah (the readmission penalty, money reported to the board, compliance) and how often the problem occurs. All counts are from the extract. The scaled copies have the same rates.

| Rank | Problem | How it was found | Size | Impact | Risk |
|---|---|---|---|---|---|
| 1 | **The readmission definition counts the wrong things.** Outpatient follow-ups, planned returns and transfers all count. | I applied the brief's definition and broke the result down by visit type and discharge type. | 24.7% by the brief's definition, against 11.3% for unplanned inpatient returns | The penalty metric would more than double. This is the most expensive number in the brief. | **High** |
| 2 | **Patients registered twice under different ids** | I grouped patients by name (ignoring case), birth date, city, region and registration date. | 424 pairs (1% of patients), all with ids 740002–740519, and both ids have encounters | Each person's history is split, so readmissions are missed and distinct patients are overcounted. | **High** |
| 3 | **Department history is lost before 1 July 2025** | I counted empty `department_id` by month. Then I compared encounter departments with providers' current departments. | 57,434 encounters (41%) have no department. 29 providers have moved since. | Reports about the past put people in today's department, which is a compliance issue. It can only partly be recovered (ADR-004). | **High** |
| 4 | **Duplicate bills** | I grouped bills by every column except the id. | 420 bills worth GH₵872,821 | Revenue is overstated by that amount. | **High** |
| 5 | **"Expired" doesn't mean the patient died** | I checked for visits after an "expired" discharge. | 2,690 "expired" encounters. 1,526 are outpatient, and 73% of these patients come back. | Deaths can't be removed from readmission counts. Anyone trusting the code would get wrong mortality figures. | **Medium–high** |
| 6 | **Negative charges** | I looked at the sign and at the paid amount. | 141 bills. Each is the only bill on its encounter, and the paid amount matches the positive value. | They are sign errors, not refunds. Revenue is understated by GH₵595,963. | **Medium** |
| 7 | **Copied encounters** | I grouped encounters by patient, provider, visit type and dates, then checked for diagnoses and bills. | 261 copies with no diagnosis and no bill, all with high ids | Volumes are inflated, and each copy looks like a same-day readmission. | **Medium** |
| 8 | **Two spellings of the same diagnosis code** | I checked codes against the ICD-10 pattern. | 15,114 rows (5.9%). 20 real codes appear as 37. | Q2 pairs are split, and every "top diagnosis" list is wrong. | **Medium** |
| 9 | **Payment status contradicts the amounts** | I compared `payment_status` with `paid_amount`. | 9,056 "paid" with nothing paid. 9,004 "outstanding" but fully paid. | Status can't be used for collections reporting. I report billed revenue, and amounts collected separately. | **Medium** |
| 10 | **The specialty copy on encounters disagrees with the provider** | I compared `encounters.specialty_id` with `providers.specialty_id`. | 1,397 encounters (1%), spread across 314 providers | Some volumes and revenue go to the wrong specialty. When the two disagree, the provider's specialty matches the department 758 times out of 780, so the copy is the wrong one. | **Medium–low** |
| 11 | **Bills with no encounter** | I looked for bills whose encounter doesn't exist. | 311 bills worth GH₵636,178 | A join silently drops this money. I report it as "no matching visit". | **Medium–low** |
| 12 | **Discharged before admitted** | I compared the two dates. | 180 encounters, 1–4 days apart | The length of stay is negative. These can't count as discharges for readmissions. | **Low** |
| 13 | **Encounters never closed** | I counted empty discharge dates by month. | 312 left open for over a month. Another 253 are in August 2026. | The 312 can't be judged for readmission. The 253 are explained in the next section. | **Low** |
| 14 | **Encounters pointing to unknown patients or providers** | I looked for patient and provider ids that don't exist. | 95 unknown patients, 240 unknown providers | These are small. Unknown providers fall back to the specialty copy. | **Low** |
| 15 | **More than one primary diagnosis** | I counted primary diagnoses per encounter. | 1,515 encounters | This doesn't affect the four questions. It would distort a "main reason for visit" report. | **Low** |
| 16 | **The same code entered twice on one encounter** | I counted repeated codes per encounter. | 2,100 cases | Pair counts are inflated if not removed. | **Low** |
| 17 | **Sex is coded ten ways, and may be unreliable** | I counted distinct values. | `F` 6,713, `M` 6,557, `f` 3,511, `m` 3,467, `Female` 3,431, `U` 3,403, `1` 3,375, empty 3,372, `Male` 3,354, `2` 3,337 | There is no lookup table or rule, so each system wrote its own format. Grouping by sex would show ten groups. Even after cleaning, the values look doubtful: the first patient is "Daniel, Female", and `1`/`2` could mean either. None of the four questions uses sex, so it is not cleaned. If a report needs it, map it to male, female or unknown with a small lookup, and label `1`/`2` as an assumption. | **Low** |
| 18 | **Impossible birth dates** | I checked the range and compared with admission dates. | 24 in the future, 70 before 1900, 139 admitted before birth | Age reports would be wrong. Not used here. | **Low** |
| 19 | **Overlapping inpatient stays for one patient** | I checked for inpatient stays that overlap in time. | 191 pairs | Either a transfer or a data entry error. This is small. | **Low** |
| 20 | **Encounters with no diagnosis and no bill** | I counted encounters with neither. | 2,806, mostly outpatient, most with high ids | 261 are the copies above. I couldn't verify the rest: they may be no-shows or registrations. They are kept, and flagged. | **Low** |

## 4. Things that look wrong but are not

Effort spent fixing these would be wasted.

| Looks wrong | Why it's fine |
|---|---|
| Department is empty on 41% of encounters | It's empty on every encounter before 1 July 2025 and on none after. It's the system upgrade, not lost data. The history it can't show is covered in ADR-004. |
| 253 encounters in August 2026 have no discharge date | That's the last month of the extract. These patients were most likely still in hospital when the data was taken. |
| 54,152 encounters have no procedure | Most are outpatient visits, which often involve no procedure. |
| Hospital name is repeated on every department row | It's redundant, but it's consistent: 3 hospital ids and 3 names, with no conflicts. It's harmless in a 33-row table. |
| Bills are always dated the day of admission | It's consistent across all bills, so billing month and visit month are the same. Nothing to fix. |
| 12 inactive providers have 5,229 encounters | All 12 kept seeing patients until the last week of the data (their last visits fall between 24 and 31 August 2026). So the `active` flag is wrong or set ahead of time, not a record of who has left. Reports ignore the flag and count every encounter. |
| No foreign keys, and no indexes beyond primary keys | That's a design choice in a busy recording system, where every index slows writes. I don't change it (the brief forbids it), and the reporting layer doesn't need it. |
