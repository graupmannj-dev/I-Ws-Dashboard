#!/usr/bin/env python3
"""Validate the globe front end, source chronology, and inherited classic view."""
from pathlib import Path
import json
import sys

site=Path(sys.argv[1])
atlas=json.loads((site/"atlas.json").read_text(encoding="utf-8"))
geo=json.loads((site/"dashboard"/"countries.geojson").read_text(encoding="utf-8"))
html=(site/"index.html").read_text(encoding="utf-8")
classic=(site/"classic.html").read_text(encoding="utf-8")
assert atlas["hotspots"] and atlas["reports"], "Missing source-linked data"
assert geo["type"]=="FeatureCollection" and len(geo["features"])>=150
assert "id=\"globe\"" in html and 'id="timeStart"' in html and 'id="timeEnd"' in html
assert 'id="timeSelection"' in html and 'id="discoveryDrawer"' in html
assert 'id="discoveryToggle"' in html and 'id="zoomLevel"' in html
assert 'id="severityControls"' in html and 'id="layerGlobalSignals"' in html
assert 'id="layerReports"' in html
assert 'id="layerHotspots"' not in html and 'id="layerCommands"' not in html
assert 'id="executiveBrief"' not in html
assert 'id="restrictionLiveStatus"' not in html and 'cairn-map-method' not in html
assert 'Layer timing' not in html
assert 'id="watchlist"' in html and 'id="watchSort"' in html
assert 'id="watchDetailLink"' in html
assert (site/"families.html").exists(), "Standalone Indicator families page missing"
assert (site/"dashboard"/"families.js").exists(), "Standalone Indicator families script missing"
assert "warning_evaluation" in atlas, "No embedded warning review status"
evaluation=atlas["warning_evaluation"]
assert evaluation["schema"]=="aiba.atlas-public-evaluation-readiness.v1"
assert evaluation["status"]=="prospective_skill_not_established"
assert evaluation["public_forecast_ledger"]=="not_connected"
assert evaluation["production_warning_updates"] is False
assert evaluation["publication_of_private_ledger"] is False
assert evaluation["claims_of_predictive_skill"] is False
assert all(value is None for value in evaluation["metrics"].values())
assert all(value=="not_connected" for value in evaluation["verification_gates"].values())
assert evaluation["observation"]["worldwide_source_completeness_verified"] is False
assert evaluation["observation"]["unobserved_intervals_are_negative_events"] is False
assert json.loads((site/"evaluation_summary.json").read_text(encoding="utf-8")) == evaluation
assert "behavioral_discovery" in atlas
assert atlas.get("behavior_live_url", "").startswith(
    "https://raw.githubusercontent.com/graupmannj-dev/I-Ws-Dashboard/aiba-feed-data/observations/latest/behavioral_fusion.json"
)
behavior = atlas["behavioral_discovery"]
assert behavior["schema"] == "aiba.behavioral-convergence-shadow.v1"
assert behavior["status"] in ("read_only_shadow_evidence", "unavailable")
assert behavior["approved_warning_count"] == 0
assert behavior["automated_severity_changes"] == 0
assert behavior["source_continuity_proven"] is False
assert behavior["map_coordinates_inferred"] is False
assert behavior["forecast_probability"] is None
assert len(behavior["review_groups"]) <= 25 and len(behavior["new_single_source_leads"]) <= 50
assert (site/"friction_briefs.json").exists(), "No durable friction briefing fallback"
assert "friction_briefs" in atlas and atlas["friction_briefs"].get("shadow_mode", True)
assert "friction_live_url" in atlas and atlas["friction_live_url"].startswith("https://")
assert "id=\"payload\"" in classic, "Classic watchboard unexpectedly lost"
assert (site/"dashboard"/"atlas.js").stat().st_size>10000
for h in atlas["hotspots"]:
    assert h["severity"] in ("critical","active","high","watch","low")
    assert "Approximate theater" in h["coordinate_precision"]
    assert -90 <= h["lat"] <= 90 and -180 <= h["lon"] <= 180
    if h["new_evidence"]:
        assert h["new_evidence_count"]>0 and h["brief_asof"]
    if h.get("new_analyst_lead"):
        assert h.get("new_analyst_lead_count", 0)>0 and h.get("new_analyst_lead_summary")
for r in atlas["reports"]:
    assert r["date"] and r["hotspot_id"] and "geocod" in r["location_precision"].lower() or (
        r["date"] and r["hotspot_id"] and "location" in r["location_precision"].lower()
    )
    assert not r["url"] or r["url"].startswith("https://")
    if r["id"].startswith("analyst:"):
        assert r["assessment"] == "OSINT intake; not independently reverified"
