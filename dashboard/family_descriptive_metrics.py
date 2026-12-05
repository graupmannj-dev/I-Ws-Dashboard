"""Join already-published aggregate historical comparisons to source families.

The robust deviation is descriptive only, not a standard-deviation z score,
event attribution, warning, or directional hypothesis evidence. No new
measurements, geographic precision, or severity classifications are inferred.
"""
from __future__ import annotations

import datetime as dt
import math
import hashlib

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


MAX_SERIES = 32


def build_series(rows, report, health, now):
    """Stable aggregate series cards, independent of the capped event index.

    Only normalized current-registry rows are accepted here. A monthly
    measurement can be old by design; source-period recency remains governed
    by the upstream cohort report. These cards are a separate descriptive
    view of existing source evidence, never extra evidence or alerts.
    """
    by_key = {}
    conflicts = set()
    for row in rows:
        if not isinstance(row, dict):
            continue
        first = stamp(row.get("first_observed_at"))
        if first is None or first > now or not row.get("id"):
            continue
        key = identity(row)
        if key is None:
            continue
        old = by_key.get(key)
        if old is not None and old["source_measurement"]["value"] != row["source_measurement"]["value"]:
            conflicts.add(key)
        if old is None or (first, row["id"]) < (stamp(old["first_observed_at"]), old["id"]):
            by_key[key] = row
    candidates = [{"sources": [row]} for key, row in sorted(by_key.items())
                  if key not in conflicts]
    receipt = attach(candidates, report, health, now)
    selected = {}
    ambiguous_series = set()
    for f in candidates:
        metric = f.get("descriptive_metric")
        if not metric:
            continue
        row = f["sources"][0]
        key = (row["collection_mode"], metric["series"], metric["unit"])
        if key in selected:
            ambiguous_series.add(key)
            continue
        selected[key] = (row, metric)
    cards = []
    for key, (row, metric) in sorted(selected.items()):
        if key in ambiguous_series:
            continue
        # Series identity is independent of the measurement period and source
        # observation ID; changes in the latest measurement update one card.
        ident = hashlib.sha256("\x1f".join(key).encode()).hexdigest()[:20]
        first = stamp(row["first_observed_at"])
        age = now - first
        state = ("emerging" if age <= dt.timedelta(hours=36) else
                 "monitoring" if age <= dt.timedelta(days=14) else "quiet")
        cards.append({
            "id": "series:" + ident,
            "kind": "descriptive_measurement_series",
            "title": row.get("title") or metric["series"],
            "state": state, "new_activity": False,
            "first_observed_at": first.isoformat(),
            "last_observed_at": first.isoformat(),
            "source_record_count": 1, "information_root_count": 1,
            "source_families": [row["source_family"]] if row.get("source_family") else [],
            "providers": [row["provider"]] if row.get("provider") else [],
            "case_hints": [],
            "geography_label": row.get("geography_label"),
            "geography_precision": row.get("geography_precision"),
            "map_eligible": False,
            "source_independence_established": False,
            "event_occurrence_verified": False,
            "warning_approved": False,
            "anomaly_metric": {"status": "not_calibrated", "z_score": None},
            "descriptive_metric": metric,
            "evidence_facets": {"profile": "general", "values": [],
                                "independent_event_corroboration_established": False},
            "corroboration": {"status": "not_assessed", "independent_roots": None},
            "sources": [row], "sources_truncated": False,
            "reason": ("Stable public aggregate measurement series; newest matched source period "
                       "only. Descriptive comparison, not a verified disruption, security "
                       "assessment, or additional independent evidence."),
        })
    return {"status": receipt["status"], "count_total": len(cards),
            "count_displayed": min(len(cards), MAX_SERIES),
            "truncated": len(cards) > MAX_SERIES,
            "conflicting_source_periods": len(conflicts),
            "ambiguous_series": len(ambiguous_series),
            "series": cards[:MAX_SERIES]}
