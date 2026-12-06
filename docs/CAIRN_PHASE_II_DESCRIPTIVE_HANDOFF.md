# CAIRN Phase II — descriptive data and publication handoff

Status checkpoint: 2026-12-05. This document records implemented descriptive
measurement and publication-integrity work, not validation of strategic forecasts
or an operational assessment system.

## Implemented scope

- PRs #123–#124: source-period-matched robust historical comparison cards for
  lagged public Brazil ONS regional electricity load and Singapore MPA monthly
  aggregate arrivals. Stable series identities are separate from event families.
- PRs #126–#127: immutable computation receipts and a bounded history view.
- PRs #128–#130: descriptive change receipts, continuity during collection gaps,
  and a synthetic five-cycle integration test.
- PRs #131–#133: front-page publication availability, descriptive summaries,
  read-only actual-report round-trip and cross-artifact consistency checks.
- PRs #125, #134–#135: presentation of existing automated review activity,
  reviewed evidence accounting, and oldest/latest source-check provenance.
  These do not modify the reviewer-gated ordinal balance.
- PRs #136–#137: distinguish absent from rejected history; preserve valid
  measurements but withhold comparison claims when integrity failures obscure
  continuity.

- PRs #139–#140: explicit display caps and unsupported-status handling;
  malformed receipt filenames count as integrity gaps rather than absent data.

## Data interpretation

The comparison is (measurement - historical median)/(1.4826 * MAD), using a
matched provider-specific historical cohort. These are robust descriptive units,
not standard deviations from a fitted distribution, security risk, or a
probability. A new computation is not necessarily a new measurement period.
Unavailable values are null, never zero. No historical snapshot means no
established prior comparison. Revisions to a source value and recomputations
of a baseline are distinct from a new source period.

A matched cohort and a defined numerical deviation are separate states.
The report counts matched cohorts in `series_with_matched_cohort` and defined
deviations in `series_ready_for_descriptive_deviation`. A zero MAD produces
an undefined deviation (null); a valid deviation equal to zero remains a
numerical result. The coverage page derives these counts from individual
rows so that older reports are not misrepresented. Source period identities
must be canonical UTC half-hour strings for ONS and YYYY-MM for MPA.
Retained points with invalid or future source periods are unavailable, not
new periods. Historical receipts are not rewritten.

## Published interfaces

- Atlas: aggregate availability and descriptive summary, with a link to Coverage
  & Gaps; aggregate cards in the family workspace.
- Coverage & Gaps: bounded retained-computation history.
- Hypothesis page: review and collection provenance; existing review contract
  remains separate from aggregate metrics.
- Artifacts: metric_baselines.json, aggregate_comparison_history.json,
  aggregate_change_state.json, and the corresponding dynamic_bins records in
  atlas.json.

## Validation evidence at this checkpoint

