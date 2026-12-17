"""Generate the CAIRN Sunday Weekly Roll-Up report, RSS feed, and email digest payloads."""
from __future__ import annotations

import datetime as dt
import html
import json
from pathlib import Path
from typing import Any

UTC = dt.timezone.utc
SCHEMA = "cairn.weekly-rollup.v1"

CASE_REGION_MAP: dict[str, list[str]] = {
    "iran_gulf": ["Middle East / Iran & Gulf"],
    "taiwan": ["Taiwan Strait / Indo-Pacific"],
    "russia_nato": ["Eastern Europe / Russia-NATO"],
    "korea": ["Korean Peninsula"],
    "horn_ethiopia_eritrea": ["Horn of Africa"],
    "horn_ethiopia_sudan": ["Horn of Africa"],
    "horn_ethiopia_kenya_moyale": ["Horn of Africa"],
    "afpak": ["South Asia (Af-Pak)"],
    "drc_rwanda": ["Great Lakes (DRC-Rwanda)"],
    "thailand_cambodia": ["Southeast Asia"],
}

REGION_OPTIONS = [
    "Middle East / Iran & Gulf",
    "Taiwan Strait / Indo-Pacific",
    "Eastern Europe / Russia-NATO",
    "Korean Peninsula",
    "Horn of Africa",
    "South Asia (Af-Pak)",
    "Great Lakes (DRC-Rwanda)",
    "Southeast Asia",
    "Americas & Arctic",
]

TOPIC_OPTIONS = [
    "Maritime & Chokepoints",
    "Aviation & Airspace",
    "Internet / BGP Outages",
    "Prediction Markets",
    "Official Advisories",
    "OSINT Social Radar",
    "Media vs. Alt Divergence",
]


def _infer_regions(text: str, case_id: str | None = None) -> list[str]:
    if case_id and case_id in CASE_REGION_MAP:
        return list(CASE_REGION_MAP[case_id])
    low = (text or "").lower()
    matched: list[str] = []
    checks = [
        ("Middle East / Iran & Gulf", ("iran", "hormuz", "gulf", "red sea", "yemen", "israel", "lebanon", "tehran")),
        ("Taiwan Strait / Indo-Pacific", ("taiwan", "strait", "south china sea", "philippines", "china")),
        ("Eastern Europe / Russia-NATO", ("russia", "ukraine", "nato", "baltic", "black sea", "kaliningrad", "belarus")),
        ("Korean Peninsula", ("korea", "pyongyang", "seoul", "dmz")),
        ("Horn of Africa", ("ethiopia", "eritrea", "sudan", "somalia", "kenya", "djibouti", "horn")),
        ("South Asia (Af-Pak)", ("pakistan", "afghanistan", "kabul", "islamabad", "india")),
        ("Great Lakes (DRC-Rwanda)", ("congo", "drc", "rwanda", "kivu", "goma")),
        ("Southeast Asia", ("thailand", "cambodia", "myanmar", "asean")),
        ("Americas & Arctic", ("venezuela", "arctic", "cuba", "caribbean", "haiti", "panama")),
    ]
    for label, kws in checks:
        if any(kw in low for kw in kws):
            matched.append(label)
    return matched or ["Global"]


def _infer_topics(text: str) -> list[str]:
    low = (text or "").lower()
    matched: list[str] = []
    checks = [
        ("Maritime & Chokepoints", ("maritime", "vessel", "ship", "tanker", "port", "navwarn", "navtex", "ais", "strait")),
        ("Aviation & Airspace", ("aviation", "aircraft", "flight", "notam", "airspace", "ads-b", "tfr", "faa")),
        ("Internet / BGP Outages", ("internet", "bgp", "ioda", "ripe", "outage", "ooni", "network", "telecom", "dns")),
        ("Prediction Markets", ("polymarket", "manifold", "market", "contract", "odds")),
        ("Official Advisories", ("state department", "do not travel", "official", "advisory", "embassy", "gov.uk")),
        ("OSINT Social Radar", ("bluesky", "telegram", "mastodon", "osint", "chatter")),
        ("Media vs. Alt Divergence", ("gdelt", "media", "news", "pre-media", "divergence")),
    ]
    for label, kws in checks:
        if any(kw in low for kw in kws):
            matched.append(label)
    return matched or ["Media vs. Alt Divergence"]


