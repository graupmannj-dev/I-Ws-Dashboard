"""CAIRN pre-news irregular indicator adapters (OONI, GPSJam GNSS, Frankfurter FX).

Free, unauthenticated, source-identified public feeds designed to surface
structural/informational anomalies prior to mainstream media saturation.
Zero paid APIs, zero fabricated incident GPS, and explicit missingness.
"""
from __future__ import annotations

import csv
import datetime as dt
import io
import json
import math
import re
import statistics
import urllib.parse
from statistics import median
from pathlib import Path
from xml.etree import ElementTree as ET

from cairn_national_sensors import _element_text, _entries, _iso, _stamp
from dashboard.world_gazetteer import match_countries_in_text

ROOT = Path(__file__).resolve().parent
CORRIDORS_PATH = ROOT / "data" / "gpsjam_corridors.json"
H3_RES1_PATH = ROOT / "data" / "h3_res1_centers.json"

PRENEWS_MODES = ("ooni", "gpsjam", "fx_stress", "gdacs", "wiki_chokepoint_revs", "voidly_censorship", "phantom_airspace")
PRENEWS_SCOPE = {
    "ooni": "OONI 7-day aggregated censorship anomaly rates across WhatsApp, Telegram, Signal, and NEWS web probes by country; probe-sample dependent",
    "gpsjam": "GPSJam daily H3-res4 ADS-B GNSS interference ratios across 12 strategic corridors and global daily manifest; aircraft-density dependent, not military intent",
    "fx_stress": "Frankfurter/ECB daily USD FX reference moves across 12 emerging/strategic currencies vs 20-day robust baseline; official ECB daily fixing, not intraday stress",
    "gdacs": "UN/EC JRC GDACS global natural-hazard RSS catalog (earthquakes, cyclones, floods, fires, volcanoes); environmental context control, not conflict indicator",
    "wiki_chokepoint_revs": "English Wikipedia revision velocity on 13 strategic maritime chokepoint & border articles; public editing burst signal, not verified military activity",
    "voidly_censorship": "Voidly Censorship Index (CC BY 4.0, OONI-derived): country-level internet blocking & censorship risk scores across 119+ countries; shares underlying OONI probe lineage",
    "phantom_airspace": "Phantom Tide public restricted/special-use airspace crossing telemetry (open API, attribution: Phantom Tide / James Sawyer); transponder-dependent, not verified military intent",
}

CHOKEPOINT_ARTICLES = {
    "Strait_of_Hormuz": ("iran", 26.57, 56.25),
    "Bab-el-Mandeb": ("yemen", 12.58, 43.33),
    "Suwałki_Gap": ("poland", 54.10, 22.93),
    "Kinmen": ("taiwan", 24.44, 118.38),
    "Kaliningrad": ("russia", 54.71, 20.45),
    "Taiwan_Strait": ("taiwan", 24.00, 119.50),
    "Second_Thomas_Shoal": ("philippines", 9.75, 115.86),
    "Panmunjom": ("south korea", 37.96, 126.68),
    "Kerch_Strait": ("ukraine", 45.30, 36.60),
    "Port_Sudan": ("sudan", 19.62, 37.22),
    "Windward_Passage": ("cuba", 20.00, -74.00),
    "Straits_of_Florida": ("cuba", 24.00, -81.50),
    "Guantanamo_Bay": ("cuba", 19.90, -75.15),
}

_FX_COUNTRY = {
    "TRY": ("TR", "Türkiye"),
    "BRL": ("BR", "Brazil"),
    "MXN": ("MX", "Mexico"),
    "KRW": ("KR", "South Korea"),
    "PLN": ("PL", "Poland"),
    "ZAR": ("ZA", "South Africa"),
    "IDR": ("ID", "Indonesia"),
    "PHP": ("PH", "Philippines"),
    "ILS": ("IL", "Israel"),
    "HUF": ("HU", "Hungary"),
    "INR": ("IN", "India"),
    "CNY": ("CN", "China"),
}

_CORRIDOR_CACHE: dict | None = None
_H3_RES1_CACHE: dict | None = None


def _load_h3_res1() -> dict:
    global _H3_RES1_CACHE
    if _H3_RES1_CACHE is not None:
        return _H3_RES1_CACHE
    try:
        raw = json.loads(H3_RES1_PATH.read_text(encoding="utf-8"))
        cells = raw.get("cells") if isinstance(raw, dict) else {}
    except (OSError, ValueError):
        cells = {}
    _H3_RES1_CACHE = cells if isinstance(cells, dict) else {}
    return _H3_RES1_CACHE


def _res4_to_res1(hex_str: str) -> str | None:
    """Convert an H3 res-4 hex index to its res-1 parent string via pure bitwise math."""
    try:
        val = int(hex_str, 16)
    except ValueError:
        return None
    if ((val >> 52) & 0xF) != 4:
        return None
    parent = (val & ~(0xF << 52)) | (1 << 52) | ((1 << 42) - 1)
    return format(parent, "x")


