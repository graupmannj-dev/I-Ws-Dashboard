"""Retain public aggregate series identities when current comparisons are missing.

The inventory is descriptive; it does not supply a substitute score, infer
normality, establish an event, or assign any location or warning.
"""
from __future__ import annotations
import hashlib

SCHEMA = "cairn.aggregate-series-availability.v1"
REPORT = "cairn.metric-cohort-baselines.v1"
HISTORY = "cairn.aggregate-comparison-history.v1"
MAX_SERIES = 32


def key(row):
    if not isinstance(row, dict):
        return None
    mode, name, unit = (row.get(k) for k in ("mode", "series", "unit"))
    if not isinstance(name, str) or not 1 <= len(name) <= 120:
        return None
    if mode == "ons_br" and name in {"br-ons:N", "br-ons:NE", "br-ons:S", "br-ons:SECO"} and unit == "MWmed":
        return mode, name, unit
    if mode == "sg_mpa" and name.startswith("sg-mpa:") and len(name) > 7 and unit == "arrivals_over_75_gt":
        return mode, name, unit
    return None


def build(current, report, history):
    known = set()
    for artifact, schema in [(report, REPORT), (history, HISTORY)]:
        if (not isinstance(artifact, dict) or artifact.get("schema") != schema
                or artifact.get("warnings_approved") != 0
                or not isinstance(artifact.get("series"), list)):
            continue
        for row in artifact["series"][:MAX_SERIES]:
            k = key(row)
            if k:
                known.add(k)
    live = {row["id"] for row in current.get("series", [])}
    missing = []
    for mode, name, unit in sorted(known):
        ident = "series:" + hashlib.sha256("\x1f".join((mode, name, unit)).encode()).hexdigest()[:20]
        if ident in live:
            continue
        missing.append({
            "id": ident, "kind": "descriptive_measurement_series",
            "title": name, "state": "unavailable",
            "source_families": ["grid_load" if mode == "ons_br" else "maritime_aggregate"],
            "providers": [mode], "case_hints": [], "sources": [],
            "map_eligible": False, "warning_approved": False,
            "new_activity": False, "event_occurrence_verified": False,
            "anomaly_metric": {"status": "not_calibrated", "z_score": None},
            "descriptive_metric": {"status": "unavailable", "series": name,
                                   "unit": unit, "robust_deviation_score": None},
            "reason": "Known aggregate series; a current matched comparison is unavailable. No normality or activity is inferred.",
        })
    return {"schema": SCHEMA, "unavailable_count": len(missing),
            "displayed_count": min(len(missing), MAX_SERIES),
            "truncated": len(missing) > MAX_SERIES,
            "series": missing[:MAX_SERIES], "warnings_approved": 0}
