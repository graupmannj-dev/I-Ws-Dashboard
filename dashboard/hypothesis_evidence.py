"""CAIRN hypothesis-centered analyst evidence: explicit links, review-gated direction.

A topical or geographic association never creates directional evidence.
Evidence may be associated with several hypotheses. Signed evidence balances
are *ordinal review summaries*, never calibrated likelihoods or attack risk.
"""
from __future__ import annotations

from collections import defaultdict
import datetime as dt
import hashlib
import re
from urllib.parse import urlsplit

try:
    from .evidence_scoring import compute_weighted_balance, item_weight_and_lineage
except ImportError:
    from evidence_scoring import compute_weighted_balance, item_weight_and_lineage

SCHEMA = "cairn.hypothesis-evidence.v1"
REVIEW_SCHEMA = "cairn.hypothesis-reviews.v1"
DIRECTIONS = {"supports", "contradicts", "context"}
MAX_HYPOTHESES = 40
MAX_FAMILIES = 150
MAX_ALTERNATIVES = 3


def clean(value, cap=240):
    return value.strip()[:cap] if isinstance(value, str) else ""


def safe_url(value):
    if not isinstance(value, str) or len(value) > 1800:
        return None
    try:
        x = urlsplit(value)
        return value if x.scheme == "https" and x.hostname and not x.username and not x.password else None
    except ValueError:
        return None


def iso(value):
    if not isinstance(value, str):
        return None
    try:
        parsed = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            return None
        return parsed.astimezone(dt.timezone.utc).isoformat().replace("+00:00", "Z")
    except ValueError:
        return None


def signal_key(hypothesis_id, root):
    return "dossier:" + hashlib.sha256((hypothesis_id + "\x1f" + root).encode()).hexdigest()[:24]


def reviewed_annotations(config):
    """Validate optional reviewer annotations; reject incompatible score formats."""
    if not config:
        return {}, {}
    if not isinstance(config, dict) or config.get("schema") != REVIEW_SCHEMA:
        raise ValueError("Hypothesis-review contract must be versioned")
    results, alternatives = {}, {}
    reviews = config.get("reviews", [])
    if not isinstance(reviews, list) or len(reviews) > 1000:
        raise ValueError("Invalid hypothesis review record list")
    for row in reviews:
        if not isinstance(row, dict):
            raise ValueError("Review must be a dictionary")
        hid, key = clean(row.get("hypothesis_id"), 100), clean(row.get("evidence_key"), 100)
        direction, reason = row.get("direction"), clean(row.get("rationale"), 600)
        strength, stamp = row.get("strength"), iso(row.get("reviewed_at"))
        if not hid or not key or direction not in DIRECTIONS or not reason or not stamp:
            raise ValueError("Incomplete or invalid directional review")
        if type(strength) is not int or strength not in (1, 2, 3):
            raise ValueError("Review strength must be ordinal 1-3")
        dep = clean(row.get("dependency_group"), 120) or key
        slot = (hid, key)
        if slot in results:
            raise ValueError("Duplicate directional review")
        results[slot] = {
            "direction": direction, "strength": strength, "rationale": reason,
            "reviewed_at": stamp, "dependency_group": dep,
            "evidence_model": "analyst_ordinal_review_not_calibrated_likelihood",
        }
    extras = config.get("alternative_hypotheses", {})
    if not isinstance(extras, dict):
        raise ValueError("Alternative hypothesis definitions must be keyed by case ID")
    for hid, items in extras.items():
        if not isinstance(hid, str) or not isinstance(items, list):
            raise ValueError("Alternative hypotheses must be text lists")
        if len(items) > MAX_ALTERNATIVES:
            raise ValueError("Maximum three alternatives per hypothesis")
        alternatives[hid] = [clean(i, 300) for i in items if clean(i, 300)]
    return results, alternatives


def alternative_ach_annotations(config):
    """Independent ordinal annotations for explicit competing alternatives.

    A signed judgment about the primary claim is NOT transferable to an
    alternative; a source may be consistent with multiple hypotheses.
    """
    if not config:
        return {}
    if config.get("schema") != REVIEW_SCHEMA:
        raise ValueError("Invalid ACH review contract")
    rows = config.get("ach_reviews", [])
    if not isinstance(rows, list) or len(rows) > 2000:
        raise ValueError("Invalid ACH review list")
    results = {}
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("ACH review must be a dictionary")
        hid = clean(row.get("hypothesis_id"), 100)
        key = clean(row.get("evidence_key"), 100)
        index = row.get("alternative_index")
        direction = row.get("direction")
        strength = row.get("strength")
        reason = clean(row.get("rationale"), 600)
        stamp = iso(row.get("reviewed_at"))
        if not hid or not key or type(index) is not int or index not in (1, 2, 3):
            raise ValueError("ACH review needs valid case, evidence and competing index")
        if direction not in DIRECTIONS or type(strength) is not int or strength not in (1, 2, 3) or not reason or not stamp:
            raise ValueError("Invalid alternative ACH direction, strength, rationale or time")
        slot = (hid, key, index)
        if slot in results:
            raise ValueError("Duplicate alternative ACH review")
        results[slot] = {"direction": direction, "strength": strength,
                         "rationale": reason, "reviewed_at": stamp,
                         "dependency_group": clean(row.get("dependency_group"), 120) or key,
                         "evidence_model": "reviewed_ordinal_not_probability"}
    return results


