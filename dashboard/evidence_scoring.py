"""Nuanced independence-weighted hypothesis evidence scoring (-10 to +10 scale).

Replaces naive unweighted (S - C) / (S + C) ratios — which snapped to extremes
on 2 or 3 items — with shrinkage-regularized scoring weighted by source class
and damped within shared information lineages / dependency groups.

Never overrides signed analyst reviews and never claims calibrated probability.
"""
from __future__ import annotations

import re

PRIOR_STRENGTH = 6.0  # Neutral evidentiary inertia from center 0.
DIMINISHING_DECAYS = (1.0, 0.35, 0.15, 0.08, 0.04)
MAX_GROUP_MULTIPLIER = 1.65

# Source dependency lineages that must never be double-counted as independent.
_LINEAGE_MAP = {
    "ooni": "ooni_censorship",
    "voidly_censorship": "ooni_censorship",
    "usgs": "natural_hazard",
    "bmkg_quake": "natural_hazard",
    "bmkg_nowcast": "natural_hazard",
    "eonet": "natural_hazard",
    "nws": "natural_hazard",
    "inmet_br": "natural_hazard",
    "gdacs": "natural_hazard",
    "saws_za": "natural_hazard",
    "imd_in": "natural_hazard",
    "swpc": "space_weather",
    "official": "official_advisory",
    "gdelt": "gdelt_media",
    "watchlist": "prediction_market",
}


def item_weight_and_lineage(item: dict, country_hint: str = "") -> tuple[float, str, str]:
    """Return (base_weight, lineage_group, canonical_stream) for one evidence item."""
    if not isinstance(item, dict):
        return 0.5, "other", "other"
    origin = str(item.get("origin") or "").lower()
    title = str(item.get("title") or "").lower()
    reason = str(item.get("reason") or "").lower()
    blob = f"{origin} {title} {reason}"

    # Extract declared mode in parentheses, e.g. 'Alternative feed (gpsjam)'
    mode_match = re.search(r"\(([a-z0-9_:+ -]{2,40})\)", origin)
    raw_mode = mode_match.group(1).strip() if mode_match else ""
    if ";" in raw_mode:
        raw_mode = raw_mode.split(";", 1)[0].strip()

    # Determine canonical stream label
    stream = raw_mode or (
        "friction" if "friction" in origin else
        "discriminator" if "discriminator" in origin or "alternative (" in origin else
        "market" if "market" in origin else
        "osint_social" if "social osint" in origin else
        "page_diff" if "page diff" in origin else
        "gdelt" if "gdelt" in origin else
        "dossier" if "dossier" in origin else
        "other"
    )

    # Determine reliability / specificity base weight (bounded 0.40 .. 1.65)
    if "friction" in origin or "multi-stream" in blob or "convergence" in blob:
        weight = 1.50
    elif "discriminator" in origin or ("alternative (" in origin and "baseline" not in blob):
        weight = 1.30
    elif any(k in blob for k in ("extreme", "critical", "level 4", "do not travel", "ordered departure")):
        weight = 1.25
    elif any(k in blob for k in ("gpsjam", "ioda", "ooni", "phantom_airspace", "ris_bgp", "tw_power", "ons_br", "sg_mpa")):
        weight = 1.10
    elif "social osint" in origin:
        weight = 1.15 if ("2 claims" in origin or "3 claims" in origin or "claims)" in origin) else 0.75
    elif any(k in blob for k in ("page diff", "voidly_censorship", "fx_stress", "wiki_chokepoint", "level 3", "uk_tenders", "cbp_wait")):
        weight = 0.85
    elif "analyst" in raw_mode:
        weight = 0.45
    elif "market" in origin:
        weight = 0.65
    elif any(k in blob for k in ("gdacs", "usgs", "eonet", "bmkg", "inmet_br", "nws", "swpc", "environmental", "hazard")):
        weight = 0.70
    elif "gdelt" in origin:
        weight = 0.55
    elif "dossier baseline" in origin:
        weight = 0.65
    else:
        weight = 0.70

    # Lineage / dependency root key (damps repeats from same underlying source)
    lineage_prefix = _LINEAGE_MAP.get(raw_mode, stream)
    scope = re.sub(r"[^a-z0-9]+", "_", country_hint.lower()).strip("_") or "global"
    if lineage_prefix == "dossier":
        url_tail = re.sub(r"[^a-z0-9]+", "_", str(item.get("source_url") or title)[:48].lower()).strip("_")
        lineage_key = f"dossier:{url_tail or scope}"
    elif lineage_prefix == "social_osint" or stream == "osint_social":
        lineage_key = f"osint_social:{scope}"
    else:
        lineage_key = f"{lineage_prefix}:{scope}"

    return round(weight, 3), lineage_key, stream


