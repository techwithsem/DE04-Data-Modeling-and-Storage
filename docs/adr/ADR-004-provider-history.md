# ADR-004: Tracking provider department history

**Status:** accepted

## Context
Compliance needs reports about the past to show where a provider worked **at the time**. The clinical system keeps only each provider's current department (`providers.department_id`). When someone moves, the old value is overwritten.

## Decision: keep every version from now on
`reporting.dim_provider` has one row per provider per period. Each row has `valid_from`, `valid_to` (the first day it no longer applies) and `is_current`. Every nightly refresh compares the clinical system with the current rows:
1. If a provider's department or specialty has changed, their current row is closed with today's date.
2. A new current row is opened for them, and for any new provider.

Nothing is ever deleted, and running the refresh twice changes nothing. A database rule allows only one current row per provider. We tested the history and found no gaps and no overlaps. Each encounter is linked to the provider row that was valid on its admission date.

**Limit:** a move is dated by the night the refresh notices it, so the date is accurate to one day if the refresh runs nightly. If the refresh stops for a week, moves in that week are dated to the day it restarts. The health check (see the improvement) makes such a gap visible.

## How much of the past can be recovered

**Short answer: it's recoverable with high confidence from 1 July 2025, and it's a best guess before that.**

**What the source stores.** Encounters record their own department, but only from **1 July 2025**, when the system upgrade added the column. Every encounter before that date has an empty department (57,434 encounters, 41% of the extract). Every encounter from that date has one, with none missing. The switch happens cleanly between 30 June and 1 July 2025.

**What we can rebuild, and how.** We compared each encounter's department with the provider's current department. **29 of 318 providers (9%)** have encounters in a department they are no longer in. Each of them shows exactly one move: months in the old department, then a switch to the current one. For example, provider 3018 worked in Neurology at Korle (department 223) until 20 March 2026, then in Cardiology at Ridge (department 201). The move date is taken as the day after the last encounter in the old department. Around each switch there are a few stray encounters in the "other" department, typically one or two a month. These look like cover shifts. Reports use the department recorded on each encounter, so the strays are counted where they actually happened.

**Where it stops.** Before 1 July 2025 there is no evidence at all:
- Diagnoses, procedures and billing carry no department.
- The specialty copy on encounters follows the provider, not the department. Provider 3018's encounters say Cardiology even while they worked in Neurology, so it can't reveal a move.

For that period we assume each provider was in the department where we first see them after the upgrade, and these rows are marked `history_source = 'assumed'`.

**How sure we are.**

| Period | Confidence | Why |
|---|---|---|
| From 1 July 2025 | **High** | Recorded on every encounter. Move dates are accurate to within days. |
| September 2024 – June 2025 (10 months) | **Medium–low** | We saw 29 moves in the 14 months after the upgrade, about 2 per month. At that rate we expect **about 20 moves before the upgrade that we can't see**. That means roughly 6–7% of providers may be shown in the wrong department for part of that period. We can't tell which ones. |
| Before September 2024 | **None** | It's outside the extract. |

This matters most for department and hospital reports. It doesn't affect the four questions, which group by specialty. Specialty belongs to the provider, and the data never shows it changing.

**What would raise confidence.** HR or rota records of transfers for September 2024 – June 2025 could confirm or correct the assumed rows. The table already has the columns for that.
