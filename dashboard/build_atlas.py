#!/usr/bin/env python3
"""Publish a globe interface with evidence-grounded locations and timeline.

The deployment consumes the SAME daily hotspot JSON and operational decision
briefs as AIBA's analytical UI, and does not fabricate geocoded incidents or
historical severity labels. Country outlines are vendored separately.
"""
from __future__ import annotations
import argparse
import datetime as dt
import json
import os
import re
import shutil
from pathlib import Path
from collections import defaultdict

try:
    from .analyst_intake import load_history as load_analyst_history
    from .feed_history import source_reports
    from .pre_news_synthesis import (
        ISO2_TO_COUNTRY as _ISO2_TO_COUNTRY,
        _extract_countries_from_gdelt_label,
        _infer_plain_event_topic,
        _plain_country_label,
        _plain_signal_list,
    )
    from .world_gazetteer import COUNTRY_ALIASES_FULL, ISO2_TO_COUNTRY_FULL, match_countries_in_text
except ImportError:  # Direct CLI invocation: python dashboard/build_atlas.py
    from analyst_intake import load_history as load_analyst_history
    from feed_history import source_reports
    from pre_news_synthesis import (
        ISO2_TO_COUNTRY as _ISO2_TO_COUNTRY,
        _extract_countries_from_gdelt_label,
        _infer_plain_event_topic,
        _plain_country_label,
        _plain_signal_list,
    )
    from world_gazetteer import COUNTRY_ALIASES_FULL, ISO2_TO_COUNTRY_FULL, match_countries_in_text

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "dashboard"

# Theater anchors, not actual event or source coordinates. Deliberately
# avoid spurious point precision for reports without geocoded incident data.
ANCHORS = {
    "horn_ethiopia_eritrea": (14.4, 39.3, "Northern Ethiopia / Eritrea border"),
    "horn_ethiopia_sudan": (12.8, 36.4, "Ethiopia–Sudan border"),
    "horn_ethiopia_kenya_moyale": (3.53, 39.06, "Moyale border area"),
    "afpak": (34.1, 70.7, "Afghanistan–Pakistan border sector"),
    "drc_rwanda": (-1.6, 29.0, "North Kivu / Rwanda border"),
    "thailand_cambodia": (13.6, 103.2, "Thailand–Cambodia border"),
    "russia_nato": (54.4, 23.2, "Baltic / eastern NATO theater"),
    "iran_gulf": (26.8, 55.6, "Strait of Hormuz / Persian Gulf"),
    "taiwan": (24.0, 121.0, "Taiwan Strait theater"),
    "korea": (38.3, 127.2, "Korean Peninsula theater")
}

# Severity describes EXISTING sourced state only. "Critical" is reserved for
# a specifically reviewed, separately verified critical classification.
# No existing dossier is silently promoted to Critical by UI code.
STATE_MAP = {
    "Active conflict": ("active", "Active conflict"),
    "Escalation watch": ("high", "Escalation watch"),
    "Hybrid warning": ("high", "Hybrid warning"),
    "Fragile ceasefire": ("high", "Fragile ceasefire"),
    "New tension": ("watch", "New tension"),
    "Persistent coercion": ("watch", "Persistent coercion"),
    "Activity watch": ("watch", "Activity watch"),
    "Active displacement / border watch": ("high", "Border / spillover watch")
}
MAX_POINTS = 400

def safe_date(value):
    try:
        if not value:
            return None
        value = str(value)[:10]
        return dt.date.fromisoformat(value).isoformat()
    except ValueError:
        return None

def read(path, default):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default

def sanitize_url(value):
    return value if isinstance(value, str) and value.startswith("https://") else None

def _resolve_center(country, centers):
    if not country or not isinstance(centers, dict):
        return None
    key = str(country).strip().lower()
    key = _COUNTRY_NAME_ALIASES.get(key, key)
    coords = centers.get(key)
    if isinstance(coords, (list, tuple)) and len(coords) >= 2 and all(isinstance(v, (int, float)) for v in coords[:2]):
        return key, (float(coords[0]), float(coords[1]))
    return None


def _extract_lead_countries(title, summary="", explicit=None, centers=None, limit=4):
    """Resolve ordered primary countries mentioned in a lead using title/explicit tags first."""
    out = []
    for raw_c in (explicit or ()):
        resolved = _resolve_center(raw_c, centers)
        if resolved and resolved[0] not in out:
            out.append(resolved[0])
    if not out or len(out) == 1:
        for raw_c in match_countries_in_text(title):
            resolved = _resolve_center(raw_c, centers)
            if resolved and resolved[0] not in out:
                out.append(resolved[0])
    if not out and summary:
        for raw_c in match_countries_in_text(summary):
            resolved = _resolve_center(raw_c, centers)
            if resolved and resolved[0] not in out:
                out.append(resolved[0])
    return out[:limit]