def _health_for(family, health, generated_at=None):
    modes = sorted({clean(x.get("collection_mode"), 60)
                    for x in family.get("sources", []) if isinstance(x, dict)
                    and clean(x.get("collection_mode"), 60)})
    if family.get("origin") == "curated_dossier":
        return {"status": "historical_reference_not_live",
                "checked_at": None, "modes": [], "coverage": "manual dated case dossier"}
    if not modes:
        return {"status": "unknown", "checked_at": None, "modes": [],
                "coverage": "no provider status linked"}
    observed = [health.get(mode, {}) for mode in modes]
    observed = [x if isinstance(x, dict) else {} for x in observed]
    statuses = [x.get("status") for x in observed]
    published = iso(generated_at)
    publication_time = dt.datetime.fromisoformat(published.replace("Z", "+00:00")) if published else None
    clocks = []
    missing = future = 0
    for item in observed:
        clock = iso(item.get("checked_at"))
        if not clock:
            missing += 1
            continue
        time = dt.datetime.fromisoformat(clock.replace("Z", "+00:00"))
        if publication_time is not None and time > publication_time:
            future += 1
            continue
        clocks.append(time)
    truncated = family.get("source_list_truncated") is True
    # This is display provenance, not an evidence-direction decision.
    # Keep provider-specific freshness rules rather than invent a universal SLA.
    if not statuses or any(st not in ("current", "current_partial") for st in statuses):
        status = "stale_or_unavailable"
    elif missing or future or publication_time is None or truncated:
        status = "unknown"
    elif any(st == "current_partial" for st in statuses):
        status = "current_partial"
    else:
        status = "current"
    oldest = min(clocks).isoformat().replace("+00:00", "Z") if clocks else None
    latest = max(clocks).isoformat().replace("+00:00", "Z") if clocks else None
    return {"status": status, "checked_at": oldest, "latest_checked_at": latest,
            "missing_check_count": missing, "future_check_count": future,
            "source_list_truncated": truncated,
            "modes": modes, "coverage": "provider-specific sampling; not global completeness"}


def _dossier_families(dossier):
    hid = clean(dossier.get("id"), 100)
    grouped = defaultdict(list)
    for index, signal in enumerate((dossier.get("signals") or [])[:100]):
        if not isinstance(signal, dict):
            continue
        link = safe_url(signal.get("url"))
        if not link:
            continue
        root = clean(signal.get("root"), 140) or link
        grouped[root].append((index, signal))
    families = []
    for root, members in grouped.items():
        key = signal_key(hid, root)
        sources = []
        for _, signal in members:
            sources.append({
                "title": clean(signal.get("title"), 240),
                "source_url": safe_url(signal.get("url")),
                "provider": clean(signal.get("source"), 140),
                "observed_at": clean(signal.get("date"), 30),
                "assessment": clean(signal.get("assessment"), 160),
                "category": clean(signal.get("category"), 70),
                "details": clean(signal.get("details"), 500),
            })
        families.append({
            "evidence_key": key, "title": sources[0]["title"] or root,
            "kind": "dated_curated_source_root",
            "origin": "curated_dossier", "source_mechanism": sources[0]["category"] or "dossier reporting",
            "source_root_count": 1, "source_independence_established": False,
            "observation_verified_as_hypothesis": False,
            "sources": sources[:20], "source_count": len(sources),
        })
    return families


def _dynamic_families(hid, dynamic, registry=None):
    candidates = dynamic.get("families", []) if isinstance(dynamic, dict) else []
    try:
        from .hypothesis_auto_review import _match_case
    except ImportError:
        from hypothesis_auto_review import _match_case

    out = []
    seen_ids = set()
    seen_urls = set()

    def build_entry(ident, title, kind, origin, families_list, root_count, independence, sources, truncated):
        return {
            "evidence_key": ident, "title": clean(title, 240),
            "kind": clean(kind, 80),
            "origin": origin,
            "source_mechanism": ", ".join((families_list or [])[:4]),
            "source_root_count": root_count,
            "source_independence_established": independence is True,
            "observation_verified_as_hypothesis": False,
            "sources": sources, "source_count": len(sources),
            "source_list_truncated": bool(truncated),
        }

    # 1. Explicit case_hints links first (preserves many-to-many contract).
    for family in candidates[:800]:
        if not isinstance(family, dict) or hid not in (family.get("case_hints") or []):
            continue
        ident = clean(family.get("id"), 100)
        if not ident or ident in seen_ids:
            continue
        seen_ids.add(ident)
        sources = []
        for row in (family.get("sources") or [])[:20]:
            if not isinstance(row, dict) or not safe_url(row.get("source_url")):
                continue
            url = safe_url(row.get("source_url"))
            seen_urls.add(url.rstrip("/").lower())
            sources.append({
                "title": clean(row.get("title"), 240),
                "source_url": url,
                "provider": clean(row.get("provider"), 140),
                "observed_at": clean(row.get("first_observed_at"), 42),
                "assessment": "unreviewed_observation",
                "category": clean(row.get("source_family"), 90),
                "collection_mode": clean(row.get("collection_mode"), 60),
                "source_dependency_class": clean(row.get("source_dependency_class"), 100),
            })
        out.append(build_entry(
            ident, family.get("title"), family.get("kind"),
            "dynamic_family_case_hint_not_verified_event",
            family.get("source_families", []), family.get("information_root_count"),
            family.get("source_independence_established"), sources,
            family.get("sources_truncated") or len(family.get("sources") or []) > 20,
        ))

    # 2. Conservative deterministic matching across live non-dossier families & registry feeds.
    live_added = 0
    for family in candidates[:800]:
        if live_added >= 12:
            break
        if not isinstance(family, dict) or family.get("kind") == "analytical_topic_family":
            continue
        ident = clean(family.get("id"), 100)
        if not ident or ident in seen_ids:
            continue
        matched_rows = []
        for row in (family.get("sources") or [])[:20]:
            if not isinstance(row, dict) or not safe_url(row.get("source_url")):
                continue
            probe = {
                "title": row.get("title"),
                "case_hint": row.get("case_hint"),
                "collection_mode": row.get("collection_mode"),
                "source_family": row.get("source_family"),
                "provider": row.get("provider"),
                "source_url": row.get("source_url"),
                "geography": {"label": row.get("geography_label"), "key": row.get("geography_key")},
            }
            if _match_case(hid, probe):
                matched_rows.append(row)
        if not matched_rows:
            continue
        seen_ids.add(ident)
        sources = []
        for row in matched_rows:
            url = safe_url(row.get("source_url"))
            seen_urls.add(url.rstrip("/").lower())
            sources.append({
                "title": clean(row.get("title"), 240),
                "source_url": url,
                "provider": clean(row.get("provider"), 140),
                "observed_at": clean(row.get("first_observed_at"), 42),
                "assessment": "unreviewed_observation",
                "category": clean(row.get("source_family"), 90),
                "collection_mode": clean(row.get("collection_mode"), 60),
                "source_dependency_class": clean(row.get("source_dependency_class"), 100),
            })
        entry = build_entry(
            ident, family.get("title"), family.get("kind"),
            "dynamic_family_case_matched_not_verified_event",
            family.get("source_families", []), family.get("information_root_count"),
            family.get("source_independence_established"), sources,
            family.get("sources_truncated") or len(family.get("sources") or []) > 20,
        )
        if isinstance(family.get("descriptive_metric"), dict):
            entry["descriptive_metric"] = family["descriptive_metric"]
        out.append(entry)
        live_added += 1

    for row in (registry or {}).get("records") or []:
        if live_added >= 15:
            break
        if not isinstance(row, dict) or not safe_url(row.get("source_url")):
            continue
        url = safe_url(row.get("source_url"))
        norm_u = url.rstrip("/").lower()
        if norm_u in seen_urls or not _match_case(hid, row):
            continue
        ident = clean(row.get("id") or f"reg:{row.get('collection_mode')}:{norm_u[-24:]}", 100)
        if not ident or ident in seen_ids:
            continue
        seen_ids.add(ident)
        seen_urls.add(norm_u)
        out.append(build_entry(
            ident, row.get("title"), "live_source_observation",
            "dynamic_family_case_matched_not_verified_event",
            [clean(row.get("source_family"), 90) or clean(row.get("collection_mode"), 60)],
            1, False,
            [{
                "title": clean(row.get("title"), 240),
                "source_url": url,
                "provider": clean(row.get("provider"), 140),
                "observed_at": clean(row.get("first_observed_at") or row.get("observed_at"), 42),
                "assessment": "unreviewed_observation",
                "category": clean(row.get("source_family"), 90),
                "collection_mode": clean(row.get("collection_mode"), 60),
                "source_dependency_class": clean(row.get("source_dependency_class"), 100),
            }],
            False,
        ))
        live_added += 1

    return out