def _load_corridors() -> dict:
    global _CORRIDOR_CACHE
    if _CORRIDOR_CACHE is not None:
        return _CORRIDOR_CACHE
    try:
        raw = json.loads(CORRIDORS_PATH.read_text(encoding="utf-8"))
        corridors = raw.get("corridors") if isinstance(raw, dict) else {}
    except (OSError, ValueError):
        corridors = {}
    hex_map: dict[str, list[str]] = {}
    for zid, meta in (corridors or {}).items():
        if not isinstance(meta, dict):
            continue
        for hx in meta.get("hexes") or []:
            hex_map.setdefault(str(hx).lower(), []).append(zid)
    _CORRIDOR_CACHE = {"corridors": corridors or {}, "hex_map": hex_map}
    return _CORRIDOR_CACHE


def urls(mode: str, now: dt.datetime) -> list[str]:
    today = now.astimezone(dt.timezone.utc).date()
    if mode == "ooni":
        since = (today - dt.timedelta(days=7)).isoformat()
        until = (today + dt.timedelta(days=1)).isoformat()
        base = "https://api.ooni.io/api/v1/aggregation?"
        urls_list = [
            base + urllib.parse.urlencode({
                "test_name": test_name,
                "since": since,
                "until": until,
                "axis_x": "probe_cc",
            })
            for test_name in ("whatsapp", "telegram", "signal")
        ]
        urls_list.append(
            base + urllib.parse.urlencode({
                "test_name": "web_connectivity",
                "category_code": "NEWS",
                "since": since,
                "until": until,
                "axis_x": "probe_cc",
            })
        )
        return urls_list
    if mode == "gpsjam":
        d1 = (today - dt.timedelta(days=1)).isoformat()
        d2 = (today - dt.timedelta(days=2)).isoformat()
        return [
            "https://gpsjam.org/data/manifest.csv",
            f"https://gpsjam.org/data/merged/{d1}-h3_4.csv",
            f"https://gpsjam.org/data/merged/{d2}-h3_4.csv",
        ]
    if mode == "fx_stress":
        start = (today - dt.timedelta(days=38)).isoformat()
        end = today.isoformat()
        ccys = ",".join(sorted(_FX_COUNTRY))
        return [f"https://api.frankfurter.app/{start}..{end}?from=USD&to={ccys}"]
    if mode == "gdacs":
        return ["https://www.gdacs.org/xml/rss.xml"]
    if mode == "wiki_chokepoint_revs":
        out = []
        for title in CHOKEPOINT_ARTICLES:
            qs = urllib.parse.urlencode({
                "action": "query",
                "titles": title,
                "prop": "revisions",
                "rvprop": "timestamp|ids|size",
                "rvlimit": 30,
                "format": "json",
            })
            out.append("https://en.wikipedia.org/w/api.php?" + qs)
        return out
    if mode == "voidly_censorship":
        return ["https://api.voidly.ai/data/censorship-index.json"]
    if mode == "phantom_airspace":
        return ["https://phantom.labs.jamessawyer.co.uk/api/public/aircraft/restricted-airspace-crossings?hours=24&limit=80&include_meta=true"]
    raise ValueError(f"Unsupported pre-news mode: {mode}")


def _test_name_from_url(url: str) -> str:
    qs = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)
    val = (qs.get("test_name") or ["whatsapp"])[0]
    cat = (qs.get("category_code") or [""])[0]
    if val == "web_connectivity" and cat == "NEWS":
        return "news_web"
    return val if val in ("whatsapp", "telegram", "signal", "web_connectivity") else "whatsapp"