def _extract_case_score(case: dict[str, Any]) -> tuple[float | None, str]:
    bal = case.get("balance") or {}
    if isinstance(bal.get("signed_ordinal_balance"), (int, float)):
        return float(bal["signed_ordinal_balance"]), "analyst_reviewed"
    pb = case.get("provisional_balance") or {}
    if isinstance(pb.get("score"), (int, float)):
        return float(pb["score"]), "provisional_collected"
    return None, "unassessed"


def build_weekly_rollup(
    atlas_payload: dict[str, Any] | None = None,
    hypothesis_views: dict[str, Any] | None = None,
    prior_scores: dict[str, float] | None = None,
    generated_at: str | None = None,
) -> dict[str, Any]:
    """Build a structured 7-day roll-up combining critical signals, movers, and market shifts."""
    atlas = atlas_payload or {}
    hv = hypothesis_views or {}
    prior = prior_scores or {}
    now = dt.datetime.now(UTC)
    stamp = generated_at or now.isoformat().replace("+00:00", "Z")
    period_end = stamp[:10]
    period_start = (now - dt.timedelta(days=7)).date().isoformat()

    # 1. Hypothesis movers across standing cases
    movers: list[dict[str, Any]] = []
    for case in hv.get("hypotheses") or []:
        cid = str(case.get("id") or "")
        if not cid:
            continue
        score, score_basis = _extract_case_score(case)
        prev = prior.get(cid)
        delta = round(score - prev, 3) if (score is not None and isinstance(prev, (int, float))) else None
        cf = case.get("confidence_and_falsification") or {}
        combined_text = " ".join([
            str(case.get("title") or ""),
            str(case.get("hypothesis") or ""),
            str(case.get("overview") or ""),
            " ".join(str(f.get("title") or "") + " " + str(f.get("source_mechanism") or "") for f in (case.get("families") or [])[:12]),
        ])
        pb = case.get("provisional_balance") or {}
        scale_10 = pb.get("scale_10")
        if not isinstance(scale_10, (int, float)) and isinstance(score, (int, float)):
            scale_10 = round(float(score) * 10.0, 1)
        delta_scale_10 = round(delta * 10.0, 1) if delta is not None else None
        movers.append({
            "id": cid,
            "title": case.get("title") or cid,
            "hypothesis": case.get("hypothesis") or "",
            "regions": _infer_regions(combined_text, cid),
            "topics": _infer_topics(combined_text),
            "current_score": round(score, 3) if score is not None else None,
            "prior_score": round(float(prev), 3) if isinstance(prev, (int, float)) else None,
            "delta_score": delta,
            "scale_10": round(float(scale_10), 1) if isinstance(scale_10, (int, float)) else None,
            "delta_scale_10": delta_scale_10,
            "abs_delta": abs(delta) if delta is not None else 0.0,
            "score_basis": score_basis,
            "support_count": pb.get("support_count", 0),
            "contradict_count": pb.get("contradict_count", 0),
            "confidence_tier": cf.get("confidence_tier") or "Early signal (unverified)",
            "falsification_criteria": cf.get("falsification_criteria") or case.get("next_discriminators") or "",
            "url": f"https://graupmannj-dev.github.io/I-Ws-Dashboard/hypotheses.html?case={cid}",
            "rel_url": f"hypotheses.html?case={cid}",
        })

    movers.sort(
        key=lambda m: (
            m["abs_delta"],
            abs(m["current_score"] or 0.0),
            m["support_count"] + m["contradict_count"],
        ),
        reverse=True,
    )

    # 2. Emergent hypotheses & pre-news divergences
    pns = hv.get("pre_news_synthesis") or {}
    emergent_highlights: list[dict[str, Any]] = []
    for eh in (pns.get("emergent_hypotheses") or [])[:12]:
        txt = " ".join([
            str(eh.get("title") or ""),
            str(eh.get("trigger_source") or ""),
            str(eh.get("hypothesis_primary") or ""),
        ])
        eid = eh.get("id") or ""
        emergent_highlights.append({
            "id": eid,
            "title": eh.get("title") or "Developing regional activity",
            "tier": eh.get("tier") or "watch",
            "tier_label": eh.get("tier_label") or "Watch",
            "trigger_source": eh.get("trigger_source") or "Multiple unusual sources",
            "hypothesis_primary": eh.get("hypothesis_primary") or "",
            "confidence_tier": eh.get("confidence_tier") or "Early signal (unverified)",
            "falsification_criteria": eh.get("falsification_criteria") or "",
            "regions": _infer_regions(txt),
            "topics": _infer_topics(txt),
            "url": f"https://graupmannj-dev.github.io/I-Ws-Dashboard/hypotheses.html?case={eid}" if eid else "https://graupmannj-dev.github.io/I-Ws-Dashboard/hypotheses.html?view=radar",
            "rel_url": f"hypotheses.html?case={eid}" if eid else "hypotheses.html?view=radar",
        })

    # 3. Critical & Active globe events
    top_events: list[dict[str, Any]] = []
    for ev in (atlas.get("globe_events") or []):
        sev = str(ev.get("severity") or "low").lower()
        if sev in {"critical", "active", "high"}:
            txt = " ".join([str(ev.get("title") or ""), str(ev.get("category") or ""), str(ev.get("detail") or "")])
            top_events.append({
                "id": ev.get("id") or "",
                "title": ev.get("title") or "Developing indicator signal",
                "severity": sev,
                "tier_label": ev.get("tier_label") or sev.title(),
                "category": ev.get("category") or "",
                "provider": ev.get("provider") or "",
                "observed_at": ev.get("observed_at") or ev.get("date") or "",
                "regions": _infer_regions(txt),
                "topics": _infer_topics(txt),
                "url": ev.get("url") or "https://graupmannj-dev.github.io/I-Ws-Dashboard/",
            })
        if len(top_events) >= 12:
            break

    # 4. 7-day market & attention shifts from trend_series
    trend_shifts: list[dict[str, Any]] = []
    for ser in ((hv.get("trend_series") or {}).get("global_series") or []):
        pts = [p for p in (ser.get("points") or []) if isinstance(p.get("value"), (int, float))]
        if len(pts) >= 2:
            tail = pts[-7:] if len(pts) >= 7 else pts
            first, last = tail[0], tail[-1]
            change = round(float(last["value"]) - float(first["value"]), 2)
            trend_shifts.append({
                "id": ser.get("id") or "",
                "label": ser.get("label") or "",
                "category": ser.get("category") or "",
                "unit": ser.get("unit") or "",
                "latest_date": last.get("date"),
                "latest_value": last.get("value"),
                "seven_day_change": change,
            })

    # 5. Unified executive summary bullets ("Where: What happened this week")
    def _place_key(label: str) -> str:
        head = str(label or "").split(":", 1)[0].split("—", 1)[0].split("-", 1)[0].strip().lower()
        return head

    biggest_items: list[dict[str, Any]] = []
    seen_places: set[str] = set()
    for m in movers[:4]:
        cur10 = m.get("scale_10")
        d10 = m.get("delta_scale_10")
        if cur10 is None and m["current_score"] is None:
            continue
        title = m["title"].replace(" — ", ": ")
        pk = _place_key(title)
        if pk:
            seen_places.add(pk)
        if d10 is not None and abs(d10) >= 0.1:
            suffix = f" {d10:+.1f} over the last 7 days (now {cur10:+.1f} / 10)"
        else:
            suffix = f": {cur10:+.1f} / 10 ({m['confidence_tier']})"
        prefix = f"{title}: "
        biggest_items.append({
            "prefix": prefix,
            "link_text": "Hypothesis Support Movement",
            "url": m["url"],
            "rel_url": m["rel_url"],
            "suffix": suffix,
            "text": f"{prefix}Hypothesis Support Movement{suffix}",
        })
    for eh in emergent_highlights[:4]:
        if len(biggest_items) >= 6:
            break
        title = eh["title"].replace(" — ", ": ")
        pk = _place_key(title)
        if pk and pk in seen_places:
            continue
        if pk:
            seen_places.add(pk)
        suffix = f" ({eh['trigger_source']})" if eh.get("trigger_source") else ""
        biggest_items.append({
            "prefix": "",
            "link_text": title,
            "url": eh["url"],
            "rel_url": eh["rel_url"],
            "suffix": suffix,
            "text": f"{title}{suffix}",
        })
    for ev in top_events[:4]:
        if len(biggest_items) >= 7:
            break
        title = ev["title"].replace(" — ", ": ")
        pk = _place_key(title)
        if pk and pk in seen_places:
            continue
        if pk:
            seen_places.add(pk)
        biggest_items.append({
            "prefix": "",
            "link_text": title,
            "url": "hypotheses.html?view=radar",
            "rel_url": "hypotheses.html?view=radar",
            "suffix": "",
            "text": title,
        })
    if not biggest_items:
        msg = "No unusual multi-source shifts exceeded alert thresholds this week."
        biggest_items.append({"prefix": msg, "link_text": "", "url": "", "rel_url": "", "suffix": "", "text": msg})
    biggest = [item["text"] for item in biggest_items]

    return {
        "schema": SCHEMA,
        "generated_at": stamp,
        "period_start": period_start,
        "period_end": period_end,
        "period_label": f"7-day roll-up ({period_start} to {period_end})",
        "analyst_approved": False,
        "disclaimer": (
            "CAIRN Sunday Weekly Roll-Up: automated open-source alternative indicator synthesis. "
            "Not a verified conflict forecast or official intelligence warning."
        ),
        "biggest_developments": biggest,
        "biggest_development_items": biggest_items,
        "hypothesis_movers": movers,
        "emergent_highlights": emergent_highlights,
        "top_events": top_events,
        "market_and_attention_shifts": trend_shifts,
        "region_options": REGION_OPTIONS,
        "topic_options": TOPIC_OPTIONS,
    }