def _sum_damped_side(items: list[dict], country_hint: str) -> tuple[float, set[str], list[dict]]:
    """Compute independence-damped weight sum across one side (supports or contradicts)."""
    grouped: dict[str, list[tuple[float, dict, str]]] = {}
    for it in items or []:
        if not isinstance(it, dict):
            continue
        w, lineage, stream = item_weight_and_lineage(it, country_hint)
        grouped.setdefault(lineage, []).append((w, it, stream))

    total_weight = 0.0
    distinct_lineages: set[str] = set()
    annotated: list[dict] = []
    for lineage, entries in grouped.items():
        distinct_lineages.add(lineage)
        entries.sort(key=lambda x: x[0], reverse=True)
        top_w = entries[0][0]
        group_cap = top_w * MAX_GROUP_MULTIPLIER
        group_sum = 0.0
        for idx, (w, it, stream) in enumerate(entries):
            decay = DIMINISHING_DECAYS[idx] if idx < len(DIMINISHING_DECAYS) else 0.02
            eff = round(min(w * decay, max(0.0, group_cap - group_sum)), 3)
            group_sum += eff
            copy_item = dict(it)
            copy_item["weight"] = eff
            copy_item["lineage"] = lineage
            copy_item["stream"] = stream
            annotated.append(copy_item)
        total_weight += group_sum
    annotated.sort(key=lambda x: x.get("weight", 0.0), reverse=True)
    return round(total_weight, 3), distinct_lineages, annotated


def compute_weighted_balance(
    support_items: list[dict],
    contradict_items: list[dict],
    *,
    country_hint: str = "",
    prior_strength: float = PRIOR_STRENGTH,
) -> dict:
    """Calculate nuanced (-10..+10) and normalized (-1..+1) evidence balance."""
    sup_n = len(support_items or [])
    ctr_n = len(contradict_items or [])
    w_sup, sup_lineages, sup_annotated = _sum_damped_side(support_items, country_hint)
    w_ctr, ctr_lineages, ctr_annotated = _sum_damped_side(contradict_items, country_hint)

    denom = w_sup + w_ctr
    if denom <= 0.0:
        scale_10 = None
        score = None
        direction = "insufficient_evidence"
    else:
        raw_10 = 10.0 * (w_sup - w_ctr) / (denom + prior_strength)
        scale_10 = round(max(-10.0, min(10.0, raw_10)), 2)
        score = round(scale_10 / 10.0, 3)
        direction = (
            "mixed" if abs(scale_10) < 1.25 else
            "leans_support" if scale_10 > 0 else "leans_contradict"
        )

    independent_streams = sorted(sup_lineages | ctr_lineages)
    return {
        "score": score,
        "scale_10": scale_10,
        "direction": direction,
        "support_count": sup_n,
        "contradict_count": ctr_n,
        "support_weight": w_sup,
        "contradict_weight": w_ctr,
        "prior_strength": prior_strength,
        "independent_lineage_count": len(independent_streams),
        "independent_lineages": independent_streams[:24],
        "supporting_items": sup_annotated,
        "contradicting_items": ctr_annotated,
        "analyst_approved": False,
    }
