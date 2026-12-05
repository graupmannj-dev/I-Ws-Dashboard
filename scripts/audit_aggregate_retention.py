#!/usr/bin/env python3
"""Audit existing aggregate publication receipts without creating or rewriting them.

An archive can be empty, damaged, or valid without establishing a continuous
sampling history. This tool reports persistence and content agreement only.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
from pathlib import Path

from dashboard.aggregate_comparison_history import (
    MAX_BYTES, REPORT_SCHEMA, build as read_history, read_snapshot, timestamp,
)
from cairn_metric_baselines import snapshot_digest

UTC = dt.timezone.utc


def audit(state, now):
    if now.tzinfo is None:
        raise ValueError("Audit clock must be timezone aware")
    now = now.astimezone(UTC)
    state = Path(state)
    history = read_history(state, now)
    result = {
        "audit_at": now.isoformat(),
        "history_status": history["status"],
        "valid_receipt_count_in_window": history["snapshot_count"],
        "invalid_receipt_count_in_window": history["invalid_snapshot_count"],
        "receipt_display_capped": history["snapshot_limit_reached"],
        "latest_report_generated_at": None,
        "latest_receipt_matches": False,
        "status": "latest_report_missing",
        "interpretation": "Persistence audit only; multiple receipts do not establish complete sampling.",
    }
    latest = state / "latest" / "metric_cohort_baselines.json"
    if not latest.exists():
        return result
    try:
        if latest.is_symlink() or latest.stat().st_size > MAX_BYTES:
            raise ValueError("Unsafe or oversized latest report")
        report = json.loads(latest.read_text(encoding="utf-8"))
        if not isinstance(report, dict):
            raise ValueError("Latest report object required")
        generated = timestamp(report.get("generated_at"))
        if (report.get("schema") != REPORT_SCHEMA or generated is None
                or generated > now or report.get("warnings_approved") != 0
                or report.get("probability_of_conflict") is not None):
            raise ValueError("Latest report identity")
        digest = snapshot_digest(report)
    except (OSError, ValueError, TypeError, OverflowError):
        result["status"] = "latest_report_invalid"
        return result
    result["latest_report_generated_at"] = generated.isoformat()
    path = (state / "history" / "metric_cohort_baselines"
            / generated.strftime("%Y-%m-%d")
            / (generated.strftime("%Y%m%dT%H%M%S%fZ") + ".json"))
    if not path.exists():
        result["status"] = "latest_receipt_missing"
        return result
    try:
        if path.is_symlink():
            raise ValueError("Receipt must be a retained file")
        read_snapshot(path, now)
        stored = json.loads(path.read_text(encoding="utf-8"))
        if stored["report_sha256"] != digest or stored["report"] != report:
            result["status"] = "latest_receipt_mismatch"
            return result
    except (OSError, ValueError, TypeError, OverflowError, KeyError):
        result["status"] = "latest_receipt_invalid"
        return result
    result["latest_receipt_matches"] = True
    if history["invalid_snapshot_count"]:
        result["status"] = "latest_matches_history_has_integrity_gaps"
    else:
        result["status"] = "latest_receipt_verified"
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--state", required=True, type=Path)
    args = p.parse_args()
    print(json.dumps(audit(args.state, dt.datetime.now(UTC)), indent=2))