def render_email_text(rollup: dict[str, Any], recipient_profile: dict[str, Any] | None = None) -> str:
    """Render clean plain-text weekly roll-up email body."""
    prof = recipient_profile or {}
    lines = [
        f"CAIRN Weekly Roll-Up — {rollup.get('period_label', '')}",
        f"Generated: {rollup.get('generated_at', '')}",
        "",
        "BIGGEST DEVELOPMENTS THIS WEEK",
    ]
    for item in rollup.get("biggest_developments") or []:
        lines.append(f"• {item}")
    lines.append("")

    reg_filter = set(prof.get("regions") or [])
    movers = rollup.get("hypothesis_movers") or []
    filtered = [m for m in movers if not reg_filter or set(m.get("regions") or []) & reg_filter] or movers
    lines.append("HYPOTHESIS SUPPORT & 7-DAY MOVEMENT")
    for m in filtered[:8]:
        sc10 = m.get("scale_10")
        d10 = m.get("delta_scale_10")
        score_str = f"{sc10:+.1f}/10" if isinstance(sc10, (int, float)) else (f"{m['current_score']:+.2f}" if m.get("current_score") is not None else "unassessed")
        delta_str = f" (7d {d10:+.1f})" if isinstance(d10, (int, float)) else ""
        lines.append(f"- {m['title']}: {score_str}{delta_str} | {m.get('confidence_tier', '')} ({m.get('url', '')})")
        if m.get("falsification_criteria"):
            lines.append(f"  Disproved if: {m['falsification_criteria'][:160]}")
    lines.extend([
        "",
        "View live atlas & customize alerts: https://graupmannj-dev.github.io/I-Ws-Dashboard/rollup.html",
        rollup.get("disclaimer", ""),
    ])
    return "\n".join(lines)