def _balance(families):
    """One maximum ordinal strength per declared dependent root and direction.

    Unknown independence is NOT treated as probabilistically independent.
    Mixed direction in the same declared dependency group is excluded.
    """
    dep = defaultdict(lambda: {"supports": [], "contradicts": []})
    for family in families:
        review = family.get("review")
        if not review or review["direction"] == "context":
            continue
        dep[review["dependency_group"]][review["direction"]].append(review["strength"])
    supports = contradicts = conflicts = 0
    for group in dep.values():
        if group["supports"] and group["contradicts"]:
            conflicts += 1
            continue
        if group["supports"]:
            supports += max(group["supports"])
        if group["contradicts"]:
            contradicts += max(group["contradicts"])
    total = supports + contradicts
    value = round((supports - contradicts) / total, 3) if total else None
    direction = ("not_assessed" if value is None else
                 "mixed" if abs(value) < 0.2 else
                 "leans_support" if value > 0 else "leans_contradict")
    return {"direction": direction, "signed_ordinal_balance": value,
            "support_strength": supports, "contradict_strength": contradicts,
            "conflicting_dependency_groups_excluded": conflicts,
            "reviewed_directional_family_count": sum(bool(f.get("review")) and
                f["review"]["direction"] in ("supports","contradicts") for f in families),
            "calibrated_probability": None,
            "interpretation": "Reviewer-tagged ordinal evidence only; not a probability or live threat score"}


