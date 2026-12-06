#!/usr/bin/env python3
"""Check internal reproducibility of an existing descriptive numerical report.

Does not read original source observations, collect new data, calculate new
measurements, change a report, or make judgments about events or risk.
"""
from __future__ import annotations

import argparse
from collections import Counter
import datetime as dt
import hashlib
import json
import math
from pathlib import Path

SCHEMA = "cairn.metric-cohort-baselines.v1"
MAX_BYTES = 512 * 1024
MAX_ROWS = 300
TOLERANCE = 0.00051


def finite(value):
    return type(value) in (int, float) and math.isfinite(value)


def integer(value):
    return type(value) is int and value >= 0


def aware_timestamp(value):
    if not isinstance(value, str):
        return False
    try:
        return dt.datetime.fromisoformat(value.replace("Z", "+00:00")).tzinfo is not None
    except ValueError:
        return False


def audit(report):
    errors = Counter()
    result = {
        "status": "invalid_report", "report_generated_at": None,
        "rows": 0, "matched": 0, "defined": 0, "undefined_zero_dispersion": 0,
        "unavailable": 0, "formula_checks": 0,
        "maximum_absolute_rounding_error": None,
        "errors": {}, "limitations": (
            "Internal report arithmetic and schema only. "
            "No independent validation of source observations or sampling completeness."
        )
    }
    if not isinstance(report, dict) or report.get("schema") != SCHEMA:
        result["errors"] = {"report_schema": 1}
        return result
    result["report_generated_at"] = report.get("generated_at")
    if not aware_timestamp(result["report_generated_at"]):
        errors["report_clock"] += 1
    rows = report.get("series")
    if not isinstance(rows, list) or len(rows) > MAX_ROWS:
        result["errors"] = dict(errors + Counter({"row_list": 1}))
        return result
    result["rows"] = len(rows)
    seen = set()
    for row in rows:
        if not isinstance(row, dict):
            errors["row_type"] += 1
            continue
        key = tuple(row.get(k) for k in ("mode", "series", "unit"))
        if not all(isinstance(k, str) and k.strip() for k in key):
            errors["invalid_identity"] += 1
        elif key in seen:
            errors["duplicate_identity"] += 1
        else:
            seen.add(key)
        total, count, distinct = (row.get(k) for k in (
            "historical_unique_points_total", "comparable_historical_points",
            "independent_comparable_periods"))
        if not (all(integer(v) for v in (total, count, distinct))
                and 0 <= distinct <= count < total):
            errors["denominator_order"] += 1
        status = row.get("status")
        score = row.get("robust_deviation_score")
        median = row.get("historical_median")
        mad = row.get("median_absolute_deviation")
        value = row.get("current_measured_value")
        zero = row.get("zero_mad_no_division")
        if status == "descriptive_matched_cohort":
            result["matched"] += 1
            if not all(finite(v) for v in (value, median, mad)) or mad < 0:
                errors["matched_inputs"] += 1
                continue
            if mad == 0:
                if score is not None or zero is not True:
                    errors["zero_dispersion_contract"] += 1
                else:
                    result["undefined_zero_dispersion"] += 1
                continue
            if not finite(score) or zero is not False:
                errors["defined_value_contract"] += 1
                continue
            result["defined"] += 1
            try:
                delta = abs(score - (value - median) / (1.4826 * mad))
            except (ZeroDivisionError, OverflowError):
                errors["formula"] += 1
                continue
            if not math.isfinite(delta):
                errors["formula"] += 1
                continue
            result["formula_checks"] += 1
            previous = result["maximum_absolute_rounding_error"]
            result["maximum_absolute_rounding_error"] = delta if previous is None else max(delta, previous)
            if delta > TOLERANCE:
                errors["formula"] += 1
        elif status == "insufficient_or_incomplete_baseline":
            result["unavailable"] += 1
            if any(v is not None for v in (score, median, mad)) or zero is not False:
                errors["unavailable_value_contract"] += 1
        else:
            errors["row_status"] += 1
    for field, expected in (
        ("series_total", result["rows"]),
        ("series_ready_for_descriptive_deviation", result["defined"]),
        ("series_with_matched_cohort", result["matched"]),
    ):
        # Earlier reports lack the matched-cohort count. Empty reports may
        # omit totals. Neither case manufactures a missing numerical result.
        if field not in report and (field == "series_with_matched_cohort" or not rows):
            continue
        if not integer(report.get(field)) or report[field] != expected:
            errors["reported_total_mismatch"] += 1
    result["errors"] = dict(sorted(errors.items()))
    result["status"] = ("invalid_report" if errors else
                        "no_defined_values_to_check" if not result["formula_checks"] else
                        "internally_consistent")
    return result


def audit_file(path):
    path = Path(path)
    if path.is_symlink() or path.stat().st_size > MAX_BYTES:
        raise ValueError("Unsupported file or size")
    raw = path.read_bytes()
    report = json.loads(raw.decode("utf-8"))
    result = audit(report)
    result["file_sha256"] = hashlib.sha256(raw).hexdigest()
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", required=True, type=Path)
    args = parser.parse_args()
    try:
        result = audit_file(args.report)
    except (OSError, ValueError, TypeError, OverflowError) as error:
        result = {"status": "invalid_report", "errors": {"file_read": 1},
                  "detail": str(error)}
    print(json.dumps(result, indent=2, allow_nan=False))
    raise SystemExit(1 if result["status"] == "invalid_report" else 0)