def render_email_html(rollup: dict[str, Any], recipient_profile: dict[str, Any] | None = None) -> str:
    """Render clean, email-client-safe HTML summary for the Sunday Weekly Roll-Up."""
    prof = recipient_profile or {}
    esc = html.escape
    b_items = rollup.get("biggest_development_items") or []
    if b_items:
        bullets = "".join(
            f"<li style='margin-bottom:6px'>{esc(str(it.get('prefix') or ''))}"
            + (
                f"<a href='{esc(str(it['url']))}' style='color:#38bdf8'>{esc(str(it.get('link_text') or ''))}</a>"
                if it.get("url") and it.get("link_text") else esc(str(it.get("link_text") or ""))
            )
            + f"{esc(str(it.get('suffix') or ''))}</li>"
            for it in b_items
        )
    else:
        bullets = "".join(
            f"<li style='margin-bottom:6px'>{esc(str(item))}</li>"
            for item in (rollup.get("biggest_developments") or [])
        )
    reg_filter = set(prof.get("regions") or [])
    movers = rollup.get("hypothesis_movers") or []
    filtered = [m for m in movers if not reg_filter or set(m.get("regions") or []) & reg_filter] or movers
    rows = ""
    for m in filtered[:8]:
        sc10 = m.get("scale_10")
        d10 = m.get("delta_scale_10")
        score_str = f"{sc10:+.1f}" if isinstance(sc10, (int, float)) else (f"{m['current_score']:+.2f}" if m.get("current_score") is not None else "—")
        delta_str = f"{d10:+.1f}" if isinstance(d10, (int, float)) else "—"
        url = m.get("url") or "https://graupmannj-dev.github.io/I-Ws-Dashboard/hypotheses.html"
        rows += (
            "<tr>"
            f"<td style='padding:8px;border-bottom:1px solid #1e293b'><a href='{esc(url)}' style='color:#7dd3fc;text-decoration:none'><strong>{esc(m['title'])}</strong></a><br>"
            f"<small style='color:#94a3b8'>{esc(', '.join(m.get('regions') or []))}</small></td>"
            f"<td style='padding:8px;border-bottom:1px solid #1e293b'>{esc(score_str)}</td>"
            f"<td style='padding:8px;border-bottom:1px solid #1e293b'>{esc(delta_str)}</td>"
            f"<td style='padding:8px;border-bottom:1px solid #1e293b'>{esc(m.get('confidence_tier', ''))}</td>"
            "</tr>"
        )
    return (
        "<!doctype html><html><body style='font-family:system-ui,Segoe UI,sans-serif;background:#0b1120;color:#e2e8f0;padding:24px'>"
        "<div style='max-width:680px;margin:0 auto;background:#0f172a;border:1px solid #1e293b;border-radius:10px;padding:22px'>"
        f"<h1 style='margin:0 0 6px;font-size:20px;color:#38bdf8'>CAIRN Sunday Weekly Roll-Up</h1>"
        f"<p style='margin:0 0 16px;color:#94a3b8;font-size:13px'>{esc(rollup.get('period_label', ''))}</p>"
        f"<h2 style='font-size:15px;margin:16px 0 8px'>Biggest Developments This Week</h2><ul style='padding-left:20px;margin:0'>{bullets}</ul>"
        "<h2 style='font-size:15px;margin:20px 0 8px'>Monitored Situations</h2>"
        "<table style='width:100%;border-collapse:collapse;font-size:13px'>"
        "<thead><tr style='text-align:left;color:#94a3b8;border-bottom:1px solid #334155'>"
        "<th style='padding:6px 8px'>Situation</th><th style='padding:6px 8px'>Support</th>"
        "<th style='padding:6px 8px'>7d Move</th><th style='padding:6px 8px'>Evidence Basis</th></tr></thead>"
        f"<tbody>{rows}</tbody></table>"
        "<p style='margin-top:20px;font-size:13px'><a href='https://graupmannj-dev.github.io/I-Ws-Dashboard/rollup.html' "
        "style='color:#38bdf8'>Open Roll-Up &amp; alert settings</a></p>"
        f"<p style='margin-top:12px;font-size:11px;color:#64748b'>{esc(rollup.get('disclaimer', ''))}</p>"
        "</div></body></html>"
    )


