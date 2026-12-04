# ADR-006: The readmission definition and its holes

**Status:** accepted. The final definition is Dr Mensah's decision; I report both side by side.

## The definition I was given
"A discharge followed by a new encounter for the same patient within 30 days."

## The holes, with how much each one matters in the extract

| # | Hole | Size in the extract | What I did |
|---|---|---|---|
| 1 | **Every visit has a discharge.** Outpatient visits "discharge" the same day, so a routine follow-up after a clinic visit counts as a readmission. | 80,676 of 138,688 encounters are outpatient | The strict version counts inpatient stays only. |
| 2 | **Planned returns count.** A booked second stage of treatment is not a failure of care. | 4,961 encounters end with `planned_readmission` | The strict version leaves these out. |
| 3 | **Transfers count.** A patient moved to another hospital and admitted there is not readmitted. | 8,206 encounters end with `transferred` | The strict version leaves these out. |
| 4 | **A new encounter can be anything.** A pharmacy or outpatient check is not a readmission. | — | The strict version counts only inpatient or emergency returns. |
| 5 | **"Within 30 days" is unclear on the same day.** Does a return on the discharge day count? | — | Both versions count days 1 to 30 after discharge. Same-day returns are usually transfers or a continuation of the same stay. |
| 6 | **The last 30 days can't be judged yet.** A discharge on 25 August 2026 has had only 6 days to come back. | About 1 month of discharges | Both versions leave out discharges in the last 30 days of the data until a later refresh. |
| 7 | **Missing or impossible discharge dates.** | 565 never closed (253 of them are simply still in hospital at the end of the data). 180 discharged before admission. | Neither counts as a discharge. They are listed in the data checks. |
| 8 | **The same person under two ids** splits their history, so their readmissions are missed. | 424 duplicate patient records, all with encounters | Patients are merged when name, birth date, city, region and registration date all match. See "Could the merge join two different people?" below. |
| 9 | **Copied encounters** look like a return on the same day. | 261 copies | Removed. |
| 10 | **Which specialty gets the blame?** The one that discharged the patient, or the one they came back to? | — | The specialty of the **discharge**, because the question is which specialties keep readmitting. |
| 11 | **Deaths.** A patient who dies can't be readmitted, so they should leave the count. | 2,690 encounters say `expired`, but 1,526 of them are outpatient visits and 73% of these patients visit again later | `expired` encounters **stay in both counts, unchanged**. Nothing replaces the code, because there is no other death record in the extract. This is an **open question for Dr Mensah**: what does `expired` mean in the front end? If it turns out to mean death for inpatient stays only, the strict rate would drop those discharges (595 inpatient encounters). |
| 12 | **Visits outside the network** are invisible. | Unknown | I can't fix this. All rates are "returns to the network's hospitals". |

## Could the merge join two different people?
I measured the risk instead of assuming it:
- All 424 merged pairs consist of one original patient and one id from a late block of ids (740002–740520). That looks like a batch of re-registrations.
- **No pair joins two original patients.** That is where a coincidental match between two real people would appear.
- A looser rule (name and birth date only) would merge **38 more pairs**. Those patients differ in city, region or registration date, so they are most likely different people. The strict rule leaves them apart.
- The other 95 ids in the late block match no original patient even on name and birth date, so no duplicates are being missed.

The false-merge risk is therefore low, but not zero: two different people could share all five details. A national id (such as the NHIS number) would remove the risk. The extract doesn't carry one.

## Decision
I report two rates side by side:
- **As defined in the brief** (holes 5–9 fixed): any encounter 1–30 days after any discharge.
- **Recommended:** an inpatient discharge (not transferred, not planned), followed by an inpatient or emergency encounter 1–30 days later. This is close to how readmission penalties are usually measured.

On the extract, the brief's version gives **24.7%** and the recommended version gives **11.3%**. The difference is mostly holes 1 and 4: routine follow-ups. A penalty based on the first number would be measuring the wrong thing.

## Cost
Two numbers need explaining. I think that is better than one number that is wrong.
