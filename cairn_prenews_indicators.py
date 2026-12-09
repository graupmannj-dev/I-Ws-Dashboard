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
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CORRIDORS_PATH = ROOT / "data" / "gpsjam_corridors.json"

PRENEWS_MODES = ("ooni", "gpsjam", "fx_stress")
PRENEWS_SCOPE = {
    "ooni": "OONI 7-day aggregated censorship anomaly rates by country (WhatsApp & Telegram probes); probe-sample dependent, not complete national blackout proof",
    "gpsjam": "GPSJam daily H3-res4 ADS-B GNSS interference ratios across 12 strategic corridors and global daily manifest; aircraft-density dependent, not military intent",
    "fx_stress": "Frankfurter/ECB daily USD FX reference moves across 12 emerging/strategic currencies vs 20-day robust baseline; official ECB daily fixing, not intraday stress",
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
        return [
            base + urllib.parse.urlencode({
                "test_name": test_name,
                "since": since,
                "until": until,
                "axis_x": "probe_cc",
            })
            for test_name in ("whatsapp", "telegram")
        ]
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
    raise ValueError(f"Unsupported pre-news mode: {mode}")


def _test_name_from_url(url: str) -> str:
    qs = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)
    val = (qs.get("test_name") or ["whatsapp"])[0]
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
    row_count = 0
    for row in reader:
        row_count += 1
        hx = str(row.get("hex") or "").strip().lower()
        targets = hex_map.get(hx)
        if not targets:
            continue
        try:
            good = int(row["count_good_aircraft"])
            bad = int(row["count_bad_aircraft"])
        except (ValueError, KeyError, TypeError):
            continue
        if good < 0 or bad < 0:
            continue
        for zid in targets:
            s = stats[zid]
            s["hexes"] += 1
            s["good"] += good
            s["bad"] += bad
            if bad >= 2 and (good + bad) >= 5 and (bad / (good + bad)) >= 0.10:
                s["jam_hexes"] += 1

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
            f"GPSJam {meta['label']}: {pct:.1f}% bad aircraft ({s['jam_hexes']} active hexes)",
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