def adapt_ooni(data, checked, url, entry):
    if not isinstance(data, dict) or not isinstance(data.get("result"), list):
        raise ValueError("OONI aggregation API response schema mismatch")
    test_name = _test_name_from_url(url)
    rows = data["result"]
    if len(rows) > 500:
        raise ValueError("OONI country aggregation exceeded bounded size")
    flagged = []
    for item in rows:
        if not isinstance(item, dict):
            continue
        cc = str(item.get("probe_cc") or "").upper().strip()
        if not re.fullmatch(r"[A-Z]{2}", cc):
            continue
        total = item.get("measurement_count")
        anom = item.get("anomaly_count") or 0
        conf = item.get("confirmed_count") or 0
        if not isinstance(total, (int, float)) or isinstance(total, bool) or total < 25:
            continue
        if not isinstance(anom, (int, float)) or not isinstance(conf, (int, float)):
            continue
        ratio = max(0.0, min(1.0, float(anom + conf) / float(total)))
        if ratio < 0.25:
            continue
        flagged.append((ratio, int(total), int(anom), int(conf), cc))

    flagged.sort(key=lambda t: (-t[0], -t[1], t[4]))
    out = []
    for ratio, total, anom, conf, cc in flagged[:40]:
        pct = round(ratio * 100.0, 1)
        rid = f"{test_name}:{cc}"
        explorer_url = f"https://explorer.ooni.org/chart/mat?probe_cc={cc}&test_name={test_name}"
        row = entry(
            "ooni",
            rid,
            f"OONI {cc} {test_name} probe anomaly {pct:.1f}% ({anom + conf}/{total})",
            explorer_url,
            checked,
            event_at=checked.astimezone(dt.timezone.utc).isoformat().replace("+00:00", "Z"),
            published=checked.astimezone(dt.timezone.utc).isoformat().replace("+00:00", "Z"),
            kind="network_censorship_measurement",
            geo={
                "key": f"country:{cc}",
                "kind": "country_code",
                "label": cc,
                "precision": "provider_reported_country",
                "latitude": None,
                "longitude": None,
                "verified_iso": True,
            },
            source_scope=PRENEWS_SCOPE["ooni"],
            measurement={
                "name": "ooni_probe_anomaly_ratio",
                "value": round(ratio, 4),
                "unit": "ratio",
                "test_name": test_name,
                "probe_cc": cc,
                "measurement_count": total,
                "anomaly_count": anom,
                "confirmed_count": conf,
                "baseline_status": "not_calibrated",
            },
        )
        if row:
            out.append(row)
    return out


def _adapt_gpsjam_manifest(raw_text: str, checked: dt.datetime, url: str, entry):
    reader = csv.DictReader(io.StringIO(raw_text))
    if not reader.fieldnames or "date" not in reader.fieldnames or "num_bad_aircraft_hexes" not in reader.fieldnames:
        raise ValueError("GPSJam manifest CSV schema mismatch")
    series = []
    for row in reader:
        day = str(row.get("date") or "").strip()
        val_s = str(row.get("num_bad_aircraft_hexes") or "").strip()
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", day):
            continue
        try:
            d = dt.date.fromisoformat(day)
            val = int(val_s)
        except ValueError:
            continue
        if d > checked.date() or val < 0:
            continue
        suspect = str(row.get("suspect") or "").strip().lower() == "true"
        series.append((day, val, suspect))
    if not series:
        raise ValueError("GPSJam manifest returned no dated rows")
    series.sort(key=lambda x: x[0])
    latest_day, latest_val, is_suspect = series[-1]
    hist = [float(v) for _, v, s in series[-29:-1] if not s]
    rz = None
    if len(hist) >= 14:
        med = statistics.median(hist)
        mad = statistics.median(abs(x - med) for x in hist)
        scale = max(1.4826 * mad, 1.0)
        rz = (latest_val - med) / scale
    stamp_str = (
        latest_day + "T23:59:00Z" if latest_day < checked.date().isoformat()
        else checked.astimezone(dt.timezone.utc).isoformat().replace("+00:00", "Z")
    )
    row = entry(
        "gpsjam",
        f"manifest:{latest_day}",
        f"GPSJam global manifest {latest_day}: {latest_val} bad-aircraft hexes",
        "https://gpsjam.org/data/manifest.csv",
        checked,
        event_at=stamp_str,
        published=stamp_str,
        kind="gnss_global_manifest_aggregate",
        geo={
            "key": "global:gpsjam",
            "kind": "global_aggregate",
            "label": "Global GNSS index",
            "precision": "global_summary_not_location",
            "latitude": None,
            "longitude": None,
            "verified_iso": False,
        },
        source_scope=PRENEWS_SCOPE["gpsjam"],
        measurement={
            "name": "gpsjam_global_bad_hexes",
            "value": latest_val,
            "unit": "h3_res4_hexes",
            "period": latest_day,
            "suspect_flag": is_suspect,
            "robust_z_vs_28d": round(rz, 2) if rz is not None else None,
            "baseline_status": "trailing_28d_robust_z" if rz is not None else "not_calibrated",
        },
    )
    return [row] if row else []