def render_rss_feed(rollup: dict[str, Any]) -> str:
    """Emit standard RSS 2.0 XML so readers can also subscribe without email."""
    esc = html.escape
    pub_rfc = dt.datetime.now(UTC).strftime("%a, %d %b %Y %H:%M:%S +0000")
    items_xml: list[str] = []
    for idx, line in enumerate(rollup.get("biggest_developments") or []):
        guid = f"cairn-rollup-{rollup.get('period_end', 'latest')}-{idx}"
        items_xml.append(
            f"<item><title>{esc(line[:140])}</title>"
            f"<link>https://graupmannj-dev.github.io/I-Ws-Dashboard/rollup.html</link>"
            f"<guid isPermaLink='false'>{esc(guid)}</guid>"
            f"<pubDate>{esc(pub_rfc)}</pubDate>"
            f"<description>{esc(line)}</description></item>"
        )
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<rss version="2.0"><channel>'
        '<title>CAIRN Weekly Roll-Up &amp; Alternative Indicator Shifts</title>'
        '<link>https://graupmannj-dev.github.io/I-Ws-Dashboard/rollup.html</link>'
        '<description>Automated weekly highlights and non-traditional early-warning indicator movements.</description>'
        f'<lastBuildDate>{esc(pub_rfc)}</lastBuildDate>'
        f'{"".join(items_xml)}'
        '</channel></rss>\n'
    )


def write_rollup_outputs(
    site_dir: Path,
    atlas_payload: dict[str, Any] | None = None,
    hypothesis_views: dict[str, Any] | None = None,
    prior_scores: dict[str, float] | None = None,
) -> dict[str, Any]:
    """Generate and write weekly_rollup.json and feed.xml into the target site directory."""
    rollup = build_weekly_rollup(atlas_payload, hypothesis_views, prior_scores=prior_scores)
    (site_dir / "weekly_rollup.json").write_text(
        json.dumps(rollup, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    (site_dir / "feed.xml").write_text(render_rss_feed(rollup), encoding="utf-8")
    return rollup