def build(dossiers, dynamic=None, source_health=None, reviews=None, generated_at=None, registry=None):
    """Build a bounded non-probabilistic hypothesis index from reviewed case IDs.

    A source family can appear under multiple explicit case hints. No text
    similarity, proximity, source counts or collector failure assigns a sign.
    """
    if not isinstance(dossiers, list):
        raise ValueError("Case dossiers must be a list")
    annotations, extras = reviewed_annotations(reviews)
    alternative_annotations = alternative_ach_annotations(reviews)
    analyst_registry = (reviews or {}).get("analyst_hypotheses", [])
    if not isinstance(analyst_registry, list) or len(analyst_registry)>120:
        raise ValueError("Invalid analyst hypothesis registry")
    analyst_by_case = defaultdict(list)
    seen_analyst_ids = set()
    for entry in analyst_registry:
        if not isinstance(entry, dict):
            raise ValueError("Invalid analyst hypothesis entry")
        ident, case_id = clean(entry.get("id"), 100),clean(entry.get("case_id"), 100)
        statement = clean(entry.get("statement"), 300)
        if not ident.startswith("analyst-") or ident in seen_analyst_ids or not case_id or len(statement)<20:
            raise ValueError("Invalid or duplicate analyst hypothesis identity")
        seen_analyst_ids.add(ident)
        if entry.get("active") is True:
            analyst_by_case[case_id].append(entry)
    health = source_health if isinstance(source_health, dict) else {}
    cases, used_keys = [], set()
    for dossier in dossiers[:MAX_HYPOTHESES]:
        if not isinstance(dossier, dict):
            continue
        hid = clean(dossier.get("id"), 100)
        if not hid or hid in used_keys:
            raise ValueError("Missing or duplicate hypothesis case ID")
        used_keys.add(hid)
        linked = _dossier_families(dossier) + _dynamic_families(hid, dynamic, registry=registry)
        # One-time analyst backfill joins the same source-family ACH matrix.
        # No direction is inferred; retained history is explicitly historical.
        for entry in analyst_by_case.get(hid, []):
            state = entry.get("initial_backfill") or {}
            for ref in (state.get("source_references") or [])[:24]:
                if not isinstance(ref, dict) or not clean(ref.get("evidence_key"), 100):
                    continue
                src=[]
                for r in (ref.get("sources") or [])[:3]:
                    if not isinstance(r,dict) or not safe_url(r.get("url")):
                        continue
                    src.append({"title":clean(r.get("title"),240),"source_url":safe_url(r["url"]),
                        "provider":clean(r.get("provider"),120),"observed_at":clean(r.get("first_observed_at"),42),
                        "assessment":"unreviewed_historical_candidate","collection_mode":"historical_archive",
                        "source_dependency_class":"independence_unverified"})
                if not src:
                    continue
                linked.append({"evidence_key":clean(ref["evidence_key"],100),
                    "title":clean(ref.get("family_title"),240),
                    "source_mechanism":clean(ref.get("family_mechanism"),120),
                    "origin":"analyst_initial_backfill_unreviewed",
                    "source_root_count":1,"source_independence_established":False,
                    "observation_verified_as_hypothesis":False,
                    "sources":src,"source_count":len(src)})
        deduplicated = {}
        for family in linked:
            deduplicated.setdefault(family["evidence_key"], family)
        linked = list(deduplicated.values())[:MAX_FAMILIES]
        for family in linked:
            family["health"] = _health_for(family, health, generated_at)
            family["review"] = annotations.get((hid, family["evidence_key"]))
            family["direction"] = (
                family["review"]["direction"] if family["review"] else "not_assessed")
        alternatives = []
        if clean(dossier.get("alternatives"), 400):
            alternatives.append(clean(dossier["alternatives"], 400))
        for item in extras.get(hid, []):
            if item not in alternatives and len(alternatives) < MAX_ALTERNATIVES:
                alternatives.append(item)
        analyst_entries = []
        for entry in analyst_by_case.get(hid, []):
            if entry["statement"] in alternatives:
                continue
            if len(alternatives) >= MAX_ALTERNATIVES:
                raise ValueError("Active analyst hypothesis exceeds visible ACH column limit: " + hid)
            alternatives.append(entry["statement"])
            analyst_entries.append({
                "id": entry["id"], "index":len(alternatives),
                "origin":"analyst","statement": entry["statement"],
                "activated_at":entry.get("activated_at"),
                "initial_backfill":entry.get("initial_backfill") or {},
            })
        for family in linked:
            family["ach_reviews"] = {str(index): alternative_annotations[(hid, family["evidence_key"], index)]
                for index in (1, 2, 3) if (hid, family["evidence_key"], index) in alternative_annotations}
        cases.append({
            "id": hid, "title": clean(dossier.get("name"), 180),
            "hypothesis": clean(dossier.get("scenario"), 320),
            "standing_state": clean(dossier.get("state"), 90),
            "dossier_asof": clean(dossier.get("asof"), 30),
            "overview": clean(dossier.get("analysis"), 700),
            "next_discriminators": clean(dossier.get("next"), 450),
            "alternatives": alternatives[:MAX_ALTERNATIVES],
            "analyst_hypotheses": analyst_entries,
            "families": linked, "family_count": len(linked),
            "reviewed_family_count": sum(f.get("review") is not None for f in linked),
            "balance": _balance(linked),
            "evidence_is_case_associated_not_event_verified": True,
        })
    unresolved = sorted(set(analyst_by_case) - {c["id"] for c in cases})
    if unresolved:
        raise ValueError("Analyst hypothesis refers to absent case: " + str(unresolved[:3]))
    referenced = {(c["id"], f["evidence_key"]) for c in cases for f in c["families"]}
    stale_ach_reviews = sorted(k for k in alternative_annotations
        if (k[0], k[1]) not in referenced or
        k[2] > len(next((c["alternatives"] for c in cases if c["id"] == k[0]), [])))
    if stale_ach_reviews:
        raise ValueError("Alternative ACH review targets missing hypothesis or evidence: " + str(stale_ach_reviews[:3]))
    stale_reviews = sorted(k for k in annotations if k not in referenced)
    if stale_reviews:
        raise ValueError("Review refers to missing hypothesis/evidence key: " + str(stale_reviews[:3]))
    crosslinks = defaultdict(list)
    for case in cases:
        for family in case["families"]:
            crosslinks[family["evidence_key"]].append(case["id"])
    for case in cases:
        for family in case["families"]:
            family["linked_hypotheses"] = sorted(crosslinks[family["evidence_key"]])
    return {"schema": SCHEMA, "generated_at": generated_at,
            "status": "review_gated_hypothesis_workspace",
            "warning_probability_estimated": False,
            "hypotheses": cases, "hypothesis_count": len(cases),
            "reviewed_hypotheses": sum(c["reviewed_family_count"] > 0 for c in cases),
            "directional_review_required": True,
            "method": "explicit_case_hint_links_and_reviewed_ordinal_evidence_only",
            "limitations": [
                "Case dossiers are dated historical references, not current verified assessments.",
                "Case-hint association and shared source roots do not establish corroboration.",
                "Ordinal direction is assigned only by timestamped analyst review.",
                "Collection failures, missingness and contextual anomalies never imply zero risk.",
                "A signed ordinal balance is not a conflict probability or calibrated likelihood.",
                "Evidence can relate to more than one hypothesis without being duplicated as independent confirmation.",
            ]}