def adapt_gpsjam(data, checked, url, entry):
    if not isinstance(data, str) or not data.strip():
        raise ValueError("GPSJam expected CSV text payload")
    if url.endswith("manifest.csv"):
        return _adapt_gpsjam_manifest(data, checked, url, entry)

    m = re.search(r"(\d{4}-\d{2}-\d{2})-h3_4\.csv$", url)
    day = m.group(1) if m else checked.date().isoformat()
    try:
        day_date = dt.date.fromisoformat(day)
    except ValueError as exc:
        raise ValueError("Invalid GPSJam CSV date") from exc
    if day_date > checked.date() or (checked.date() - day_date).days > 10:
        raise ValueError("GPSJam daily CSV outside currency window")

    reader = csv.DictReader(io.StringIO(data))
    need = {"hex", "count_good_aircraft", "count_bad_aircraft"}
    if not reader.fieldnames or not need.issubset(set(reader.fieldnames)):
        raise ValueError("GPSJam H3 CSV schema mismatch")

    lookup = _load_corridors()
    corridors = lookup["corridors"]
    hex_map = lookup["hex_map"]
    if not corridors:
        raise ValueError("GPSJam strategic corridor lookup unavailable")

    stats = {
        zid: {"good": 0, "bad": 0, "hexes": 0, "jam_hexes": 0}
        for zid in corridors
    }
    unmapped_stats: dict[str, dict] = {}
    h3_res1 = _load_h3_res1()
    row_count = 0
    for row in reader:
        row_count += 1
        hx = str(row.get("hex") or "").strip().lower()
        try:
            good = int(row["count_good_aircraft"])
            bad = int(row["count_bad_aircraft"])
        except (ValueError, KeyError, TypeError):
            continue
        if good < 0 or bad < 0:
            continue
        targets = hex_map.get(hx)
        if targets:
            for zid in targets:
                s = stats[zid]
                s["hexes"] += 1
                s["good"] += good
                s["bad"] += bad
                if bad >= 2 and (good + bad) >= 5 and (bad / (good + bad)) >= 0.10:
                    s["jam_hexes"] += 1
        elif h3_res1 and bad >= 2 and (good + bad) >= 5 and (bad / (good + bad)) >= 0.08:
            r1 = _res4_to_res1(hx)
            if r1 and r1 in h3_res1:
                u = unmapped_stats.setdefault(r1, {"good": 0, "bad": 0, "jam_hexes": 0})
                u["good"] += good
                u["bad"] += bad
                u["jam_hexes"] += 1

    if row_count == 0:
        raise ValueError("GPSJam daily H3 CSV contained no rows")

    stamp = (
        day + "T23:59:00Z" if day < checked.date().isoformat()
        else checked.astimezone(dt.timezone.utc).isoformat().replace("+00:00", "Z")
    )
    out = []
    for zid, s in stats.items():
        tot = s["good"] + s["bad"]
        if tot < 20:
            continue
        pct = round(100.0 * s["bad"] / tot, 2)
        meta = corridors[zid]
        row = entry(
            "gpsjam",
            f"corridor:{zid}:{day}",
            f"{meta['label']}: GPS interference — {pct:.1f}% of flights affected ({s['jam_hexes']} areas)",
            f"https://gpsjam.org/?lat={meta['lat']}&lon={meta['lon']}&z=4&date={day}",
            checked,
            event_at=stamp,
            published=stamp,
            kind="gnss_corridor_interference",
            geo={
                "key": f"corridor:{zid}",
                "kind": "strategic_gnss_corridor",
                "label": meta["label"],
                "precision": "corridor_h3_centroid_not_incident",
                "latitude": meta["lat"],
                "longitude": meta["lon"],
                "verified_iso": False,
            },
            source_scope=PRENEWS_SCOPE["gpsjam"],
            measurement={
                "name": "gpsjam_bad_aircraft_pct",
                "value": pct,
                "unit": "percent",
                "period": day,
                "corridor_id": zid,
                "case_id": meta.get("case_id"),
                "bad_aircraft": s["bad"],
                "total_aircraft": tot,
                "active_hexes": s["hexes"],
                "jam_hexes": s["jam_hexes"],
                "baseline_status": "not_calibrated",
            },
        )
        if row:
            out.append(row)

    # Surface dynamic global H3 GNSS anomalies anywhere outside the 12 corridors
    dyn_candidates = []
    for r1, u in unmapped_stats.items():
        tot = u["good"] + u["bad"]
        if tot < 30 or u["jam_hexes"] < 2 or u["bad"] < 15:
            continue
        pct = round(100.0 * u["bad"] / tot, 2)
        if pct < 8.0:
            continue
        cell = h3_res1[r1]
        dyn_candidates.append((pct, u["jam_hexes"], r1, u, tot, cell))
    dyn_candidates.sort(key=lambda t: (-t[1], -t[0], t[2]))
    per_country_dyn: dict[str, int] = {}
    emitted_dyn = 0
    for pct, jhex, r1, u, tot, cell in dyn_candidates:
        cname = cell.get("country")
        if cname:
            if per_country_dyn.get(cname, 0) >= 2:
                continue
            per_country_dyn[cname] = per_country_dyn.get(cname, 0) + 1
        area_lbl = f"{cname.title()} ({cell['lat']:.1f}, {cell['lon']:.1f})" if cname else f"Sector ({cell['lat']:.1f}, {cell['lon']:.1f})"
        row = entry(
            "gpsjam",
            f"dyn_res1:{r1}:{day}",
            f"{area_lbl}: GPS interference — {pct:.1f}% of flights affected ({jhex} areas)",
            f"https://gpsjam.org/?lat={cell['lat']}&lon={cell['lon']}&z=5&date={day}",
            checked,
            event_at=stamp,
            published=stamp,
            kind="gnss_dynamic_global_cluster",
            geo={
                "key": f"h3res1:{r1}",
                "kind": "dynamic_gnss_h3_cell",
                "label": area_lbl,
                "country": cname,
                "precision": "h3_res1_cell_centroid_not_incident",
                "latitude": cell["lat"],
                "longitude": cell["lon"],
                "verified_iso": False,
            },
            source_scope=PRENEWS_SCOPE["gpsjam"],
            measurement={
                "name": "gpsjam_bad_aircraft_pct",
                "value": pct,
                "unit": "percent",
                "period": day,
                "h3_res1": r1,
                "country": cname,
                "bad_aircraft": u["bad"],
                "total_aircraft": tot,
                "active_hexes": jhex,
                "jam_hexes": jhex,
                "baseline_status": "dynamic_unmapped_excursion",
            },
        )
        if row:
            out.append(row)
            emitted_dyn += 1
            if emitted_dyn >= 20:
                break
    return out


