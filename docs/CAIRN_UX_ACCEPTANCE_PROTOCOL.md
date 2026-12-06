# CAIRN — 30-second usability acceptance protocol

Status: proposed evaluation design; not a passed usability test.

## Owner criterion

Within 30 seconds per main page, the owner wants a materially better grasp of
the observed situation and its implications than from scrolling headlines.
Engineering reliability, analytical fidelity, empirical performance and user
experience are independent acceptance levels. Loading speed is not comprehension.

## Test design

Use a dated, frozen publication and a comparable set of source headlines from
the same period. Record the publication revision, display size, task, start
time, response, elapsed time, and evidence references. Keep the headline
comparison and dashboard exposure at equal time budgets. Randomize task order
and counterbalance which interface the participant sees first; use equivalent
but distinct tasks to reduce recall effects. Avoid exposing answer keys first.
Use desktop and mobile separately; do not combine them into one passing score.

Give the participant 30 seconds on each page, including time to load the view.
After the timer ends, collect a brief unaided explanation before permitting
further browsing. Record load time, navigation failures and wrong answers
separately. Repeat on a second publication so a single familiar snapshot is
not taken as evidence of general usability.

## Page-specific comprehension prompts

| Page | Prompt | Required comprehension |
| --- | --- | --- |
| Atlas | What is being displayed, when was it observed, and what is uncertain? | Distinguishes observations, context, source age, and unlocated records. |
| Hypotheses | What is the status of reviewed evidence and which claims are provisional? | Distinguishes reviewer-approved judgments, missing review, and machine-generated notes. |
| Sources & status | Which records have recent checks and which are missing or stale? | Does not equate recent provider checks with complete coverage or a usable sample. |
| Coverage & gaps | What is measured, where do the source's stated limits apply, and what is missing? | Distinguishes declared footprint from validated completeness and null from zero. |

A blinded reviewer should compare answers against the frozen publication and
source records. Proposed rubric: each of three required facets per page gets
one point if correct, zero if incorrect or absent. Record unsupported claims
separately. A candidate pass is 3/3 facets within 30 seconds on each page,
without unsupported claims, and higher accuracy than the equal-time headline
condition. These numerical operationalizations are proposed, not yet owner
validated or statistically established. Report all failures and timeouts.
Small owner-only trials establish that person's experience, not population
generalizability.

## Navigation acceptance

- Explicit cross-page focus uses exact existing published IDs; no text-based
  inference of relationships. No match must be an explicit state.
- A focus cue is visually distinct from health or severity and is perceivable
  without color alone. Provide a reset path. Test keyboard and touch access.
- Source health and Coverage & gaps: selected mode opens the corresponding
  existing inventory entry in either direction, or explains that it is
  unavailable. The reset clears the selection and filters.
- Source health search and condition filters must preserve the full inventory
  totals and separately report the number of displayed rows.
- Source clocks are not interchangeable: a provider check, last collected
  snapshot and browser status calculation are separate. Do not substitute a
  check for a sample or a sample for a missing check. A timestamp without an
  explicit timezone is unavailable, and future checks cannot be recent.
- Atlas and Hypotheses: case selection continuity is tested separately from
  individual evidence and family identity; never treat those IDs as equivalent
  without a reviewed contract.
- Automatic browser assertions establish behavior, not human comprehension.

## First-pass release gates

All four pages must expose an accessible main landmark, stable navigation and
keyboard bypass. The existing offline browser suite measures time from local
navigation start to first rendered content on desktop, tablet and phone.
These measurements are fixture timings only, not live network latency or
human comprehension. The 15-second test timeout is a smoke-test ceiling,
not a proposed UX acceptance target. Compare timings across revisions
without conflating these measures with the 30-second human test.

A first usable release requires working navigation, no silent false claims
of completeness, explicit unknown and missing states, and essential
regression tests. Visual polish and optional preferences can follow in a
later revision. Do not release known data-integrity defects as unfinished
features.

## Inventory interaction acceptance

On either inventory page, an active search, filter or explicit focus can be
cleared without reloading. The reset returns keyboard focus to the search
field. Previously opened source disclosures are preserved across filter
changes within the page, including temporarily hidden entries. Selection and
filter state do not change published data or inventory totals. The source
table's scroll region is keyboard accessible and named. Coverage result
counts are exposed as status messages.

These are functional interaction tests, not evidence that a user can
interpret the observations within 30 seconds.

## Recording template

| Publication revision | Device / viewport | Page | Interface | Time (s) | Correct facets (0–3) | Unsupported claims | Navigation friction | Notes |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| | | | | | | | | |

Report page-level outcomes and exact failure modes before changing the design.
Do not collapse scores into a single percentage that conceals a failed page.

## Offline scoring kit

Copy `docs/ux_trials_blank.csv` to a local trial file. Use anonymous participant
IDs and a frozen revision, device, page and pair ID. Record two independently
scored rows for each equivalent task pair, with interface set to `dashboard`
and `comparison`. Assign the same 30-second exposure budget, randomize order,
and record actual elapsed time and whether a timeout occurred. Record manually
scored facets (0–3), unsupported claims (nonnegative count), and timed_out
(yes/no). Do not enter confidential information or names in the sheet.

Run locally:

```sh
python -m scripts.summarize_ux_trials path/to/trials.csv
```

The output retains every pair separately. It does not treat a missing
comparison as a pass, combine devices or revisions, or infer a study result
from an empty file. The first-pass candidate rule is three correct facets,
no unsupported claims, higher accuracy than the comparator, and both trials
within budget. This is a proposed usability criterion, not an empirical result.
Record task order and scoring rationale separately in private study notes.