def generate(site, generated=None, state_dir=None):
    site = Path(site)
    country_centers = _country_centroids()
    current = read(site / "hotspots.json", {})
    records = read(ROOT / "data/verified_hotspots.json", [])
    decision = read(site / "ops" / "decision_briefs.json", {})
    decision_by_id = {item["id"]: item for item in decision.get("cases", [])}
    collected = read(site / "collection_status.json", {})
    friction = read(site / "friction_briefs.json", {})
    asof = safe_date(current.get("asof")) or (dt.datetime.now(dt.timezone.utc).date().isoformat())
    now = generated or dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()
    # Only a case with a newly recorded case-specific change, not just a
    # successful download, qualifies for the pulse treatment.
    brief_time = None
    try:
        brief_time = dt.datetime.fromisoformat(decision.get("generated_at", "").replace("Z", "+00:00"))
        if brief_time.tzinfo is None:
            brief_time = brief_time.replace(tzinfo=dt.timezone.utc)
    except ValueError:
        pass
    render_time = dt.datetime.fromisoformat(now.replace("Z", "+00:00"))
    if render_time.tzinfo is None:
        render_time = render_time.replace(tzinfo=dt.timezone.utc)
    state_dir = Path(state_dir) if state_dir else None
    analyst = (load_analyst_history(state_dir, clock=render_time) if state_dir else
               {"records": [], "status": "not_connected", "run_count": 0,
                "distinct_observations": 0, "latest_collected_at": None})
    by_case = defaultdict(list)
    located_analyst_items = []
    unlocated_analyst = []
    for item in analyst["records"]:
        if item["case_id"] in ANCHORS:
            by_case[item["case_id"]].append(item)
        else:
            lead_countries = (
                []
                if item["case_id"] == "synthetic_unlocated"
                else _extract_lead_countries(item.get("title"), item.get("summary"), centers=country_centers)
            )
            if lead_countries:
                located_analyst_items.append((item, lead_countries))
            else:
                unlocated_analyst.append({
                    "id": item["observation_id"], "case_id": item["case_id"],
                    "title": item["title"], "summary": item["summary"],
                    "published_at": item["published_at"], "source_url": item["source_url"],
                    "confidence": item["confidence"], "classification": "Unreviewed OSINT lead",
                })
    feed_reports, feed_stats = (source_reports(
        state_dir, read(ROOT / "data/decision_registry.json", {}), render_time)
        if state_dir else ([], {}))

    def is_recent_lead(item):
        # A reissued old story does not pulse. Source dates and first intake
        # clocks are independent, and both must be recent.
        if not item["published_at"]:
            return False
        first_seen = dt.datetime.fromisoformat(item["first_collected_at"])
        published = dt.date.fromisoformat(item["published_at"])
        return (dt.timedelta(0) <= render_time - first_seen <= dt.timedelta(hours=36)
                and dt.timedelta(0) <= render_time.date() - published <= dt.timedelta(days=7))

    fresh_brief = bool(brief_time and dt.timedelta(0) <= render_time - brief_time <= dt.timedelta(hours=36))
    hotspots, reports = [], []
    for dossier in records:
        case_id = dossier.get("id")
        if case_id not in ANCHORS:
            continue
        lat, lon, area = ANCHORS[case_id]
        severity, label = STATE_MAP.get(dossier.get("state"), ("watch", dossier.get("state") or "Watch"))
        brief = decision_by_id.get(case_id, {})
        evidence = brief.get("source_evidence", []) if fresh_brief else []
        # Need an actual observed change from the previous collection, not a
        # standing advisory, today's scrape, or a mere Wikipedia view anomaly.
        updated = bool(evidence)
        fresh_leads = [r for r in by_case[case_id] if is_recent_lead(r)]
        hotspots.append({
            "id": case_id, "name": dossier.get("name"), "area": area,
            "lat": lat, "lon": lon, "coordinate_precision": "Approximate theater anchor; NOT incident coordinates",
            "severity": severity, "state": label, "original_state": dossier.get("state"),
            "scope": dossier.get("scope", "Standing watch"),
            "baseline_asof": safe_date(dossier.get("asof")),
            "description": dossier.get("summary", ""),
            "scenario": dossier.get("scenario", ""),
            "analysis": dossier.get("analysis", ""),
            "next": brief.get("what_would_change_assessment") or dossier.get("next", ""),
            "so_what": brief.get("so_what") or dossier.get("analysis", ""),
            "what_changed": brief.get("what_changed") if evidence else None,
            "alternative": brief.get("alternative_explanation") or dossier.get("alternatives", ""),
            "review_status": brief.get("collection_priority", "Curated snapshot"),
            "new_evidence": updated, "new_evidence_count": len(evidence),
            "new_analyst_lead": bool(fresh_leads),
            "new_analyst_lead_count": len(fresh_leads),
            "new_analyst_lead_summary": fresh_leads[-1]["summary"] if fresh_leads else None,
            "brief_asof": decision.get("generated_at") if brief else None
        })
        for ix, sig in enumerate(dossier.get("signals", [])):
            day = safe_date(sig.get("date"))
            if not day:
                continue
            reports.append({
                "id": f"{case_id}:{ix}", "hotspot_id": case_id,
                "lat": lat, "lon": lon, "date": day,
                "category": sig.get("category", "Reporting"),
                "title": sig.get("title", "Sourced observation"),
                "assessment": sig.get("assessment", "Reported"),
                "detail": sig.get("details", ""),
                "source": sig.get("source", ""),
                "url": sanitize_url(sig.get("url")),
                "location_precision": "Theater-associated report; no event-point geolocation was supplied.",
                "root": sig.get("root")
            })
        for ix, sig in enumerate(evidence):
            pub = safe_date(sig.get("published_at"))
            # An undated advisory can be new relative to another snapshot but
            # cannot honestly be positioned at a precise source event date.
            if not pub:
                continue
            reports.append({
                "id": f"{case_id}:new:{ix}", "hotspot_id": case_id,
                "lat": lat, "lon": lon, "date": pub,
                "category": sig.get("source_family", "New observed change"),
                "title": sig.get("title", "New evidence"),
                "assessment": "New since prior collection",
                "detail": sig.get("assessment_ceiling", ""),
                "source": sig.get("publisher", ""),
                "url": sanitize_url(sig.get("source_url")),
                "location_precision": "Theater-associated evidence, not a geocoded incident.",
                "root": sig.get("root")
            })
    # Append source-dated history without treating ordinary polls as new
    # case-specific changes or evidence of verified commercial behavior.
    for item in feed_reports:
        if item["hotspot_id"] not in ANCHORS:
            continue
        lat, lon, _ = ANCHORS[item["hotspot_id"]]
        reports.append({**item, "lat": lat, "lon": lon})
    for item in analyst["records"]:
        if item["case_id"] not in ANCHORS or not item["published_at"]:
            continue
        lat, lon, _ = ANCHORS[item["case_id"]]
        reports.append({
            "id": "analyst:" + item["observation_id"],
            "hotspot_id": item["case_id"], "lat": lat, "lon": lon,
            "date": item["published_at"],
            "category": "Unreviewed analyst lead: " + item["evidence_class"].replace("_", " "),
            "title": item["title"], "assessment": "OSINT intake; not independently reverified",
            "detail": item["summary"], "source": item["publisher"],
            "url": item["source_url"], "root": item["information_root"],
            "location_precision": "Theater-associated source; no incident-point geolocation.",
            "confidence": item["confidence"],
            "independently_confirmed": item["independently_confirmed"],
            "collected_at": item["first_collected_at"],
        })
    # A separate source-review queue makes accepted evidence discoverable
    # regardless of whether its case is one of the standing map anchors.
    # This is neither a verified event list nor an executive-warning feed.
    queue = []
    for row in analyst["records"]:
        first = dt.datetime.fromisoformat(row["first_collected_at"].replace("Z", "+00:00"))
        pub = safe_date(row.get("published_at"))
        recent = (dt.timedelta(0) <= render_time - first <= dt.timedelta(hours=36)
                  and pub is not None
                  and dt.timedelta(0) <= render_time.date() - dt.date.fromisoformat(pub) <= dt.timedelta(days=7))
        queue.append({
            "id": "analyst:" + row["observation_id"], "title": row["title"],
            "summary": row["summary"], "source_url": sanitize_url(row["source_url"]),
            "publisher": row["publisher"], "source_family": row["evidence_class"],
            "case_id": row["case_id"] if row["case_id"] in ANCHORS else None,
            "case_association": "standing_case" if row["case_id"] in ANCHORS else "unassigned",
            "original_case_hint": row["case_id"],
            "published_at": pub, "first_observed_at": row["first_collected_at"],
            "information_root": row["information_root"], "recent_new": recent,
            "classification": "unreviewed_source_report", "reviewed_warning": False,
        })
    # The operational source chronology is included for search/review, but
    # repeated snapshots are not counted as fresh claims.
    for row in feed_reports:
        queue.append({
            "id": row["id"], "title": row["title"], "summary": row["detail"],
            "source_url": sanitize_url(row["url"]), "publisher": row["source"],
            "source_family": row["category"], "case_id": row["hotspot_id"],
            "case_association": "standing_case", "original_case_hint": row["hotspot_id"],
            "published_at": row["date"], "first_observed_at": None,
            "information_root": row["root"], "recent_new": False,
            "classification": "unreviewed_source_report", "reviewed_warning": False,
        })
    queue.sort(key=lambda x: (x["first_observed_at"] or x["published_at"] or "", x["id"]), reverse=True)
    queue_total = len(queue)
    queue = queue[:200]
    new_queue_count = sum(x["recent_new"] for x in queue)
    for item in queue:
        reasons = ["not_an_analyst_reviewed_warning"]
        if item["case_association"] != "standing_case":
            reasons.append("no_source_verified_map_association")
        if not item["published_at"]:
            reasons.append("missing_source_publication_date")
        if not item["first_observed_at"]:
            reasons.append("first_collection_time_not_in_chronology")
        if not item["recent_new"]:
            reasons.append("not_recent_new_report")
        item["display_targets"] = ["source_queue"]
        if item["case_association"] == "standing_case" and item["published_at"]:
            item["display_targets"].append("dated_map_context")
        item["visibility_reasons"] = reasons

    # The source-separated behavioral engine already publishes a verified,
    # capped shadow-feed snapshot under /behavior/. Embed its bounded public
    # summary in the SAME Atlas without promoting any threat label.
    try:
        from dashboard.behavioral_embed import embed as embedded_behavior
    except ModuleNotFoundError:
        from behavioral_embed import embed as embedded_behavior
    behavioral = embedded_behavior(site)
    # Make the complete publication funnel auditable without treating accepted
    # source mentions, map points, or source counts as confirmed events.
    visibility = behavioral.get("discovery_visibility") or {}
    providers = behavioral.get("collection_coverage") or {}
    visibility_funnel = {
        "schema": "aiba.atlas-visibility-funnel.v1",
        "generated_at": now,
        "source_queue_total_before_cap": queue_total,
        "source_queue_displayed": len(queue),
        "source_queue_truncated": queue_total > len(queue),
        "analyst_intake_accepted": analyst["distinct_observations"],
        "analyst_intake_health": analyst["status"],
        "new_source_reports_for_review": new_queue_count,
        "source_queue_unassigned": sum(x["case_association"] != "standing_case" for x in queue),
        "source_queue_undated": sum(not x["published_at"] for x in queue),
        "source_queue_map_context": sum("dated_map_context" in x["display_targets"] for x in queue),
        "dated_map_reports_total": len(reports),
        "curated_standing_cases": len(hotspots),
        "reviewed_case_changes": sum(bool(x["new_evidence"]) for x in hotspots),
        "behavioral_recent_72h": visibility.get("recent_unique_record_count_72h"),
        "behavioral_missing_geo_72h": visibility.get("recent_unlocated_count_72h"),
        "behavioral_exact_geo_overlaps": visibility.get("shared_exact_geography_keys_across_behavior_families"),
        "behavioral_new_leads": behavioral.get("single_source_count_total"),
        "behavioral_cross_family_leads": behavioral.get("cross_family_count_total"),
        "provider_health": [
            {"name": name, "status": record.get("status", "unknown"),
             "scope": record.get("source_scope", "coverage not established"),
             "asof": record.get("snapshot_at")}
            for name, record in sorted(providers.items()) if isinstance(record, dict)
        ],
        "explanation": "Each counter represents a different processing population. The map is a subset of source-linked geographic context, not all accepted OSINT and not an event truth set.",
        "reviewed_warning_from_source_queue": False,
    }

    # Dynamic candidate families are investigative source records. Unlike
    # the ten legacy curated theaters, they include worldwide and unlocated
    # sources from the source-separated behavioral registry.
    try:
        from dashboard.dynamic_bins import build as build_dynamic_bins, normalize_registry
    except ModuleNotFoundError:
        from dynamic_bins import build as build_dynamic_bins, normalize_registry
    registry = read(state_dir / "latest" / "behavioral_registry.json", {}) if state_dir else {}
    archive = read(state_dir / "latest" / "family_archive.json", {}) if state_dir else {}
    archive_available = (archive.get("schema") == "aiba.family-archive.v1"
                         and isinstance(archive.get("records"), list))
    # Archive records are persistent across source outages / 45-day index
    # expiry; source health still comes from the current registry snapshot.
    if archive_available:
        durable_registry = {
            "schema": "aiba.behavioral-observations.v1",
            "records": archive["records"],
            "source_health": registry.get("source_health", {}),
            "automatic_topic_index": archive.get("automatic_topic_index"),
        }
        families_links = archive.get("report_relationships")
    else:
        durable_registry = registry
        families_links = behavioral.get("report_relationships")
    dynamic_families = build_dynamic_bins(
        durable_registry, analyst, families_links, now=render_time)
    dynamic_families["archive_status"] = ("durable_bounded_public_index"
        if archive_available else "not_yet_collected")
    dynamic_families["archive_root_count_total"] = (
        archive.get("root_count_total") if archive_available else None)
    dynamic_families["archive_public_truncated"] = (
        archive.get("public_snapshot_truncated") if archive_available else None)
    # Public source geography / missingness ledger. Jurisdictions are NOT
    # assumed geographic coverage; missing source never implies all-clear.
    try:
        from dashboard.source_coverage import build as build_source_coverage
    except ModuleNotFoundError:
        from source_coverage import build as build_source_coverage
    source_coverage = build_source_coverage(registry, generated_at=now)
    (site / "coverage.json").write_text(
        json.dumps(source_coverage, ensure_ascii=False, indent=2), encoding="utf-8")
    # Matched physical history diagnostics; not calibrated conflict forecasts.
    metric_path = state_dir / "latest" / "metric_cohort_baselines.json" if state_dir else None
    metrics = read(metric_path, {}) if metric_path else {}
    if not isinstance(metrics, dict) or metrics.get("schema") != "cairn.metric-cohort-baselines.v1":
        metrics = {"schema": "cairn.metric-cohort-baselines.v1",
                   "status": "metric_history_not_yet_collected",
                   "series": [], "series_total": 0,
                   "series_ready_for_descriptive_deviation": 0,
                   "warnings_approved": 0}
    (site / "metric_baselines.json").write_text(
        json.dumps(metrics, ensure_ascii=False, indent=2), encoding="utf-8")
    # Publish only retained as-computed aggregate comparison snapshots.
    try:
        from dashboard.aggregate_comparison_history import build as build_comparison_history
    except ModuleNotFoundError:
        from aggregate_comparison_history import build as build_comparison_history
    history = build_comparison_history(state_dir, render_time)
    (site / "aggregate_comparison_history.json").write_text(
        json.dumps(history, ensure_ascii=False, indent=2), encoding="utf-8")
    # Join exact current source-period identities, keeping robust historical
    # comparisons separate from calibrated z scores and hypothesis reviews.
    try:
        from dashboard.family_descriptive_metrics import attach as attach_descriptive, build_series
    except ModuleNotFoundError:
        from family_descriptive_metrics import attach as attach_descriptive, build_series
    dynamic_families["descriptive_metric_status"] = attach_descriptive(
        dynamic_families["families"], metrics, registry.get("source_health", {}),
        render_time)
    # The bounded archive and family list can omit valid current measurements.
    # Publish a separate stable series view, outside candidate/event counts
    # and hypothesis evidence, from the validated current observation registry.
    current_rows, current_status = normalize_registry(registry)
    dynamic_families["descriptive_series"] = build_series(
        current_rows, metrics, registry.get("source_health", {}), render_time)
    dynamic_families["descriptive_series"]["registry_status"] = current_status
    try:
        from dashboard.aggregate_change_state import build as build_aggregate_changes
    except ModuleNotFoundError:
        from aggregate_change_state import build as build_aggregate_changes
    changes = build_aggregate_changes(dynamic_families["descriptive_series"], history, render_time)
    (site / "aggregate_change_state.json").write_text(
        json.dumps(changes, ensure_ascii=False, indent=2), encoding="utf-8")
    dynamic_families["aggregate_change_state"] = changes
    try:
        from dashboard.aggregate_series_availability import build as build_series_availability
    except ModuleNotFoundError:
        from aggregate_series_availability import build as build_series_availability
    dynamic_families["aggregate_series_availability"] = build_series_availability(
        dynamic_families["descriptive_series"], metrics, history)
    try:
        from dashboard.aggregate_comparison_summary import build as summarize_aggregate
    except ModuleNotFoundError:
        from aggregate_comparison_summary import build as summarize_aggregate
    dynamic_families["aggregate_comparison_summary"] = summarize_aggregate(
        dynamic_families["descriptive_series"], dynamic_families["aggregate_series_availability"],
        changes, history)
    # Cross-publisher common event candidates are NOT independent incidents.
    dependency_path = state_dir / "latest" / "source_dependency_audit.json" if state_dir else None
    dependency = read(dependency_path, {}) if dependency_path else {}
    if not isinstance(dependency, dict) or dependency.get("schema") != "cairn.source-dependency-audit.v1":
        dependency = {"schema": "cairn.source-dependency-audit.v1",
                      "comparison_available": False,
                      "candidate_common_event_pairs": [], "ambiguous_pair_candidates": [],
                      "independent_physical_event_count_estimated": None,
                      "approved_corroborations": 0}
    (site / "source_dependency_audit.json").write_text(
        json.dumps(dependency, ensure_ascii=False, indent=2), encoding="utf-8")
    # Hypothesis center: explicit case IDs and reviewer-tagged evidence only.
    # Historical dossier source items are visible, not reverified as live data.
    try:
        from dashboard.hypothesis_evidence import (
            attach_provisional_balance,
            build as build_hypothesis_views,
            promote_emergent_hypotheses,
        )
    except ModuleNotFoundError:
        from hypothesis_evidence import (
            attach_provisional_balance,
            build as build_hypothesis_views,
            promote_emergent_hypotheses,
        )
    hypothesis_views = build_hypothesis_views(
        records, dynamic_families, registry.get("source_health", {}),
        read(ROOT / "data" / "hypothesis_reviews.json", {}),
        generated_at=now, registry=registry)
    # Post-collection preliminary screening, rerun on each approved Pages
    # publication (including collection-completion workflow_run events).
    # No lexical candidate can alter signed analyst reviews or issue warnings.
    try:
        from dashboard.hypothesis_auto_review import screen as auto_screen
    except ModuleNotFoundError:
        from hypothesis_auto_review import screen as auto_screen
    machine_screen = auto_screen(records, registry, archive, at=render_time)
    hypothesis_views["automated_screen"] = {
        key: value for key, value in machine_screen.items() if key != "cases"}
    gdelt_trends = read(site / "gdelt_case_trends.json", {})
    valid_trends = (gdelt_trends.get("schema") == "cairn.gdelt-case-trends.v1"
                    and isinstance(gdelt_trends.get("cases"), dict))
    hypothesis_views["gdelt_case_status"] = (
        {k: gdelt_trends.get(k) for k in
         ("schema", "status", "asof", "coverage", "window_days", "baseline_days",
          "measured_case_count", "hypothesis_direction_estimated")}
        if valid_trends else {"status": "unavailable_missing_trend_file",
                             "asof": None, "hypothesis_direction_estimated": False})
    for case in hypothesis_views["hypotheses"]:
        case["automated_screen"] = machine_screen["cases"].get(case["id"], {})
        case["gdelt_media_trend"] = (
            gdelt_trends["cases"].get(case["id"]) if valid_trends else None)
    # Explicit discriminators: search recent source-linked observations for
    # signposts under primary and competing explanations. This read-only
    # nomination does not write approved reviews or touch case severity.
    try:
        from dashboard.hypothesis_discriminator_engine import assess as assess_hypotheses
    except ModuleNotFoundError:
        from hypothesis_discriminator_engine import assess as assess_hypotheses
    discriminator_config = read(ROOT / "data" / "hypothesis_discriminators.json", {})
    provider_baselines = (
        read(state_dir / "latest" / "behavioral_baselines.json", {})
        if state_dir else {})
    discriminator_review = assess_hypotheses(
        records, registry, archive, gdelt_trends, provider_baselines,
        discriminator_config, at=render_time)
    # A separate allowlisted original-document inspection runs in the Pages
    # collection job. Failure or blocked sources remain explicitly uninspected.
    # The join never modifies rule nominations, reviewed evidence or warnings.
    try:
        from dashboard.hypothesis_source_link import attach as attach_source_inspections
    except ModuleNotFoundError:
        from hypothesis_source_link import attach as attach_source_inspections
    original_source_inspections = read(site / "source_inspection.json", {})
    discriminator_review = attach_source_inspections(
        discriminator_review, original_source_inspections)
    # Keep a published, source-provenanced review artifact so a subsequent
    # researcher can audit the literal rule, source ID and time window.
    (site / "hypothesis_discriminator_screen.json").write_text(
        json.dumps(discriminator_review, ensure_ascii=False, indent=2), encoding="utf-8")
    hypothesis_views["discriminator_screen"] = {
        k: v for k, v in discriminator_review.items() if k not in ("cases", "original_source_inspection")}
    hypothesis_views["source_inspection"] = discriminator_review.get(
        "original_source_inspection", {})
    for case in hypothesis_views["hypotheses"]:
        case["competing_screen"] = discriminator_review["cases"].get(case["id"])
    watchlist_snapshot = (
        read(state_dir / "latest" / "watchlist.json", {})
        if state_dir else {})
    globe_registry = _merge_registry_with_history(registry, state_dir, render_time, days=90)
    globe_events = _build_globe_events(
        registry=globe_registry,
        descriptive_series=dynamic_families.get("descriptive_series"),
        friction=friction,
        country_centers=country_centers,
        render_time=render_time,
    )
    try:
        from dashboard.pre_news_synthesis import build as build_pre_news
    except ModuleNotFoundError:
        from pre_news_synthesis import build as build_pre_news
    social_clusters = (
        read(state_dir / "latest" / "osint_social_clusters.json", {})
        if state_dir else {}
    )
    page_diff_snapshot = (
        read(state_dir / "latest" / "page_diff.json", {})
        if state_dir else {}
    )
    synthesis = build_pre_news(
        collected=current,
        gdelt_trends=gdelt_trends,
        registry=registry,
        descriptive_series=dynamic_families.get("descriptive_series"),
        watchlist=watchlist_snapshot,
        globe_events=globe_events,
        country_centers=country_centers,
        social_clusters=social_clusters,
        page_diffs=page_diff_snapshot,
        dynamic_families=dynamic_families,
        generated_at=now,
    )
    tier_rank_map = {"critical": 0, "active": 1, "high": 2, "watch": 3, "low": 4}
    seen_ev_ids = {str(e.get("id") or "") for e in globe_events}
    for eh in synthesis.get("emergent_hypotheses") or []:
        if not isinstance(eh, dict) or eh.get("tier") not in ("critical", "active", "high"):
            continue
        raw_countries = [c for c in (eh.get("countries") or []) if isinstance(c, str)]
        resolved_points = []
        seen_c = set()
        elat, elon = eh.get("lat"), eh.get("lon")
        if raw_countries:
            for idx, cname in enumerate(raw_countries):
                res = _resolve_center(cname, country_centers)
                if res and res[0] not in seen_c:
                    seen_c.add(res[0])
                    coords = (float(elat), float(elon)) if (idx == 0 and isinstance(elat, (int, float)) and isinstance(elon, (int, float))) else res[1]
                    resolved_points.append((res[0], coords[0], coords[1]))
        elif isinstance(elat, (int, float)) and isinstance(elon, (int, float)):
            resolved_points.append(("", float(elat), float(elon)))
        if not resolved_points:
            continue
        raw_eh_id = str(eh.get("id") or "")
        base_eid = raw_eh_id if raw_eh_id.startswith("emergent:") else f"emergent:{raw_eh_id}"
        if base_eid in seen_ev_ids:
            continue
        p0_lat, p0_lon = resolved_points[0][1], resolved_points[0][2]
        already_elevated = any(
            str(e.get("id") or "").startswith("emergent:")
            and str(e.get("story_id") or "") != base_eid
            and isinstance(e.get("lat"), (int, float))
            and isinstance(e.get("lon"), (int, float))
            and abs(float(e["lat"]) - p0_lat) <= 1.2
            and abs(float(e["lon"]) - p0_lon) <= 1.2
            for e in globe_events
        )
        if already_elevated:
            continue
        sev = eh["tier"]
        related_news = []
        seen_news_urls = set()
        for s in (eh.get("supporting_items") or []):
            su = sanitize_url(s.get("source_url"))
            if not su or su in seen_news_urls:
                continue
            seen_news_urls.add(su)
            related_news.append({
                "title": str(s.get("title") or "Related report")[:140],
                "url": su,
                "origin": str(s.get("origin") or "Source")[:48],
            })
            if len(related_news) >= 5:
                break
        top_url = related_news[0]["url"] if related_news else None
        raw_detail = str(eh.get("event_bluf") or eh.get("hypothesis_primary") or "").strip()
        if len(raw_detail) > 420:
            raw_detail = raw_detail[:417].rsplit(" ", 1)[0] + "..."
        linked_labels = [_plain_country_label(c.title()) for c, _, _ in resolved_points if c]
        for idx, (cname, pt_lat, pt_lon) in enumerate(resolved_points):
            eid = base_eid if idx == 0 else f"{base_eid}::loc{idx}"
            if eid in seen_ev_ids:
                continue
            seen_ev_ids.add(eid)
            globe_events.append({
                "id": eid,
                "story_id": base_eid,
                "linked_countries": linked_labels,
                "title": str(eh.get("title") or "Regional activity update")[:180],
                "lat": round(float(pt_lat), 3),
                "lon": round(float(pt_lon), 3),
                "severity": sev,
                "tier_label": _TIER_LABELS.get(sev, "Escalation"),
                "category": "",
                "provider": str(eh.get("trigger_source") or "Unusual multi-source activity")[:90],
                "observed_at": now,
                "url": top_url,
                "related_news": related_news,
                "detail": raw_detail,
                "coordinate_precision": str(eh.get("coordinate_precision") or "Source-declared country centroid; NOT incident GPS"),
                "fresh": True,
            })

    # Plot located multi-country / single-country analyst intake leads across all named primary countries.
    for item, lead_countries in located_analyst_items:
        story_id = f"analyst:{item['observation_id']}"
        obs_date = item.get("published_at") or str(item.get("first_collected_at") or "")[:10]
        obs_iso = f"{obs_date}T12:00:00Z" if obs_date and len(obs_date) == 10 else str(item.get("first_collected_at") or now)
        sev = "high" if item.get("confidence") == "high" else "watch"
        linked_labels = [_plain_country_label(c.title()) for c in lead_countries]
        fresh_lead = is_recent_lead(item)
        for idx, cname in enumerate(lead_countries):
            res = _resolve_center(cname, country_centers)
            if not res:
                continue
            _, (pt_lat, pt_lon) = res
            eid = story_id if idx == 0 else f"{story_id}::loc{idx}"
            if eid in seen_ev_ids:
                continue
            seen_ev_ids.add(eid)
            globe_events.append({
                "id": eid,
                "story_id": story_id,
                "linked_countries": linked_labels,
                "title": str(item.get("title") or "Reported development")[:180],
                "lat": round(pt_lat, 3),
                "lon": round(pt_lon, 3),
                "severity": sev,
                "tier_label": _TIER_LABELS.get(sev, "Watch"),
                "category": "Reported incident",
                "provider": str(item.get("publisher") or "News & field reporting")[:80],
                "observed_at": obs_iso,
                "url": sanitize_url(item.get("source_url")),
                "detail": str(item.get("summary") or "Unreviewed source report.")[:420],
                "coordinate_precision": "Subject-country anchor(s) from reporting; NOT GPS coordinates",
                "fresh": fresh_lead,
            })

    # Plot GDELT algorithmic country-pair leads across all resolved primary countries; leave unresolvable ones unlocated.
    raw_provisional = [v for v in current.get("hotspots", []) if v.get("scope") == "Algorithmic lead"]
    provisional = []
    for x in raw_provisional:
        g_countries = _extract_lead_countries(
            x.get("name"),
            x.get("summary"),
            explicit=_extract_countries_from_gdelt_label(x.get("name")),
            centers=country_centers,
        )
        if not g_countries:
            provisional.append(x)
            continue
        story_id = f"gdelt:{x.get('id') or len(seen_ev_ids)}"
        obs_day = safe_date(x.get("asof")) or asof
        linked_labels = [_plain_country_label(c.title()) for c in g_countries]
        for idx, cname in enumerate(g_countries):
            res = _resolve_center(cname, country_centers)
            if not res:
                continue
            _, (pt_lat, pt_lon) = res
            eid = story_id if idx == 0 else f"{story_id}::loc{idx}"
            if eid in seen_ev_ids:
                continue
            seen_ev_ids.add(eid)
            globe_events.append({
                "id": eid,
                "story_id": story_id,
                "linked_countries": linked_labels,
                "title": str(x.get("name") or "News coverage surge")[:180],
                "lat": round(pt_lat, 3),
                "lon": round(pt_lon, 3),
                "severity": "watch",
                "tier_label": _TIER_LABELS["watch"],
                "category": "News surge",
                "provider": "Global news coverage",
                "observed_at": f"{obs_day}T12:00:00Z",
                "url": sanitize_url(((x.get("sample_article_urls") or [None])[0])),
                "detail": str(x.get("summary") or "Unreviewed news surge across multiple sources.")[:420],
                "coordinate_precision": "Subject-country anchor(s) from lead; NOT GPS coordinates",
                "fresh": True,
            })

    globe_events = _polish_globe_events(globe_events)
    globe_events = _select_90d_globe_events(globe_events, render_time)
    (site / "pre_news_synthesis.json").write_text(
        json.dumps(synthesis, ensure_ascii=False, indent=2), encoding="utf-8")
    attach_provisional_balance(
        hypothesis_views,
        records,
        registry=registry,
        watchlist=watchlist_snapshot,
        friction=friction,
        social_clusters=social_clusters,
        page_diffs=page_diff_snapshot,
        descriptive_series=dynamic_families.get("descriptive_series"),
        country_centers=country_centers,
    )
    promote_emergent_hypotheses(hypothesis_views, synthesis, generated_at=now)
    hypothesis_views["pre_news_synthesis"] = synthesis
    try:
        from dashboard.cairn_analytics import build_backtest_timeline, build_trend_series
    except ModuleNotFoundError:
        from cairn_analytics import build_backtest_timeline, build_trend_series
    hypothesis_views["historical_backtesting"] = build_backtest_timeline(
        ROOT / "data", state_dir=state_dir, dossiers=records)
    hypothesis_views["trend_series"] = build_trend_series(
        ROOT / "data", state_dir=state_dir, dossiers=records, hypothesis_views=hypothesis_views)
    (site / "hypotheses.json").write_text(
        json.dumps(hypothesis_views, ensure_ascii=False, indent=2), encoding="utf-8")
    # Only safe source monitoring context is included publicly. The private
    # forecast ledger, Sigstore subject records and outcome labels stay off
    # GitHub Pages until a separately approved audited aggregate pipeline.
    try:
        from dashboard.evaluation_readiness import write as write_evaluation
    except ModuleNotFoundError:
        from evaluation_readiness import write as write_evaluation
    evaluation = write_evaluation(site, behavioral, generated_at=now)
    # Stable IDs keep repeat collections from multiplying a report.
    reports = sorted({r["id"]: r for r in reports}.values(),
                     key=lambda v: (v["date"], v["id"]))[-MAX_POINTS:]
    # Data source may nominate country-pair anomalies without location
    # coordinates; only entries without resolvable subject countries stay unplotted.
    dates = sorted({r["date"] for r in reports} | {asof})
    payload = {
        "version": 1, "generated_at": now, "asof": asof,
        "layer_feed": {"url": os.environ.get("AIBA_LAYER_FEED_URL", "layers.json"),
                       "live_url": "https://raw.githubusercontent.com/graupmannj-dev/I-Ws-Dashboard/aiba-feed-data/observations/latest/live_layers.json"},
        "title": "CAIRN — Alternative Indicator Early Warning",
        "hotspots": hotspots, "globe_events": globe_events, "reports": reports, "report_dates": dates,
        "pre_news_synthesis": {
            "summary": synthesis["summary"],
            "emergent_hypotheses": synthesis["emergent_hypotheses"][:30],
            "pre_news_divergences": synthesis["pre_news_divergences"][:12],
            "narrative_checks": [
                {k: v for k, v in n.items() if k not in ("supporting_items", "contradicting_items", "context_items")}
                for n in synthesis["narrative_checks"][:8]
            ],
        },
        "friction_briefs": friction,
        "behavioral_discovery": behavioral,
        "intake_queue": queue,
        "intake_queue_new_count": new_queue_count,
        "visibility_funnel": visibility_funnel,
        "dynamic_bins": dynamic_families,
        "metric_baselines": {"url": "metric_baselines.json",
                             "status": metrics.get("status"),
                             "series_total": len(metrics.get("series", [])),
                             "readiness_count": metrics.get("series_ready_for_descriptive_deviation", 0),
                             "automatic_security_warnings": 0},
        "source_coverage": {"url": "coverage.html",
                           "source_modes_total": source_coverage["source_modes_total"],
                           "recently_checked_modes": source_coverage["currently_checked_modes"]},
        "source_dependency_audit": {"url": "source_dependency_audit.json",
                                    "comparison_available": dependency["comparison_available"],
                                    "potential_common_physical_events": len(dependency["candidate_common_event_pairs"]),
                                    "reviewed_independent_confirmations": 0},
        "hypothesis_views": {"url": "hypotheses.html",
                             "hypothesis_count": hypothesis_views["hypothesis_count"],
                             "reviewed_hypotheses": hypothesis_views["reviewed_hypotheses"]},
        "warning_evaluation": evaluation,
        "behavior_live_url": "https://raw.githubusercontent.com/graupmannj-dev/I-Ws-Dashboard/aiba-feed-data/observations/latest/behavioral_fusion.json",
        "friction_live_url": "https://raw.githubusercontent.com/graupmannj-dev/I-Ws-Dashboard/aiba-feed-data/observations/latest/friction_briefs.json",
        "algorithmic_unlocated_count": len(provisional),
        "discovery_leads": [{
            "id": x.get("id"), "title": x.get("name"),
            "summary": x.get("summary"), "date": safe_date(x.get("asof")),
            "classification": "Unverified media-coded anomaly",
        } for x in provisional[:25]],
        "unlocated_analyst_leads": unlocated_analyst[-25:],
        "algorithmic_caveat": "Media-coded actor-pair anomalies without incident coordinates are not plotted.",
        "collection_summary": current.get("collection_summary", "No GDELT collection status available"),
        "status": {
            "gdelt": collected.get("gdelt", {}),
            "wikipedia": (collected.get("wikipedia") or {}).get("status"),
            "decision_asof": decision.get("generated_at"),
            "decision_changed_cases": decision.get("new_change_count", 0),
            "operational_feeds": read(site / "ops" / "status.json", {}).get("sources", {}),
            "operational_history": feed_stats,
            "analyst_intake": {key: value for key, value in analyst.items() if key != "records"},
            "friction_generated_at": friction.get("generated_at"),
            "friction_shadow_mode": True,
            "curated_source_age": "Original dated dossiers; not reverified by this publication"
        },
        "geographic_notice": ("All colored markers are approximate theater anchors, not GPS incident locations. "
                              "Grey reporting points share those theater locations because sources provide no precise coordinates. "
                              "Combatant-command reference overlays are schematic geographic orientation, NOT official AOR boundaries."),
        "time_notice": ("Timeline filters the publication dates of available source observations. "
                        "Current hotspot severity labels are NOT reconstructed historical states."),
        "pulses_notice": ("Pulses distinguish fresh source-specific fusion evidence and recently ingested "
                          "unreviewed OSINT leads; neither automatically changes standing severity "
                          "or establishes independently verified military escalation.")
    }
    (site / "atlas.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    try:
        from dashboard.weekly_rollup import write_rollup_outputs
    except ModuleNotFoundError:
        from weekly_rollup import write_rollup_outputs
    prior_scores = {}
    if state_dir:
        prior_file = Path(state_dir) / "notifications" / "last_hypothesis_scores.json"
        if prior_file.exists():
            try:
                loaded_prior = json.loads(prior_file.read_text(encoding="utf-8"))
                prior_scores = {
                    k: float(v) for k, v in (loaded_prior.get("scores") or {}).items()
                    if isinstance(v, (int, float))
                }
            except (json.JSONDecodeError, OSError):
                prior_scores = {}
    write_rollup_outputs(site, payload, hypothesis_views, prior_scores=prior_scores)
    integrations_src = ROOT / "data" / "site_integrations.json"
    embedded_analytics_json = "{}"
    if integrations_src.exists():
        shutil.copyfile(integrations_src, site / "site_integrations.json")
        try:
            loaded_integ = json.loads(integrations_src.read_text(encoding="utf-8"))
            if isinstance(loaded_integ.get("analytics"), dict):
                embedded_analytics_json = json.dumps(loaded_integ["analytics"], ensure_ascii=False)
        except (json.JSONDecodeError, OSError):
            embedded_analytics_json = "{}"
    asset_dir = site / "dashboard"
    asset_dir.mkdir(exist_ok=True)
    for name in ("atlas.css", "cairn-nav.css", "cairn-nav.js", "atlas.js", "layers.js", "countries.geojson",
                 "hypotheses.css", "hypotheses.js",
                 "families.css", "families.js",
                 "coverage.css", "coverage.js",
                 "cairn_profile.css", "cairn_telemetry.js", "cairn_profile.js"):
        if name == "cairn_telemetry.js":
            raw_js = (WEB / name).read_text(encoding="utf-8")
            (asset_dir / name).write_text(
                f"window.CAIRN_ANALYTICS_CFG={embedded_analytics_json};\n" + raw_js,
                encoding="utf-8",
            )
        else:
            shutil.copyfile(WEB / name, asset_dir / name)
    if not (site / "layers.json").exists():
        try:
            from dashboard.collect_layers import empty
        except ModuleNotFoundError:
            from collect_layers import empty
        (site / "layers.json").write_text(json.dumps(empty()), encoding="utf-8")
    # Preserve original fully featured watchboard as a linked legacy view.
    prior = site / "index.html"
    if prior.exists():
        (site / "classic.html").write_bytes(prior.read_bytes())
    shutil.copyfile(WEB / "atlas.html", prior)
    shutil.copyfile(WEB / "sources.html", site / "sources.html")
    shutil.copyfile(WEB / "hypotheses.html", site / "hypotheses.html")
    shutil.copyfile(WEB / "coverage.html", site / "coverage.html")
    shutil.copyfile(WEB / "families.html", site / "families.html")
    shutil.copyfile(WEB / "rollup.html", site / "rollup.html")
    shutil.copyfile(WEB / "source_status.js", asset_dir / "source_status.js")
    return payload

try:
    from .world_gazetteer import COUNTRY_ALIASES_FULL, ISO2_TO_COUNTRY_FULL
except ImportError:
    from world_gazetteer import COUNTRY_ALIASES_FULL, ISO2_TO_COUNTRY_FULL

_ISO_COUNTRY_ALIASES = {
    **ISO2_TO_COUNTRY_FULL,
    "TZ": "united republic of tanzania",
}
_COUNTRY_NAME_ALIASES = {
    **COUNTRY_ALIASES_FULL,
    "tanzania": "united republic of tanzania",
    "republic of congo": "republic of the congo",
    "dr congo": "democratic republic of the congo",
    "turkiye": "turkey",
    "czechia": "czech republic",
}
_STATION_COORDS = {
    "9414290": (37.806, -122.465), "8724580": (24.551, -81.808), "8638610": (36.947, -76.330),
    "br-ons:N": (-3.1, -60.0), "br-ons:NE": (-8.0, -39.0),
    "br-ons:S": (-27.5, -51.0), "br-ons:SECO": (-21.0, -46.0),
    "sg-mpa": (1.29, 103.85),
}
_TIER_LABELS = {
    "critical": "Critical", "active": "Active", "high": "Escalation",
    "watch": "Watch", "low": "Other signals",
}


def _polish_globe_event_title(title, provider=""):
    """Convert raw feed titles into country-first, plain-English event headlines without acronyms."""
    raw = re.sub(r"\s+", " ", str(title or "")).strip()
    prov = str(provider or "").strip().lower()
    if not raw:
        return "Regional activity update"

    m = re.match(r"^Singapore MPA\s+\d{4}-\d{2}\s+(.+?)(?:\s*\(>?\d+\s*GT\))?$", raw, re.I)
    if m:
        metric = m.group(1).strip().lower()
        return f"Singapore: Unusual {metric}"

    m = re.match(r"^BMKG\s+earthquake\s+M\s*([\d.]+)", raw, re.I)
    if m:
        return f"Indonesia: Magnitude {m.group(1)} earthquake"

    m = re.match(r"^M\s*([\d.]+)\s*[-–]\s*(.+)$", raw, re.I)
    if m:
        mag, place = m.group(1), m.group(2).strip()
        if "," in place:
            sub, tail = [p.strip() for p in place.rsplit(",", 1)]
            area = f"{_plain_country_label(tail)} ({sub})" if sub else _plain_country_label(tail)
        else:
            area = re.sub(r"\s+region$", "", place, flags=re.I).strip() or "Offshore"
        return f"{area}: Magnitude {mag} earthquake"

    m = re.match(r"^GDACS\s+\w+\s+\w+:\s*(?:Red|Orange|Green)?\s*([A-Za-z\s]+?)\s*(?:\(|in\b)", raw, re.I)
    if m:
        hazard = m.group(1).strip().lower()
        cm = re.search(r"\bin\s+([A-Za-z][A-Za-z\s'-]{1,40}?)(?:\s+\d{2}/\d{2}/\d{4}|,|$)", raw)
        area = _plain_country_label(cm.group(1).strip()) if cm else "Regional"
        mag_m = re.search(r"Magnitude\s+([\d.]+)M?", raw, re.I)
        if "earthquake" in hazard and mag_m:
            return f"{area}: Magnitude {mag_m.group(1)} earthquake"
        return f"{area}: {hazard.capitalize()} alert"

    m = re.match(r"^OONI\s+([A-Z]{2})\s+([A-Za-z0-9_-]+)\s+probe anomaly(?:\s+([\d.]+%))?", raw, re.I)
    if m:
        iso2, app, pct = m.group(1).upper(), m.group(2), m.group(3)
        country = _plain_country_label(_ISO2_TO_COUNTRY.get(iso2, iso2).title())
        app_lbl = "web access" if app.lower() == "web" else f"{app.title()} app"
        suffix = f" ({pct} disrupted)" if pct else ""
        return f"{country}: {app_lbl} blocking{suffix}"

    m = re.match(r"^Voidly Censorship Index:\s*(.+?)\s*\([A-Z]{2}\)", raw, re.I)
    if m:
        country = _plain_country_label(m.group(1).strip())
        return f"{country}: Internet & messaging blocking"

    m = re.match(r"^IODA detected connectivity anomaly:\s*country\s+([A-Z]{2})$", raw, re.I)
    if m:
        iso2 = m.group(1).upper()
        country = _plain_country_label(_ISO2_TO_COUNTRY.get(iso2, iso2).title())
        return f"{country}: Internet outage detected"

    m = re.match(r"^ECB FX\s+\S+\s+([+-][\d.]+%).*?\s+[—–-]\s*(.+)$", raw, re.I)
    if m:
        move, country = m.group(1), _plain_country_label(m.group(2).strip())
        return f"{country}: Unusual currency move ({move})"

    m = re.match(
        r"^(?:GPSJam\s+)?(.+?)(?:\s*\([-+]?\d+\.\d+,\s*[-+]?\d+\.\d+\))?\s*:\s*GPS interference\s*[—–-]\s*([\d.]+%)\s+of\s+(?:flights|bad aircraft).*$",
        raw,
        re.I,
    )
    if m:
        area = re.sub(r"\s+maritime corridor$", " corridor", m.group(1).strip(), flags=re.I)
        area = _plain_country_label(area) if len(area.split()) <= 4 else area
        return f"{area}: Flight GPS interference ({m.group(2)} affected)"

    m = re.match(r"^Restricted airspace\s+\S+:\s*(?:\S+\s+in\s+)?([A-Za-z0-9-]+)", raw, re.I)
    if m:
        return f"Restricted airspace flight activity ({m.group(1)})"

    m = re.match(r"^Wiki edits\s*\(([^)]+)\)", raw, re.I)
    if m:
        return f"{m.group(1).strip()}: Wikipedia attention activity"

    m = re.match(r"^(.+?)\s+observed water level\b", raw, re.I)
    if m:
        return f"{m.group(1).strip()}: Coastal water level"

    if raw.lower().startswith("taipower nationwide"):
        return "Taiwan: National electricity load"

    if prov == "niord" and "firing exercises" in raw.lower():
        first = raw.split(".", 1)[0].strip()
        second = raw.split(".", 2)[1].strip() if raw.count(".") >= 2 else ""
        area = f"{first} ({second})" if second and len(second) < 30 else first
        return f"{area}: Maritime firing exercise warning"

    if prov == "official" and ":" not in raw and len(raw.split()) <= 4 and "travel" not in raw.lower():
        return f"{_plain_country_label(raw)}: Government travel advisory"

    return raw


def _polish_globe_events(events):
    out = []
    for ev in (events or ()):
        if not isinstance(ev, dict):
            continue
        item = dict(ev)
        item["title"] = _polish_globe_event_title(item.get("title"), provider=item.get("provider"))[:180]
        if str(item.get("category") or "").strip().lower() == "multi-signal escalation":
            item["category"] = ""
        out.append(item)
    return out


def _country_centroids():
    geo = read(WEB / "countries.geojson", {})
    centers = {"singapore": (1.35, 103.82)}
    for feat in geo.get("features") or []:
        name = str((feat.get("properties") or {}).get("name") or "").strip().lower()
        geom = feat.get("geometry") or {}
        polys = (geom.get("coordinates") if geom.get("type") == "MultiPolygon"
                 else [geom.get("coordinates")] if geom.get("type") == "Polygon" else [])
        best_ring = None
        for poly in polys:
            if poly and isinstance(poly[0], list) and (best_ring is None or len(poly[0]) > len(best_ring)):
                best_ring = poly[0]
        if name and best_ring:
            lons = [pt[0] for pt in best_ring if isinstance(pt, list) and len(pt) >= 2]
            lats = [pt[1] for pt in best_ring if isinstance(pt, list) and len(pt) >= 2]
            if lons and lats:
                centers[name] = (round(sum(lats) / len(lats), 2), round(sum(lons) / len(lons), 2))
    return centers


def _merge_registry_with_history(registry, state_dir, render_time, days=90):
    """Combine current registry with trailing N-day behavioral history deltas for the globe."""
    base_records = list((registry or {}).get("records") or []) if isinstance(registry, dict) else []
    if not state_dir:
        return registry
    hist_dir = Path(state_dir) / "history" / "behavioral_registry"
    if not hist_dir.is_dir():
        return registry
    cutoff_compact = (render_time - dt.timedelta(days=days)).strftime("%Y%m%d")
    seen_ids = {str(r.get("id") or "") for r in base_records if isinstance(r, dict) and r.get("id")}
    extra = []
    for path in sorted(hist_dir.glob("*.json"), key=lambda p: p.name, reverse=True):
        if len(path.name) >= 8 and path.name[:8].isdigit() and path.name[:8] < cutoff_compact:
            continue
        payload = read(path, {})
        if not isinstance(payload, dict):
            continue
        for row in (payload.get("new_records") or payload.get("records") or []):
            if not isinstance(row, dict):
                continue
            rid = str(row.get("id") or "")
            if rid and rid in seen_ids:
                continue
            if rid:
                seen_ids.add(rid)
            extra.append(row)
    out = dict(registry) if isinstance(registry, dict) else {}
    out["records"] = base_records + extra
    return out


_merge_registry_with_30d_history = _merge_registry_with_history


def _select_90d_globe_events(events, render_time, max_per_day=28, mid_cap=38, recent_cap=75, max_total=3200):
    """Keep balanced per-day coverage over the trailing 90 UTC days without letting spikes starve history."""
    tier_rank = {"critical": 0, "active": 1, "high": 2, "watch": 3, "low": 4}
    cutoff_iso = (render_time - dt.timedelta(days=90)).date().isoformat()
    mid_iso = (render_time - dt.timedelta(days=30)).date().isoformat()
    recent_iso = (render_time - dt.timedelta(days=1)).date().isoformat()
    in_window = [
        e for e in events
        if not str(e.get("observed_at") or "")[:10]
        or str(e.get("observed_at") or "")[:10] >= cutoff_iso
    ]
    pool = in_window if in_window else list(events)
    by_day = {}
    for ev in pool:
        day = str(ev.get("observed_at") or "")[:10] or "undated"
        by_day.setdefault(day, []).append(ev)
    selected = []
    for day, bucket in by_day.items():
        bucket.sort(key=lambda e: str(e.get("observed_at") or ""), reverse=True)
        bucket.sort(key=lambda e: (
            tier_rank.get(e.get("severity"), 4),
            0 if str(e.get("id") or "").startswith("emergent:") else 1,
            0 if e.get("fresh") else 1,
        ))
        cap = (
            recent_cap if (day != "undated" and day >= recent_iso)
            else mid_cap if (day != "undated" and day >= mid_iso)
            else max_per_day
        )
        head = bucket[:cap]
        selected.extend(head)
        head_stories = {str(e.get("story_id") or "") for e in head if e.get("story_id")}
        if head_stories:
            head_ids = {str(e.get("id") or "") for e in head}
            for extra in bucket[cap:]:
                if str(extra.get("story_id") or "") in head_stories and str(extra.get("id") or "") not in head_ids:
                    selected.append(extra)
                    head_ids.add(str(extra.get("id") or ""))
    selected.sort(key=lambda e: str(e.get("observed_at") or ""), reverse=True)
    selected.sort(key=lambda e: (
        tier_rank.get(e.get("severity"), 4),
        0 if str(e.get("id") or "").startswith("emergent:") else 1,
        0 if e.get("fresh") else 1,
    ))
    final = selected[:max_total]
    final_ids = {str(e.get("id") or "") for e in final}
    final_stories = {str(e.get("story_id") or "") for e in final if e.get("story_id")}
    if final_stories:
        for extra in selected[max_total:]:
            if str(extra.get("story_id") or "") in final_stories and str(extra.get("id") or "") not in final_ids:
                final.append(extra)
                final_ids.add(str(extra.get("id") or ""))
    return final


def _build_globe_events(*, registry, descriptive_series, friction, country_centers, render_time):
    events = []
    seen = set()
    tier_rank = {"critical": 0, "active": 1, "high": 2, "watch": 3, "low": 4}

    def resolve_country(text):
        key = str(text or "").strip().lower()
        key = _COUNTRY_NAME_ALIASES.get(key, key)
        return country_centers.get(key)

    for s in (descriptive_series or {}).get("series") or []:
        dm = s.get("descriptive_metric") or {}
        score = dm.get("robust_deviation_score")
        sid = dm.get("series") or ""
        coords = _STATION_COORDS.get(sid) or (_STATION_COORDS["sg-mpa"] if sid.startswith("sg-mpa:") else None)
        if not coords:
            continue
        az = abs(score) if isinstance(score, (int, float)) else 0.0
        sev = "active" if az >= 5.0 else "high" if az >= 3.0 else "watch" if az >= 2.0 else "low"
        events.append({
            "id": s.get("id") or f"series:{sid}",
            "title": s.get("title") or sid,
            "lat": coords[0], "lon": coords[1],
            "severity": sev, "tier_label": _TIER_LABELS[sev],
            "category": "Matched-cohort sensor",
            "provider": (s.get("providers") or ["Official telemetry"])[0],
            "observed_at": s.get("last_observed_at"),
            "url": sanitize_url(((s.get("sources") or [{}])[0]).get("source_url")),
            "detail": f"Descriptive cohort deviation: {score:+.2f} robust units ({dm.get('current_measured_value')} {dm.get('unit') or ''}).",
            "coordinate_precision": "Source-declared regional/port centroid; NOT incident GPS",
            "fresh": sev in ("active", "high", "watch"),
        })

    official_date_counts = {}
    for row in (registry or {}).get("records") or []:
        if isinstance(row, dict) and row.get("collection_mode") == "official":
            obs_str = str(row.get("first_observed_at") or row.get("observed_at") or "")
            if len(obs_str) >= 10:
                dkey = obs_str[:10]
                official_date_counts[dkey] = official_date_counts.get(dkey, 0) + 1
    bulk_official_dates = {d for d, cnt in official_date_counts.items() if cnt >= 25}

    by_country_streams = {}
    for row in (registry or {}).get("records") or []:
        if not isinstance(row, dict):
            continue
        mode = row.get("collection_mode")
        geo = row.get("geography") if isinstance(row.get("geography"), dict) else {}
        lat, lon = geo.get("latitude"), geo.get("longitude")
        precision = "Source-supplied sensor coordinates"
        country_match = None
        if not (isinstance(lat, (int, float)) and isinstance(lon, (int, float))):
            gkey = str(geo.get("key") or "")
            if gkey.startswith("country:"):
                iso2 = gkey.split(":", 1)[1].upper().strip()
                cname = _ISO_COUNTRY_ALIASES.get(iso2)
                coords = resolve_country(cname) if cname else None
                if coords:
                    lat, lon = coords
                    country_match = cname
                    precision = "Source-declared country centroid; NOT incident GPS"
            elif mode == "official":
                title = str(row.get("title") or "")
                cname = title.split(" - ", 1)[0].split(" travel advice", 1)[0].split(" · ", 1)[0].strip()
                coords = resolve_country(cname)
                if coords:
                    lat, lon = coords
                    country_match = cname.lower()
                    precision = "Source-declared country centroid; NOT incident GPS"
            elif mode == "coops":
                st = (row.get("source_measurement") or {}).get("station")
                if st in _STATION_COORDS:
                    lat, lon = _STATION_COORDS[st]
                    precision = "Official NOAA tide-gauge station"
        if not (isinstance(lat, (int, float)) and isinstance(lon, (int, float))):
            continue
        title = str(row.get("title") or "")
        low_title = title.lower()
        sev = "low"
        if mode == "official":
            if "level 4" in low_title or "do not travel" in low_title or "ordered departure" in low_title:
                sev = "high"
            elif "level 3" in low_title or "reconsider travel" in low_title:
                sev = "watch"
        elif mode == "ioda":
            sev = "watch"
        elif mode == "ooni":
            meas = row.get("source_measurement") or {}
            ratio = meas.get("value")
            cnt = meas.get("measurement_count") or 0
            sev = "high" if isinstance(ratio, (int, float)) and ratio >= 0.70 and cnt >= 50 else "watch"
        elif mode == "gpsjam":
            meas = row.get("source_measurement") or {}
            pct = meas.get("value")
            bad = meas.get("bad_aircraft") or 0
            sev = (
                "high" if isinstance(pct, (int, float)) and pct >= 8.0 and bad >= 250 else
                "watch" if isinstance(pct, (int, float)) and pct >= 3.5 and bad >= 50 else
                "low"
            )
        elif mode == "fx_stress":
            meas = row.get("source_measurement") or {}
            pct = abs(meas.get("value") or 0)
            rz = abs(meas.get("robust_z") or 0)
            sev = "high" if pct >= 3.5 or rz >= 5.0 else "watch" if pct >= 2.0 or rz >= 2.5 else "low"
        elif mode == "gdacs":
            alert = str((row.get("source_measurement") or {}).get("alert_level") or "Green")
            sev = "active" if alert == "Red" else "high" if alert == "Orange" else "low"
        elif mode == "wiki_chokepoint_revs":
            edits_24h = (row.get("source_measurement") or {}).get("edits_24h") or 0
            sev = "high" if edits_24h >= 6 else "watch" if edits_24h >= 3 else "low"
        elif mode in ("usgs", "bmkg_quake"):
            mag = (row.get("source_measurement") or {}).get("value")
            if isinstance(mag, (int, float)):
                sev = "critical" if mag >= 7.0 else "active" if mag >= 6.5 else "watch" if mag >= 6.0 else "low"
        elif mode == "voidly_censorship":
            score = (row.get("source_measurement") or {}).get("value")
            if isinstance(score, (int, float)):
                sev = "high" if score >= 60 else "watch" if score >= 40 else "low"
        elif mode == "phantom_airspace":
            sev = "watch"
        obs = row.get("first_observed_at") or row.get("observed_at")
        obs_date = str(obs or "")[:10]
        corridor_id = (row.get("source_measurement") or {}).get("corridor_id") if mode == "gpsjam" else None
        rid = (
            f"gpsjam:corridor:{corridor_id}:{obs_date}" if corridor_id and obs_date
            else f"gpsjam:corridor:{corridor_id}" if corridor_id
            else str(row.get("id") or f"{mode}:{title[:40]}")
        )
        if rid in seen:
            continue
        seen.add(rid)
        is_bulk_baseline_official = (mode == "official" and obs_date in bulk_official_dates)
        fresh = False
        try:
            if obs:
                t = dt.datetime.fromisoformat(str(obs).replace("Z", "+00:00"))
                if t.tzinfo is None:
                    t = t.replace(tzinfo=dt.timezone.utc)
                fresh = dt.timedelta(0) <= (render_time - t) <= dt.timedelta(hours=36)
        except ValueError:
            pass
        if is_bulk_baseline_official and not fresh:
            sev = "low"
        if country_match and sev in ("high", "watch"):
            bucket = by_country_streams.setdefault(
                country_match,
                {"lat": lat, "lon": lon, "official": None, "other": None, "observed_at": obs},
            )
            if mode == "official" and bucket["official"] is None:
                bucket["official"] = row
            elif mode in ("ioda", "ooni", "voidly_censorship", "phantom_airspace", "gpsjam", "fx_stress", "wiki_chokepoint_revs", "live_maritime", "live_airspace", "commercial") and bucket["other"] is None:
                bucket["other"] = row
        detail_text = (
            "Standing baseline travel advisory captured during initial catalog ingest; not a new day-of escalation."
            if is_bulk_baseline_official and not fresh
            else str(row.get("claim_level") or row.get("source_scope") or "Unreviewed source observation").replace("_", " ")
        )
        events.append({
            "id": rid, "title": title[:180],
            "lat": round(float(lat), 3), "lon": round(float(lon), 3),
            "severity": sev, "tier_label": _TIER_LABELS[sev],
            "category": str(row.get("source_family") or mode or "signal").replace("_", " "),
            "provider": str(row.get("provider") or mode or "source"),
            "observed_at": obs,
            "url": sanitize_url(row.get("source_url")),
            "detail": detail_text,
            "coordinate_precision": precision,
            "fresh": fresh,
        })
    for cname, conv in by_country_streams.items():
        if conv["official"] and conv["other"]:
            off_row, oth_row = conv["official"], conv["other"]
            cid = f"convergence:{cname}"
            if cid not in seen:
                seen.add(cid)
                events.append({
                    "id": cid,
                    "title": _infer_plain_event_topic(cname.title(), sup_items=[off_row, oth_row]),
                    "lat": round(float(conv["lat"]), 3), "lon": round(float(conv["lon"]), 3),
                    "severity": "active", "tier_label": _TIER_LABELS["active"],
                    "category": "",
                    "provider": _plain_signal_list(extra_modes=[
                        off_row.get("collection_mode"), off_row.get("provider"),
                        oth_row.get("collection_mode"), oth_row.get("provider"),
                    ]),
                    "observed_at": conv["observed_at"],
                    "url": sanitize_url(oth_row.get("source_url") or off_row.get("source_url")),
                    "detail": f"Independent official advisory ({off_row.get('title')}) co-occurs with {oth_row.get('collection_mode')} signal ({oth_row.get('title')}).",
                    "coordinate_precision": "Source-declared country centroid; NOT incident GPS",
                    "fresh": True,
                })
    return _select_90d_globe_events(events, render_time)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--site", type=Path, required=True)
    parser.add_argument("--state", type=Path,
                        help="Validated durable observations (aiba-feed-data/observations)")
    args = parser.parse_args()
    data = generate(args.site, state_dir=args.state)
    print(f"Atlas: {len(data['hotspots'])} watchspots, {len(data['reports'])} dated sourced observations; "
          f"{data['algorithmic_unlocated_count']} unplotted GDELT location-unknown leads.")

if __name__ == "__main__":
    main()
