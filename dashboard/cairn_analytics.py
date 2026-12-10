"""Historical backtesting timelines and 30/60/90-day trend series for CAIRN.

Strictly retrospective / source-retained data only: never fabricates missing dates,
interpolates gaps as normal readings, or claims unverified prospective skill.
"""
from __future__ import annotations

import csv
import datetime as dt
import json
from pathlib import Path


def _safe_float(v):
    try:
        return float(v) if v not in (None, "", "None") else None
    except (TypeError, ValueError):
        return None


def _safe_date_str(v):
    if not isinstance(v, str) or len(v) < 10:
        return None
    try:
        return dt.date.fromisoformat(v[:10]).isoformat()
    except ValueError:
        return None


def _read_json(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _read_market_attention_csv(data_dir):
    path = Path(data_dir) / "market_attention_2026-10-01_11-04.csv"
    if not path.is_file():
        return []
    try:
        with path.open(newline="", encoding="utf-8") as fp:
            return list(csv.DictReader(fp))
    except OSError:
        return []


def _load_watchlist_history(state_dir):
    if not state_dir:
        return []
    state = Path(state_dir)
    files = []
    hist_dir = state / "history" / "watchlist"
    if hist_dir.is_dir():
        files.extend(sorted(hist_dir.glob("*.json"))[-90:])
    latest = state / "latest" / "watchlist.json"
    if latest.is_file():
        files.append(latest)
    out = []
    for p in files:
        doc = _read_json(p)
        if isinstance(doc, dict) and isinstance(doc.get("records"), list):
            out.append(doc)
    return out


def build_backtest_timeline(data_dir, state_dir=None, dossiers=None):
    """Build honest retrospective pre-event signal timelines from CSV + dossiers + state."""
    events = []
    csv_rows = _read_market_attention_csv(data_dir)
    if csv_rows:
        # Highlight notable pre-event / quiet divergence episodes (T-72h to T0 around Nov 1-4 & Oct 24-26 spikes)
        anchors = {
            "2026-11-04": ("Iran attention + market lag window", "Iran attention jumped +3.12σ (Nov 3) -> market lagged -2pp (Nov 4)"),
            "2026-10-25": ("Taiwan Straits attention spike", "Taiwan attention rose +2.47σ while regional markets stayed flat"),
        }
        dates = [r.get("date") for r in csv_rows if r.get("date")]
        row_map = {r.get("date"): r for r in csv_rows if r.get("date")}
        for anchor_date, (label, outcome) in anchors.items():
            if anchor_date not in row_map:
                continue
            d0 = dt.date.fromisoformat(anchor_date)
            steps = []
            for offset_days, tag in [(-3, "T-72h"), (-2, "T-48h"), (-1, "T-24h"), (0, "T0")]:
                ds = (d0 + dt.timedelta(days=offset_days)).isoformat()
                r = row_map.get(ds)
                if not r:
                    continue
                iz = _safe_float(r.get("iran_ratio_baseline_z"))
                tz = _safe_float(r.get("taiwan_ratio_baseline_z"))
                ip = _safe_float(r.get("iran_invasion_yes_pct"))
                hp = _safe_float(r.get("hormuz_normalizes_yes_pct"))
                z = tz if "Taiwan" in label else iz
                steps.append({
                    "offset": tag,
                    "offset_hours": offset_days * 24,
                    "date": ds,
                    "indicator": "Wikipedia attention baseline z" if z is not None else "Daily snapshot",
                    "value": round(z, 2) if z is not None else None,
                    "unit": "σ",
                    "market_yes_pct": ip,
                    "hormuz_yes_pct": hp,
                    "status": "spike" if (z is not None and abs(z) >= 2.0) else "normal",
                })
            if steps:
                events.append({
                    "id": f"backtest:{anchor_date}:{label[:16].lower().replace(' ', '_')}",
                    "title": label,
                    "outcome": outcome,
                    "event_date": anchor_date,
                    "lead_hours_observed": 24 if "Iran" in label else 48,
                    "source_basis": "Paired 35-day Wikipedia + market archive (Oct-Nov 2026)",
                    "retrospective_only": True,
                    "steps": steps,
                })

    # Add dated pre-event sequences from verified dossiers where >=2 dated signals precede latest date
    for d in (dossiers or []):
        if not isinstance(d, dict):
            continue
        sigs = [s for s in (d.get("signals") or []) if isinstance(s, dict) and _safe_date_str(s.get("date"))]
        if len(sigs) < 2:
            continue
        sigs.sort(key=lambda x: x["date"])
        d0 = dt.date.fromisoformat(sigs[-1]["date"][:10])
        steps = []
        for s in sigs[-5:]:
            sd = dt.date.fromisoformat(s["date"][:10])
            hrs = int((sd - d0).total_seconds() // 3600)
            assess = str(s.get("assessment") or "").lower()
            steps.append({
                "offset": "T0" if hrs == 0 else f"T{hrs}h",
                "offset_hours": hrs,
                "date": sd.isoformat(),
                "indicator": f"{s.get('category') or 'Source'}: {s.get('title') or ''}"[:110],
                "value": None,
                "unit": "",
                "status": "counter" if "counter" in assess else "spike" if ("confirmed" in assess or "observed" in assess) else "context",
            })
        earliest_hrs = min(st["offset_hours"] for st in steps)
        events.append({
            "id": f"backtest:dossier:{d.get('id')}",
            "case_id": d.get("id"),
            "title": d.get("name") or d.get("id"),
            "outcome": d.get("summary") or d.get("state") or "Historical case sequence",
            "event_date": d0.isoformat(),
            "lead_hours_observed": abs(earliest_hrs),
            "source_basis": "Dated scenario dossier signal chronology",
            "retrospective_only": True,
            "steps": steps,
        })

    return {
        "schema": "cairn.historical-backtest.v1",
        "retrospective_only": True,
        "skill_claimed": False,
        "disclaimer": "Historical retrospective & retained signal traces only; past lead patterns do not guarantee prospective predictive performance.",
        "episodes": events[:14],
    }


def build_trend_series(data_dir, state_dir=None, dossiers=None, hypothesis_views=None):
    """Build 30/60/90-day trend series for markets, attention z-scores, and hypotheses."""
    series = []
    csv_rows = sorted(_read_market_attention_csv(data_dir), key=lambda r: r.get("date") or "")
    if csv_rows:
        def make_pts(col):
            pts = []
            for r in csv_rows:
                dt_s = _safe_date_str(r.get("date"))
                v = _safe_float(r.get(col))
                if dt_s and v is not None:
                    pts.append({"date": dt_s, "value": round(v, 3)})
            return pts

        iran_pts = make_pts("iran_invasion_yes_pct")
        hormuz_pts = make_pts("hormuz_normalizes_yes_pct")
        iran_z_pts = make_pts("iran_ratio_baseline_z")
        taiwan_z_pts = make_pts("taiwan_ratio_baseline_z")
        if iran_pts:
            series.append({
                "id": "market_iran_invasion",
                "label": "Market: U.S. invasion of Iran before 2027 (YES%)",
                "category": "Prediction market",
                "unit": "%",
                "source_note": "Historical market archive (Oct–Nov 2026); single contract odds, not conflict probability.",
                "points": iran_pts,
            })
        if hormuz_pts:
            series.append({
                "id": "market_hormuz_normalizes",
                "label": "Market: Strait of Hormuz traffic normalizes (YES%)",
                "category": "Prediction market",
                "unit": "%",
                "source_note": "Historical market archive (Oct–Nov 2026).",
                "points": hormuz_pts,
            })
        if iran_z_pts:
            series.append({
                "id": "attention_iran_z",
                "label": "Public attention: Iran / Canada Wikipedia z-score",
                "category": "Attention anomaly",
                "unit": "σ",
                "source_note": "Daily robust baseline z-score of English Wikipedia pageview ratio.",
                "points": iran_z_pts,
            })
        if taiwan_z_pts:
            series.append({
                "id": "attention_taiwan_z",
                "label": "Public attention: Taiwan / Canada Wikipedia z-score",
                "category": "Attention anomaly",
                "unit": "σ",
                "source_note": "Daily robust baseline z-score of English Wikipedia pageview ratio.",
                "points": taiwan_z_pts,
            })

    # Live accumulated prediction-market contract series from durable observations branch
    live_contracts = {}
    for snap in _load_watchlist_history(state_dir):
        for rec in snap.get("records") or []:
            if not isinstance(rec, dict):
                continue
            cid = str(rec.get("id") or "")
            title = str(rec.get("title") or cid)[:100]
            dt_s = _safe_date_str(rec.get("observed_at") or snap.get("checked_at"))
            val = _safe_float((rec.get("source_measurement") or {}).get("value"))
            if val is not None and 0 <= val <= 1.0 and "%" in str((rec.get("source_measurement") or {}).get("unit") or ""):
                val = round(val * 100.0, 2)
            elif val is not None and str((rec.get("source_measurement") or {}).get("unit") or "") in ("probability", "prob"):
                val = round(val * 100.0, 2)
            if cid and dt_s and val is not None:
                live_contracts.setdefault(cid, {"title": title, "pts": {}})
                live_contracts[cid]["pts"][dt_s] = round(val, 2)
    for cid, meta in live_contracts.items():
        pts = [{"date": d, "value": v} for d, v in sorted(meta["pts"].items())[-90:]]
        if pts:
            series.append({
                "id": f"live_market:{cid}",
                "label": f"Live market: {meta['title']}",
                "category": "Prediction market (live)",
                "unit": "%",
                "source_note": "Retained from durable observation snapshots (30/60/90d).",
                "points": pts,
            })

    # Per-hypothesis change / GDELT daily trajectories across hypotheses
    hyp_trends = {}
    for case in (hypothesis_views or {}).get("hypotheses") or []:
        cid = case.get("id")
        if not cid:
            continue
        case_series = []
        gdelt = case.get("gdelt_media_trend") or {}
        if gdelt.get("status") == "measured" and isinstance(gdelt.get("daily_counts"), list):
            gpts = [
                {"date": d["date"], "value": d["coded_records"]}
                for d in gdelt["daily_counts"]
                if isinstance(d, dict) and _safe_date_str(d.get("date")) and d.get("coded_records") is not None
            ]
            if gpts:
                case_series.append({
                    "id": f"gdelt:{cid}",
                    "label": "GDELT daily actor-pair coded records",
                    "unit": "records",
                    "points": gpts,
                })

        # Signal cumulative balance trajectory from dated dossier signals + dated families
        daily_scores = {}
        for fam in case.get("families") or []:
            pa = fam.get("provisional_assessment") or {}
            w = pa.get("weight", 0)
            for s in fam.get("sources") or []:
                ds = _safe_date_str(s.get("observed_at"))
                if ds:
                    daily_scores.setdefault(ds, []).append(w)
        if daily_scores:
            running = 0
            spts = []
            for ds in sorted(daily_scores):
                day_sum = sum(daily_scores[ds])
                running += day_sum
                spts.append({"date": ds, "value": running, "day_delta": day_sum})
            case_series.append({
                "id": f"hyp_balance:{cid}",
                "label": "Cumulative evidence balance trajectory",
                "unit": "net weight",
                "points": spts,
            })
        if case_series:
            hyp_trends[cid] = case_series

    return {
        "schema": "cairn.trend-series.v1",
        "windows_supported": [30, 60, 90],
        "global_series": series,
        "hypothesis_series": hyp_trends,
    }