- Main publication following #132:
  [run 47567757842](https://github.com/graupmannj-dev/I-Ws-Dashboard/actions/runs/47567757842).
  Production logs reported 12 of 12 available aggregate series, zero conflicts
  or ambiguous series, and zero retained snapshots.
- Actual-report temporary round-trip in #133:
  [run 47567858755](https://github.com/graupmannj-dev/I-Ws-Dashboard/actions/runs/47567858755),
  family-archive-real-input job. Twelve historical series and twelve exact
  current joins; zero unavailable comparisons. One receipt retained in
  temporary storage, no prior change inferred. This is not production history.
- #137 standalone validation:
  [run 47569040747](https://github.com/graupmannj-dev/I-Ws-Dashboard/actions/runs/47569040747).
  840 tests passed, including the integrity-gap regression tests.
- At the checkpoint, #123–#135 are merged and deployed; #136 and #137 are
  merged with production deployment verification outstanding. The standalone
  test total is not a claim about the combined post-merge total.

- #139 validation: [run 47575391497](https://github.com/graupmannj-dev/I-Ws-Dashboard/actions/runs/47575391497), all applicable jobs passed (842 tests).
- #140 validation: [run 47577494335](https://github.com/graupmannj-dev/I-Ws-Dashboard/actions/runs/47577494335), all applicable jobs passed (844 tests).
- #140 production: [run 47577959265](https://github.com/graupmannj-dev/I-Ws-Dashboard/actions/runs/47577959265), test, collect and deployment jobs passed.


## Four independent acceptance levels

1. Engineering: reliable collection, retention, reproducible builds and publication.
2. Analytical: faithful measurement interpretation and transparent, qualified,
   source-linked review; descriptive change alone does not establish an event.
3. Empirical: independent outcome validation, including false positives,
   missing observations and negative results; not inferred from engineering tests.
4. User experience: within 30 seconds per main page, the owner should obtain a
   materially better grasp of the observed situation, its interpretation and
   remaining uncertainty than from scrolling through headlines.

The fourth level is an owner-specified acceptance target, not a measured result.
Evaluate it using a timed walkthrough of Atlas, Hypotheses, Sources & Status
and Coverage & Gaps on desktop and mobile. Use the same dated publication and
comparable source headlines, record what the user can accurately explain after
30 seconds, and check comprehension of observations, evidence limits and
missing data. Record navigation friction and errors; do not equate load time
or browser automation with human comprehension.

Cross-page selection is a convenience state, not evidence. An explicitly
selected case can be restored across Atlas and Hypotheses within a browser tab
only when the exact published case ID matches. It does not assign new
geography, alter severity or infer relationships. Unmatched selections are
disclosed. Family-level and individual source-record linking require a separate
identity/association audit; do not guess links from names or text similarity.

## Subsequent validation checkpoint

- #141: 847 regression tests passed; production deployment verified in
  [run 47578853531](https://github.com/graupmannj-dev/I-Ws-Dashboard/actions/runs/47578853531).
- #142: bidirectional exact case-ID selection, validated in
  [run 47579577114](https://github.com/graupmannj-dev/I-Ws-Dashboard/actions/runs/47579577114);
  production [run 47580525734](https://github.com/graupmannj-dev/I-Ws-Dashboard/actions/runs/47580525734)
  completed deployment and post-deployment evaluation.
- #143: exact source-to-coverage navigation and timed UX protocol; validated
  in [run 47579830112](https://github.com/graupmannj-dev/I-Ws-Dashboard/actions/runs/47579830112).
  Production [run 47580541621](https://github.com/graupmannj-dev/I-Ws-Dashboard/actions/runs/47580541621)
  completed deployment and post-deployment evaluation.
- #144: reciprocal source navigation, clock provenance and filters;
  [run 47580761519](https://github.com/graupmannj-dev/I-Ws-Dashboard/actions/runs/47580761519)
  passed all applicable checks before merge.
- #145: reject contradictory historical summary inputs and display receipts;
  [run 47581046773](https://github.com/graupmannj-dev/I-Ws-Dashboard/actions/runs/47581046773)
  passed all applicable checks, including 848 regression tests, before merge.
- The read-only retention audit is documented in
  [CAIRN_METRIC_BASELINES.md](CAIRN_METRIC_BASELINES.md). It checks actual
  retained receipts, not temporary copies. The five-cycle synthetic test also
  checks the published summary and missing-series counts.
- See [CAIRN_UX_ACCEPTANCE_PROTOCOL.md](CAIRN_UX_ACCEPTANCE_PROTOCOL.md)
  for the human-comprehension evaluation. Browser validation does not establish
  the 30-second UX criterion.

## First production retention and publication checkpoint

The first actual retained report was computed at
2026-12-06T00:17:10.959616+00:00 (December 5, 7:17 p.m. EST).
The evidence branch contained its generation-time receipt at
`observations/history/metric_cohort_baselines/2026-12-06/20261206T001710959616Z.json`.
Direct inspection confirmed equality of the latest report and embedded
receipt report. The receipt blob was c5a0091043c83d0fdefdcd2d79a5b50c3f4975fa.
The publication run
[47587103746](https://github.com/graupmannj-dev/I-Ws-Dashboard/actions/runs/47587103746)
completed test, collect, deploy and postdeployment checks. The collect log
reported one retained receipt, zero invalid receipts, 12 historical series,
eight available current descriptive comparisons and zero new source periods.
This establishes first-pass production persistence and publication only.
Subsequent independent computations are required for continuity checks.

- #146: 852 tests; deployed in run 47582217125.
- #147: four-page accessibility and fixture content-readiness measurements;
  deployed in run 47585771636.
- #148: inventory interaction controls; deployed in run 47586575985.
- #149: read-only arithmetic and denominator audit; 860 tests; deployed
  in run 47587103746.
- #150: offline usability scoring kit; 867 tests and 16 applicable CI jobs
  passed in run 47587795646. Merged; production verification pending at
  this checkpoint.

The arithmetic check and retention check are separate. Neither independently
verifies original source observations. The local usability kit is ready
for human trials; no human comprehension results have been collected.
Defer optional UI polish until after the trials.

## Remaining limits and acceptance criteria

Production history was still empty at the checkpoint; the most recent scheduled
aggregate collection predates the retention merge. No retrospective receipts
were fabricated. Historical persistence is not accepted as production-verified
until actual scheduled collection writes a valid retained snapshot and a
subsequent publication reports it. One receipt alone does not establish a
change. The public reader is bounded to 14 calendar days and 120 receipts;
this is a display window, not a retention guarantee or proof of complete
sampling. SHA-256 verifies consistency of the stored content, not external
authenticity.

The current implementation does not establish predictive validity, verified
event occurrence, independent corroboration, directional security assessments,
or automatic changes to geographic severity. Aggregate data availability is
not geographic coverage. The broader dynamic assessment objectives remain
outside this completed descriptive workstream.

No new paid service was introduced.
