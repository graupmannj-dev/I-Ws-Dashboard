#!/usr/bin/env python3
"""Longitudinal Lead-Time Tracker for CAIRN (Admin-Only Supabase Sink).

Scans pre_news_synthesis + historical_backtesting output from a CAIRN build,
tracks open T0 pre-media detections against subsequent GDELT discovery surges
(T1) to measure real empirical lead hours ahead of mainstream news curves, and
optionally syncs rows into Supabase `public.lead_time_examples` when
SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY are provided in environment variables.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import urllib.error
import urllib.request
from pathlib import Path

UTC = dt.timezone.utc


def _iso(stamp: dt.datetime) -> str:
    return stamp.astimezone(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _parse_ts(value: str | None, fallback: dt.datetime) -> dt.datetime:
    if not isinstance(value, str) or not value.strip():
        return fallback
    try:
        parsed = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=UTC)
        return parsed.astimezone(UTC)
    except ValueError:
        return fallback


def evaluate_lead_times(
    hypothesis_payload: dict,
    existing_rows: list[dict] | None = None,
    *,
    surge_ratio_threshold: float = 1.8,
    now: dt.datetime | None = None,
) -> list[dict]:
    """Compute new pre_news_open detections and T0->T1 confirmed/strong leads."""
    clock = (now or dt.datetime.now(UTC)).astimezone(UTC)
    now_iso = _iso(clock)
    syn = (hypothesis_payload or {}).get("pre_news_synthesis") or {}
    existing_by_fp = {
        str(r.get("fingerprint")): dict(r)
        for r in (existing_rows or [])
        if isinstance(r, dict) and r.get("fingerprint")
    }

    surge_by_country: dict[str, dict] = {}
    for nc in syn.get("narrative_checks") or []:
        if not isinstance(nc, dict):
            continue
        ratio = nc.get("media_share_ratio")
        verdict = str(nc.get("verdict") or "")
        is_surge = (isinstance(ratio, (int, float)) and ratio >= surge_ratio_threshold) or verdict.startswith("corroborated")
        if not is_surge:
            continue
        for c in nc.get("countries") or []:
            cn = str(c or "").strip().lower()
            if cn and cn not in surge_by_country:
                surge_by_country[cn] = nc

    updates: list[dict] = []

    # 1. Resolve open pre-media T0 items against newly arrived GDELT T1 surges
    for fp, row in existing_by_fp.items():
        if row.get("status") != "pre_news_open":
            continue
        country = str(row.get("country") or "").strip().lower()
        surge = surge_by_country.get(country)
        if not surge:
            continue
        t0 = _parse_ts(row.get("first_detected_at"), clock)
        lead_hrs = round(max(0.5, (clock - t0).total_seconds() / 3600.0), 1)
        urls = [u for u in (*(row.get("evidence_urls") or []), *(surge.get("sample_urls") or [])) if u][:6]
        ratio = surge.get("media_share_ratio")
        updates.append({
            "fingerprint": fp,
            "title": str(row.get("title") or "Lead example")[:180],
            "country": country,
            "topic": str(row.get("topic") or "alternative_sensor")[:100],
            "status": "strong_lead" if lead_hrs >= 6.0 else "confirmed_lead",
            "first_detected_at": _iso(t0),
            "mainstream_matched_at": now_iso,
            "lead_hours": lead_hrs,
            "alt_sources": list(row.get("alt_sources") or []),
            "gdelt_status": f"GDELT surged ({ratio if ratio is not None else '—'}x) after CAIRN pre-media alert",
            "gdelt_ratio": float(ratio) if isinstance(ratio, (int, float)) else None,
            "evidence_urls": list(dict.fromkeys(urls)),
            "summary": f"{row.get('summary') or ''} Confirmed +{lead_hrs}h ahead of GDELT surge.".strip()[:420],
            "updated_at": now_iso,
        })

    # 2. Seed newly observed pre_news_divergences as open T0 watches
    for div in syn.get("pre_news_divergences") or []:
        if not isinstance(div, dict):
            continue
        country = str(div.get("country") or "").strip().lower()
        if not country:
            continue
        prov = str(div.get("provider") or "alt").lower()
        title = str(div.get("title") or f"{country.title()} pre-media signal")
        fp = f"pre:{country}:{prov}:{title[:48].lower()}"
        if fp in existing_by_fp:
            continue
        t0_iso = _iso(_parse_ts(div.get("observed_at") or hypothesis_payload.get("generated_at"), clock))
        updates.append({
            "fingerprint": fp,
            "title": title[:180],
            "country": country,
            "topic": prov[:100],
            "status": "pre_news_open",
            "first_detected_at": t0_iso,
            "alt_sources": [prov],
            "gdelt_status": str(div.get("gdelt_status") or "Quiet in GDELT discovery surges")[:200],
            "evidence_urls": [div["source_url"]] if div.get("source_url") else [],
            "summary": str(div.get("reason") or "Alternative signal active while mainstream GDELT is quiet.")[:420],
            "updated_at": now_iso,
        })

    return [
        {
            "fingerprint": r["fingerprint"],
            "title": r["title"],
            "country": r.get("country"),
            "topic": r.get("topic"),
            "status": r["status"],
            "first_detected_at": r["first_detected_at"],
            "mainstream_matched_at": r.get("mainstream_matched_at"),
            "lead_hours": r.get("lead_hours"),
            "alt_sources": r.get("alt_sources") or [],
            "gdelt_status": r.get("gdelt_status"),
            "gdelt_ratio": r.get("gdelt_ratio"),
            "evidence_urls": r.get("evidence_urls") or [],
            "summary": r.get("summary"),
            "updated_at": r["updated_at"],
        }
        for r in updates
    ]


def _supabase_creds(url: str | None = None, service_key: str | None = None) -> tuple[str, str]:
    sb_url = (url or os.environ.get("SUPABASE_URL") or "").strip().rstrip("/")
    sb_key = (
        service_key
        or os.environ.get("SUPABASE_SERVICE_ROLE_KEY")
        or os.environ.get("SUPABASE_SECRET_KEY")
        or ""
    ).strip()
    return sb_url, sb_key


def _supabase_headers(sb_key: str, *, json_body: bool = False, prefer: str | None = None) -> dict[str, str]:
    headers = {
        "apikey": sb_key,
        "Accept": "application/json",
        "User-Agent": "CAIRN-LeadTracker/1.0 (+https://github.com/graupmannj-dev/I-Ws-Dashboard)",
    }
    # Legacy service_role JWTs (eyJ...) go in both apikey & Authorization: Bearer;
    # modern sb_secret_... keys authenticate via apikey alone.
    if not sb_key.startswith("sb_secret_"):
        headers["Authorization"] = f"Bearer {sb_key}"
    if json_body:
        headers["Content-Type"] = "application/json"
    if prefer:
        headers["Prefer"] = prefer
    return headers


def fetch_existing_from_supabase(*, url: str | None = None, service_key: str | None = None) -> list[dict]:
    """Fetch existing lead-time rows from Supabase so scheduled CI can resolve T0->T1 leads."""
    sb_url, sb_key = _supabase_creds(url, service_key)
    if not sb_url or not sb_key:
        return []
    req = urllib.request.Request(
        f"{sb_url}/rest/v1/lead_time_examples?select=fingerprint,title,country,topic,status,first_detected_at,alt_sources,evidence_urls,summary&limit=500",
        headers=_supabase_headers(sb_key),
        method="GET",
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        data = json.loads(resp.read().decode("utf-8"))
        return data if isinstance(data, list) else []


def push_to_supabase(rows: list[dict], *, url: str | None = None, service_key: str | None = None) -> dict:
    """Upsert evaluated lead-time rows into Supabase when admin service credentials exist."""
    sb_url, sb_key = _supabase_creds(url, service_key)
    if not sb_url or not sb_key:
        return {"status": "skipped_no_service_key", "upserted": 0}
    if not rows:
        return {"status": "ok_nothing_to_upsert", "upserted": 0}
    req = urllib.request.Request(
        f"{sb_url}/rest/v1/lead_time_examples?on_conflict=fingerprint",
        data=json.dumps(rows[:50]).encode("utf-8"),
        headers=_supabase_headers(sb_key, json_body=True, prefer="resolution=merge-duplicates,return=minimal"),
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        return {"status": "ok", "http_status": resp.status, "upserted": len(rows[:50])}


def main() -> int:
    ap = argparse.ArgumentParser(description="Evaluate and optionally sync CAIRN lead-time examples.")
    ap.add_argument("--hypotheses", default="_site/hypotheses.json", help="Path to built hypotheses.json")
    ap.add_argument("--push", action="store_true", help="Push results to Supabase when env credentials are set")
    args = ap.parse_args()
    p = Path(args.hypotheses)
    if not p.exists():
        print(f"Hypotheses JSON not found: {p}")
        return 0
    payload = json.loads(p.read_text(encoding="utf-8"))
    try:
        existing = fetch_existing_from_supabase() if args.push else []
        rows = evaluate_lead_times(payload, existing_rows=existing)
        print(f"Evaluated {len(rows)} lead-time candidate(s) (loaded {len(existing)} existing).")
        if args.push:
            res = push_to_supabase(rows)
            print("Supabase sync:", res)
    except urllib.error.HTTPError as exc:
        body = ""
        try:
            body = exc.read().decode("utf-8", errors="replace")[:350]
        except Exception:
            pass
        print(f"Supabase sync HTTP {exc.code}: {body}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
