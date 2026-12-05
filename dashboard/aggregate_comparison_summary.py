"""Summarize aggregate comparison receipts, not events or security assessments."""
from collections import Counter

SCHEMA = "cairn.aggregate-comparison-summary.v1"
KNOWN = {"new_measurement_period", "unchanged_comparison",
         "same_period_baseline_recomputed", "same_period_value_revision",
         "previously_retained_period", "period_regression_or_invalid",
         "prior_unavailable", "no_prior_comparison", "unavailable", "history_integrity_gap"}
COMPARABLE = {"new_measurement_period", "unchanged_comparison",
              "same_period_baseline_recomputed", "same_period_value_revision"}


def build(current, availability, changes, history):
    entries = changes["entries"]
    counts = Counter(row["status"] if row["status"] in KNOWN else "unknown"
                     for row in entries)
    total = len(entries)
    comparable = sum(counts[k] for k in COMPARABLE)
    snapshots = history["snapshot_count"]
    missing = availability["unavailable_count"]
    new_count = counts["new_measurement_period"]
    invalid = history["invalid_snapshot_count"]
    # Summaries must not assert continuity across a missing or damaged
    # history artifact, even if an upstream status is inconsistent.
    if invalid or not snapshots:
        comparable = 0
        new_count = 0
    if not snapshots and invalid:
        history_status = "invalid_retained_history"
        text = f"No valid retained history; {invalid} invalid snapshot(s) excluded."
    elif not snapshots:
        history_status = "no_retained_history"
        text = "No retained comparison history yet; measurement change is not established."
    elif invalid:
        history_status = "history_integrity_gap"
        text = "Retained history has integrity gaps; comparison continuity is not established."
    elif not comparable:
        history_status = "no_comparable_prior"
        text = "No usable prior comparisons for currently displayed series."
    else:
        history_status = "partially_comparable" if comparable < total else "comparable"
        text = (f"Latest retained computation: {new_count} of {comparable} comparable series "
                f"have a new source period; {counts['unchanged_comparison']} unchanged; "
                f"{counts['same_period_value_revision'] + counts['same_period_baseline_recomputed']} "
                "same-period revisions.")
    if snapshots and invalid:
        text += f" History incomplete: {invalid} invalid snapshot(s) excluded."
    if history.get("snapshot_limit_reached") or history.get("series_limit_reached"):
        text += " Published history is bounded."
    return {"schema": SCHEMA, "history_status": history_status,
            "retained_snapshot_count": snapshots,
            "invalid_snapshot_count": history["invalid_snapshot_count"],
            "available_series_count": current["count_total"],
            "unavailable_series_count": missing,
            "displayed_current_count": total, "comparable_series_count": comparable,
            "unresolved_current_count": total-comparable,
            "new_source_period_count": new_count if comparable else None,
            "status_counts": dict(sorted(counts.items())), "summary": text,
            "warnings_approved": 0,
            "interpretation": "Latest computation receipts, not changes since page load or security assessments."}