def adapt_fx_stress(data, checked, url, entry):
    if not isinstance(data, dict) or not isinstance(data.get("rates"), dict):
        raise ValueError("Frankfurter FX time-series schema mismatch")
    rates_by_day = data["rates"]
    days = sorted(
        d for d in rates_by_day
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(d)) and str(d) <= checked.date().isoformat()
    )
    if len(days) < 3:
        raise ValueError("Frankfurter FX time-series requires >= 3 trading days")
    latest_day = days[-1]
    prev_day = days[-2]
    latest_stamp = latest_day + "T00:00:00Z"

    movers = []
    for ccy, (iso2, cname) in _FX_COUNTRY.items():
        series = []
        for d in days:
            v = (rates_by_day.get(d) or {}).get(ccy)
            if isinstance(v, (int, float)) and not isinstance(v, bool) and v > 0:
                series.append((d, float(v)))
        if len(series) < 3 or series[-1][0] != latest_day or series[-2][0] != prev_day:
            continue
        cur_rate = series[-1][1]
        prev_rate = series[-2][1]
        pct_1d = ((cur_rate - prev_rate) / prev_rate) * 100.0
        pct_hist = [
            ((series[i][1] - series[i - 1][1]) / series[i - 1][1]) * 100.0
            for i in range(1, len(series) - 1)
        ][-20:]
        rz = None
        if len(pct_hist) >= 10:
            med = statistics.median(pct_hist)
            mad = statistics.median(abs(x - med) for x in pct_hist)
            scale = max(1.4826 * mad, 0.15)
            rz = (pct_1d - med) / scale
        movers.append((abs(rz) if rz is not None else abs(pct_1d), pct_1d, rz, ccy, iso2, cname, cur_rate))

    if not movers:
        raise ValueError("Frankfurter FX response had no comparable currency series")

    movers.sort(key=lambda t: (-t[0], -abs(t[1]), t[3]))
    significant = [m for m in movers if abs(m[1]) >= 1.5 or (m[2] is not None and abs(m[2]) >= 2.5)]
    chosen = significant if significant else movers[:2]

    out = []
    for _, pct_1d, rz, ccy, iso2, cname, cur_rate in chosen[:12]:
        z_txt = f" ({rz:+.2f}σ)" if rz is not None else ""
        row = entry(
            "fx_stress",
            f"{ccy}:{latest_day}",
            f"ECB FX USD/{ccy} {pct_1d:+.2f}% on {latest_day}{z_txt} — {cname}",
            "https://www.frankfurter.app/",
            checked,
            event_at=latest_stamp,
            published=latest_stamp,
            kind="fx_daily_move",
            geo={
                "key": f"country:{iso2}",
                "kind": "country_code",
                "label": iso2,
                "precision": "national_currency_scope_not_incident",
                "latitude": None,
                "longitude": None,
                "verified_iso": True,
            },
            source_scope=PRENEWS_SCOPE["fx_stress"],
            measurement={
                "name": "fx_usd_daily_pct_move",
                "value": round(pct_1d, 3),
                "unit": "percent",
                "currency": ccy,
                "country_name": cname,
                "spot_rate": round(cur_rate, 6),
                "period": latest_day,
                "robust_z": round(rz, 2) if rz is not None else None,
                "baseline_status": "trailing_20d_robust_z" if rz is not None else "not_calibrated",
            },
        )
        if row:
            out.append(row)
    return out


