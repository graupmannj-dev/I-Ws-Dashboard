"""Descriptive change receipts for public aggregate measurements only."""
from __future__ import annotations
import datetime as dt
import math

SCHEMA = "cairn.aggregate-change-state.v1"
HISTORY_SCHEMA = "cairn.aggregate-comparison-history.v1"


def stamp(value):
    if not isinstance(value, str):
        return None
    try:
        t = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
        return t.astimezone(dt.timezone.utc) if t.tzinfo else None
    except ValueError:
        return None


def finite(value):
    return type(value) in (int, float) and math.isfinite(value)


def period_time(value, mode):
    if not isinstance(value, str):
        return None
    if mode == "sg_mpa":
        try:
            d = dt.datetime.strptime(value, "%Y-%m")
            return d.replace(tzinfo=dt.timezone.utc) if d.strftime("%Y-%m") == value else None
        except ValueError:
            return None
    return stamp(value)


def describe(metric, points, mode):
    t = stamp(metric.get("report_generated_at"))
    period = metric.get("current_period")
    score = metric.get("robust_deviation_score")
    value = metric.get("current_measured_value")
    result = {"status": "no_prior_comparison", "score_delta": None,
              "value_delta": None, "previous_period": None,
              "previous_computed_at": None, "new_period": False, "points": []}
    source_time = period_time(period, mode)
    if t is None or source_time is None or not finite(score) or not finite(value):
        result["status"] = "unavailable"
        return result
    # A report cannot be its own predecessor; future receipts are excluded.
    prior = sorted((p for p in points if isinstance(p, dict) and
                    stamp(p.get("computed_at")) is not None and
                    stamp(p["computed_at"]) < t), key=lambda p: stamp(p["computed_at"]))
    result["points"] = prior[-12:] + [{
        "computed_at": t.isoformat(), "period": period,
        "score": score, "value": value, "status": "descriptive"}]
    if not prior:
        return result
    prev = prior[-1]
    if prev.get("status") != "descriptive" or not finite(prev.get("score")) or not finite(prev.get("value")):
        result["status"] = "prior_unavailable"
        return result
    prev_time = period_time(prev.get("period"), mode)
    if prev_time is None or source_time < prev_time:
        result["status"] = "period_regression_or_invalid"
        return result
    result.update(previous_period=prev["period"], previous_computed_at=prev["computed_at"])
    if source_time == prev_time:
        result["status"] = ("same_period_value_revision" if value != prev["value"] else
                            "same_period_baseline_recomputed" if score != prev["score"] else
                            "unchanged_comparison")
        return result
    # A period previously present in the retained window is not novel.
    if any(period_time(x.get("period"), mode) == source_time for x in prior):
        result["status"] = "previously_retained_period"
        return result
    result.update(status="new_measurement_period", new_period=True,
                  score_delta=round(score-prev["score"], 3),
                  value_delta=round(value-prev["value"], 6))
    return result


def build(series_view, history, now):
    hist = {}
    if (isinstance(history, dict) and history.get("schema") == HISTORY_SCHEMA
            and history.get("warnings_approved") == 0
            and isinstance(history.get("series"), list)):
        for row in history["series"]:
            if isinstance(row, dict) and isinstance(row.get("points"), list):
                hist[(row.get("mode"), row.get("series"), row.get("unit"))] = row["points"]
    entries = []
    for card in series_view.get("series", []):
        m = card.get("descriptive_metric", {})
        sources = card.get("sources", [])
        if not sources or not isinstance(sources[0], dict):
            continue
        mode = sources[0].get("collection_mode")
        receipt = describe(m, hist.get((mode, m.get("series"), m.get("unit")), []), mode)
        # An excluded receipt may conceal an intervening computation.
        # Preserve valid displayed values but do not claim continuity across
        # an archive with unlocated integrity failures.
        if history.get("invalid_snapshot_count", 0) and receipt["status"] != "unavailable":
            receipt.update(status="history_integrity_gap", score_delta=None,
                           value_delta=None, previous_period=None,
                           previous_computed_at=None, new_period=False)
        receipt["series_id"] = card["id"]
        card["descriptive_change"] = receipt
        entries.append({"series_id": card["id"], "series": m.get("series"),
                        "status": receipt["status"], "new_period": receipt["new_period"],
                        "score_delta": receipt["score_delta"]})
    return {"schema": SCHEMA, "generated_at": now.isoformat(), "entries": entries,
            "series_count": len(entries),
            "new_period_count": sum(e["new_period"] for e in entries),
            "warnings_approved": 0,
            "interpretation": "Aggregate descriptive comparisons; not risk, intent or a warning."}
