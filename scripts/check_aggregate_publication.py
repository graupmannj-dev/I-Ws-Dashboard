#!/usr/bin/env python3
"""Read-only integration exercise using an actual retained aggregate report.

Only temporary storage is written. The original report is tested at its
own computation time, not relabeled as a new observation or a production
historical snapshot. No source collection or external requests are made.
"""
import argparse
import datetime as dt
import json
from pathlib import Path
import tempfile

from cairn_metric_baselines import retain_snapshot
from dashboard.aggregate_comparison_history import build as read_history
from dashboard.aggregate_change_state import build as build_changes
from dashboard.aggregate_series_availability import build as availability
from dashboard.aggregate_comparison_summary import build as summary
from dashboard.family_descriptive_metrics import build_series
from dashboard.dynamic_bins import normalize_registry


def check(state):
    state = Path(state)
    report = json.loads((state/"latest"/"metric_cohort_baselines.json").read_text())
    registry = json.loads((state/"latest"/"behavioral_registry.json").read_text())
    now = dt.datetime.fromisoformat(report["generated_at"].replace("Z", "+00:00"))
    assert now.tzinfo is not None
    rows, status = normalize_registry(registry)
    assert status == "available"
    with tempfile.TemporaryDirectory(prefix="cairn-aggregate-audit-") as tmp:
        retain_snapshot(tmp, report)
        history = read_history(tmp, now)
        assert history["snapshot_count"] == 1
        assert history["invalid_snapshot_count"] == 0
        assert history["warnings_approved"] == 0
        # The registry can be newer than this retained report. Existing
        # identity, source timestamp, and health checks remain mandatory;
        # do not force a match or synthesize a contemporaneous registry.
        current = build_series(rows, report, registry.get("source_health", {}), now)
        change = build_changes(current, history, now)
        gaps = availability(current, report, history)
        result = summary(current, gaps, change, history)
        assert change["new_period_count"] == 0
        assert result["new_source_period_count"] is None
        assert result["comparable_series_count"] == 0
        assert result["history_status"] == "no_comparable_prior"
        assert len(change["entries"]) == len(current["series"])
        assert not ({c["id"] for c in current["series"]} &
                    {c["id"] for c in gaps["series"]})
        for c in current["series"]:
            assert c["descriptive_change"]["status"] == "no_prior_comparison"
            assert c["descriptive_change"]["score_delta"] is None
        for s in history["series"]:
            assert len(s["points"]) == 1
        for c in gaps["series"]:
            assert c["descriptive_metric"]["robust_deviation_score"] is None
        print("CAIRN actual-report temporary snapshot audit:",
              history["snapshot_count"], "retained in temp;",
              len(history["series"]), "historical series;",
              len(current["series"]), "exact current joins;",
              gaps["unavailable_count"], "unavailable comparisons;",
              "no prior comparison or new period inferred")
        return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state", required=True, type=Path)
    check(parser.parse_args().state)
