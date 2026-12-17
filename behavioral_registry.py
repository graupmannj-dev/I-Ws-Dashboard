#!/usr/bin/env python3
"""Worldwide-capable source-separated behavioral observation registry.

Normalizes *existing* source records without imposing AIBA's curated-case list.
No inference of hostile intent, country attribution from prose, or verified
preparatory behavior. Unknown availability is not a measured zero.
This is an observation ledger, not an operational alert/forecast engine.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import re
from urllib.parse import urlsplit

from ops_pipeline import load_json, parse_time, write_json
from behavioral_restrictions import SOURCES as RESTRICTION_SOURCES, adapt_layer
from behavioral_event_resolution import reported_site
from cairn_national_sensors import MODES as NATIONAL_MODES, SCOPE as NATIONAL_SCOPE
from cairn_singapore_port import SCOPE as SG_MPA_SCOPE
from cairn_brazil_power import SCOPE as ONS_SCOPE
from cairn_grid_and_bgp import SCOPE as GRID_NET_SCOPE
from cairn_prenews_indicators import PRENEWS_MODES, PRENEWS_SCOPE

UTC = dt.timezone.utc
SCHEMA = "aiba.behavioral-observations.v1"
MODES = ("ioda", "nga", "amsa", "official", "commercial", "watchlist", "live_airspace", "live_maritime",
         "usgs", "eonet", "nws", "usace", "coops", "swpc", "ripe",
         "uk_tenders", "wiki_edits", "cbp_wait", "sg_mpa", "ons_br", "tw_power", "ris_bgp")+PRENEWS_MODES+NATIONAL_MODES
ALLOWED_STATES = {"collected", "partial"}
FRESH_HOURS = {"ioda": 6, "nga": 6, "amsa": 6,
               "official": 12, "commercial": 48, "watchlist": 12,
               "live_airspace": 2, "live_maritime": 2,
               "usgs": 8, "eonet": 8, "nws": 8, "usace": 12, "coops": 8,
               "swpc": 8, "ripe": 8, "uk_tenders": 8, "wiki_edits": 8, "cbp_wait": 8, "sg_mpa": 8, "ons_br": 8, "tw_power": 8, "ris_bgp": 8,
               "ooni": 12, "gpsjam": 36, "fx_stress": 36, "gdacs": 12, "wiki_chokepoint_revs": 12,
               "voidly_censorship": 12, "phantom_airspace": 6,
               **{mode:8 for mode in NATIONAL_MODES}}
FAMILIES = {"ioda": "internet_reachability", "nga": "maritime_restriction",
            "amsa": "maritime_restriction", "official": "protective_notice",
            "commercial": "commercial_media", "watchlist": "market_expectation",
            "live_airspace": "airspace_restriction", "live_maritime": "maritime_restriction",
            "usgs": "environmental_context", "eonet": "environmental_context",
            "nws": "environmental_context", "usace": "waterway_restriction",
            "coops": "port_conditions", "swpc":"environmental_context",
            "ripe":"internet_reachability", "uk_tenders":"public_procurement",
            "wiki_edits":"public_attention","cbp_wait":"border_transport_delay",
            "sg_mpa":"port_throughput", "ons_br":"grid_load",
            "tw_power":"grid_load","ris_bgp":"internet_routing",
            "ooni":"information_controls","gpsjam":"gnss_interference","fx_stress":"currency_stress",
            "gdacs":"environmental_context","wiki_chokepoint_revs":"public_attention",
            "voidly_censorship":"information_controls","phantom_airspace":"airspace_restriction",
            **{mode:"environmental_context" for mode in NATIONAL_MODES}}
EVIDENCE = {"ioda": "network_measurement", "nga": "official_notice",
            "amsa": "official_notice", "official": "official_notice",
            "commercial": "media_mention", "watchlist": "market_quote",
            "live_airspace": "official_notice", "live_maritime": "official_notice",
            "usgs": "measured_natural_event", "eonet": "hazard_catalog",
            "nws": "official_weather_alert", "usace": "official_navigation_notice",
            "coops": "station_measurement", "swpc":"issued_space_weather_alert",
            "ripe":"aggregated_public_network_measurement",
            "uk_tenders":"official_public_tender_release",
            "wiki_edits":"public_edit_activity_aggregate",
            "cbp_wait":"government_border_wait_estimate",
            "sg_mpa":"official_monthly_vessel_arrival_counts",
            "ons_br":"national_grid_verified_load_measurement",
            "tw_power":"national_grid_reported_power_snapshot",
            "ris_bgp":"routing_update_activity_aggregate",
            "ooni":"network_censorship_measurement",
            "gpsjam":"gnss_interference_measurement",
            "fx_stress":"official_fx_reference_move",
            "gdacs":"hazard_catalog",
            "wiki_chokepoint_revs":"public_edit_activity_aggregate",
            "voidly_censorship":"censorship_index_ooni_derived",
            "phantom_airspace":"restricted_airspace_crossing_telemetry",
            **{mode:("national_seismic_measurement" if mode=="bmkg_quake" else
                     "national_issued_weather_bulletin") for mode in NATIONAL_MODES}}
# No source is yet verified as a military preparations sensor.
DIRECT_BEHAVIOR = {"ioda": True, "nga": False, "amsa": False,
                   "official": False, "commercial": False, "watchlist": False,
                   "live_airspace": False, "live_maritime": False,
                   "usgs": True, "eonet": False, "nws": False,
                   "usace": False, "coops": True,
                   "swpc": False, "ripe": True, "uk_tenders": False, "wiki_edits": False, "cbp_wait": False, "sg_mpa": True, "ons_br": True,
                   "tw_power": True, "ris_bgp": True,
                   "ooni": True, "gpsjam": True, "fx_stress": True,
                   "gdacs": False, "wiki_chokepoint_revs": False,
                   "voidly_censorship": True, "phantom_airspace": True,
                   **{mode:mode=="bmkg_quake" for mode in NATIONAL_MODES}}
MAX_PER_MODE = 500
# 45-day rolling identity index across 30+ active modes (~600-850 new IDs/day).
MAX_INDEX = 75000
MAX_SNAPSHOT = 2500


def when(value):
    parsed = parse_time(value)
    return parsed.astimezone(UTC) if parsed else None


def iso(value):
    return value.astimezone(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def fingerprint(*components):
    return hashlib.sha256("\x1f".join(str(x) for x in components).encode()).hexdigest()[:28]


def safe_url(value):
    if not isinstance(value, str) or len(value)>2000:
        return None
    v = urlsplit(value)
    if v.scheme != "https" or not v.hostname or v.username or v.password:
        return None
    return value


def mode_status(state, mode, now):
    """Source-by-source freshness, including later failures after a stale latest."""
    state=Path(state)
    if mode in RESTRICTION_SOURCES:
        source=RESTRICTION_SOURCES[mode][0]
        snapshot=load_json(state/"latest"/"live_layers.json",{}) or {}
        layer=snapshot.get("layers",{}).get(source,{})
        snap_at=when(layer.get("checked_at"))
        health=(load_json(state/"health"/"live_layers.json",{}) or {}).get(source,{})
        available=layer.get("status") in ("snapshot","partial")
        healthy=health.get("status") in ("snapshot","partial")
        truncated=health.get("status")=="partial" or bool(health.get("skipped"))
        scope=("FAA temporary flight restrictions: United States only" if mode=="live_airspace"
               else "Danish Maritime Authority Niord notices: regional Baltic/North Sea")
        status=("current_partial" if available and healthy and truncated else
                "current" if available and healthy else "stale_or_unavailable")
        age=(now-snap_at).total_seconds()/3600 if snap_at else None
        current=bool(available and healthy and age is not None and 0<=age<=FRESH_HOURS[mode])
        return {"mode":mode,"status":status if current else "stale_or_unavailable",
                "provider_status":health.get("status","never_checked"),
                "checked_at":health.get("checked_at"),
                "snapshot_at":iso(snap_at) if snap_at else None,
                "age_hours":round(age,2) if age is not None else None,
                "truncated_or_partial":truncated,
                "source_scope":scope,
                "missingness":"not_measured_not_zero" if not current else
                    "partial_sampling_not_worldwide_exhaustive" if truncated else
                    "provider_bounded_not_exhaustive",
                "_current":current, "_snapshot":snapshot}
    if mode in ("ioda", "nga", "amsa"):
        snapshot=load_json(state/"latest"/"friction.json",{}) or {}
        snap_at=when(snapshot.get("collected_at"))
        health=load_json(state/"health"/f"friction_{mode}.json",{}) or {}
        available=mode in snapshot.get("health",{}) and mode in (
            r.get("provider") for r in snapshot.get("records",[]) if isinstance(r,dict)
        )
        # The provider may successfully return zero events. Its presence in
        # snapshot.health, not a nonzero record count, defines success.
        available=mode in snapshot.get("health",{})
    else:
        snapshot=load_json(state/"latest"/f"{mode}.json",{}) or {}
        snap_at=when(snapshot.get("observed_at"))
        health=load_json(state/"health"/f"{mode}.json",{}) or {}
        available=bool(snapshot)
    health_at=when(health.get("checked_at"))
    age=(now-snap_at).total_seconds()/3600 if snap_at else None
    healthy=health.get("status") in ALLOWED_STATES
    if health_at and snap_at and health_at>snap_at and not healthy:
        available=False
    current=(bool(available) and healthy and age is not None
             and 0<=age<=FRESH_HOURS[mode])
    truncated=bool(health.get("truncated")) or health.get("status")=="partial"
    return {"mode":mode,"status":"current_partial" if current and truncated else
            "current" if current else "stale_or_unavailable",
            "provider_status":health.get("status","never_checked"),
            "checked_at":health.get("checked_at"),
            "snapshot_at":iso(snap_at) if snap_at else None,
            "age_hours":round(age,2) if age is not None else None,
            "truncated_or_partial":truncated,
            "source_scope":("IODA country events (first 100 of first page, 4-hour query)" if mode=="ioda"
                            else "NGA active broadcast warnings; provider availability varies" if mode=="nga"
                            else "AMSA NAVAREA X only" if mode=="amsa"
                            else "US State and UK FCDO travel-advice feeds" if mode=="official"
                            else "selected maritime/air-cargo/war-risk press and syndication" if mode=="commercial"
                            else "USGS M4.5+ earthquake feed (one-day global sample)" if mode=="usgs"
                            else "NASA EONET open events, seven-day bounded global sample" if mode=="eonet"
                            else "NWS marine weather alerts (bounded United States sample)" if mode=="nws"
                            else "USACE inland navigation notices beginning in last 14 days" if mode=="usace"
                            else "NOAA CO-OPS three monitored U.S. station levels" if mode=="coops"
                            else "UK Find a Tender official two-day bounded release sample" if mode=="uk_tenders"
                            else "Wikipedia global 14-edition main-namespace edit sample (language not location)" if mode=="wiki_edits"
                            else "CBP public northern/southern border commercial waits (port-local clocks; not volume)" if mode=="cbp_wait"
                            else SG_MPA_SCOPE if mode=="sg_mpa"
                            else ONS_SCOPE if mode=="ons_br"
                            else GRID_NET_SCOPE[mode] if mode in GRID_NET_SCOPE
                            else PRENEWS_SCOPE[mode] if mode in PRENEWS_SCOPE
                            else NATIONAL_SCOPE[mode] if mode in NATIONAL_MODES
                            else "registered, exact-ID forecast contracts only"),
            "missingness":"not_measured_not_zero" if not current else
                          "partial_sampling_not_worldwide_exhaustive" if truncated else
                          "provider_bounded_not_exhaustive",
            "_current":current, "_snapshot":snapshot}


def location(row, mode):
    """Only source-declared geography; no inferred coordinate from text."""
    if mode=="ioda":
        kind=str(row.get("entity_type") or "").lower().strip()
        code=str(row.get("entity_code") or "").upper().strip()
        if kind=="country" and re.fullmatch(r"[A-Z]{2,3}",code):
            return {"key":f"country:{code}","kind":"country_code","label":code,
                    "precision":"provider_reported_country","verified_iso":False,
                    "latitude":None,"longitude":None}
        if kind in ("region","asn","geoasn") and re.fullmatch(r"[A-Za-z0-9_.:-]{1,32}",code):
            return {"key":f"network:{kind}:{code}","kind":"network_entity","label":f"{kind} {code}",
                    "precision":"provider_network_or_region_not_incident","verified_iso":False,
                    "latitude":None,"longitude":None}
    if mode=="amsa":
        # AMSA's feed is NAVAREA X; a warning's actual hazard point is not inferred.
        return {"key":"navarea:X","kind":"maritime_region","label":"NAVAREA X",
                "precision":"regional_not_point","verified_iso":False,
                "latitude":None,"longitude":None}
    if mode=="nga":
        region=str(row.get("area") or "").strip()
        if region and len(region)<=50 and re.fullmatch(r"[\w /.-]+",region):
            return {"key":f"maritime-area:{region.casefold()}","kind":"maritime_region",
                    "label":region,"precision":"source_text_region_not_point",
                    "verified_iso":False,"latitude":None,"longitude":None}
    return {"key":None,"kind":"unlocated","label":None,
            "precision":"no_source_verified_geography",
            "verified_iso":False,"latitude":None,"longitude":None}


def normalize(mode, row, now):
    if not isinstance(row,dict):
        return None, "invalid_record_shape"
    provider=str(row.get("provider") or mode).strip().lower()
    if mode in ("ioda","nga","amsa") and provider!=mode:
        return None,"friction_provider_mismatch"
    if mode in RESTRICTION_SOURCES and provider!=RESTRICTION_SOURCES[mode][1]:
        return None,"restriction_provider_mismatch"
    rid=str(row.get("id") or "").strip()
    url=safe_url(row.get("source_url"))
    if not rid or not url or len(rid)>200:
        return None,"missing_source_id_or_https_url"
    collected=when(row.get("collected_at") or row.get("observed_at"))
    if not collected or collected>now+dt.timedelta(minutes=5):
        return None,"missing_or_future_collection_clock"
    published=when(row.get("source_published_at") or row.get("published_at"))
    occurred=when(row.get("event_at"))
    first_feed=when(row.get("first_seen_at"))
    if any(t and t>collected+dt.timedelta(minutes=5) for t in (published,occurred,first_feed)):
        return None,"source_clock_after_observation"
    group=(row.get("geography") if mode in ("usgs","eonet","nws","usace","coops","swpc","ripe","uk_tenders","wiki_edits","cbp_wait","sg_mpa","ons_br","tw_power","ris_bgp")+PRENEWS_MODES+NATIONAL_MODES else
           row["geography"] if mode in RESTRICTION_SOURCES else location(row,mode))
    if not isinstance(group,dict):
        group=location(row,mode)
    family=FAMILIES[mode]
    root=str(row.get("root") or "").strip() if mode in ("ioda","nga","amsa","usgs","eonet","nws","usace","coops","swpc","ripe") or mode in RESTRICTION_SOURCES else ""
    # Do not promote syndication to independently confirmed commercial action.
    if not root:
        root=f"{mode}:{rid}"
    result={
        "id":"beh:"+fingerprint(mode,rid),
        "collection_mode":mode,
        "raw_source_id":rid,"provider":provider,"source_family":family,
        "evidence_class":EVIDENCE[mode],"direct_observed_behavior":DIRECT_BEHAVIOR[mode],
        "observed_at":iso(collected),"event_at":iso(occurred) if occurred else None,
        "source_published_at":iso(published) if published else None,
        "upstream_first_seen_at":iso(first_feed) if first_feed else None,
        "source_url":url,"information_root":root[:230],
        "title":str(row.get("title") or row.get("event") or "").strip()[:240],
        "source_kind":str(row.get("kind") or row.get("status") or "")[:90],
        "geography":group,
        "case_hint":str(row.get("case_id"))[:90] if row.get("case_id") else None,
        "claim_level":("official_scheduled_restriction_not_military_preparation"
                       if mode in RESTRICTION_SOURCES else
                       "measurement_no_attribution" if mode=="ioda" else
                       "notice_not_verified_preparation" if mode in ("amsa","nga","official") else
                       "news_mention_not_action" if mode=="commercial" else
                       "market_quote_not_war_probability" if mode=="watchlist" else
                       "issued_waterway_notice_not_verified_disruption" if mode=="usace" else
                       "aggregate_ping_no_country_or_threat_attribution" if mode=="ripe" else
                       "border_delay_estimate_not_actual_vehicle_flow" if mode=="cbp_wait" else
                       "monthly_maritime_throughput_not_current_disruption" if mode=="sg_mpa" else
                       "verified_grid_load_not_outage_or_intent" if mode=="ons_br" else
                       "national_power_snapshot_not_outage_attribution" if mode=="tw_power" else
                       "public_routing_updates_not_country_outage" if mode=="ris_bgp" else
                       "probe_reported_messaging_anomaly_not_complete_blackout" if mode=="ooni" else
                       "adsb_gnss_interference_ratio_not_military_intent" if mode=="gpsjam" else
                       "official_fx_reference_move_not_crisis_prediction" if mode=="fx_stress" else
                       "natural_hazard_control_not_conflict_indicator" if mode=="gdacs" else
                       "wikipedia_chokepoint_edit_velocity_not_event_confirmation" if mode=="wiki_chokepoint_revs" else
                       "national_hazard_context_not_hostile_attribution" if mode in NATIONAL_MODES else
                       "environmental_context_not_threat_attribution"),
        "actor_identified":False,
        "alert_eligible":False,
    }
    # Publisher location and reported event location are completely separate.
    # Never map a dateline, reporting office, bulletin issuer or physical
    # notice polygon to the site of a hostile event.
    if "reporting_origin" in row:
        origin = row["reporting_origin"]
        if not isinstance(origin, str) or len(origin)>100:
            return None,"invalid_reporting_origin"
        result["reporting_origin"]=origin
    if "reported_event_location" in row:
        event_site = reported_site(row)
        if event_site is None:
            return None,"unverified_or_invalid_reported_event_site"
        claim = row["reported_event_location"]
        result["reported_event_location"]={
            "role":"reported_event_site",
            "basis":claim["basis"],
            "lat":event_site[0],"lon":event_site[1],
            "location_quality":"source_declared_unreviewed",
        }
    if mode in ("usgs","eonet","nws","usace","coops","swpc","ripe","uk_tenders","wiki_edits","cbp_wait","sg_mpa","ons_br","tw_power","ris_bgp")+PRENEWS_MODES+NATIONAL_MODES:
        # Metadata is source-declared: no synthetic anomaly score or
        # independent corroboration is inferred from natural hazards.
        result["source_scope"]=str(row.get("source_scope") or "")[:220]
        result["source_measurement"]=row.get("source_measurement")
        result["source_dependency_class"]=(
            "environmental_hazard_reporting" if mode in ("usgs","eonet","nws","swpc")
            else "official_navigation_notice" if mode=="usace"
            else "network_aggregate_monitoring" if mode=="ripe"
            else "official_public_procurement_release" if mode=="uk_tenders"
            else "public_encyclopedia_edit_aggregate" if mode=="wiki_edits"
            else "government_border_wait_estimate" if mode=="cbp_wait"
            else "official_monthly_port_throughput_historical" if mode=="sg_mpa"
            else "verified_national_grid_load_measurement" if mode=="ons_br"
            else "public_national_power_snapshot" if mode=="tw_power"
            else "routing_collector_sampled_asn_updates" if mode=="ris_bgp"
            else "ooni_messaging_probe_censorship_measurement" if mode=="ooni"
            else "gpsjam_adsb_gnss_interference_telemetry" if mode=="gpsjam"
            else "ecb_daily_fx_reference_rate_series" if mode=="fx_stress"
            else "gdacs_global_natural_hazard_rss" if mode=="gdacs"
            else "wikipedia_chokepoint_revision_sample" if mode=="wiki_chokepoint_revs"
            else "national_seismic_reporting_may_represent_same_usgs_event" if mode=="bmkg_quake"
            else "national_issued_weather_warning_not_independent_observation" if mode in NATIONAL_MODES
            else "station_physical_measurement")
        result["warning_approved"]=False
    if mode in RESTRICTION_SOURCES:
        result["restriction_status"]=row["restriction_time_state"]
        result["scheduled_valid_from"]=row["scheduled_valid_from"]
        result["scheduled_valid_until"]=row["scheduled_valid_until"]
        result["source_updated_at"]=row["source_updated_at"]
        result["source_version"]=row["source_version"]
    return result,None


def create(state, clock=None, write=True, run_id=None):
    """Reconcile latest bounded collectors into an auditable normalized registry.

    Stable identities persist 45 days; first pass initializes the baseline.
    A failed or stale provider never contributes an observation.
    """
    now=(clock or (lambda:dt.datetime.now(UTC)))().astimezone(UTC)
    state=Path(state)
    prev=load_json(state/"latest"/"behavioral_registry.json",{}) or {}
    old_index=load_json(state/"index"/"behavioral_seen.json",{}) or {}
    if not isinstance(old_index,dict):
        raise ValueError("Behavioral identity index is not a dictionary")
    source_first=load_json(state/"index"/"behavioral_sources_seen.json",{}) or {}
    if not isinstance(source_first,dict):
        raise ValueError("Behavioral per-source first-baseline index corrupted")
    new_source_first=dict(source_first)
    index={}
    for k,v in old_index.items():
        if not isinstance(v,dict):
            raise ValueError("Behavioral source identity index corrupted")
        at=when(v.get("last_observed_at"))
        if at and dt.timedelta(0)<=now-at<=dt.timedelta(days=45):
            index[k]=v
    statuses={}
    incoming=[]
    rejects={}
    for mode in MODES:
        status=mode_status(state,mode,now)
        statuses[mode]={k:v for k,v in status.items() if not k.startswith("_")}
        if not status["_current"]:
            continue
        snap=status["_snapshot"]
        if mode in ("ioda","nga","amsa"):
            raw=[r for r in snap.get("records",[]) if isinstance(r,dict) and r.get("provider")==mode]
        elif mode in RESTRICTION_SOURCES:
            raw,source_rejected=adapt_layer(snap,mode)
            for reason,n in source_rejected.items():
                rejects[f"{mode}:{reason}"]=rejects.get(f"{mode}:{reason}",0)+n
        else:
            raw=snap.get("records",[])
        if not isinstance(raw,list):
            raise ValueError(f"{mode} source snapshot records are not a list")
        if mode not in new_source_first:
            # Adding an already-existing provider must NOT turn all
            # standing old notices into first-day warning leads.
            new_source_first[mode]=iso(now)
            statuses[mode]["first_provider_baseline"]=True
        else:
            statuses[mode]["first_provider_baseline"]=False
        if len(raw)>MAX_PER_MODE:
            statuses[mode]["truncated_or_partial"]=True
            statuses[mode]["missingness"]="partial_sampling_not_worldwide_exhaustive"
            rejects[f"{mode}:bounded"]=len(raw)-MAX_PER_MODE
        for entry in raw[:MAX_PER_MODE]:
            item,error=normalize(mode,entry,now)
            if error:
                rejects[f"{mode}:{error}"]=rejects.get(f"{mode}:{error}",0)+1
            else:
                incoming.append(item)
    if len(incoming)>MAX_SNAPSHOT:
        raise ValueError("Behavioral snapshot exceeds bounded safety cap")
    unique={}
    for item in incoming:
        if item["id"] in unique and item!=unique[item["id"]]:
            raise ValueError(f"Conflicting same-source behavioral identity: {item['id']}")
        unique[item["id"]]=item
    prior_initialized=prev.get("schema")==SCHEMA
    changes=[]
    for item in unique.values():
        old=index.get(item["id"])
        if old and old.get("information_root")!=item["information_root"]:
            raise ValueError("Information root for persistent identity changed; manual reconciliation needed")
        if old:
            first=when(old.get("first_observed_at"))
            if not first or first>now:
                raise ValueError("Corrupt first-observed timestamp")
            item["first_observed_at"]=iso(first)
            item["registry_novelty"]="existing"
        else:
            first=when(item["upstream_first_seen_at"]) or now
            item["first_observed_at"]=iso(first)
            first_provider_baseline=statuses[item["collection_mode"]]["first_provider_baseline"]
            item["registry_novelty"]=("initial_baseline" if not prior_initialized or first_provider_baseline
                                       else "newly_observed")
            if item["registry_novelty"]=="newly_observed":
                changes.append(item.copy())
        index[item["id"]]={
            "first_observed_at":item["first_observed_at"],
            "last_observed_at":iso(now),
            "information_root":item["information_root"],
            "source_family":item["source_family"]}
    if len(index)>MAX_INDEX:
        raise ValueError("Behavioral index cap exceeded; audit source churn before truncation")
    records=sorted(unique.values(),key=lambda r:(r["source_family"],r["id"]))
    # These are bounded *provider snapshots*, not global event counts.
    # Record the denominator per adapter; do not infer a missing source
    # contributed zero observations.
    snapshot_counts={}
    novelty_counts={}
    for mode in MODES:
        snapshot_counts[mode]=(
            sum(r["collection_mode"]==mode for r in records)
            if statuses[mode]["status"] in ("current","current_partial") else None)
        novelty_counts[mode]=(
            sum(r["collection_mode"]==mode for r in changes)
            if snapshot_counts[mode] is not None else None)
    result={
        "schema":SCHEMA,"generated_at":iso(now),"scope":"worldwide_capable_but_source_bounded",
        "records":records,"source_health":statuses,"invalid_records":rejects,
        "snapshot_counts_by_mode":snapshot_counts,
        "first_seen_counts_by_mode":novelty_counts,
        "record_count":len(records),"new_after_baseline_count":len(changes),
        "first_registry_baseline":not prior_initialized,
        "alert_eligible":False,
        "limitations":[
            "No evidence of preparation or military intent is inferred by normalization.",
            "Commercial trade press is a media mention, not an independently verified commercial action.",
            "NGA and AMSA are maritime notices, not confirmed kinetic events.",
            "An IODA outage is not cyberattack attribution.",
            "Unlocated observations remain unlocated, even when text names a theater.",
            "Current source availability is bounded; no global completeness claim.",
        ],
    }
    if write:
        run=re.sub(r"[^a-zA-Z0-9_-]","",str(run_id or os.environ.get("GITHUB_RUN_ID","local")))[:48]
        filename=now.strftime("%Y%m%dT%H%M%SZ")+"-"+run+".json"
        delta={
            "schema":SCHEMA,"generated_at":iso(now),
            "first_registry_baseline":not prior_initialized,
            "new_records":changes,"source_health":statuses,"invalid_records":rejects,
            "snapshot_counts_by_mode":snapshot_counts,
            "first_seen_counts_by_mode":novelty_counts,
            "full_snapshot_count":len(records),
            "operational_alerts_generated":0}
        history=state/"history"/"behavioral_registry"/filename
        if history.exists():
            raise ValueError("Append-only behavioral run identity collision; no overwrite")
        write_json(history,delta)
        write_json(state/"index"/"behavioral_seen.json",index)
        write_json(state/"index"/"behavioral_sources_seen.json",new_source_first)
        write_json(state/"latest"/"behavioral_registry.json",result)
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--state",type=Path,required=True)
    args=p.parse_args()
    result=create(args.state)
    print(json.dumps({"registry_count":result["record_count"],
                      "new_after_baseline":result["new_after_baseline_count"],
                      "source_health":result["source_health"],
                      "invalid":result["invalid_records"],
                      "alert_eligible":False},indent=2))


if __name__=="__main__":
    main()
