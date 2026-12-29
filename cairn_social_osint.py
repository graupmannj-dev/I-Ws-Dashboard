#!/usr/bin/env python3
"""CAIRN multi-platform open social/OSINT collector & noise-mitigating clusterer.

Collects strictly unauthenticated public streams from curated Bluesky accounts,
public Telegram channel previews (t.me/s/), and Mastodon/investigative/maritime RSS.
To counter circular reporting, identical reposts and shared external links are
collapsed by information root within (country, domain) clusters rather than
counting raw post volume as independent corroboration.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import html as html_mod
import json
import re
import urllib.parse
import urllib.request
from pathlib import Path
from xml.etree import ElementTree as ET

from cairn_national_sensors import _element_text, _iso, _stamp, xml_parse
from dashboard.world_gazetteer import match_countries_in_text
from ops_pipeline import write_json

UTC = dt.timezone.utc
SCHEMA = "cairn.social-osint-clusters.v1"
ROOT = Path(__file__).resolve().parent
WATCHLIST_PATH = ROOT / "data" / "osint_watchlist.json"
USER_AGENT = "CAIRN-Public-OSINT-Collector/1.0 (+https://github.com/graupmannj-dev/I-Ws-Dashboard)"
MAX_BYTES = 750_000

_THEATER_KEYWORDS = (
    ("iran", ("iran", "tehran", "hormuz", "strait of hormuz", "bandar abbas", "isfahan", "natanz", "иран", "тегеран", "ایران", "تهران", "هرمز")),
    ("israel", ("israel", "tel aviv", "idf", "jerusalem", "haifa", "израиль")),
    ("palestine", ("gaza", "rafah", "khan younis", "west bank", "газа")),
    ("lebanon", ("lebanon", "beirut", "litani", "hezbollah", "ливан", "бейрут")),
    ("syria", ("syria", "damascus", "aleppo", "latakia", "deir ez-zor", "сирия", "дамаск")),
    ("yemen", ("yemen", "houthi", "red sea", "bab el-mandeb", "hodeidah", "aden", "йемен", "красное море")),
    ("ukraine", ("ukraine", "kyiv", "kharkiv", "odesa", "crimea", "kerch", "donetsk", "zaporizhzhia", "dnipro", "украин", "киев", "крым", "одесс", "харків", "україн")),
    ("russia", ("russia", "moscow", "kremlin", "kaliningrad", "belgorod", "kursk", "novorossiysk", "murmansk", "росси", "москв", "белгород", "калининград")),
    ("poland", ("poland", "suwalki", "warsaw", "rzeszow")),
    ("belarus", ("belarus", "minsk", "brest")),
    ("taiwan", ("taiwan", "taipei", "kinmen", "taiwan strait", "penghu", "bashi")),
    ("china", ("china", "pla", "beijing", "south china sea", "second thomas", "scarborough", "sabina shoal")),
    ("philippines", ("philippines", "manila", "west philippine sea")),
    ("south korea", ("south korea", "seoul", "panmunjom", "dmz")),
    ("north korea", ("north korea", "pyongyang", "dprk", "icbm")),
    ("sudan", ("sudan", "khartoum", "darfur", "el fasher", "port sudan", "rsf")),
    ("ethiopia", ("ethiopia", "addis ababa", "tigray", "amhara")),
    ("eritrea", ("eritrea", "asmara", "massawa")),
    ("democratic republic of the congo", ("congo", "drc", "goma", "north kivu", "m23", "kinshasa")),
    ("rwanda", ("rwanda", "kigali")),
    ("myanmar", ("myanmar", "burma", "yangon", "mandalay", "rakhine", "shan state")),
    ("pakistan", ("pakistan", "islamabad", "torkham", "balochistan", "khyber")),
    ("afghanistan", ("afghanistan", "kabul", "kandahar")),
    ("cambodia", ("cambodia", "phnom penh", "preah vihear")),
    ("thailand", ("thailand", "bangkok", "border clash")),
    ("turkey", ("turkey", "türkiye", "ankara", "bosphorus")),
    ("venezuela", ("venezuela", "caracas", "essequibo")),
    ("cuba", ("cuba", "havana", "cuban", "guantanamo", "matanzas", "santiago de cuba", "strait of florida", "куба", "гавана")),
    ("sahel", ("mali", "niger", "burkina faso", "sahel", "bamako", "niamey")),
    ("somalia", ("somalia", "mogadishu", "al-shabaab", "somaliland", "berbera")),
    ("azerbaijan", ("azerbaijan", "armenia", "baku", "yerevan", "caucasus")),
    ("india", ("india", "new delhi", "ladakh", "kashmir", "indian ocean")),
    ("japan", ("japan", "tokyo", "senkaku", "okinawa")),
    ("egypt", ("egypt", "suez", "sinai", "cairo")),
    ("georgia", ("georgia", "tbilisi", "abkhazia", "south ossetia")),
    ("haiti", ("haiti", "port-au-prince")),
)

_DOMAIN_RULES = (
    ("gnss_aviation", ("gps", "gnss", "jamming", "spoofing", "notam", "airspace", "flightradar", "airport", "diverted")),
    ("maritime_naval", ("ship", "vessel", "tanker", "maritime", "strait", "ukmto", "port", "frigate", "submarine", "blockade")),
    ("comms_blackout", ("internet", "blackout", "shutdown", "censorship", "ooni", "netblocks", "bgp", "whatsapp", "telegram", "signal", "outage")),
    ("kinetic_escalation", ("missile", "drone", "airstrike", "strike", "explosion", "shelling", "artillery", "intercepted", "attack", "bombardment")),
    ("border_mobilization", ("troops", "convoy", "deployment", "mobilization", "drill", "exercise", "incursion", "artillery", "border")),
    ("civil_unrest", ("protest", "curfew", "martial", "crackdown", "arrests", "unrest", "riot", "evacuation")),
)


def load_watchlist(path: Path = WATCHLIST_PATH) -> list[dict]:
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    sources = raw.get("sources") if isinstance(raw, dict) else []
    return [s for s in sources if isinstance(s, dict) and s.get("platform") in ("bluesky", "telegram", "rss")]


def _strip_html(raw: str) -> str:
    txt = re.sub(r"<br\s*/?>", " ", str(raw or ""), flags=re.I)
    txt = re.sub(r"<[^>]+>", " ", txt)
    txt = html_mod.unescape(txt)
    return " ".join(txt.split())


def _canonical_external_url(url: str | None) -> str | None:
    if not isinstance(url, str) or not url.startswith("https://") or len(url) > 1500:
        return None
    p = urllib.parse.urlsplit(url)
    if not p.hostname or p.username or p.password:
        return None
    if p.hostname in ("t.me", "telegram.me", "bsky.app"):
        return None
    clean_path = p.path.rstrip("/") or "/"
    return f"https://{p.hostname.lower()}{clean_path}"


def _extract_first_external_url(raw_text: str) -> str | None:
    for match in re.findall(r"https://[^\s\"'<>]+", str(raw_text or "")):
        cleaned = _canonical_external_url(match.rstrip(".,;:)]}"))
        if cleaned:
            return cleaned
    return None


def _tokens(text: str) -> set[str]:
    words = re.findall(r"[a-z0-9]{4,}", text.lower())
    stop = {"that", "this", "with", "from", "have", "been", "were", "will", "about", "after", "near", "reports", "reported", "breaking", "update", "according"}
    return {w for w in words if w not in stop}


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def _http_get(url: str, accept: str = "*/*") -> str:
    p = urllib.parse.urlsplit(url)
    if p.scheme != "https" or p.username or p.password or not p.hostname:
        raise ValueError("Invalid HTTPS URL")
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": accept})
    with urllib.request.urlopen(req, timeout=12) as resp:
        raw = resp.read(MAX_BYTES + 1)
        if len(raw) > MAX_BYTES:
            raise ValueError("Feed payload exceeded cap")
        return raw.decode("utf-8", errors="replace")


def parse_bluesky_feed(data: dict, source: dict, cutoff: dt.datetime, clock: dt.datetime) -> list[dict]:
    feed = data.get("feed") if isinstance(data, dict) else None
    if not isinstance(feed, list):
        return []
    out = []
    handle = source["handle"]
    for item in feed:
        if not isinstance(item, dict):
            continue
        # Discount blind reposts unless no original commentary exists
        reason = item.get("reason") or {}
        if isinstance(reason, dict) and reason.get("$type", "").endswith("#reasonRepost"):
            continue
        post = item.get("post") or {}
        rec = post.get("record") or {}
        ts = _stamp(rec.get("createdAt"))
        if ts is None or ts < cutoff or ts > clock + dt.timedelta(minutes=5):
            continue
        text = " ".join(str(rec.get("text") or "").split())
        if len(text) < 28:
            continue
        embed = post.get("embed") or {}
        ext_uri = ((embed.get("external") or {}).get("uri") if isinstance(embed, dict) else None)
        if not ext_uri and isinstance(embed, dict) and isinstance(embed.get("record"), dict):
            ext_uri = (((embed["record"].get("embeds") or [{}])[0]).get("external") or {}).get("uri")
        uri = str(post.get("uri") or "")
        rkey = uri.rsplit("/", 1)[-1] if "/" in uri else hashlib.sha256(text.encode()).hexdigest()[:12]
        post_url = f"https://bsky.app/profile/{handle}/post/{rkey}"
        out.append({
            "source_id": source["id"],
            "source_name": source.get("name") or handle,
            "platform": "bluesky",
            "region": source.get("region") or "global",
            "domain_hint": source.get("domain") or "conflict",
            "published_at": _iso(ts),
            "post_url": post_url,
            "external_root": _canonical_external_url(ext_uri) or _extract_first_external_url(text),
            "text": text[:600],
        })
    return out


def parse_telegram_html(html_text: str, source: dict, cutoff: dt.datetime, clock: dt.datetime) -> list[dict]:
    channel = source["handle"]
    # Split cleanly at message wrapper boundaries
    blocks = re.split(r'<div[^>]+class="tgme_widget_message\b', html_text)[1:]
    out = []
    for blk in blocks[-25:]:
        m_id = re.search(rf'data-post="{re.escape(channel)}/(\d+)"', blk, re.I)
        m_ts = re.search(r'<time[^>]+datetime="([^"]+)"', blk)
        m_txt = re.search(r'<div[^>]+class="tgme_widget_message_text[^"]*"[^>]*>(.*?)</div>', blk, re.S)
        if not m_id or not m_ts or not m_txt:
            continue
        ts = _stamp(m_ts.group(1))
        if ts is None or ts < cutoff or ts > clock + dt.timedelta(minutes=5):
            continue
        # Collect external hrefs inside message HTML
        ext_root = None
        for href in re.findall(r'href="(https://[^"]+)"', m_txt.group(1)):
            c = _canonical_external_url(href)
            if c:
                ext_root = c
                break
        text = _strip_html(m_txt.group(1))
        # Skip boilerplate channel signatures / promos under 30 chars
        if len(text) < 30:
            continue
        out.append({
            "source_id": source["id"],
            "source_name": source.get("name") or channel,
            "platform": "telegram",
            "region": source.get("region") or "global",
            "domain_hint": source.get("domain") or "conflict",
            "published_at": _iso(ts),
            "post_url": f"https://t.me/{channel}/{m_id.group(1)}",
            "external_root": ext_root or _extract_first_external_url(text),
            "text": text[:600],
        })
    return out


def parse_rss_xml(raw_xml: str, source: dict, cutoff: dt.datetime, clock: dt.datetime) -> list[dict]:
    root = xml_parse(raw_xml.encode("utf-8", errors="replace"))
    out = []
    items = root.findall(".//item") or root.findall(".//{http://www.w3.org/2005/Atom}entry") or root.findall(".//entry")
    if not items:
        # Handle RDF (RSS 1.0 like AllAfrica)
        items = root.findall(".//{http://purl.org/rss/1.0/}item")
    for item in items[:25]:
        title = _element_text(item, "title")
        desc = _element_text(item, "description") or _element_text(item, "summary")
        pub_raw = (
            _element_text(item, "pubDate")
            or _element_text(item, "published")
            or _element_text(item, "updated")
            or _element_text(item, "date")
        )
        link = _element_text(item, "link")
        if not link:
            for ch in item:
                if ch.tag.rsplit("}", 1)[-1] == "link" and ch.attrib.get("href"):
                    link = ch.attrib["href"]
                    break
        ts = _stamp(pub_raw)
        if ts is None or ts < cutoff or ts > clock + dt.timedelta(minutes=5):
            continue
        if isinstance(link, str) and link.startswith("http://") and "allafrica.com" not in link:
            link = "https://" + link[len("http://"):]
        if not isinstance(link, str) or not link.startswith("https://"):
            continue
        body = _strip_html(f"{title}. {desc}" if desc else title)
        if len(body) < 28:
            continue
        out.append({
            "source_id": source["id"],
            "source_name": source.get("name") or source["id"],
            "platform": "rss",
            "region": source.get("region") or "global",
            "domain_hint": source.get("domain") or "geopolitics",
            "published_at": _iso(ts),
            "post_url": link,
            "external_root": _canonical_external_url(link),
            "text": body[:600],
        })
    return out


_WIRE_DATELINE_RE = re.compile(
    r"(?:By\s+[A-Z][^.;]{2,60}?\s+)?"
    r"\b[A-Z][A-Z\s.'-]{2,28},\s*(?:(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?\s+\d{1,2}\s*)?"
    r"\((?:Reuters|AP|AFP|dpa|Bloomberg|UPI|Xinhua|TASS|EFE)\)\s*[-–—:]*",
)


def _strip_wire_datelines(text: str) -> str:
    """Remove wire-service bureau datelines (e.g. 'BUENOS AIRES, Dec 25 (Reuters) –') before geo-tagging."""
    return _WIRE_DATELINE_RE.sub(" ", str(text or "")).strip()


_TARGET_PREP_RX = r"(?:in|on|against|off|over|near|into|toward|towards|around|across)"


def _tag_item(item: dict) -> tuple[list[str], str]:
    clean_text = _strip_wire_datelines(item["text"])
    low = clean_text.lower()
    scores: dict[str, tuple[int, int]] = {}
    def _record_country(cname: str, kws: tuple[str, ...], case_sensitive: bool = False) -> None:
        text_src = clean_text if case_sensitive else low
        total_hits = 0
        prep_hits = 0
        first_pos = len(text_src)
        for k in kws:
            if any(ord(ch) > 127 for ch in k):
                pos = text_src.find(k)
                if pos != -1:
                    total_hits += text_src.count(k)
                    first_pos = min(first_pos, pos)
            else:
                pat = k if case_sensitive else rf"\b{re.escape(k)}\b"
                flags = 0 if case_sensitive else re.I
                matches = list(re.finditer(pat, text_src, flags))
                if matches:
                    total_hits += len(matches)
                    first_pos = min(first_pos, matches[0].start())
                    prep_hits += len(re.findall(rf"\b{_TARGET_PREP_RX}\s+(?:the\s+)?(?:{pat})", text_src, flags))
        if total_hits > 0:
            score = prep_hits * 3 + total_hits
            prev = scores.get(cname)
            if prev is None or (score, -first_pos) > (prev[0], -prev[1]):
                scores[cname] = (score, first_pos)

    for cname, kws in _THEATER_KEYWORDS:
        _record_country(cname, kws)
    for gcountry in match_countries_in_text(clean_text):
        _record_country(gcountry, (gcountry,))
        scores.setdefault(gcountry, (1, len(clean_text)))
    if re.search(r"\bU\.?S\.?(?=\W|$)", clean_text):
        _record_country("united states of america", (r"\bU\.?S\.?(?=\W|$)",), case_sensitive=True)
    countries = [c for c, _ in sorted(scores.items(), key=lambda kv: (-kv[1][0], kv[1][1]))]
    domain = "general_geopolitical"
    for dname, kws in _DOMAIN_RULES:
        if any(re.search(rf"\b{re.escape(k)}\b", low) for k in kws):
            domain = dname
            break
    if domain == "general_geopolitical" and item.get("domain_hint") in ("maritime", "aviation", "cyber_comms"):
        domain = (
            "maritime_naval" if item["domain_hint"] == "maritime" else
            "gnss_aviation" if item["domain_hint"] == "aviation" else
            "comms_blackout"
        )
    return countries[:4], domain


_BOILERPLATE_RE = re.compile(
    r"(?:subscribe now for exclusive|click the link in bio|sponsored post|"
    r"use promo code|in summary,\s+as an ai|delve into the complexities of|"
    r"it is important to note that in today's rapidly evolving)",
    re.I,
)


def is_boilerplate_or_slop(text: str) -> bool:
    """Lightweight template/AI-boilerplate hygiene filter to curb synthetic noise."""
    return bool(_BOILERPLATE_RE.search(text or ""))


def synthesize_social_clusters(posts: list[dict], *, generated_at: str) -> dict:
    """Group social posts into noise-filtered, root-deduplicated theater/domain clusters."""
    buckets: dict[tuple[str, str], list[dict]] = {}
    tagged_count = 0
    boilerplate_filtered = 0
    for item in posts:
        if is_boilerplate_or_slop(item.get("text", "")):
            boilerplate_filtered += 1
            continue
        countries, domain = _tag_item(item)
        if not countries:
            continue
        tagged_count += 1
        toks = _tokens(item["text"])
        enriched = {**item, "domain": domain, "tokens": toks}
        for cname in countries:
            buckets.setdefault((cname, domain), []).append(enriched)

    clusters = []
    for (cname, domain), items in buckets.items():
        # Root & similarity deduplication: collapse circular reposts to 1 distinct claim
        distinct_claims: list[dict] = []
        seen_urls: set[str] = set()
        for it in sorted(items, key=lambda x: x["published_at"], reverse=True):
            ext = it.get("external_root")
            if ext and ext in seen_urls:
                continue
            dup = any(_jaccard(it["tokens"], cl["tokens"]) >= 0.50 for cl in distinct_claims)
            if dup:
                continue
            if ext:
                seen_urls.add(ext)
            distinct_claims.append(it)

        platforms = sorted({x["platform"] for x in items})
        sources = sorted({x["source_id"] for x in items})
        regions = sorted({x["region"] for x in items})
        # Discount single-source non-specific chatter unless corroborated across platforms or multiple independent claims
        if len(distinct_claims) == 1 and len(sources) == 1 and domain == "general_geopolitical":
            continue

        quality = (
            "multi_platform_corroborated" if len(platforms) >= 2 or (len(distinct_claims) >= 2 and len(sources) >= 2)
            else "single_platform_multi_source" if len(sources) >= 2
            else "single_source_early_lead"
        )
        score = round(len(platforms) * 2.0 + len(distinct_claims) * 1.25 + len(sources) * 0.5, 2)
        lead = distinct_claims[0]
        cid_raw = f"{cname}:{domain}"
        clusters.append({
            "id": "osint:" + hashlib.sha256(cid_raw.encode()).hexdigest()[:14],
            "country": cname,
            "domain": domain,
            "signal_quality": quality,
            "platforms": platforms,
            "platform_count": len(platforms),
            "independent_claims_count": len(distinct_claims),
            "raw_mentions_collapsed": len(items),
            "distinct_sources_count": len(sources),
            "source_regions": regions,
            "score": score,
            "latest_at": lead["published_at"],
            "headline": f"{cname.title()} ({domain.replace('_', ' ')}): {lead['text'][:150]}",
            "lead_url": lead["post_url"],
            "claims": [
                {
                    "source_name": c["source_name"],
                    "platform": c["platform"],
                    "published_at": c["published_at"],
                    "post_url": c["post_url"],
                    "external_root": c["external_root"],
                    "summary": c["text"][:220],
                }
                for c in distinct_claims[:5]
            ],
            "analyst_approved": False,
        })

    clusters.sort(key=lambda c: (-c["score"], -c["platform_count"], c["latest_at"]), reverse=False)
    clusters.sort(key=lambda c: (-c["score"], -c["platform_count"]))
    return {
        "schema": SCHEMA,
        "generated_at": generated_at,
        "summary": {
            "raw_recent_posts": len(posts),
            "boilerplate_filtered": boilerplate_filtered,
            "geo_tagged_posts": tagged_count,
            "clusters_count": len(clusters[:50]),
            "multi_platform_clusters": sum(c["platform_count"] >= 2 for c in clusters[:50]),
        },
        "clusters": clusters[:50],
    }


def collect(state: Path, *, clock=None, fetcher=None, watchlist_path: Path = WATCHLIST_PATH) -> dict:
    now = (clock or (lambda: dt.datetime.now(UTC)))().astimezone(UTC)
    cutoff = now - dt.timedelta(hours=48)
    roster = load_watchlist(watchlist_path)
    posts: list[dict] = []
    health_sources: dict[str, dict] = {}
    ok_count = 0

    for src in roster:
        sid = src["id"]
        plat = src["platform"]
        if plat == "bluesky":
            url = "https://public.api.bsky.app/xrpc/app.bsky.feed.getAuthorFeed?" + urllib.parse.urlencode({"actor": src["handle"], "limit": 8})
            accept = "application/json"
        elif plat == "telegram":
            url = f"https://t.me/s/{urllib.parse.quote(src['handle'])}"
            accept = "text/html"
        else:
            url = src["url"]
            accept = "application/rss+xml, application/atom+xml, application/xml, text/xml"

        try:
            body = fetcher(url) if fetcher else _http_get(url, accept=accept)
            if plat == "bluesky":
                data = json.loads(body) if isinstance(body, str) else body
                parsed = parse_bluesky_feed(data, src, cutoff, now)
            elif plat == "telegram":
                parsed = parse_telegram_html(body, src, cutoff, now)
            else:
                parsed = parse_rss_xml(body, src, cutoff, now)
            posts.extend(parsed)
            ok_count += 1
            health_sources[sid] = {"status": "collected", "platform": plat, "recent_posts": len(parsed), "url": url}
        except Exception as exc:
            health_sources[sid] = {"status": "unavailable", "platform": plat, "error": f"{type(exc).__name__}: {str(exc)[:140]}", "url": url}

    payload = synthesize_social_clusters(posts, generated_at=_iso(now))
    payload["source_roster_count"] = len(roster)
    payload["sources_ok"] = ok_count
    state = Path(state)
    health_report = {
        "schema": SCHEMA,
        "mode": "osint_social",
        "checked_at": _iso(now),
        "status": "collected" if ok_count == len(roster) else "partial" if ok_count > 0 else "unavailable",
        "source_queries_attempted": len(roster),
        "source_queries_ok": ok_count,
        "clusters_emitted": payload["summary"]["clusters_count"],
        "raw_recent_posts": len(posts),
        "sources": health_sources,
        "operational_warning_approved": False,
    }
    write_json(state / "health" / "osint_social.json", health_report)
    if ok_count > 0:
        write_json(state / "latest" / "osint_social_clusters.json", payload)
    return payload


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state", type=Path, required=True)
    args = parser.parse_args()
    out = collect(args.state)
    print(json.dumps(out["summary"], indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
