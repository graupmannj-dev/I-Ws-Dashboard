"""Join already-published aggregate historical comparisons to source families.

The robust deviation is descriptive only, not a standard-deviation z score,
event attribution, warning, or directional hypothesis evidence. No new
measurements, geographic precision, or severity classifications are inferred.
"""
from __future__ import annotations

import datetime as dt
import math

SCHEMA = "cairn.metric-cohort-baselines.v1"
MAX_REPORT_AGE = dt.timedelta(hours=24)
MAX_SOURCE_CHECK_AGE = dt.timedelta(hours=24)


def stamp(value):
    if not isinstance(value, str):
        return None
    try:
        t = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
        return t.astimezone(dt.timezone.utc) if t.tzinfo else None
    except ValueError:
        return None


def number(value):
    return type(value) in (int, float) and math.isfinite(value)


def recent(value, now, limit):
    t = stamp(value)
    return t is not None and dt.timedelta(0) <= now - t <= limit


def identity(row):
    """Match the same public source-period identity as the baseline producer."""
    m = row.get("source_measurement")
    if not isinstance(m, dict) or not number(m.get("value")):
        return None
    mode = row.get("collection_mode")
    if mode == "ons_br":
        t = stamp(row.get("event_at"))
        area = m.get("load_area_code")
        if (m.get("name") != "verified_half_hour_global_load"
                or m.get("historical_verified_not_live") is not True
                or area not in ("SECO", "N", "NE", "S")
                or t is None or t.minute not in (0, 30) or t.second != 0
                or t.microsecond != 0 or m.get("unit") != "MWmed"):
            return None
        return mode, "br-ons:" + area, t.strftime("%Y-%m-%dT%H:%MZ"), "MWmed"
    if mode == "sg_mpa":
        kind, period = m.get("vessel_type"), m.get("period")
        if (m.get("name") != "monthly_vessel_arrivals_over_75_gt"
                or m.get("not_live_tracking") is not True
                or not isinstance(kind, str) or not kind
                or not isinstance(period, str) or m["value"] < 0
                or not float(m["value"]).is_integer()):
            return None
        try:
            t = dt.datetime.strptime(period, "%Y-%m")
            if t.strftime("%Y-%m") != period:
                return None
        except ValueError:
            return None
        return mode, "sg-mpa:" + kind, period, "arrivals_over_75_gt"
    return None


def attach(families, report, health, now):
    """Annotate exact source-period matches, without changing anomaly_metric."""
    valid = (isinstance(report, dict) and report.get("schema") == SCHEMA
             and report.get("status") == "source_measurement_history_descriptive_only"
             and report.get("warnings_approved") == 0
             and recent(report.get("generated_at"), now, MAX_REPORT_AGE)
             and isinstance(report.get("series"), list))
    by_key = {}
    duplicates = set()
    if valid:
        for s in report["series"]:
            if not isinstance(s, dict):
                continue
            key = tuple(s.get(k) for k in ("mode", "series", "current_period", "unit"))
            if not all(isinstance(v, str) for v in key):
                continue
            if key in by_key:
                duplicates.add(key)
            by_key[key] = s
    matched = 0
    for f in families:
        f.pop("descriptive_metric", None)
        # Do not select a sample from an incomplete group or combine units.
        if f.get("sources_truncated") or not valid:
            continue
        hits = {}
        for row in f.get("sources", []):
            if not isinstance(row, dict):
                continue
            key = identity(row)
            if key is None or key in duplicates:
                continue
            s = by_key.get(key)
            h = health.get(key[0], {}) if isinstance(health, dict) else {}
            if not isinstance(h, dict) or h.get("status") not in ("current", "current_partial"):
                continue
            if not recent(h.get("checked_at"), now, MAX_SOURCE_CHECK_AGE):
                continue
            if not s or s.get("status") != "descriptive_matched_cohort":
                continue
            if (s.get("collector_current") is not True
                    or s.get("latest_source_fresh_enough") is not True
                    or s.get("warning_approved") is not False
                    or s.get("directional_hypothesis_evidence") is not None
                    or s.get("calibrated_conflict_risk") is not None):
                continue
            score = s.get("robust_deviation_score")
            value = s.get("current_measured_value")
            median = s.get("historical_median")
            mad = s.get("median_absolute_deviation")
            periods = s.get("independent_comparable_periods")
            minimum = 8 if key[0] == "ons_br" else 3
            if (not all(number(v) for v in (score, value, median, mad))
                    or mad <= 0 or type(periods) is not int or periods < minimum
                    or value != row["source_measurement"]["value"]
                    or abs(score - (value - median) / (1.4826 * mad)) > 0.00051):
                continue
            hits[key] = {
                "status": "descriptive_matched_cohort",
                "robust_deviation_score": score,
                "series": s["series"], "current_period": s["current_period"],
                "unit": s["unit"], "current_measured_value": value,
                "historical_median": median,
                "comparable_periods": periods,
                "source_id": row.get("id"),
                "source_health": h["status"],
                "report_generated_at": report["generated_at"],
                "warning_approved": False,
            }
        if len(hits) == 1:
            f["descriptive_metric"] = next(iter(hits.values()))
            matched += 1
    return {"status": "available" if valid else "missing_or_stale",
            "families_with_descriptive_comparison": matched,
            "method": "exact_source_period_value_match_no_security_inference"}