def attach_provisional_balance(
    hypothesis_views,
    dossiers,
    registry=None,
    watchlist=None,
    friction=None,
    *,
    social_clusters=None,
    page_diffs=None,
    descriptive_series=None,
    country_centers=None,
):
    """Attach deterministic provisional collected-evidence balance per case.

    Never alters signed analyst reviews (`balance`) or issues automatic warnings.
    Deduplicates repeated reports by normalized source URL / title within a case
    and uses independence-weighted shrinkage scoring on [-10, +10] (stored as
    both `scale_10` and normalized `score` in [-1, +1]).
    """
    try:
        from .hypothesis_auto_review import CASE_OFFICIAL_COUNTRIES, CONTEXT_ONLY_MODES, _directional_hint, _match_case
    except ImportError:
        from hypothesis_auto_review import CASE_OFFICIAL_COUNTRIES, CONTEXT_ONLY_MODES, _directional_hint, _match_case
    try:
        from .pre_news_synthesis import _nearest_country_by_coords, _record_country
    except ImportError:
        from pre_news_synthesis import _nearest_country_by_coords, _record_country

    dossier_map = {d.get("id"): d for d in (dossiers or []) if isinstance(d, dict)}
    reg_records = (registry or {}).get("records", []) if isinstance(registry, dict) else []
    reg_health = (registry or {}).get("source_health", {}) if isinstance(registry, dict) else {}
    watch_records = (watchlist or {}).get("records", []) if isinstance(watchlist, dict) else []
    friction_map = {c.get("id"): c for c in ((friction or {}).get("cases") or []) if isinstance(c, dict)}
    social_list = [c for c in ((social_clusters or {}).get("clusters") or []) if isinstance(c, dict)]
    active_reg_modes = sorted(
        m for m, info in reg_health.items()
        if isinstance(info, dict) and info.get("status") in ("current", "current_partial")
    )
    aux_active_modes = []
    if watch_records:
        aux_active_modes.append("watchlist")
    if social_list:
        aux_active_modes.append("osint_social_clusters")
    if isinstance(page_diffs, dict) and page_diffs.get("events"):
        aux_active_modes.append("page_diff")
    if isinstance(descriptive_series, dict) and descriptive_series:
        aux_active_modes.append("descriptive_series")
    if friction_map:
        aux_active_modes.append("friction")
    all_screened_modes = sorted(set(active_reg_modes) | set(aux_active_modes) | {"gdelt"})

    for case in hypothesis_views.get("hypotheses", []):
        cid = case.get("id")
        seen = set()
        supporting, contradicting, ambiguous = [], [], []

        def add_item(bucket, *, title, source_url, origin, reason, observed_at=None, extra_key=None):
            url = safe_url(source_url)
            base_key = (url or "").rstrip("/").lower() or clean(title, 180).lower()
            dedup_key = (base_key, extra_key) if extra_key else base_key
            if not base_key or dedup_key in seen:
                return
            seen.add(dedup_key)
            entry = {
                "title": clean(title, 220) or "Source observation",
                "source_url": url,
                "origin": clean(origin, 80),
                "reason": clean(reason, 280),
                "observed_at": clean(observed_at, 40) or None,
                "analyst_approved": False,
            }
            if bucket == "supports":
                supporting.append(entry)
            elif bucket == "contradicts":
                contradicting.append(entry)
            else:
                ambiguous.append(entry)

        # 1. Competing-explanation discriminator nominations (highest specificity)
        competing = case.get("competing_screen") or {}
        for rule in competing.get("discriminators") or []:
            role = rule.get("role")
            for src in rule.get("sources") or []:
                bucket_name = src.get("screening_bucket")
                if bucket_name == "candidate" and role == "escalation_candidate":
                    add_item("supports", title=src.get("title"), source_url=src.get("source_url"),
                             origin=f"Discriminator ({src.get('source_mode') or 'source'})",
                             reason=f"{rule.get('label')}: {src.get('reason') or ''}",
                             observed_at=src.get("first_observed_at"))
                elif bucket_name == "candidate" and role == "alternative_candidate":
                    add_item("contradicts", title=src.get("title"), source_url=src.get("source_url"),
                             origin=f"Alternative ({src.get('source_mode') or 'source'})",
                             reason=f"{rule.get('label')}: {src.get('reason') or ''}",
                             observed_at=src.get("first_observed_at"))
                else:
                    add_item("ambiguous", title=src.get("title"), source_url=src.get("source_url"),
                             origin=f"Ambiguous ({src.get('source_mode') or 'source'})",
                             reason=src.get("reason") or rule.get("label") or "Requires source review",
                             observed_at=src.get("first_observed_at"))

        # 2. Automated incoming + 7-day rolling archive screening
        auto = case.get("automated_screen") or {}
        for item in (auto.get("candidates") or []) + (auto.get("historical_sources") or []):
            d = item.get("preliminary_direction")
            bucket = "supports" if d == "possible_support" else "contradicts" if d == "possible_counter" else "ambiguous"
            add_item(bucket, title=item.get("title"), source_url=item.get("source_url"),
                     origin=f"Auto screen ({item.get('source_mode') or item.get('provider') or 'feed'})",
                     reason=item.get("rationale") or "Provisional signpost screen",
                     observed_at=item.get("first_observed_at"))

        # 3. Live active prediction-market contracts (watchlist.json)
        for m in watch_records:
            if not isinstance(m, dict) or m.get("case_id") != cid or m.get("status") != "eligible":
                continue
            price = m.get("price")
            if type(price) not in (int, float):
                continue
            pct = round(float(price) * 100, 1)
            eff = m.get("effect")
            q = m.get("event") or m.get("market_question") or "Market contract"
            note = f"Contract quote at {pct}% ({m.get('provider') or 'market'}; single-contract quote, not calibrated probability)"
            if eff == "escalation":
                bucket = "supports" if price >= 0.35 else "contradicts" if price <= 0.10 else "ambiguous"
            elif eff == "deescalation":
                bucket = "contradicts" if price >= 0.35 else "ambiguous"
            else:
                bucket = "ambiguous"
            add_item(bucket, title=q, source_url=m.get("source_url"),
                     origin="Market quote", reason=note, observed_at=m.get("observed_at"))

        # 4. Active current behavioral registry (all active feeds + coordinate/country-resolved sensors + hazard confounders)
        case_countries = set(CASE_OFFICIAL_COUNTRIES.get(cid, ()))
        for row in reg_records:
            if not isinstance(row, dict):
                continue
            mode = row.get("collection_mode")
            if mode == "watchlist":
                continue
            if isinstance(reg_health.get(mode), dict) and reg_health[mode].get("status") not in ("current", "current_partial"):
                continue
            row_country = _record_country(row, country_centers=country_centers)
            basis = _match_case(cid, row)
            if not basis and row_country and row_country in case_countries:
                basis = "country_center_match"
            if not basis:
                if mode == "swpc":
                    t_low = str(row.get("title") or "").lower()
                    if any(k in t_low for k in ("g3", "g4", "g5", "r3", "r4", "r5", "s3", "blackout", "geomagnetic")) and case_countries & {"russia", "iran", "taiwan", "ukraine"}:
                        add_item("contradicts", title=row.get("title"), source_url=row.get("source_url"),
                                 origin="Environmental confounder (swpc)",
                                 reason="Severe space-weather notice may explain GNSS or RF degradation without hostile intent.",
                                 observed_at=row.get("first_observed_at") or row.get("observed_at"))
                continue
            if mode in CONTEXT_ONLY_MODES or row.get("source_family") == "environmental_context":
                add_item("contradicts", title=row.get("title"), source_url=row.get("source_url"),
                         origin=f"Environmental confounder ({mode or 'hazard'})",
                         reason="Natural hazard or weather notice in theater may explain infrastructure/travel disruptions non-hostilely.",
                         observed_at=row.get("first_observed_at") or row.get("observed_at"))
                continue
            direction, reason = _directional_hint(row)
            bucket = "supports" if direction == "possible_support" else "contradicts" if direction == "possible_counter" else "ambiguous"
            add_item(bucket, title=row.get("title"), source_url=row.get("source_url"),
                     origin=f"Live feed ({mode or 'sensor'})", reason=reason,
                     observed_at=row.get("first_observed_at") or row.get("observed_at"))

        # 4B. Cross-source OSINT Social Clusters (Bluesky, Telegram, RSS)
        for sc in social_list:
            sc_country = str(sc.get("country") or "").strip().lower()
            if not sc_country or sc_country not in case_countries:
                continue
            claims = sc.get("independent_claims_count") or 1
            plats = ", ".join(sc.get("platforms") or ["osint"])
            bucket = "supports" if (sc.get("platform_count", 1) >= 2 or claims >= 2) else "ambiguous"
            add_item(bucket, title=sc.get("headline"), source_url=sc.get("lead_url"),
                     origin=f"Social OSINT ({plats}; {claims} claims)",
                     reason=f"Root-deduplicated cluster ({sc.get('raw_mentions_collapsed', 1)} mentions) matched to {sc_country.title()}.",
                     observed_at=sc.get("latest_at"))

        # 4C. Non-RSS Official Page Change Diffs
        page_case_map = {
            "nato_newsroom": {"russia_nato"},
            "imo_briefings": {"iran_gulf", "taiwan", "horn_ethiopia_eritrea"},
        }
        for pev in ((page_diffs or {}).get("events") or []):
            if not isinstance(pev, dict) or pev.get("status") != "changed":
                continue
            if cid in page_case_map.get(str(pev.get("id") or ""), set()):
                add_item("supports", title=f"Official page updated: {pev.get('title') or pev.get('id')}",
                         source_url=pev.get("url"), origin="Page diff (official)",
                         reason="Non-RSS monitored public bulletin changed since previous snapshot.",
                         observed_at=pev.get("checked_at"))

        # 4D. Matched-cohort quantitative series elevated for case countries
        if isinstance(descriptive_series, dict):
            for sitem in descriptive_series.get("series") or descriptive_series.get("metrics") or []:
                if not isinstance(sitem, dict):
                    continue
                sev_txt = str(sitem.get("status") or sitem.get("severity") or "").lower()
                if sev_txt not in ("active", "high", "critical", "elevated", "extreme"):
                    continue
                lbl = str(sitem.get("label") or sitem.get("id") or "").lower()
                if any(cn in lbl for cn in case_countries):
                    add_item("supports", title=f"{sitem.get('label') or sitem.get('id')}",
                             source_url=sitem.get("source_url"),
                             origin=f"{sitem.get('mode') or 'Infrastructure traffic'}",
                             reason=sitem.get("summary") or "Measured traffic is running outside its historical range.",
                             observed_at=sitem.get("latest_date"))

        # 5. Friction early-indicator promotion (if active for this case)
        fcase = friction_map.get(cid)
        if fcase and fcase.get("executive_eligible") is True:
            for ev in (fcase.get("source_evidence") or [])[:3]:
                add_item("supports", title=ev.get("title") or fcase.get("what_changed"),
                         source_url=ev.get("url"), origin="Friction early indicator",
                         reason=fcase.get("materiality_rationale") or "Matched-hour or multi-stream anomaly",
                         observed_at=ev.get("first_seen_at"))

        # 6. Curated baseline dossier signals (explicitly tagged as dossier baseline)
        dossier = dossier_map.get(cid) or {}
        for sig in (dossier.get("signals") or []):
            if not isinstance(sig, dict):
                continue
            assess_txt = str(sig.get("assessment") or "")
            low = assess_txt.lower()
            if "counter" in low:
                bucket = "contradicts"
            elif ("confirmed" in low or "observed in sourced" in low) and "unconfirmed" not in low and "disputed" not in low:
                bucket = "supports"
            else:
                bucket = "ambiguous"
            add_item(bucket, title=sig.get("title"), source_url=sig.get("url"),
                     origin=f"Dossier baseline ({sig.get('source') or 'curated'})",
                     reason=f"{assess_txt}: {sig.get('details') or ''}".strip(": "),
                     observed_at=sig.get("date"),
                     extra_key=clean(sig.get("root") or sig.get("title"), 100).lower())

        # 7. Per-family contextual initial analysis for ACH matrix (+ / - / context)
        # Never modifies signed `review` or `balance`; provides editable initial baseline.
        esc_urls = set()
        alt_urls = set()
        for rule in competing.get("discriminators") or []:
            role = rule.get("role")
            for src in rule.get("sources") or []:
                u = (safe_url(src.get("source_url")) or "").rstrip("/").lower()
                if u:
                    if role == "escalation_candidate":
                        esc_urls.add(u)
                    elif role == "alternative_candidate":
                        alt_urls.add(u)

        for family in case.get("families") or []:
            sup_hits, ctr_hits = 0, 0
            reasons = []
            for src in family.get("sources") or []:
                if not isinstance(src, dict):
                    continue
                su = (safe_url(src.get("source_url")) or "").rstrip("/").lower()
                if su and su in esc_urls:
                    sup_hits += 1
                    reasons.append("Escalation discriminator match")
                elif su and su in alt_urls:
                    ctr_hits += 1
                    reasons.append("Alternative explanation match")
                else:
                    a_txt = str(src.get("assessment") or "").lower()
                    if "counter" in a_txt:
                        ctr_hits += 1
                        reasons.append("Counter-indicator assessment")
                    elif ("confirmed" in a_txt or "observed in sourced" in a_txt) and "unconfirmed" not in a_txt and "disputed" not in a_txt:
                        sup_hits += 1
                        reasons.append("Sourced observation")
                    else:
                        d_hint, d_reason = _directional_hint({
                            "title": src.get("title"),
                            "source_family": src.get("category"),
                            "collection_mode": src.get("collection_mode"),
                        })
                        if d_hint == "possible_support":
                            sup_hits += 1
                            reasons.append(d_reason)
                        elif d_hint == "possible_counter":
                            ctr_hits += 1
                            reasons.append(d_reason)
            low_title = f"{family.get('title') or ''} {family.get('source_mechanism') or ''}".lower()
            if sup_hits == 0 and ctr_hits == 0:
                if any(k in low_title for k in ("closure", "restriction", "warning", "outage", "jamming", "surge", "block", "alert")):
                    sup_hits = 1
                    reasons.append("Elevated operational/disruption signal")
                elif any(k in low_title for k in ("diplom", "routine", "exercise", "de-escalat", "withdr", "ceasefire")):
                    ctr_hits = 1
                    reasons.append("Competing routine/diplomatic signal")
            if sup_hits > ctr_hits:
                w = 2 if sup_hits >= 2 else 1
                pdir, adir = "supports", "contradicts"
            elif ctr_hits > sup_hits:
                w = -2 if ctr_hits >= 2 else -1
                pdir, adir = "contradicts", "supports"
            else:
                w = 0
                pdir, adir = "context", "context"
            uniq_reasons = list(dict.fromkeys(r for r in reasons if r))
            family["provisional_assessment"] = {
                "direction": pdir,
                "weight": w,
                "alternative_direction": adir,
                "rationale": clean("; ".join(uniq_reasons[:2]) or "Contextual source classification (adjustable)", 220),
                "analyst_approved": False,
            }

        title_hint = clean(case.get("title") or cid, 80)
        wb = compute_weighted_balance(supporting, contradicting, country_hint=title_hint)
        sup_n, ctr_n = wb["support_count"], wb["contradict_count"]
        score, scale_10, direction = wb["score"], wb["scale_10"], wb["direction"]
        case["provisional_balance"] = {
            "direction": direction,
            "score": score,
            "scale_10": scale_10,
            "support_count": sup_n,
            "contradict_count": ctr_n,
            "support_weight": wb["support_weight"],
            "contradict_weight": wb["contradict_weight"],
            "prior_strength": wb["prior_strength"],
            "independent_lineage_count": wb["independent_lineage_count"],
            "independent_lineages": wb["independent_lineages"],
            "ambiguous_count": len(ambiguous),
            "supporting_items": wb["supporting_items"][:15],
            "contradicting_items": wb["contradicting_items"][:15],
            "ambiguous_items": ambiguous[:10],
            "screened_source_modes": all_screened_modes,
            "analyst_approved": False,
            "basis": "Independence-weighted shrinkage balance (−10 to +10); analyst review remains separate.",
        }
        next_sig = clean(case.get("next_discriminators"), 240)
        alt_txt = clean((case.get("alternatives") or [""])[0], 200)
        lineage_n = wb["independent_lineage_count"]
        if sup_n == 0 and ctr_n == 0:
            conf_tier = "No live signals yet"
        elif lineage_n >= 3 and ctr_n == 0 and sup_n > ctr_n:
            conf_tier = f"{lineage_n} independent sources agree ({sup_n} supporting)"
        elif lineage_n >= 2 and sup_n > ctr_n:
            conf_tier = (
                f"{lineage_n} source types ({sup_n} supporting, {ctr_n} opposing)"
                if ctr_n > 0 else f"{lineage_n} independent sources ({sup_n} supporting)"
            )
        elif sup_n > 0 and ctr_n > 0:
            conf_tier = f"Mixed ({sup_n} supporting, {ctr_n} opposing)"
        elif ctr_n > sup_n:
            conf_tier = f"Opposing context ({ctr_n} contradicting)"
        else:
            conf_tier = f"Single source type ({sup_n} signal{'s' if sup_n != 1 else ''})"
        falsify_msg = (
            f"Key escalation signs do not materialize ({next_sig})"
            if next_sig else
            "Airspace, maritime, internet, and diplomatic indicators stay normal over 72 hours"
        )
        case["confidence_and_falsification"] = {
            "confidence_tier": conf_tier,
            "supporting_summary": [x.get("title") for x in supporting[:4] if x.get("title")],
            "contradicting_summary": [x.get("title") for x in contradicting[:4] if x.get("title")],
            "falsification_criteria": clean(falsify_msg, 340),
            "probability_claimed": False,
        }
        # Synthesize a direct 2-sentence plain-English summary of what is happening.
        def _clean_ev_snippet(raw_t):
            s = clean(raw_t, 95).rstrip(".")
            s = re.sub(r"\s*\((?:general geopolitical|kinetic escalation|maritime naval|gnss aviation|comms blackout|border mobilization)\)\s*:\s*", ": ", s, flags=re.I)
            s = re.sub(r"\s*\(>?\d+\s*GT\)", "", s, flags=re.I)
            s = re.sub(r"\s*\([-+]?\d+\.\d+,\s*[-+]?\d+\.\d+\)", "", s)
            return s.strip()

        title_txt = clean(case.get("title") or case.get("id"), 120)
        hyp_txt = clean(case.get("hypothesis") or "active regional tension", 200).rstrip(".")
        hyp_lower = hyp_txt[0].lower() + hyp_txt[1:] if len(hyp_txt) > 1 and hyp_txt[1:2].islower() else hyp_txt
        sup_titles = [_clean_ev_snippet(x.get("title")) for x in supporting[:2] if x.get("title")]
        ctr_titles = [_clean_ev_snippet(x.get("title")) for x in contradicting[:1] if x.get("title")]
        if sup_titles:
            s1 = f"In {title_txt}, reporting points to {hyp_lower}, highlighted by {sup_titles[0]}"
            if len(sup_titles) > 1:
                s1 += f" and {sup_titles[1]}"
            s1 += "."
        else:
            s1 = f"In {title_txt}, {hyp_lower} remains the primary scenario under review."
        if ctr_titles and alt_txt:
            s2 = f"At the same time, {ctr_titles[0]} leaves room for an alternative: {alt_txt.rstrip('.').lower()}."
        elif ctr_titles:
            s2 = f"However, {ctr_titles[0]} currently offsets escalation signs."
        elif alt_txt:
            s2 = f"Alternatively, this may reflect {alt_txt.rstrip('.').lower()}."
        else:
            s2 = "No independent confirmation of wider intent has emerged yet."
        case["event_bluf"] = f"{s1} {s2}"
    return hypothesis_views


