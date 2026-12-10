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
        movers.append({
            "id": cid,
            "title": case.get("title") or cid,
            "hypothesis": case.get("hypothesis") or "",
            "regions": _infer_regions(combined_text, cid),
            "topics": _infer_topics(combined_text),
            "current_score": round(score, 3) if score is not None else None,
            "prior_score": round(float(prev), 3) if isinstance(prev, (int, float)) else None,
            "delta_score": delta,
            "abs_delta": abs(delta) if delta is not None else 0.0,
            "score_basis": score_basis,
            "support_count": pb.get("support_count", 0),
            "contradict_count": pb.get("contradict_count", 0),
            "confidence_tier": cf.get("confidence_tier") or "Provisional — Unverified",
            "falsification_criteria": cf.get("falsification_criteria") or case.get("next_discriminators") or "",
            "url": f"https://graupmannj-dev.github.io/I-Ws-Dashboard/hypotheses.html?case={cid}",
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
        emergent_highlights.append({
            "id": eh.get("id") or "",
            "title": eh.get("title") or "Emergent signal cluster",
            "tier": eh.get("tier") or "watch",
            "tier_label": eh.get("tier_label") or "Watch",
            "trigger_source": eh.get("trigger_source") or "Multi-stream convergence",
            "hypothesis_primary": eh.get("hypothesis_primary") or "",
            "confidence_tier": eh.get("confidence_tier") or "Provisional",
            "falsification_criteria": eh.get("falsification_criteria") or "",
            "regions": _infer_regions(txt),
            "topics": _infer_topics(txt),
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

    # 5. Unified executive summary bullets ("Biggest things that happened this week")
    biggest: list[str] = []
    for m in movers[:3]:
        if m["delta_score"] is not None and abs(m["delta_score"]) >= 0.05:
            direction = "toward H1" if m["delta_score"] > 0 else "toward H2/routine"
            biggest.append(
                f"{m['title']}: evidence balance shifted {m['delta_score']:+.2f} {direction} (now {m['current_score']:+.2f}, {m['confidence_tier']})."
            )
        elif m["current_score"] is not None:
            biggest.append(
                f"{m['title']}: working evidence score {m['current_score']:+.2f} ({m['support_count']} supporting vs {m['contradict_count']} contradicting; {m['confidence_tier']})."
            )
    for eh in emergent_highlights[:2]:
        biggest.append(f"Emergent [{eh['tier_label']}]: {eh['title']} ({eh['trigger_source']}).")
    for ev in top_events[:3]:
        if len(biggest) < 7:
            biggest.append(f"{ev['tier_label']} signal: {ev['title']} ({ev['provider'] or ev['category']}).")
    if not biggest:
        biggest.append("Routine baseline monitoring window; no elevated multi-source shifts exceeded alert thresholds.")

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
    lines.append("HYPOTHESIS DIRECTION & MOVERS")
    for m in filtered[:8]:
        score_str = f"{m['current_score']:+.2f}" if m.get("current_score") is not None else "unassessed"
        delta_str = f" (Δ {m['delta_score']:+.2f})" if m.get("delta_score") is not None else ""
        lines.append(f"- {m['title']}: score {score_str}{delta_str} | {m.get('confidence_tier', '')}")
        if m.get("falsification_criteria"):
            lines.append(f"  Falsifier: {m['falsification_criteria'][:160]}")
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
    bullets = "".join(
        f"<li style='margin-bottom:6px'>{esc(str(item))}</li>"
        for item in (rollup.get("biggest_developments") or [])
    )
    reg_filter = set(prof.get("regions") or [])
    movers = rollup.get("hypothesis_movers") or []
    filtered = [m for m in movers if not reg_filter or set(m.get("regions") or []) & reg_filter] or movers
    rows = ""
    for m in filtered[:8]:
        score_str = f"{m['current_score']:+.2f}" if m.get("current_score") is not None else "—"
        delta_str = f"{m['delta_score']:+.2f}" if m.get("delta_score") is not None else "—"
        rows += (
            "<tr>"
            f"<td style='padding:8px;border-bottom:1px solid #1e293b'><strong>{esc(m['title'])}</strong><br>"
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
        f"<p style='margin:0 0 16px;color:#94a3b8;font-size:13px'>{esc(rollup.get('period_label', ''))} · Generated {esc(rollup.get('generated_at', ''))}</p>"
        f"<h2 style='font-size:15px;margin:16px 0 8px'>Biggest Developments This Week</h2><ul style='padding-left:20px;margin:0'>{bullets}</ul>"
        "<h2 style='font-size:15px;margin:20px 0 8px'>Hypothesis Movers</h2>"
        "<table style='width:100%;border-collapse:collapse;font-size:13px'>"
        "<thead><tr style='text-align:left;color:#94a3b8;border-bottom:1px solid #334155'>"
        "<th style='padding:6px 8px'>Hypothesis</th><th style='padding:6px 8px'>Score</th>"
        "<th style='padding:6px 8px'>7d Δ</th><th style='padding:6px 8px'>Confidence</th></tr></thead>"
        f"<tbody>{rows}</tbody></table>"
        "<p style='margin-top:20px;font-size:13px'><a href='https://graupmannj-dev.github.io/I-Ws-Dashboard/rollup.html' "
        "style='color:#38bdf8'>Open interactive Roll-Up &amp; update your alert preferences</a></p>"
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
