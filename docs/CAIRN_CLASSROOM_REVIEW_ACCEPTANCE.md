# Classroom ordinal review demonstration — acceptance

Scope: fixed fictional classroom records. The demonstration is a UI exercise,
not a forecast or a validated statistical model. It does not read published
hypotheses, source observations, or operational records. No demonstration
revision leaves the browser page.

## Independent reference checks

Before inspecting the displayed ratings, a reviewer can calculate the
difference between the two fictional quiz values by hand. The expected
UI outputs use the explicitly artificial example convention described
in the panel.

| Fixed example | Hand-calculated difference | Expected initial display |
| --- | --- | --- |
| A: 60 to 70 | +10 | +2 |
| B: 70 to 60 | -10 | -2 |
| C: no follow-up | Not defined | Unassessed; marker hidden |

The mapping to +2 and -2 is an illustrative convention, not an estimate
of causal effect or confidence. Three fixed examples cannot establish
generalization, model accuracy, or performance on new records.

## Revision and display acceptance

- At the endpoints the marker is at the corresponding end of the scale.
- A genuine entered zero has a visible centered marker; unassessed has none.
- A saved practice revision must have a nonempty rationale. Preserve the
  original example value and show the previous and revised practice values
  in chronological history, newest first.
- A draft that is not saved must not become a history entry.
- Switching records restores saved practice revisions for that record only.
- Reset and page reload clear the page-local history and restore the examples.
- Render rationale as text, not markup.
- Verify that the demo works with the existing hypothesis script unavailable;
  the demo must not request live records or send practice ratings anywhere.

## Proposed human interaction trial

Use the three fictional examples only, on desktop and phone separately.
Record device, revision, elapsed time, incorrect answers and navigation
friction. The participant should be able to identify the initial rating
and its reason, revise and save a rating, find the original and revised
values in history, and distinguish unassessed from entered zero. Record
each task outcome separately. Do not infer comprehension from browser
assertions alone. No participant results have yet been recorded.

This document and the browser checks validate the bounded demonstration
only. They do not establish live hypothesis assessment capability.