def adapt_gdacs(data, checked, url, entry):
    if not isinstance(data, ET.Element):
        raise ValueError("GDACS adapter expected parsed RSS Element")
    items = _entries(data)
    cutoff = checked - dt.timedelta(days=7)
    rank_map = {"Red": 0, "Orange": 1, "Green": 2}
    candidates = []
    for item in items:
        title = _element_text(item, "title")
        guid = _element_text(item, "guid") or _element_text(item, "eventid") or title[:40]
        published = _stamp(
            _element_text(item, "datemodified")
            or _element_text(item, "pubDate")
            or _element_text(item, "fromdate")
        )
        if not title or not guid or published is None:
            continue
        if published > checked + dt.timedelta(minutes=5) or published < cutoff:
            continue
        alert = _element_text(item, "alertlevel") or "Green"
        etype = _element_text(item, "eventtype") or "HZ"
        country = _element_text(item, "country")
        point_txt = _element_text(item, "point")
        lat, lon = None, None
        if point_txt and " " in point_txt:
            parts = point_txt.split()
            try:
                la, lo = float(parts[0]), float(parts[1])
                if -90 <= la <= 90 and -180 <= lo <= 180 and math.isfinite(la) and math.isfinite(lo):
                    lat, lon = round(la, 4), round(lo, 4)
            except ValueError:
                pass
        cap_url = _element_text(item, "cap")
        link_url = _element_text(item, "link")
        src_url = url
        for cand in (cap_url, link_url):
            if cand.startswith("https://www.gdacs.org/"):
                src_url = cand
                break
            if cand.startswith("http://www.gdacs.org/"):
                src_url = "https://" + cand[len("http://"):]
                break
        candidates.append((rank_map.get(alert, 3), -published.timestamp(), {
            "guid": guid, "title": title, "published": published, "alert": alert,
            "etype": etype, "country": country, "lat": lat, "lon": lon, "url": src_url,
        }))

    if items and not candidates:
        raise ValueError("GDACS RSS contained no validated current hazard items")

    candidates.sort(key=lambda x: (x[0], x[1]))
    out = []
    for _, _, item in candidates[:35]:
        geo = {
            "kind": "source_reported_hazard_centroid",
            "latitude": item["lat"],
            "longitude": item["lon"],
            "precision": "source_supplied_point_only" if item["lat"] is not None else "unlocated",
            "label": item["country"] or None,
            "key": None,
            "verified_iso": False,
        }
        row = entry(
            "gdacs",
            item["guid"],
            f"GDACS {item['alert']} {item['etype']}: {item['title']}",
            item["url"],
            checked,
            event_at=_iso(item["published"]),
            published=_iso(item["published"]),
            kind="natural_hazard_control",
            geo=geo,
            source_scope=PRENEWS_SCOPE["gdacs"],
            measurement={
                "name": "gdacs_alert_level",
                "value": 3 if item["alert"] == "Red" else 2 if item["alert"] == "Orange" else 1,
                "unit": "gdacs_severity_tier",
                "alert_level": item["alert"],
                "event_type": item["etype"],
                "country": item["country"],
                "baseline_status": "not_calibrated",
            },
        )
        if row:
            out.append(row)
    return out


_WIKI_CRISIS_HINTS = re.compile(
    r"\b(?:conflicts?|wars?|crisis|crises|protests?|coups?|elections?|blockades?|straits?|borders?|"
    r"missiles?|sanctions?|outages?|blackouts?|attacks?|strikes?|shipping|cyber|embargos?|embargoes|"
    r"rebellions?|insurgenc(?:y|ies)|ceasefires?|unrest|clashes)\b",
    re.I,
)


def dynamic_wiki_top_urls(now: dt.datetime) -> list[str]:
    """Return Wikimedia free daily Top Pageviews endpoint URL for global dynamic interest spikes."""
    d = (now.astimezone(dt.timezone.utc).date() - dt.timedelta(days=1))
    return [f"https://wikimedia.org/api/rest_v1/metrics/pageviews/top/en.wikipedia/all-access/{d.year:04d}/{d.month:02d}/{d.day:02d}"]


def adapt_wiki_top_pageviews(data, checked, url, entry):
    """Extract geo-attributed geopolitical/crisis pages from global Wikipedia Top Pageviews."""
    items = data.get("items") if isinstance(data, dict) else None
    if not isinstance(items, list) or not items:
        return []
    articles = items[0].get("articles") if isinstance(items[0], dict) else None
    if not isinstance(articles, list):
        return []
    out = []
    day = checked.date().isoformat()
    for art in articles[:350]:
        if not isinstance(art, dict):
            continue
        title = str(art.get("article") or "")
        if not title or title.startswith(("Main_Page", "Special:", "Wikipedia:", "Portal:", "File:")) or title.isdigit():
            continue
        readable = title.replace("_", " ")
        countries = match_countries_in_text(readable)
        if not countries:
            continue
        if not _WIKI_CRISIS_HINTS.search(readable) and readable.lower() not in countries:
            continue
        views = int(art.get("views") or 0)
        if views < 20000:
            continue
        cname = next((c for c in countries if c != "united states of america"), countries[0])
        wiki_url = f"https://en.wikipedia.org/wiki/{urllib.parse.quote(title, safe='()_-')}"
        row = entry(
            "wiki_chokepoint_revs",
            f"trending:{title.lower()}:{day}",
            f"Wiki global top views ({readable}): {views:,} daily views — {cname.title()}",
            wiki_url,
            checked,
            event_at=_iso(checked),
            published=_iso(checked),
            kind="encyclopedia_dynamic_global_attention",
            geo={
                "key": f"wiki:{title.lower()}",
                "kind": "dynamic_trending_article",
                "label": readable,
                "country": cname,
                "precision": "textual_subject_country_only",
                "latitude": None,
                "longitude": None,
                "verified_iso": False,
            },
            source_scope=PRENEWS_SCOPE["wiki_chokepoint_revs"],
            measurement={
                "name": "wikipedia_daily_top_views",
                "value": views,
                "unit": "views_24h",
                "rank": art.get("rank"),
                "country": cname,
                "baseline_status": "global_top_pageviews_dynamic",
            },
        )
        if row:
            out.append(row)
        if len(out) >= 20:
            break
    return out


