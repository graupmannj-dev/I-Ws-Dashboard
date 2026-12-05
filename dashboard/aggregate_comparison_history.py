"""Bounded read-only history of previously computed public aggregate baselines.

Never recompute the past using today's inputs. Every point is a computation
receipt, not a verified event, a security assessment or a continuous sensor
reading. Missing series and unavailable comparisons are represented by null.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import math
import re
from pathlib import Path

SCHEMA = "cairn.aggregate-comparison-history.v1"
SNAPSHOT_SCHEMA = "cairn.metric-cohort-snapshot.v1"
REPORT_SCHEMA = "cairn.metric-cohort-baselines.v1"
DAYS = 14
MAX_SNAPSHOTS = 120
MAX_BYTES = 512 * 1024
MAX_SERIES = 32
NAME = re.compile(r"\d{8}T\d{12}Z\.json")


def timestamp(value):
    if not isinstance(value, str):
        return None
    try:
        t = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
        return t.astimezone(dt.timezone.utc) if t.tzinfo else None
    except ValueError:
        return None


def finite(value):
    return type(value) in (int, float) and math.isfinite(value)


def valid_series(s):
    if not isinstance(s, dict):
        return False
    mode, name, unit = (s.get(k) for k in ("mode", "series", "unit"))
    if not isinstance(name, str) or not 1 <= len(name) <= 120:
        return False
    return ((mode == "ons_br" and name in {"br-ons:N", "br-ons:NE", "br-ons:S", "br-ons:SECO"}
             and unit == "MWmed") or
            (mode == "sg_mpa" and name.startswith("sg-mpa:") and bool(name[len("sg-mpa:"):].strip())
             and unit == "arrivals_over_75_gt"))


def valid_period(mode, period, generated):
    """Require the same canonical source-period identities as the producer."""
    if not isinstance(period, str):
        return False
    if mode == "sg_mpa":
        try:
            month = dt.datetime.strptime(period, "%Y-%m").replace(tzinfo=dt.timezone.utc)
            return month.strftime("%Y-%m") == period and month <= generated
        except ValueError:
            return False
    clock = timestamp(period)
    return (clock is not None and clock <= generated
            and clock.minute in (0, 30) and clock.second == 0
            and clock.microsecond == 0
            and clock.strftime("%Y-%m-%dT%H:%MZ") == period)


def read_snapshot(path, now):
    if path.stat().st_size > MAX_BYTES:
        raise ValueError("snapshot exceeds size bound")
    obj = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(obj, dict) or obj.get("schema") != SNAPSHOT_SCHEMA:
        raise ValueError("snapshot schema")
    t = timestamp(obj.get("generated_at"))
    report = obj.get("report")
    if (t is None or t > now or not isinstance(report, dict)
            or report.get("schema") != REPORT_SCHEMA
            or timestamp(report.get("generated_at")) != t
            or report.get("warnings_approved") != 0
            or report.get("probability_of_conflict") is not None
            or path.name != t.strftime("%Y%m%dT%H%M%S%fZ") + ".json"
            or path.parent.name != t.strftime("%Y-%m-%d")):
        raise ValueError("snapshot identity")
    canonical = json.dumps(report, sort_keys=True, separators=(",", ":"),
                           ensure_ascii=False, allow_nan=False).encode("utf-8")
    if hashlib.sha256(canonical).hexdigest() != obj.get("report_sha256"):
        raise ValueError("snapshot digest mismatch")
    rows = report.get("series")
    if not isinstance(rows, list) or len(rows) > MAX_SERIES:
        raise ValueError("series list")
    by_series = {}
    for s in rows:
        if not valid_series(s):
            continue
        key = (s["mode"], s["series"], s["unit"])
        if key in by_series:
            raise ValueError("duplicate series")
        period = s.get("current_period")
        score, value = s.get("robust_deviation_score"), s.get("current_measured_value")
        median, mad = s.get("historical_median"), s.get("median_absolute_deviation")
        count = s.get("independent_comparable_periods")
        minimum = 8 if s["mode"] == "ons_br" else 3
        usable = (s.get("status") == "descriptive_matched_cohort"
                  and s.get("collector_current") is True
                  and s.get("latest_source_fresh_enough") is True
                  and s.get("warning_approved") is False
                  and s.get("directional_hypothesis_evidence") is None
                  and s.get("calibrated_conflict_risk") is None
                  and valid_period(s["mode"], period, t)
                  and type(count) is int and count >= minimum
                  and all(finite(v) for v in (score, value, median, mad))
                  and mad > 0 and abs(score-(value-median)/(1.4826*mad)) <= .00051)
        by_series[key] = {"period": period if valid_period(s["mode"], period, t) else None,
                          "score": score if usable else None,
                          "value": value if usable else None,
                          "status": "descriptive" if usable else "unavailable"}
    return t, by_series


def build(state, now):
    now = now.astimezone(dt.timezone.utc)
    root = Path(state) / "history" / "metric_cohort_baselines" if state else None
    candidates = []
    invalid = 0
    if root and root.is_dir():
        for offset in range(DAYS):
            folder = root / (now.date() - dt.timedelta(days=offset)).isoformat()
            if folder.is_dir():
                for p in folder.glob("*.json"):
                    if NAME.fullmatch(p.name):
                        candidates.append(p)
                    else:
                        # This dedicated directory should contain only receipts.
                        # A malformed filename is an integrity gap, not absence.
                        # Do not consume the valid-receipt display budget.
                        invalid += 1
    candidates.sort(reverse=True)
    truncated = len(candidates) > MAX_SNAPSHOTS
    accepted = []
    for p in candidates[:MAX_SNAPSHOTS]:
        try:
            t, rows = read_snapshot(p, now)
            accepted.append((t, rows))
        except (OSError, ValueError, TypeError, OverflowError):
            invalid += 1
    accepted.sort(key=lambda item: item[0])
    keys = sorted({key for _, rows in accepted for key in rows})
    series_truncated = len(keys) > MAX_SERIES
    series = []
    for mode, name, unit in keys[:MAX_SERIES]:
        points = []
        seen_periods = set()
        for t, rows in accepted:
            row = rows.get((mode, name, unit), {"period": None, "score": None,
                                                "value": None, "status": "unavailable"})
            new_period = (row["status"] == "descriptive" and row["period"] not in seen_periods)
            if row["status"] == "descriptive":
                seen_periods.add(row["period"])
            points.append({"computed_at": t.isoformat(), **row,
                           "new_period": new_period})
        series.append({"mode": mode, "series": name, "unit": unit, "points": points})
    return {"schema": SCHEMA, "generated_at": now.isoformat(),
            "status": ("available" if accepted else
                       "invalid_history" if invalid else "not_yet_retained"),
            "window_calendar_days": DAYS, "snapshot_count": len(accepted),
            "invalid_snapshot_count": invalid, "snapshot_limit_reached": truncated,
            "series_limit_reached": series_truncated,
            "series": series, "warnings_approved": 0,
            "interpretation": "Previously computed aggregate comparisons only; repeated periods are not new measurements; missing points are not zero."}