assert "not official aor boundaries" in atlas["geographic_notice"].lower()
# Verify the exact published aggregate-series contract. This receipt is
# intentionally counts only: no unverified event classification or warning.
dynamic = atlas["dynamic_bins"]
series_view = dynamic["descriptive_series"]
series_cards = series_view["series"]
assert series_view["count_displayed"] == len(series_cards)
assert series_view["count_total"] >= len(series_cards)
assert series_view["truncated"] == (series_view["count_total"] > len(series_cards))
assert len({c["id"] for c in series_cards}) == len(series_cards)
assert not ({c["id"] for c in series_cards} & {f["id"] for f in dynamic["families"]})
for card in series_cards:
    assert card["kind"] == "descriptive_measurement_series"
    assert card["id"].startswith("series:")
    assert card["map_eligible"] is False and card["warning_approved"] is False
    assert card["new_activity"] is False and card["case_hints"] == []
    assert card["anomaly_metric"]["z_score"] is None
    assert card["descriptive_metric"]["status"] == "descriptive_matched_cohort"
    assert card["descriptive_metric"]["source_id"] == card["sources"][0]["id"]
assert dynamic["automatic_warning_count"] == 0
changes = dynamic["aggregate_change_state"]
assert changes["schema"] == "cairn.aggregate-change-state.v1"
assert changes["warnings_approved"] == 0
assert changes == json.loads((site/"aggregate_change_state.json").read_text())
assert changes["series_count"] == len(series_cards)
assert changes["new_period_count"] == sum(x["new_period"] for x in changes["entries"])
history = json.loads((site/"aggregate_comparison_history.json").read_text())
assert history["schema"] == "cairn.aggregate-comparison-history.v1"
assert history["warnings_approved"] == 0
assert 0 <= history["snapshot_count"] <= 120
assert len(history["series"]) <= 32
if history["status"] == "not_yet_retained":
    assert history["snapshot_count"] == 0 and history["series"] == []
    assert history["invalid_snapshot_count"] == 0
elif history["status"] == "invalid_history":
    assert history["snapshot_count"] == 0 and history["series"] == []
    assert history["invalid_snapshot_count"] > 0
else:
    assert history["status"] == "available" and history["snapshot_count"] > 0
for series in history["series"]:
    points = series["points"]
    assert len(points) == history["snapshot_count"]
    for point in points:
        if point["status"] == "unavailable":
            assert point["score"] is None and point["value"] is None
            assert point["new_period"] is False
print("CAIRN retained aggregate history receipt:", history["status"],
      history["snapshot_count"], "snapshots;",
      history["invalid_snapshot_count"], "invalid excluded;",
      len(history["series"]), "series")
# Verify cross-view identity and missingness, not merely total counts.
availability = dynamic["aggregate_series_availability"]
missing_cards = availability["series"]
live_ids = {card["id"] for card in series_cards}
missing_ids = {card["id"] for card in missing_cards}
assert len(missing_ids) == len(missing_cards)
assert not live_ids & missing_ids
assert availability["displayed_count"] == len(missing_cards)
assert availability["unavailable_count"] >= len(missing_cards)
assert availability["warnings_approved"] == 0
for card in missing_cards:
    assert card["state"] == "unavailable"
    assert card["descriptive_metric"]["robust_deviation_score"] is None
    assert card["anomaly_metric"]["z_score"] is None
    assert card["map_eligible"] is False and card["warning_approved"] is False
entries = {row["series_id"]: row for row in changes["entries"]}
assert len(entries) == len(changes["entries"])
assert set(entries) == live_ids
for card in series_cards:
    receipt = card["descriptive_change"]
    row = entries[card["id"]]
    assert receipt["series_id"] == card["id"]
    for field in ("status", "score_delta", "new_period"):
        assert receipt[field] == row[field]
    if receipt["status"] != "new_measurement_period":
        assert receipt["score_delta"] is None and not receipt["new_period"]
summary = dynamic["aggregate_comparison_summary"]
assert summary["schema"] == "cairn.aggregate-comparison-summary.v1"
assert summary["warnings_approved"] == 0
assert summary["retained_snapshot_count"] == history["snapshot_count"]
assert summary["available_series_count"] == series_view["count_total"]
assert summary["unavailable_series_count"] == availability["unavailable_count"]
assert sum(summary["status_counts"].values()) == len(entries)
assert summary["displayed_current_count"] == len(changes["entries"])
assert summary["comparable_series_count"] + summary["unresolved_current_count"] == len(changes["entries"])
if summary["comparable_series_count"] == 0:
    assert summary["new_source_period_count"] is None
print("CAIRN descriptive summary receipt:", summary["history_status"], summary["summary"])
print("CAIRN aggregate change receipt:", changes["series_count"],
      "series;", changes["new_period_count"], "new source periods")
print("CAIRN published aggregate-series receipt:",
      series_view["status"], "registry:", series_view["registry_status"],
      "series:", series_view["count_displayed"], "/", series_view["count_total"],
      "conflicting periods:", series_view["conflicting_source_periods"],
      "ambiguous series:", series_view["ambiguous_series"])
print("Atlas validation passed:",len(atlas["hotspots"]),"theater pins,",
      len(atlas["reports"]),"dated report points,",
      len(geo["features"]),"countries.")