def adapt_wiki_chokepoint_revs(data, checked, url, entry):
    if not isinstance(data, dict) or not isinstance((data.get("query") or {}).get("pages"), dict):
        raise ValueError("Wikipedia revisions API schema mismatch")
    qs = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)
    req_title = (qs.get("titles") or [""])[0]
    pages = data["query"]["pages"]
    page = next(iter(pages.values()), {})
    revs = page.get("revisions") if isinstance(page, dict) else None
    if not isinstance(revs, list):
        raise ValueError("Wikipedia revisions missing revision list")

    c24 = checked - dt.timedelta(hours=24)
    c72 = checked - dt.timedelta(hours=72)
    c30 = checked - dt.timedelta(days=30)
    edits_24h = 0
    edits_72h = 0
    edits_30d = 0
    latest_ts = None
    for rev in revs:
        if not isinstance(rev, dict):
            continue
        ts = _stamp(rev.get("timestamp"))
        if ts is None or ts > checked + dt.timedelta(minutes=5):
            continue
        if latest_ts is None or ts > latest_ts:
            latest_ts = ts
        if ts >= c24:
            edits_24h += 1
        if ts >= c72:
            edits_72h += 1
        if ts >= c30:
            edits_30d += 1

    canonical_title = str(page.get("title") or req_title or "Chokepoint").replace(" ", "_")
    meta = CHOKEPOINT_ARTICLES.get(req_title) or CHOKEPOINT_ARTICLES.get(canonical_title) or (None, None, None)
    country, lat, lon = meta
    wiki_url = f"https://en.wikipedia.org/wiki/{urllib.parse.quote(canonical_title, safe='()_-')}"
    row = entry(
        "wiki_chokepoint_revs",
        f"{canonical_title}:{checked.date().isoformat()}",
        f"Wiki edits ({canonical_title.replace('_', ' ')}): {edits_24h} in 24h ({edits_72h} in 72h)",
        wiki_url,
        checked,
        event_at=_iso(latest_ts) if latest_ts else _iso(checked),
        published=_iso(latest_ts) if latest_ts else _iso(checked),
        kind="encyclopedia_chokepoint_edit_velocity",
        geo={
            "key": f"chokepoint:{canonical_title.lower()}",
            "kind": "strategic_chokepoint_article",
            "label": canonical_title.replace("_", " "),
            "country": country,
            "precision": "strategic_chokepoint_centroid",
            "latitude": lat,
            "longitude": lon,
            "verified_iso": False,
        },
        source_scope=PRENEWS_SCOPE["wiki_chokepoint_revs"],
        measurement={
            "name": "wikipedia_article_edits_24h",
            "value": edits_24h,
            "unit": "revisions_24h",
            "edits_24h": edits_24h,
            "edits_72h": edits_72h,
            "edits_30d_sample": edits_30d,
            "country": country,
            "baseline_status": "not_calibrated",
        },
    )
    return [row] if row else []


