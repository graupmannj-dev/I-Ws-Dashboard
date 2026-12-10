#!/usr/bin/env python3
"""CAIRN non-RSS public notice web-page change monitor (ChangeDetection-style).

Tracks allowlisted non-RSS public institutional/maritime/aviation pages by hashing
normalized text content across collection runs so silent policy or operational
notice edits are surfaced before traditional news coverage. Never invents
changes on the first baseline capture or during network failures.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import html as html_mod
import json
from pathlib import Path
import re
import urllib.request
from typing import Any

from ops_pipeline import load_json, write_json

UTC = dt.timezone.utc
SCHEMA = "cairn.page-diff-monitor.v1"
USER_AGENT = "CAIRN-Public-Page-Monitor/1.0 (+https://github.com/graupmannj-dev/I-Ws-Dashboard)"
MAX_BYTES = 450_000

MONITORED_PAGES: tuple[dict[str, Any], ...] = (
    {
        "id": "imo_briefings",
        "title": "IMO Maritime Media Briefings",
        "url": "https://www.imo.org/en/MediaCentre/PressBriefings/Pages/default.aspx",
        "domain": "maritime_naval",
        "region": "global",
    },
    {
        "id": "faa_ois",
        "title": "FAA Air Traffic Control System Command Center OIS",
        "url": "https://www.fly.faa.gov/ois/",
        "domain": "gnss_aviation",
        "region": "north_america",
    },
    {
        "id": "nato_newsroom",
        "title": "NATO Official Newsroom",
        "url": "https://www.nato.int/cps/en/natohq/news.htm",
        "domain": "defense_official",
        "region": "europe",
    },
)


def normalize_html_text(raw_html: str) -> str:
    """Strip scripts/styles/tags and volatile clock noise for stable page hashing."""
    cleaned = re.sub(r"<(script|style|noscript)[^>]*>.*?</\1>", " ", raw_html, flags=re.I | re.S)
    cleaned = re.sub(r"<[^>]+>", " ", cleaned)
    cleaned = html_mod.unescape(cleaned)
    # Strip volatile HH:MM:SS timestamps that tick every load without real content change.
    cleaned = re.sub(r"\b\d{1,2}:\d{2}(:\d{2})?\s*(UTC|GMT|EST|EDT|AM|PM)?\b", " ", cleaned, flags=re.I)
    return " ".join(cleaned.split())[:120_000]


def fetch_text(url: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=18) as resp:
        return resp.read(MAX_BYTES).decode("utf-8", errors="replace")


def check_pages(
    state_dir: Path,
    *,
    clock=None,
    fetcher=fetch_text,
    pages: tuple[dict[str, Any], ...] = MONITORED_PAGES,
) -> dict[str, Any]:
    now = (clock or (lambda: dt.datetime.now(UTC)))().astimezone(UTC)
    stamp = now.isoformat().replace("+00:00", "Z")
    out_path = Path(state_dir) / "latest" / "page_diff.json"
    prior = load_json(out_path, {}) if out_path.exists() else {}
    prior_hashes = prior.get("hashes") if isinstance(prior.get("hashes"), dict) else {}

    new_hashes: dict[str, str] = dict(prior_hashes)
    events: list[dict[str, Any]] = []
    errors: list[str] = []

    for page in pages:
        pid = page["id"]
        try:
            raw = fetcher(page["url"])
            norm = normalize_html_text(raw)
            digest = hashlib.sha256(norm.encode("utf-8")).hexdigest()[:24]
            prev = prior_hashes.get(pid)
            new_hashes[pid] = digest
            if prev is None:
                status = "baseline_captured"
            elif prev != digest:
                status = "changed"
            else:
                status = "unchanged"
            events.append({
                "id": pid,
                "title": page["title"],
                "url": page["url"],
                "domain": page["domain"],
                "region": page["region"],
                "status": status,
                "hash": digest,
                "prior_hash": prev,
                "checked_at": stamp,
                "snippet": norm[:280],
            })
        except Exception as exc:
            errors.append(f"{pid}: {type(exc).__name__}")
            events.append({
                "id": pid,
                "title": page["title"],
                "url": page["url"],
                "domain": page["domain"],
                "region": page["region"],
                "status": "unavailable",
                "hash": prior_hashes.get(pid),
                "prior_hash": prior_hashes.get(pid),
                "checked_at": stamp,
                "snippet": "",
            })

    result = {
        "schema": SCHEMA,
        "generated_at": stamp,
        "changed_count": sum(1 for e in events if e["status"] == "changed"),
        "available_count": sum(1 for e in events if e["status"] != "unavailable"),
        "hashes": new_hashes,
        "pages": events,
        "errors": errors,
    }
    write_json(out_path, result)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Check CAIRN allowlisted non-RSS public notice pages for changes.")
    parser.add_argument("--state", required=True, help="State directory path")
    args = parser.parse_args()
    res = check_pages(Path(args.state))
    print(json.dumps({"changed_count": res["changed_count"], "available_count": res["available_count"], "errors": res["errors"]}, indent=2))