def promote_emergent_hypotheses(hypothesis_views, synthesis, generated_at=None):
    """Promote automatically generated emergent hypotheses into the main Hypotheses case list."""
    if not isinstance(hypothesis_views, dict) or not isinstance(synthesis, dict):
        return hypothesis_views
    cases = hypothesis_views.setdefault("hypotheses", [])
    existing_ids = {c.get("id") for c in cases}
    promoted = 0
    for eh in synthesis.get("emergent_hypotheses") or []:
        if not isinstance(eh, dict):
            continue
        eid = clean(eh.get("id"), 100)
        if not eid or eid in existing_ids:
            continue
        existing_ids.add(eid)
        families = []
        for idx, item in enumerate(eh.get("supporting_items") or []):
            url = safe_url(item.get("source_url"))
            base_w, _, _ = item_weight_and_lineage(item, clean(eh.get("title"), 80))
            fam_w = 2 if base_w >= 1.25 else 1
            families.append({
                "evidence_key": f"{eid}:sup:{idx}",
                "title": clean(item.get("title") or "Supporting live signal", 240),
                "source_mechanism": clean(item.get("origin") or "Alternative feed", 120),
                "origin": "dynamic_emergent_signal",
                "source_root_count": 1,
                "source_independence_established": False,
                "observation_verified_as_hypothesis": False,
                "sources": [{
                    "title": clean(item.get("title") or "Live observation", 220),
                    "source_url": url,
                    "provider": clean(item.get("origin") or "Live collector", 100),
                    "observed_at": generated_at or synthesis.get("generated_at"),
                    "assessment": "Live signal",
                    "collection_mode": "dynamic_synthesis",
                }] if url else [],
                "source_count": 1 if url else 0,
                "health": {"status": "current"},
                "review": None,
                "direction": "not_assessed",
                "ach_reviews": {},
                "provisional_assessment": {
                    "direction": "supports",
                    "weight": fam_w,
                    "alternative_direction": "contradicts",
                    "rationale": clean(item.get("reason") or "Triggered automatic live grouping", 220),
                    "analyst_approved": False,
                },
            })
        for idx, item in enumerate(eh.get("contradicting_items") or []):
            url = safe_url(item.get("source_url"))
            base_w, _, _ = item_weight_and_lineage(item, clean(eh.get("title"), 80))
            fam_w = -2 if base_w >= 1.25 else -1
            families.append({
                "evidence_key": f"{eid}:ctr:{idx}",
                "title": clean(item.get("title") or "Opposing / baseline check", 240),
                "source_mechanism": clean(item.get("origin") or "Baseline check", 120),
                "origin": "dynamic_emergent_signal",
                "source_root_count": 1,
                "source_independence_established": False,
                "observation_verified_as_hypothesis": False,
                "sources": [{
                    "title": clean(item.get("title") or "Baseline check", 220),
                    "source_url": url,
                    "provider": clean(item.get("origin") or "Baseline check", 100),
                    "observed_at": generated_at or synthesis.get("generated_at"),
                    "assessment": "Baseline check",
                    "collection_mode": "dynamic_synthesis",
                }] if url else [],
                "source_count": 1 if url else 0,
                "health": {"status": "current"},
                "review": None,
                "direction": "not_assessed",
                "ach_reviews": {},
                "provisional_assessment": {
                    "direction": "contradicts",
                    "weight": fam_w,
                    "alternative_direction": "supports",
                    "rationale": clean(item.get("reason") or "Competing non-escalatory explanation", 220),
                    "analyst_approved": False,
                },
            })
        sup_items_raw = eh.get("supporting_items") or []
        ctr_items_raw = eh.get("contradicting_items") or []
        wb = compute_weighted_balance(sup_items_raw, ctr_items_raw, country_hint=clean(eh.get("title"), 80))
        pb_out = {
            "direction": wb["direction"],
            "score": wb["score"],
            "scale_10": wb["scale_10"],
            "support_count": wb["support_count"],
            "contradict_count": wb["contradict_count"],
            "support_weight": wb["support_weight"],
            "contradict_weight": wb["contradict_weight"],
            "prior_strength": wb["prior_strength"],
            "independent_lineage_count": wb["independent_lineage_count"],
            "independent_lineages": wb["independent_lineages"],
            "ambiguous_count": 0,
            "supporting_items": wb["supporting_items"][:15],
            "contradicting_items": wb["contradicting_items"][:15],
            "ambiguous_items": [],
            "screened_source_modes": (synthesis.get("summary") or {}).get("active_registry_modes") or [],
            "analyst_approved": False,
            "basis": "Independence-weighted shrinkage balance (−10 to +10); analyst review remains separate.",
        }
        sup_list = [f["title"] for f in families if f["provisional_assessment"]["direction"] == "supports"]
        ctr_list = [f["title"] for f in families if f["provisional_assessment"]["direction"] == "contradicts"]
        alt_stmt = clean(eh.get("hypothesis_alternative"), 300)
        bluf = clean(eh.get("event_bluf") or eh.get("hypothesis_primary"), 600)
        cases.append({
            "id": eid,
            "origin": "dynamic_emergent",
            "title": clean(eh.get("title"), 180),
            "hypothesis": clean(eh.get("hypothesis_primary"), 320),
            "standing_state": clean(eh.get("tier_label") or "Watch", 90),
            "dossier_asof": (generated_at or synthesis.get("generated_at") or "")[:10],
            "event_bluf": bluf,
            "overview": bluf,
            "next_discriminators": clean(eh.get("falsification_criteria"), 450),
            "alternatives": [alt_stmt] if alt_stmt else [],
            "analyst_hypotheses": [],
            "families": families,
            "family_count": len(families),
            "reviewed_family_count": 0,
            "balance": {
                "direction": "not_assessed",
                "signed_ordinal_balance": None,
                "reviewed_directional_family_count": 0,
                "conflicting_dependency_groups_excluded": 0,
                "support_strength": 0,
                "contradict_strength": 0,
                "calibrated_probability": None,
            },
            "provisional_balance": pb_out,
            "confidence_and_falsification": {
                "confidence_tier": eh.get("confidence_tier") or "Provisional — Unverified",
                "supporting_summary": sup_list[:4],
                "contradicting_summary": ctr_list[:4],
                "falsification_criteria": clean(eh.get("falsification_criteria"), 340),
                "probability_claimed": False,
            },
            "evidence_is_case_associated_not_event_verified": True,
        })
        promoted += 1
    hypothesis_views["hypothesis_count"] = len(cases)
    hypothesis_views["dynamic_hypothesis_count"] = promoted
    return hypothesis_views