def adapt_voidly_censorship(data, checked, url, entry):
    if not isinstance(data, dict) or not isinstance(data.get("countries"), list):
        raise ValueError("Voidly Censorship Index API schema mismatch")
    rows = data["countries"]
    if len(rows) > 300:
        raise ValueError("Voidly country list exceeded bounded size")
    out = []
    for item in rows:
        if not isinstance(item, dict):
            continue
        cc = str(item.get("code") or "").upper().strip()
        if not re.fullmatch(r"[A-Z]{2}", cc):
            continue
        score = item.get("score")
        level = str(item.get("level") or "").lower().strip()
        shrunk = item.get("shrunkRate")
        samples = item.get("samples") or 0
        if not isinstance(score, (int, float)) or isinstance(score, bool):
            continue
        if score < 40 and level not in ("high", "critical", "severe"):
            continue
        blocked = [str(b) for b in (item.get("blocked") or []) if isinstance(b, str)][:8]
        ts = _stamp(item.get("ingestionAsOf") or data.get("dataAsOf") or data.get("generated_at_utc")) or checked
        cname = str(item.get("country") or cc).strip()[:60]
        blocked_txt = ", ".join(blocked) if blocked else "general connectivity"
        row = entry(
            "voidly_censorship",
            f"{cc}:{checked.date().isoformat()}",
            f"Voidly Censorship Index: {cname} ({cc}) score {int(score)}/100 ({level or 'elevated'}; {blocked_txt})",
            f"https://voidly.ai/censorship-index#{cc}",
            checked,
            event_at=_iso(ts),
            published=_iso(ts),
            kind="censorship_index_measurement_ooni_derived",
            geo={
                "key": f"country:{cc}",
                "kind": "country_level_censorship_index",
                "label": f"{cname} ({cc})",
                "precision": "country_level_probe_cohort",
                "latitude": None,
                "longitude": None,
                "verified_iso": False,
            },
            source_scope=PRENEWS_SCOPE["voidly_censorship"],
            measurement={
                "name": "voidly_censorship_index_score",
                "value": float(score),
                "unit": "score_0_100",
                "shrunk_rate": round(float(shrunk), 4) if isinstance(shrunk, (int, float)) else None,
                "samples": int(samples) if isinstance(samples, (int, float)) else 0,
                "level": level or "elevated",
                "trend": str(item.get("trend") or "unknown")[:30],
                "blocked": blocked,
                "license": "CC BY 4.0",
                "shared_lineage": "ooni",
                "baseline_status": "not_calibrated",
            },
        )
        if row:
            # Explicit shared lineage with raw OONI probes to prevent double counting.
            row["information_root"] = f"ooni_derived:voidly:{cc}"
            out.append(row)
    return sorted(out, key=lambda r: r["source_measurement"]["value"], reverse=True)[:40]


def adapt_phantom_airspace(data, checked, url, entry):
    if not isinstance(data, dict) or not isinstance(data.get("crossings"), list):
        raise ValueError("Phantom Tide airspace crossings API schema mismatch")
    rows = data["crossings"]
    if len(rows) > 250:
        raise ValueError("Phantom Tide crossings exceeded bounded size")
    out = []
    for item in rows[:80]:
        if not isinstance(item, dict):
            continue
        eid = str(item.get("event_id") or "").strip()[:160]
        who = item.get("who") if isinstance(item.get("who"), dict) else {}
        what = item.get("what") if isinstance(item.get("what"), dict) else {}
        airspace = what.get("airspace") if isinstance(what.get("airspace"), dict) else {}
        where = item.get("where") if isinstance(item.get("where"), dict) else {}
        lat, lon = where.get("lat"), where.get("lon")
        if not (isinstance(lat, (int, float)) and isinstance(lon, (int, float)) and math.isfinite(lat) and math.isfinite(lon)):
            continue
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            continue
        when_ts = _stamp(item.get("when")) or checked
        if when_ts > checked + dt.timedelta(minutes=10):
            continue
        callsign = str(who.get("callsign") or who.get("icao24") or "Unknown").strip()[:24]
        zone_name = str(airspace.get("name") or airspace.get("feature_id") or "Restricted airspace").strip()[:60]
        r_label = str(airspace.get("restriction_label") or "Special use airspace").strip()[:60]
        trans = str(what.get("transition") or "crossing").strip()[:20]
        title = f"Restricted airspace {trans}: {callsign} in {zone_name} ({r_label})"
        row = entry(
            "phantom_airspace",
            eid or f"{callsign}:{zone_name}:{_iso(when_ts)}",
            title,
            "https://phantom.labs.jamessawyer.co.uk/",
            checked,
            event_at=_iso(when_ts),
            published=_iso(when_ts),
            kind="restricted_airspace_crossing_observation_not_military_intent",
            geo={
                "key": f"airspace:{str(airspace.get('feature_id') or zone_name).lower()[:60]}",
                "kind": "adsb_airspace_crossing_point",
                "label": zone_name,
                "precision": "transponder_reported_crossing_point",
                "latitude": round(float(lat), 4),
                "longitude": round(float(lon), 4),
                "verified_iso": False,
            },
            source_scope=PRENEWS_SCOPE["phantom_airspace"],
            measurement={
                "name": "restricted_airspace_crossing",
                "value": 1,
                "unit": "crossing_event",
                "callsign": callsign,
                "icao24": str(who.get("icao24") or "")[:12],
                "transition": trans,
                "airspace_name": zone_name,
                "restriction_label": r_label,
                "attribution": "Phantom Tide (phantom.labs.jamessawyer.co.uk)",
                "baseline_status": "not_calibrated",
            },
        )
        if row:
            out.append(row)
    return out
