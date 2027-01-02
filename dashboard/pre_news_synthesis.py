"""Deterministic pre-news synthesis, GDELT claim checking, and emergent hypotheses.

Connects CAIRN's non-news irregular indicators (official advisories, IODA
connectivity outages, BGP routing, maritime/airspace notices, matched-cohort
port/grid telemetry, and prediction contracts) directly against GDELT
media-coded discovery surges and standing case trends:
  1. Tests circulating GDELT claims against live non-news evidence.
  2. Flags pre-media silent divergences (alternative signals active while news is quiet).
  3. Synthesizes emergent hypotheses with provisional left/right directional scores
     from today's top irregular events outside the 10 fixed historical dossiers.

Never infers incident GPS from country names and never fabricates analyst reviews.
"""
from __future__ import annotations

import datetime as dt
import re
from urllib.parse import urlsplit

try:
    from .hypothesis_auto_review import _directional_hint, _match_case
except ImportError:
    from hypothesis_auto_review import _directional_hint, _match_case
try:
    from .evidence_scoring import compute_weighted_balance
except ImportError:
    from evidence_scoring import compute_weighted_balance
try:
    from .world_gazetteer import COUNTRY_ALIASES_FULL, ISO2_TO_COUNTRY_FULL, match_countries_in_text
except ImportError:
    from world_gazetteer import COUNTRY_ALIASES_FULL, ISO2_TO_COUNTRY_FULL, match_countries_in_text

SCHEMA = "cairn.pre-news-synthesis.v1"

GDELT_COUNTRY_ALIASES = {
    **COUNTRY_ALIASES_FULL,
    "afr": "africa",
    "africa": "africa",
}

ISO2_TO_COUNTRY = {
    **ISO2_TO_COUNTRY_FULL,
}

HAZARD_MODES = frozenset({"usgs", "bmkg_quake", "eonet", "nws", "imd_in", "inmet_br", "saws_za", "bmkg_nowcast", "gdacs", "swpc"})
CASE_COUNTRY_MAP = {
    "horn_ethiopia_eritrea": ("ethiopia", "eritrea"),
    "horn_ethiopia_sudan": ("ethiopia", "sudan"),
    "horn_ethiopia_kenya_moyale": ("ethiopia", "kenya"),
    "afpak": ("afghanistan", "pakistan"),
    "drc_rwanda": ("democratic republic of the congo", "rwanda"),
    "thailand_cambodia": ("thailand", "cambodia"),
    "russia_nato": ("russia", "ukraine", "belarus", "poland", "estonia", "latvia", "lithuania"),
    "iran_gulf": ("iran",),
    "taiwan": ("taiwan",),
    "korea": ("north korea", "south korea"),
}
CORRIDOR_COUNTRY_MAP = {
    "baltic_kaliningrad": "russia",
    "black_sea": "ukraine",
    "levant_eastern_med": "israel",
    "hormuz_persian_gulf": "iran",
    "red_sea_babelmandeb": "yemen",
    "taiwan_strait": "taiwan",
    "korean_peninsula": "south korea",
    "horn_ethiopia_sudan": "sudan",
    "afpak_border": "pakistan",
    "caspian_caucasus": "azerbaijan",
    "caribbean_essequibo": "venezuela",
}


def _safe_url(value):
    if not isinstance(value, str) or len(value) > 1800:
        return None
    try:
        parsed = urlsplit(value)
        return value if parsed.scheme == "https" and parsed.hostname and not parsed.username and not parsed.password else None
    except ValueError:
        return None


_HTML_TAG_RX = re.compile(r"<[^>]+(?:>|$)")


def _clean(value, cap=240):
    txt = _HTML_TAG_RX.sub(" ", str(value or ""))
    return re.sub(r"\s+", " ", txt).strip()[:cap]


def _extract_countries_from_gdelt_label(label):
    """Resolve country names from a GDELT bilateral or domestic lead label."""
    raw = str(label or "").replace("(domestic activity)", "").strip()
    parts = [p.strip().lower() for p in re.split(r"[–—\-/]+", raw) if p.strip()]
    countries = []
    for p in parts:
        mapped = GDELT_COUNTRY_ALIASES.get(p)
        if mapped and mapped != "africa" and mapped not in countries:
            countries.append(mapped)
    return countries


def _nearest_country_by_coords(lat, lon, country_centers):
    """Map coordinates to nearest declared country center within bounded regional radius."""
    if not country_centers or not isinstance(lat, (int, float)) or not isinstance(lon, (int, float)):
        return None
    best_name, best_dist = None, None
    for cname, coords in country_centers.items():
        if not isinstance(coords, (list, tuple)) or len(coords) < 2:
            continue
        clat, clon = coords[0], coords[1]
        if not isinstance(clat, (int, float)) or not isinstance(clon, (int, float)):
            continue
        d2 = (float(lat) - float(clat)) ** 2 + (float(lon) - float(clon)) ** 2
        if d2 <= 38.0 and (best_dist is None or d2 < best_dist):
            best_dist = d2
            best_name = cname
    return best_name


def _record_countries(row, country_centers=None):
    """Return ordered list of canonical countries associated with an observation."""
    geo = row.get("geography") if isinstance(row.get("geography"), dict) else {}
    meas = row.get("source_measurement") if isinstance(row.get("source_measurement"), dict) else {}
    out = []
    gkey = str(geo.get("key") or "")
    if gkey.startswith("country:"):
        iso2 = gkey.split(":", 1)[1].upper().strip()
        if iso2 in ISO2_TO_COUNTRY:
            out.append(ISO2_TO_COUNTRY[iso2])
    mode = str(row.get("collection_mode") or "").lower()
    if mode == "gpsjam":
        cid = str(meas.get("corridor_id") or "")
        if cid in CORRIDOR_COUNTRY_MAP:
            c = CORRIDOR_COUNTRY_MAP[cid]
            if c not in out:
                out.append(c)
    if mode == "ris_bgp":
        hint_cc = str(meas.get("registered_network_country_hint") or "").upper().strip()
        if hint_cc in ISO2_TO_COUNTRY and ISO2_TO_COUNTRY[hint_cc] not in out:
            out.append(ISO2_TO_COUNTRY[hint_cc])
    if mode == "wiki_chokepoint_revs":
        c = str(meas.get("country") or geo.get("country") or "").strip().lower()
        c = GDELT_COUNTRY_ALIASES.get(c, c)
        if c and c not in out:
            out.append(c)
    if isinstance(meas.get("country"), str) and meas["country"].strip():
        c = GDELT_COUNTRY_ALIASES.get(meas["country"].strip().lower(), meas["country"].strip().lower())
        if c and c not in out:
            out.append(c)
    title = str(row.get("title") or "")
    if mode == "official":
        head = title.split(" - ", 1)[0].split(" travel advice", 1)[0].split(" · ", 1)[0].strip().lower()
        mapped = GDELT_COUNTRY_ALIASES.get(head, head if len(head) >= 3 else None)
        if mapped and mapped not in out:
            out.append(mapped)
    label = str(geo.get("label") or "").strip().lower()
    if label in GDELT_COUNTRY_ALIASES and GDELT_COUNTRY_ALIASES[label] not in out:
        out.append(GDELT_COUNTRY_ALIASES[label])
    if not out or mode in ("commercial", "wiki_chokepoint_revs"):
        for c in match_countries_in_text(f"{title} {label}"):
            if c not in out:
                out.append(c)
    if not out and country_centers:
        lat, lon = geo.get("latitude"), geo.get("longitude")
        near = _nearest_country_by_coords(lat, lon, country_centers)
        if near:
            out.append(near)
    return out[:3]


def _record_country(row, country_centers=None):
    """Identify primary country association cleanly."""
    hits = _record_countries(row, country_centers=country_centers)
    return hits[0] if hits else None


def _confidence_and_falsification(supporting, contradicting, hypothesis_alt="", hint_text=""):
    sup_n = len(supporting or [])
    ctr_n = len(contradicting or [])
    origins = {str(x.get("origin") or "").split("(")[0].strip().lower() for x in (supporting or []) if isinstance(x, dict)}
    orig_n = len([o for o in origins if o])
    if sup_n == 0 and ctr_n == 0:
        tier = "No live signals yet"
    elif orig_n >= 3 and sup_n > ctr_n and ctr_n == 0:
        tier = f"{orig_n} independent sources agree ({sup_n} supporting)"
    elif orig_n >= 2 and sup_n > ctr_n:
        tier = (
            f"{orig_n} source types ({sup_n} supporting, {ctr_n} opposing)"
            if ctr_n > 0 else f"{orig_n} independent sources ({sup_n} supporting)"
        )
    elif sup_n > 0 and ctr_n > 0:
        tier = f"Mixed ({sup_n} supporting, {ctr_n} opposing)"
    elif ctr_n > sup_n:
        tier = f"Opposing context ({ctr_n} contradicting)"
    else:
        tier = f"Single source type ({sup_n} signal{'s' if sup_n != 1 else ''})"

    low = f"{hint_text} {' '.join(str(x.get('origin') or '') + ' ' + str(x.get('title') or '') for x in (supporting or []))}".lower()
    if any(k in low for k in ("gps", "gnss", "airspace", "notam", "flight")):
        falsify = "Flight GPS interference drops below 2% and airspace restrictions lift over two consecutive days with normal civil flights."
    elif any(k in low for k in ("ooni", "ioda", "bgp", "connectivity", "outage", "censorship")):
        falsify = "Internet access and messaging apps stay normal for 48 hours with confirmed technical maintenance."
    elif any(k in low for k in ("maritime", "hormuz", "vessel", "port", "shipping")):
        falsify = "Port traffic returns to normal and maritime hazard notices lift for 72 hours without ship rerouting."
    elif any(k in low for k in ("gdelt", "narrative", "media")):
        falsify = "News coverage returns to baseline within 72 hours while travel, shipping, airspace, and internet monitors stay normal."
    else:
        falsify = "Unusual real-world signals return to baseline within 72 hours without confirmation from independent sources."
    return tier, _clean(falsify, 320)


_OFFTOPIC_NOISE_RX = re.compile(
    r"\b(?:astronauts|space station|tiangong|orbit|rhino horn|leopard skin|tiger claw|"
    r"hollywood|film festival|movie|box office|soccer|football|monument|museum|concert|"
    r"celebrity|oscars|grammy)\b",
    re.I,
)


def _is_offtopic_social_noise(headline):
    return bool(_OFFTOPIC_NOISE_RX.search(str(headline or "")))


_LINKED_CORRIDOR_DYADS = frozenset({
    frozenset({"russia", "ukraine"}),
    frozenset({"russia", "belarus"}),
    frozenset({"russia", "poland"}),
    frozenset({"russia", "estonia"}),
    frozenset({"russia", "latvia"}),
    frozenset({"russia", "lithuania"}),
    frozenset({"russia", "finland"}),
    frozenset({"iran", "israel"}),
    frozenset({"iran", "united states of america"}),
    frozenset({"iran", "oman"}),
    frozenset({"iran", "united arab emirates"}),
    frozenset({"iran", "yemen"}),
    frozenset({"iran", "iraq"}),
    frozenset({"iran", "saudi arabia"}),
    frozenset({"israel", "lebanon"}),
    frozenset({"israel", "syria"}),
    frozenset({"israel", "palestine"}),
    frozenset({"israel", "yemen"}),
    frozenset({"saudi arabia", "yemen"}),
    frozenset({"yemen", "djibouti"}),
    frozenset({"yemen", "eritrea"}),
    frozenset({"ethiopia", "sudan"}),
    frozenset({"ethiopia", "eritrea"}),
    frozenset({"ethiopia", "kenya"}),
    frozenset({"ethiopia", "somalia"}),
    frozenset({"afghanistan", "pakistan"}),
    frozenset({"india", "pakistan"}),
    frozenset({"democratic republic of the congo", "rwanda"}),
    frozenset({"thailand", "cambodia"}),
    frozenset({"china", "taiwan"}),
    frozenset({"china", "philippines"}),
    frozenset({"china", "japan"}),
    frozenset({"north korea", "south korea"}),
    frozenset({"north korea", "japan"}),
    frozenset({"venezuela", "guyana"}),
    frozenset({"united states of america", "cuba"}),
    frozenset({"united states of america", "venezuela"}),
})

_NON_TRANSITIVE_BASELINE_MODES = frozenset({"official", "ooni", "voidly_censorship", "fx_stress"})


def _is_bilateral_linked(
    text,
    primary_country,
    row_countries=None,
    partner_country=None,
    collection_mode=None,
):
    """Balance cross-country linking: connect shared corridors or explicit mentions, not unrelated domestic baselines."""
    if not primary_country:
        return False
    p_low = str(primary_country).strip().lower()
    if p_low in (c.lower() for c in (row_countries or ()) if isinstance(c, str)):
        return True
    matched = match_countries_in_text(text)
    if p_low in matched:
        return True
    low = str(text or "").lower()
    aliases = [p_low]
    if p_low == "united states of america":
        aliases.extend(["united states", "u.s.", "us shipping", "us embassy"])
    elif p_low == "democratic republic of the congo":
        aliases.extend(["congo", "drc"])
    elif p_low == "united kingdom":
        aliases.extend(["uk ", "britain", "british"])
    if any(a in low for a in aliases if len(a) >= 3):
        return True
    # Physically/strategically coupled neighbors and corridors link for active telemetry/conflict signals,
    # without exporting generic standing travel advisories or chronic domestic censorship baselines.
    if partner_country and str(collection_mode or "").lower() not in _NON_TRANSITIVE_BASELINE_MODES:
        dyad = frozenset({p_low, str(partner_country).strip().lower()})
        if dyad in _LINKED_CORRIDOR_DYADS:
            return True
    return False


def _score_bucket(support_items, contradict_items, country_hint=""):
    return compute_weighted_balance(support_items, contradict_items, country_hint=country_hint)


def _plain_origin_label(raw_origin):
    """Map technical collector/origin identifiers to plain English."""
    txt = str(raw_origin or "").strip()
    low = txt.lower()
    if not txt:
        return "Live monitor"
    if "social osint" in low or "osint" in low:
        return "Social media"
    if "gdelt" in low:
        return "News coverage"
    for key, label in _PLAIN_SIGNAL_MAP:
        if key in low:
            return label
    if "matched-cohort" in low:
        return "Port & infrastructure traffic"
    if "indicator family" in low:
        return "Clustered signals"
    if "environmental confounder" in low:
        return "Natural hazard check"
    if "baseline check" in low or "coverage check" in low:
        return "Baseline comparison"
    return re.sub(r"^(?:Alternative|Live|Context)\s+feed\s*\(([^)]+)\)", r"\1", txt, flags=re.I)


def _plain_evidence_reason(raw_reason):
    """Rewrite internal detector jargon strings into plain English."""
    r = _clean(raw_reason, 220)
    low = r.lower()
    if not r:
        return ""
    if "adsb gnss" in low:
        return "Flight navigation signal interference above normal levels."
    if "descriptive cohort deviation" in low:
        return "Traffic volume is running well outside its historical range."
    if "cross-source social osint cluster" in low:
        return "Multiple independent social media reports aligned on the same event."
    if "collapsed from" in low and "social posts" in low:
        return "Independent social media reports combined from duplicate posts."
    return r


_ISO3_PLAIN_NAMES = {
    "AFG": "Afghanistan", "ALB": "Albania", "DZA": "Algeria", "AGO": "Angola", "ARG": "Argentina",
    "ARM": "Armenia", "AUS": "Australia", "AUT": "Austria", "AZE": "Azerbaijan", "BHR": "Bahrain",
    "BGD": "Bangladesh", "BLR": "Belarus", "BEL": "Belgium", "BOL": "Bolivia", "BIH": "Bosnia & Herzegovina",
    "BRA": "Brazil", "BGR": "Bulgaria", "BFA": "Burkina Faso", "BDI": "Burundi", "KHM": "Cambodia",
    "CMR": "Cameroon", "CAN": "Canada", "CAF": "Central African Republic", "TCD": "Chad", "CHL": "Chile",
    "CHN": "China", "COL": "Colombia", "COD": "DR Congo", "COG": "Congo", "CRI": "Costa Rica",
    "HRV": "Croatia", "CUB": "Cuba", "CYP": "Cyprus", "CZE": "Czechia", "DNK": "Denmark",
    "DJI": "Djibouti", "DOM": "Dominican Republic", "ECU": "Ecuador", "EGY": "Egypt", "SLV": "El Salvador",
    "ERI": "Eritrea", "EST": "Estonia", "ETH": "Ethiopia", "FIN": "Finland", "FRA": "France",
    "GAB": "Gabon", "GEO": "Georgia", "DEU": "Germany", "GHA": "Ghana", "GRC": "Greece",
    "GTM": "Guatemala", "GIN": "Guinea", "HTI": "Haiti", "HND": "Honduras", "HUN": "Hungary",
    "IND": "India", "IDN": "Indonesia", "IRN": "Iran", "IRQ": "Iraq", "IRL": "Ireland",
    "ISR": "Israel", "ITA": "Italy", "JPN": "Japan", "JOR": "Jordan", "KAZ": "Kazakhstan",
    "KEN": "Kenya", "PRK": "North Korea", "KOR": "South Korea", "KWT": "Kuwait", "KGZ": "Kyrgyzstan",
    "LAO": "Laos", "LVA": "Latvia", "LBN": "Lebanon", "LBY": "Libya", "LTU": "Lithuania",
    "MDG": "Madagascar", "MYS": "Malaysia", "MLI": "Mali", "MRT": "Mauritania", "MEX": "Mexico",
    "MDA": "Moldova", "MNG": "Mongolia", "MAR": "Morocco", "MOZ": "Mozambique", "MMR": "Myanmar",
    "NAM": "Namibia", "NPL": "Nepal", "NLD": "Netherlands", "NZL": "New Zealand", "NIC": "Nicaragua",
    "NER": "Niger", "NGA": "Nigeria", "NOR": "Norway", "OMN": "Oman", "PAK": "Pakistan",
    "PSE": "Palestine", "PAN": "Panama", "PNG": "Papua New Guinea", "PRY": "Paraguay", "PER": "Peru",
    "PHL": "Philippines", "POL": "Poland", "PRT": "Portugal", "QAT": "Qatar", "ROU": "Romania",
    "RUS": "Russia", "RWA": "Rwanda", "SAU": "Saudi Arabia", "SEN": "Senegal", "SRB": "Serbia",
    "SLE": "Sierra Leone", "SGP": "Singapore", "SVK": "Slovakia", "SOM": "Somalia", "ZAF": "South Africa",
    "SSD": "South Sudan", "ESP": "Spain", "LKA": "Sri Lanka", "SDN": "Sudan", "SWE": "Sweden",
    "CHE": "Switzerland", "SYR": "Syria", "TWN": "Taiwan", "TJK": "Tajikistan", "TZA": "Tanzania",
    "THA": "Thailand", "TUN": "Tunisia", "TUR": "Turkey", "TKM": "Turkmenistan", "UGA": "Uganda",
    "UKR": "Ukraine", "ARE": "United Arab Emirates", "GBR": "United Kingdom", "USA": "United States",
    "URY": "Uruguay", "UZB": "Uzbekistan", "VEN": "Venezuela", "VNM": "Vietnam", "YEM": "Yemen",
    "ZMB": "Zambia", "ZWE": "Zimbabwe",
}

_PLAIN_SIGNAL_MAP = (
    ("gdelt", "News coverage"),
    ("social", "Social media"),
    ("gpsjam", "Flight GPS"),
    ("gnss", "Flight GPS"),
    ("ooni", "Internet blocking"),
    ("voidly", "Internet blocking"),
    ("ioda", "Internet outages"),
    ("ris_bgp", "Internet routing"),
    ("official", "Travel advisories"),
    ("wiki", "Wikipedia traffic spikes"),
    ("fx_stress", "Currency rates"),
    ("sg_mpa", "Port shipping arrivals"),
    ("port_throughput", "Port shipping arrivals"),
    ("niord", "Maritime notices"),
    ("nga", "Maritime notices"),
    ("amsa", "Maritime notices"),
    ("phantom_airspace", "Restricted airspace flights"),
    ("live_airspace", "Airspace notices"),
    ("coops", "Coastal water gauges"),
    ("usace", "Waterway notices"),
    ("tw_power", "Power grid usage"),
    ("ons_br", "Power grid usage"),
    ("commercial", "Trade & shipping news"),
    ("watchlist", "Forecast markets"),
    ("page_diff", "Official bulletins"),
    ("usgs", "Earthquake monitors"),
    ("bmkg", "Earthquake monitors"),
    ("gdacs", "Disaster alerts"),
    ("eonet", "Natural hazards"),
    ("nws", "Marine weather"),
    ("swpc", "Space weather"),
)


def _plain_country_label(raw_label, countries=None):
    txt = _clean(raw_label, 120)
    txt = re.sub(r"\s*\(domestic activity\)\s*$", "", txt, flags=re.I).strip()
    if txt.upper() in _ISO3_PLAIN_NAMES:
        txt = _ISO3_PLAIN_NAMES[txt.upper()]
    elif countries:
        for c in countries:
            if c and len(c) > 3:
                txt = c.title()
                break
    low = txt.lower()
    if low == "united states of america":
        return "United States"
    if low == "democratic republic of the congo":
        return "DR Congo"
    if low == "russian federation":
        return "Russia"
    return txt or "Regional"


def _plain_signal_list(sup_items=None, has_gdelt=False, extra_modes=None, limit=4):
    """Build a short, jargon- and acronym-free list of active signal sources."""
    labels = []
    if has_gdelt:
        labels.append("News coverage")
    candidates = []
    for m in (extra_modes or ()):
        if m:
            candidates.append(str(m).lower())
    for item in (sup_items or ()):
        if isinstance(item, dict):
            candidates.append(f"{item.get('origin') or ''} {item.get('title') or ''}".lower())
    for blob in candidates:
        matched = False
        for key, label in _PLAIN_SIGNAL_MAP:
            if key in blob:
                if label not in labels:
                    labels.append(label)
                matched = True
                break
        if not matched and "gdelt" in blob and "News coverage" not in labels:
            labels.append("News coverage")
    return ", ".join(labels[:limit]) or "Unusual multi-source activity"


def _infer_plain_event_topic(
    area_label,
    sup_items=None,
    domains=None,
    social_headlines=None,
    extra_hints="",
    has_gdelt=False,
    bilateral_partner="",
):
    """Summarize what is happening in plain English without acronyms or status words."""
    area = _plain_country_label(area_label)
    area_low = area.lower()

    # Prioritize headlines/evidence anchored to the primary country over bilateral spillovers.
    country_texts = []
    other_texts = []
    for h in (social_headlines or ()):
        ht = _clean(h, 220)
        if not ht:
            continue
        if area_low in ht.lower():
            country_texts.append(ht)
        else:
            other_texts.append(ht)
    for item in (sup_items or ()):
        if not isinstance(item, dict):
            continue
        t = _clean(item.get("title"), 220)
        if not t or t.lower().startswith("news report:"):
            continue
        t_clean = re.sub(r"\s*\((?:general geopolitical|kinetic escalation|maritime naval|gnss aviation|comms blackout|border mobilization)\)\s*:", ":", t, flags=re.I)
        # Only place evidence anchored to the primary country into primary_blob so bilateral partner
        # posts (e.g. a Russian cargo ship under Finland–Russia) do not hijack the headline.
        target = country_texts if area_low in t_clean.lower() else other_texts
        target.append(t_clean)

    primary_blob = " ".join(country_texts).lower()
    all_blob = f"{primary_blob} {' '.join(other_texts)} {extra_hints}".lower()
    dom_set = {str(d or "").lower() for d in (domains or ())}

    def _pick(blob, dset):
        if any(k in blob for k in ("famine", "starvation", "malnutrition", "food shortage", "hunger")):
            return "Famine & humanitarian crisis"
        if any(k in blob for k in ("disease outbreak", "cholera", "ebola", "mpox", "epidemic")):
            return "Disease outbreak & public strain"
        if any(k in blob for k in ("earthquake", "tsunami")):
            return "Major earthquake activity"
        if any(k in blob for k in ("flood", "cyclone", "typhoon", "hurricane", "avalanche", "wildfire")):
            return "Severe weather & disaster impact"
        if any(k in blob for k in ("embassy", "pulled out", "evacuat")):
            return "Embassy & security tensions"
        if any(k in blob for k in ("eastern border", "border attack", "border clash", "across our", "exploiting sudan war")):
            return "Cross-border conflict & security tensions"
        if any(k in blob for k in ("airstrike", "attack", "missile", "bombing", "shelling", "drone", "struck", "precision bombs")):
            if any(k in blob for k in ("shipping", "vessel", "tanker", "strait", "hormuz", "naval blockade", "havana port")):
                return "Military strikes & shipping risk"
            return "Armed strikes & security risk"
        if any(k in blob for k in ("peacekeeper", "withdraw", "troops", "mobiliz", "incursion")) or "border_mobilization" in dset:
            return "Troop & border tensions"
        if any(k in blob for k in ("accuse", "sovereignty", "fighting", "clashes", "ceasefire", "armed", "militia")) or "kinetic_escalation" in dset:
            return "Conflict & security escalation"
        if any(k in blob for k in ("protest", "unrest", "riot", "coup", "martial law", "labour dispute", "crackdown")):
            return "Protests & civil unrest"
        if any(k in blob for k in ("refugee", "displaced", "humanitarian")):
            return "Humanitarian & displacement strain"
        if any(k in blob for k in ("vessel arrivals", "sg_mpa", "tug ", "barges", "freighter", "port traffic")):
            return "Unusual port vessel arrivals"
        if ("gps interference" in blob or "flights affected" in blob) and (
            "blocking" in blob or "probe anomaly" in blob or "connectivity anomaly" in blob
        ):
            return "Flight GPS & internet disruption"
        if any(k in blob for k in ("shipping", "blockade", "tanker", "firing exercises", "naval", "seized ships")):
            return "Shipping & naval disruption"
        if any(k in blob for k in ("probe anomaly", "censorship", "blocking")) or "comms_blackout" in dset:
            if any(k in blob for k in ("connectivity anomaly", "outage")):
                return "Internet outages & blocking"
            return "Internet & messaging blocking"
        if any(k in blob for k in ("connectivity anomaly", "internet outage", "bgp")):
            return "Internet outage disruption"
        if any(k in blob for k in ("gps interference", "flights affected", "gnss")) or "gnss_aviation" in dset:
            return "Flight GPS interference"
        if any(k in blob for k in ("currency", "exchange-rate", "fx ", "usd/")):
            return "Unusual currency pressure"
        if any(k in blob for k in ("restricted airspace", "special use airspace", "notam")):
            return "Airspace restriction activity"
        if any(k in blob for k in ("do not travel", "reconsider travel")):
            if has_gdelt or bilateral_partner:
                return "Security & travel warning tensions"
            return "Elevated travel security risk"
        return ""

    topic = _pick(primary_blob, dom_set if len(country_texts) > 0 else set()) or _pick(all_blob, set())
    if not topic:
        if bilateral_partner:
            partner = _plain_country_label(bilateral_partner)
            if partner and partner.lower() != area_low:
                topic = f"Tensions involving {partner}"
            else:
                topic = "Cross-border security tensions"
        elif has_gdelt:
            topic = "Developing conflict & security coverage"
        else:
            topic = "Unusual regional activity"
    return f"{area}: {topic}"


_WIKI_ARTICLE_CRISIS_RX = re.compile(
    r"\b(?:attack|attaque|strike|war|invasion|blockade|crisis|conflict|coup|sanctions|protest|unrest|clash|missile|bomb)\b",
    re.I,
)


def _collect_country_observations(registry, country_centers=None, page_diffs=None):
    """Index current/partial non-hazard, hazard, and page-diff observations by normalized country."""
    alt_by_country = {}
    hazards_by_country = {}
    global_hazards = []
    active_modes = set()
    reg_health = (registry or {}).get("source_health") or {}
    for row in (registry or {}).get("records") or []:
        if not isinstance(row, dict):
            continue
        mode = str(row.get("collection_mode") or "")
        if mode == "watchlist":
            continue
        h_entry = reg_health.get(mode) if isinstance(reg_health, dict) else None
        if isinstance(h_entry, dict) and h_entry.get("status") not in ("current", "current_partial"):
            continue
        active_modes.add(mode)
        if mode == "swpc":
            t_low = str(row.get("title") or "").lower()
            if any(k in t_low for k in ("g3", "g4", "g5", "r3", "r4", "r5", "s3", "warning", "blackout", "geomagnetic")):
                global_hazards.append(row)
            continue
        if mode == "wiki_edits":
            meas = row.get("source_measurement") if isinstance(row.get("source_measurement"), dict) else {}
            seen_wiki = set()
            for art in meas.get("most_edited_article_counts") or []:
                if not isinstance(art, dict):
                    continue
                atitle = str(art.get("title") or "").strip()
                if not atitle or not _WIKI_ARTICLE_CRISIS_RX.search(atitle):
                    continue
                for cname in match_countries_in_text(atitle):
                    key = (cname, atitle.lower())
                    if key in seen_wiki:
                        continue
                    seen_wiki.add(key)
                    alt_by_country.setdefault(cname, []).append({
                        "collection_mode": "wiki_edits",
                        "title": f"Wikipedia edit surge: {atitle}",
                        "source_url": art.get("source_url") or row.get("source_url"),
                        "source_measurement": {"name": "wiki_article_edits", "value": art.get("edits") or 1},
                    })
            continue
        countries = _record_countries(row, country_centers=country_centers)
        if not countries:
            continue
        if mode in HAZARD_MODES or row.get("source_family") == "environmental_context":
            for country in countries:
                hazards_by_country.setdefault(country, []).append(row)
        else:
            for country in countries:
                alt_by_country.setdefault(country, []).append(row)
    # Include non-RSS official web-page change diffs when an actual content shift occurred.
    page_domain_countries = {
        "nato_newsroom": ("russia", "ukraine"),
        "imo_briefings": ("iran", "yemen"),
        "faa_ois": ("united states of america",),
    }
    for ev in (page_diffs or {}).get("events") or []:
        if not isinstance(ev, dict) or ev.get("status") != "changed":
            continue
        active_modes.add("page_diff")
        syn_row = {
            "collection_mode": "page_diff",
            "title": f"Official page updated: {ev.get('title') or ev.get('id')}",
            "source_url": ev.get("url"),
            "source_measurement": {"name": "page_diff", "value": 1},
        }
        for cname in page_domain_countries.get(str(ev.get("id") or ""), ()):
            alt_by_country.setdefault(cname, []).append(syn_row)
    return alt_by_country, hazards_by_country, global_hazards, sorted(active_modes)


def _alt_entry_direction(row):
    mode = str(row.get("collection_mode") or "")
    title = _clean(row.get("title"), 200)
    meas = row.get("source_measurement") or {}
    if mode == "ioda":
        return "supports", f"Internet outage detected: {title}"
    if mode == "ooni":
        val = meas.get("value")
        cnt = meas.get("measurement_count") or 0
        if isinstance(val, (int, float)) and val >= 0.40 and cnt >= 25:
            return "supports", f"Messaging app blocking surge: {title}"
        return "context", f"Partial internet blocking check: {title}"
    if mode == "gpsjam":
        pct = meas.get("value")
        bad = meas.get("bad_aircraft") or 0
        if isinstance(pct, (int, float)) and pct >= 3.5 and bad >= 50:
            return "supports", f"Flight GPS interference elevated: {title}"
        if isinstance(pct, (int, float)) and pct < 1.0 and (meas.get("total_aircraft") or 0) >= 100:
            return "contradicts", f"Flight GPS traffic appears normal: {title}"
        return "context", f"Flight GPS check: {title}"
    if mode == "fx_stress":
        pct = abs(meas.get("value") or 0)
        rz = abs(meas.get("robust_z") or 0)
        if pct >= 2.0 or rz >= 2.5:
            return "supports", f"Unusual currency swing: {title}"
        return "context", f"Currency exchange check: {title}"
    if mode == "wiki_chokepoint_revs":
        edits = meas.get("edits_24h") or 0
        views = meas.get("value") or 0
        if edits >= 3 or (meas.get("name") == "wikipedia_daily_top_views" and isinstance(views, (int, float)) and views >= 50000):
            return "supports", f"Wikipedia public attention spike: {title}"
        return "context", f"Wikipedia activity check: {title}"
    if mode == "wiki_edits":
        return "context", f"Wikipedia live edit spike: {title}"
    if mode == "voidly_censorship":
        val = meas.get("value")
        lvl = str(meas.get("level") or "").lower()
        if (isinstance(val, (int, float)) and val >= 60) or lvl in ("high", "critical", "severe"):
            return "supports", f"Elevated internet & app blocking: {title}"
        return "context", f"Internet blocking baseline: {title}"
    if mode == "phantom_airspace":
        if any(k in title.lower() for k in ("prohibited", "restricted", "danger", "military", "moa", "temporary")):
            return "supports", f"Restricted airspace flight activity: {title}"
        return "context", f"Airspace traffic check: {title}"
    if mode == "ris_bgp":
        val = meas.get("value")
        if isinstance(val, (int, float)) and val >= 50000:
            return "supports", f"Internet traffic routing spike: {title}"
        return "context", f"Internet routing check: {title}"
    if mode == "page_diff":
        return "supports", f"Official bulletin updated: {title}"
    direction, reason = _directional_hint(row)
    if direction == "possible_support":
        return "supports", reason
    if direction == "possible_counter":
        return "contradicts", reason
    return "context", f"{_plain_origin_label(mode)}: {title}"


def build(
    *,
    collected=None,
    gdelt_trends=None,
    registry=None,
    descriptive_series=None,
    watchlist=None,
    globe_events=None,
    country_centers=None,
    social_clusters=None,
    page_diffs=None,
    dynamic_families=None,
    generated_at=None,
):
    """Build unified pre-news divergence checks, GDELT claim verification, and emergent hypotheses."""
    now = generated_at or dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    centers = country_centers or {}
    alt_by_country, hazards_by_country, global_hazards, active_registry_modes = _collect_country_observations(
        registry, country_centers=centers, page_diffs=page_diffs
    )
    social_list = [c for c in ((social_clusters or {}).get("clusters") or []) if isinstance(c, dict)]
    social_by_country = {}
    for sc in social_list:
        cn = str(sc.get("country") or "").strip().lower()
        if cn:
            social_by_country.setdefault(cn, []).append(sc)
    watch_rows = (watchlist or {}).get("records") or []
    events = globe_events or []
    discovery_leads = [
        h for h in ((collected or {}).get("hotspots") or [])
        if isinstance(h, dict) and h.get("scope") == "Algorithmic lead"
    ]
    gdelt_cases = (gdelt_trends or {}).get("cases") if isinstance(gdelt_trends, dict) else {}

    # Track countries already represented in GDELT discovery spikes so we can detect quiet divergences.
    gdelt_surge_countries = set()
    narrative_checks = []
    pre_news_divergences = []
    seen_div = set()

    # 1A. Test GDELT Discovery Surges against live non-news observations.
    for lead in discovery_leads[:20]:
        label = _clean(lead.get("name"), 140)
        countries = _extract_countries_from_gdelt_label(label)
        gdelt_surge_countries.update(countries)
        primary_country = next((c for c in countries if c != "united states of america"), countries[0]) if countries else ""
        metrics = lead.get("metrics") or {}
        ratio = metrics.get("ratio")
        recent_n = metrics.get("recent")
        base_n = metrics.get("baseline")
        sample_urls = [u for u in (lead.get("sample_article_urls") or [])[:4] if _safe_url(u)]

        supporting, contradicting, contexts = [], [], []
        seen_urls = set()
        alt_modes = set()
        partner_linked = False
        for c in countries:
            is_partner = bool(primary_country and c != primary_country)
            for row in alt_by_country.get(c, []):
                row_title = _clean(row.get("title"), 180)
                cmode = str(row.get("collection_mode") or "")
                if is_partner and not _is_bilateral_linked(
                    row_title,
                    primary_country,
                    row_countries=row.get("countries"),
                    partner_country=c,
                    collection_mode=cmode,
                ):
                    continue
                if is_partner:
                    partner_linked = True
                u = _safe_url(row.get("source_url")) or row.get("id")
                if u in seen_urls:
                    continue
                seen_urls.add(u)
                bucket, reason = _alt_entry_direction(row)
                item = {
                    "title": row_title,
                    "source_url": _safe_url(row.get("source_url")),
                    "origin": f"Alternative feed ({row.get('collection_mode') or 'sensor'})",
                    "reason": _clean(reason, 220),
                }
                if bucket == "supports" and cmode not in ("commercial", "wiki_edits"):
                    supporting.append(item)
                    alt_modes.add(cmode)
                elif bucket == "supports":
                    contexts.append(item)
                elif bucket == "contradicts":
                    contradicting.append(item)
                else:
                    contexts.append(item)
            for hrow in hazards_by_country.get(c, [])[:2]:
                ht = _clean(hrow.get("title"), 180)
                if is_partner and not _is_bilateral_linked(ht, primary_country, partner_country=c):
                    continue
                contradicting.append({
                    "title": ht,
                    "source_url": _safe_url(hrow.get("source_url")),
                    "origin": f"Hazard confounder ({hrow.get('collection_mode')})",
                    "reason": "Natural hazard activity may drive regional attention without conflict escalation.",
                })
            for sc in social_by_country.get(c, [])[:2]:
                hl = _clean(sc.get("headline"), 180)
                if _is_offtopic_social_noise(hl):
                    continue
                sc_dom = str(sc.get("domain") or "").lower()
                social_mode = "social" if sc_dom in ("kinetic_escalation", "maritime_naval", "comms_blackout", "border_mobilization") else "official"
                if is_partner and not _is_bilateral_linked(
                    hl,
                    primary_country,
                    row_countries=sc.get("countries"),
                    partner_country=c,
                    collection_mode=social_mode,
                ):
                    continue
                if is_partner:
                    partner_linked = True
                contexts.append({
                    "title": hl,
                    "source_url": _safe_url(sc.get("lead_url")),
                    "origin": f"Social OSINT ({', '.join(sc.get('platforms') or [])}; {sc.get('independent_claims_count', 1)} claims)",
                    "reason": "Root-deduplicated social/blog chatter (unverified discovery context).",
                })
        if not supporting:
            contradicting.append({
                "title": "No elevated official warning, IODA blackout, or maritime/airspace anomaly matched",
                "source_url": None,
                "origin": "Alternative-sensor cross-check",
                "reason": "GDELT media share surged without corroborating elevation in non-news telemetry.",
            })

        distinct_streams = len(alt_modes) + (1 if len(supporting) >= 2 and len(alt_modes) == 1 else 0)
        verdict = (
            "corroborated_by_alternative" if len(alt_modes) >= 2 or (len(supporting) >= 2) else
            "partially_corroborated" if len(supporting) == 1 else
            "media_only_uncorroborated"
        )
        pb = _score_bucket(supporting, contradicting, country_hint=", ".join(countries))
        lat_lon = next((centers[c] for c in countries if c in centers), (None, None))
        narrative_checks.append({
            "id": _clean(lead.get("id"), 100),
            "label": label,
            "kind": "gdelt_discovery_surge",
            "countries": countries,
            "lat": lat_lon[0],
            "lon": lat_lon[1],
            "media_share_ratio": ratio,
            "recent_count": recent_n,
            "baseline_count": base_n,
            "summary": _clean(lead.get("summary"), 320),
            "sample_article_urls": sample_urls,
            "verdict": verdict,
            "alternative_stream_count": distinct_streams,
            "supporting_items": supporting[:8],
            "contradicting_items": contradicting[:8],
            "context_items": contexts[:5],
            "provisional_balance": pb,
            "analyst_approved": False,
        })

    # 1B. Test standing GDELT case share trends against non-news alternative telemetry.
    if isinstance(gdelt_cases, dict):
        for cid, trend in gdelt_cases.items():
            if not isinstance(trend, dict) or trend.get("status") != "measured":
                continue
            ratio = trend.get("media_share_ratio")
            countries = list(CASE_COUNTRY_MAP.get(cid, ()))
            if isinstance(ratio, (int, float)) and ratio >= 1.1:
                gdelt_surge_countries.update(countries)
            supporting, contradicting = [], []
            alt_modes = set()
            for c in countries:
                for row in alt_by_country.get(c, []):
                    bucket, reason = _alt_entry_direction(row)
                    item = {
                        "title": _clean(row.get("title"), 180),
                        "source_url": _safe_url(row.get("source_url")),
                        "origin": f"Alternative feed ({row.get('collection_mode') or 'sensor'})",
                        "reason": _clean(reason, 220),
                    }
                    if bucket == "supports":
                        supporting.append(item)
                        alt_modes.add(str(row.get("collection_mode") or ""))
                    elif bucket == "contradicts":
                        contradicting.append(item)
            for m in watch_rows:
                if isinstance(m, dict) and m.get("case_id") == cid and m.get("status") == "eligible":
                    p = m.get("price")
                    if isinstance(p, (int, float)):
                        pct = round(float(p) * 100, 1)
                        bucket = "supports" if (m.get("effect") == "escalation" and p >= 0.35) else "contradicts" if (p <= 0.10 or (m.get("effect") == "deescalation" and p >= 0.35)) else None
                        if bucket == "supports":
                            supporting.append({"title": _clean(m.get("event"), 180), "source_url": _safe_url(m.get("source_url")), "origin": "Market contract", "reason": f"Priced at {pct}%"})
                            alt_modes.add("watchlist")
                        elif bucket == "contradicts":
                            contradicting.append({"title": _clean(m.get("event"), 180), "source_url": _safe_url(m.get("source_url")), "origin": "Market contract", "reason": f"Priced at {pct}%"})
            if not supporting and not contradicting:
                continue
            verdict = (
                "pre_media_alternative_lead" if (isinstance(ratio, (int, float)) and ratio < 1.0 and len(supporting) > len(contradicting)) else
                "corroborated_by_alternative" if len(alt_modes) >= 2 else
                "partially_corroborated" if len(supporting) >= 1 else
                "media_only_uncorroborated"
            )
            if verdict == "pre_media_alternative_lead" and cid not in seen_div:
                seen_div.add(cid)
                first_sig = supporting[0]
                pre_news_divergences.append({
                    "id": f"pre:case:{cid}",
                    "title": f"{cid.replace('_', ' ').title()}: {first_sig['title']}",
                    "country": countries[0] if countries else cid,
                    "severity": "high",
                    "tier_label": "Pre-media lead",
                    "provider": first_sig.get("origin") or "Alternative feeds",
                    "lat": None, "lon": None,
                    "coordinate_precision": "Case theater scope",
                    "observed_at": now,
                    "source_url": _safe_url(first_sig.get("source_url")),
                    "reason": f"{len(supporting)} supporting non-news indicator(s) while GDELT 7d share is below baseline ({ratio}×).",
                    "gdelt_status": f"GDELT 7d share ratio {ratio}× (< 1.0 baseline); alternative sensors lead news",
                })
            narrative_checks.append({
                "id": f"case:{cid}",
                "label": cid.replace("_", " ").title(),
                "kind": "standing_case_trend",
                "countries": countries,
                "lat": None, "lon": None,
                "media_share_ratio": ratio,
                "recent_count": trend.get("recent_coded_records"),
                "baseline_count": trend.get("baseline_coded_records"),
                "summary": f"GDELT 7d share ratio {ratio}× ({trend.get('recent_coded_records')} recent vs {trend.get('baseline_coded_records')} baseline records).",
                "sample_article_urls": [],
                "verdict": verdict,
                "alternative_stream_count": len(alt_modes),
                "supporting_items": supporting[:8],
                "contradicting_items": contradicting[:8],
                "context_items": [],
                "provisional_balance": _score_bucket(supporting, contradicting),
                "analyst_approved": False,
            })

    # 2. Detect Pre-Media Silent Divergences & 3. Generate Emergent Hypotheses.
    emergent_hypotheses = []
    seen_emergent = set()

    # 2A. Active multi-stream convergence & high/watch infrastructure signals from globe_events
    for ev in events:
        if ev.get("severity") not in ("critical", "active", "high"):
            continue
        title = _clean(ev.get("title"), 200)
        ev_id = str(ev.get("id") or "")
        prov = str(ev.get("provider") or "").lower()
        cat_low = str(ev.get("category") or "").lower()
        if prov in HAZARD_MODES or any(h in cat_low for h in ("environmental", "natural disaster", "earthquake", "weather")):
            continue
        is_conv = ev_id.startswith("convergence:")
        is_series = "matched-cohort" in cat_low
        is_high_sensor = prov in ("gpsjam", "ooni", "fx_stress") and ev.get("severity") == "high"
        if is_series and "singapore" in title.lower():
            country_norm = "singapore"
        elif (is_series and "br-ons" in ev_id.lower()) or "brazil ons" in title.lower():
            country_norm = "brazil"
        elif prov == "gpsjam" and ":corridor:" in ev_id:
            zid = ev_id.split(":corridor:", 1)[1].split(":", 1)[0]
            country_norm = CORRIDOR_COUNTRY_MAP.get(zid, zid.replace("_", " "))
        elif prov == "ooni" and title.startswith("OONI "):
            iso2 = title[5:7].upper()
            country_norm = ISO2_TO_COUNTRY.get(iso2, iso2.lower())
        elif prov == "fx_stress" and " — " in title:
            cname = title.rsplit(" — ", 1)[-1].strip().lower()
            country_norm = GDELT_COUNTRY_ALIASES.get(cname, "turkey" if "türkiye" in cname or "turkiye" in cname else cname)
        else:
            country_key = title.split(":", 1)[0].split(" - ", 1)[0].strip().lower()
            country_key = re.sub(r"\s*\([^)]*\)$", "", country_key).strip()
            country_norm = GDELT_COUNTRY_ALIASES.get(country_key, country_key)
        if not (is_conv or is_series or is_high_sensor or ev.get("severity") in ("active", "critical")):
            continue

        news_quiet = country_norm not in gdelt_surge_countries
        div_key = f"{country_norm}:{is_series}"
        if news_quiet and div_key not in seen_div:
            seen_div.add(div_key)
            pre_news_divergences.append({
                "id": f"pre:{ev.get('id')}",
                "title": title,
                "country": country_norm,
                "severity": ev.get("severity"),
                "tier_label": ev.get("tier_label"),
                "provider": ev.get("provider"),
                "lat": ev.get("lat"),
                "lon": ev.get("lon"),
                "coordinate_precision": ev.get("coordinate_precision"),
                "observed_at": ev.get("observed_at"),
                "source_url": _safe_url(ev.get("url")),
                "reason": ev.get("detail") or "Alternative / multi-stream anomaly detected while GDELT discovery alerts remain absent or quiet.",
                "gdelt_status": "No matching GDELT discovery spike; pre-media signal candidate",
            })

        # Build Emergent Hypothesis for non-standing or active multi-stream anomalies
        ekey = f"ev:{country_norm}:{is_series}"
        if ekey not in seen_emergent and len(emergent_hypotheses) < 10:
            seen_emergent.add(ekey)
            supporting = [{
                "title": title,
                "source_url": _safe_url(ev.get("url")),
                "origin": _clean(ev.get("provider") or ev.get("category"), 80),
                "reason": _clean(ev.get("detail"), 240),
            }]
            if is_series:
                for other_ev in events:
                    if other_ev is not ev and "matched-cohort" in str(other_ev.get("category") or "").lower():
                        ot = _clean(other_ev.get("title"), 200)
                        if country_norm and country_norm in ot.lower() and other_ev.get("severity") in ("active", "high"):
                            supporting.append({
                                "title": ot,
                                "source_url": _safe_url(other_ev.get("url")),
                                "origin": _clean(other_ev.get("provider") or "Matched-cohort sensor", 80),
                                "reason": _clean(other_ev.get("detail"), 220),
                            })
            for row in alt_by_country.get(country_norm, [])[:8]:
                b, r = _alt_entry_direction(row)
                if b == "supports" and _clean(row.get("title"), 160) != title:
                    supporting.append({
                        "title": _clean(row.get("title"), 180),
                        "source_url": _safe_url(row.get("source_url")),
                        "origin": f"Live feed ({row.get('collection_mode')})",
                        "reason": _clean(r, 220),
                    })
            for sc_row in social_by_country.get(country_norm, [])[:3]:
                supporting.append({
                    "title": _clean(sc_row.get("headline"), 170),
                    "source_url": _safe_url(sc_row.get("lead_url")),
                    "origin": f"Social OSINT ({', '.join(sc_row.get('platforms') or [])}; {sc_row.get('independent_claims_count', 1)} claims)",
                    "reason": f"Cross-source social OSINT cluster ({sc_row.get('raw_mentions_collapsed', 1)} mentions collapsed).",
                })
            contradicting = []
            for hrow in hazards_by_country.get(country_norm, [])[:3]:
                contradicting.append({
                    "title": _clean(hrow.get("title"), 180),
                    "source_url": _safe_url(hrow.get("source_url")),
                    "origin": f"Environmental confounder ({hrow.get('collection_mode')})",
                    "reason": "Environmental event in the same country may account for connectivity/operational disruption.",
                })
            for gh in global_hazards[:1]:
                contradicting.append({
                    "title": "Recent solar storm activity",
                    "source_url": _safe_url(gh.get("source_url")),
                    "origin": "Space weather",
                    "reason": "Solar storm activity may cause temporary flight GPS or radio disruptions.",
                })
            for row in alt_by_country.get(country_norm, [])[:6]:
                b, r = _alt_entry_direction(row)
                if b == "contradicts":
                    contradicting.append({
                        "title": _clean(row.get("title"), 180),
                        "source_url": _safe_url(row.get("source_url")),
                        "origin": f"Live feed ({row.get('collection_mode')})",
                        "reason": _clean(r, 220),
                    })
            if news_quiet and not contradicting:
                contradicting.append({
                    "title": "Broader news coverage remains near normal",
                    "source_url": "https://data.gdeltproject.org/events/",
                    "origin": "News coverage check",
                    "reason": "Mainstream news has not spiked yet; unusual signals could be an early warning or a routine technical shift.",
                })
            pb = _score_bucket(supporting, contradicting, country_hint=country_norm)
            conf_tier, falsify = _confidence_and_falsification(supporting, contradicting, "", f"{country_norm} {title}")
            area = _plain_country_label(country_norm.title() if country_norm else "this corridor")
            if is_conv:
                plain_event = _infer_plain_event_topic(area, sup_items=supporting, extra_hints=title)
                trigger_src = _plain_signal_list(sup_items=supporting, extra_modes=[prov])
            elif is_series:
                plain_event = _infer_plain_event_topic(area, sup_items=supporting, extra_hints=title)
                trigger_src = _plain_signal_list(sup_items=supporting, extra_modes=[prov])
            elif prov == "gpsjam":
                plain_event = f"{area}: Flight GPS interference"
                trigger_src = _plain_signal_list(sup_items=supporting, extra_modes=["gpsjam"])
            elif prov in ("ooni", "ioda", "voidly_censorship"):
                plain_event = _infer_plain_event_topic(area, sup_items=supporting, extra_hints=f"{prov} {title}")
                trigger_src = _plain_signal_list(sup_items=supporting, extra_modes=[prov])
            elif prov == "fx_stress":
                plain_event = f"{area}: Unusual currency pressure"
                trigger_src = _plain_signal_list(sup_items=supporting, extra_modes=["fx_stress"])
            else:
                plain_event = _infer_plain_event_topic(area, sup_items=supporting, extra_hints=title)
                trigger_src = _plain_signal_list(sup_items=supporting, extra_modes=[prov])
            raw_topic = plain_event.split(":", 1)[1].strip() if ":" in plain_event else plain_event
            topic_phrase = re.sub(r"\bgps\b", "GPS", raw_topic.lower())
            sig_parts = [re.sub(r"\bgps\b", "GPS", p.strip().lower()) for p in trigger_src.split(",") if p.strip()]
            extra_sigs = [p for p in sig_parts if p not in topic_phrase]
            if is_series:
                primary_stmt = f"{area} is showing {topic_phrase} well outside seasonal norms."
            elif is_conv:
                primary_stmt = f"Multiple real-world monitors point to {topic_phrase} in {area}" + (f" ({', '.join(extra_sigs)})." if extra_sigs else ".")
            elif extra_sigs:
                primary_stmt = f"{area} is showing {topic_phrase}, alongside {', '.join(extra_sigs)}."
            else:
                primary_stmt = f"{area} is showing elevated {topic_phrase}."
            alt_stmt = "Routine traffic swings, localized technical glitches, or isolated reporting."
            bluf_s1 = primary_stmt
            real_ctr = next((c for c in contradicting if "news coverage" not in str(c.get("title") or "").lower()), None)
            if real_ctr:
                ctr_clean = re.sub(r"\bgps\b", "GPS", _clean(real_ctr["title"], 90).rstrip("."), flags=re.I)
                if len(ctr_clean) > 1:
                    ctr_clean = ctr_clean[0].lower() + ctr_clean[1:]
                bluf_s2 = f"However, {ctr_clean} or routine technical issues remain plausible."
            else:
                bluf_s2 = f"Alternatively, this may reflect {alt_stmt[0].lower() + alt_stmt[1:]}"
            for sitem in supporting:
                sitem["origin"] = _plain_origin_label(sitem.get("origin"))
                sitem["reason"] = _plain_evidence_reason(sitem.get("reason"))
            for citem in contradicting:
                citem["origin"] = _plain_origin_label(citem.get("origin"))
                citem["reason"] = _plain_evidence_reason(citem.get("reason"))
            emergent_hypotheses.append({
                "id": f"emergent:{country_norm or ev.get('id')}",
                "title": plain_event,
                "trigger_source": trigger_src,
                "tier": ev.get("severity"),
                "tier_label": ev.get("tier_label"),
                "lat": ev.get("lat"),
                "lon": ev.get("lon"),
                "coordinate_precision": ev.get("coordinate_precision"),
                "hypothesis_primary": primary_stmt,
                "hypothesis_alternative": alt_stmt,
                "event_bluf": f"{bluf_s1} {bluf_s2}",
                "confidence_tier": conf_tier,
                "falsification_criteria": falsify,
                "supporting_items": supporting[:8],
                "contradicting_items": contradicting[:8],
                "provisional_balance": pb,
                "analyst_approved": False,
            })

    # 3B. Add top GDELT discovery surges into Emergent Hypotheses (testing whether alternative evidence backs or denies news claims)
    ranked_surges = [nc for nc in narrative_checks if nc["kind"] == "gdelt_discovery_surge"]
    ranked_surges.sort(
        key=lambda nc: (
            -(nc.get("alternative_stream_count") or 0),
            -sum(len(social_by_country.get(c, [])) for c in (nc.get("countries") or [])),
            -(float(nc.get("media_share_ratio") or 0)),
        )
    )
    for nc in ranked_surges:
        if len(emergent_hypotheses) >= 22:
            break
        countries = nc["countries"]
        tag = next((c for c in countries if c != "united states of america"), countries[0]) if countries else nc["id"]
        if f"ev:{tag}:False" in seen_emergent:
            continue
        seen_emergent.add(f"ev:{tag}:False")
        extra_sup = []
        seen_titles = {x.get("title") for x in nc["supporting_items"]}
        partner_linked = False
        for c in countries:
            is_partner = bool(tag and c != tag)
            for sc_row in social_by_country.get(c, [])[:3]:
                hl = _clean(sc_row.get("headline"), 170)
                if not hl or _is_offtopic_social_noise(hl):
                    continue
                sc_dom = str(sc_row.get("domain") or "").lower()
                social_mode = "social" if sc_dom in ("kinetic_escalation", "maritime_naval", "comms_blackout", "border_mobilization") else "official"
                if is_partner and not _is_bilateral_linked(
                    hl,
                    tag,
                    row_countries=sc_row.get("countries"),
                    partner_country=c,
                    collection_mode=social_mode,
                ):
                    continue
                if is_partner:
                    partner_linked = True
                if hl not in seen_titles and (
                    int(sc_row.get("independent_claims_count") or 1) >= 2
                    or sc_row.get("domain") in ("kinetic_escalation", "maritime_naval", "comms_blackout", "border_mobilization")
                ):
                    seen_titles.add(hl)
                    extra_sup.append({
                        "title": hl,
                        "source_url": _safe_url(sc_row.get("lead_url")),
                        "origin": f"Social OSINT ({', '.join(sc_row.get('platforms') or [])}; {sc_row.get('independent_claims_count', 1)} claims)",
                        "reason": f"Cross-source social OSINT cluster ({sc_row.get('raw_mentions_collapsed', 1)} mentions collapsed).",
                    })
            for ctx_row in alt_by_country.get(c, [])[:6]:
                cm = str(ctx_row.get("collection_mode") or "")
                b, r = _alt_entry_direction(ctx_row)
                ct = _clean(ctx_row.get("title"), 180)
                if not ct or ct in seen_titles:
                    continue
                if is_partner and not _is_bilateral_linked(
                    ct,
                    tag,
                    row_countries=ctx_row.get("countries"),
                    partner_country=c,
                    collection_mode=cm,
                ):
                    continue
                if is_partner:
                    partner_linked = True
                if b == "supports" or cm in ("wiki_edits", "commercial"):
                    seen_titles.add(ct)
                    extra_sup.append({
                        "title": ct,
                        "source_url": _safe_url(ctx_row.get("source_url")),
                        "origin": f"Context feed ({cm})",
                        "reason": _clean(r, 220),
                    })
        sample_urls = [u for u in (nc.get("sample_article_urls") or []) if _safe_url(u)]
        seen_urls = {x.get("source_url") for x in (nc["supporting_items"] + extra_sup) if x.get("source_url")}
        other_countries = [c for c in countries if c != tag]
        has_bilateral_link = partner_linked or any(
            _is_bilateral_linked(x.get("title"), oc, partner_country=tag, collection_mode="gdelt")
            for oc in other_countries
            for x in (nc["supporting_items"] + extra_sup)
        )
        raw_pair_label = "–".join(_plain_country_label(p.strip()) for p in str(nc["label"]).split("–")) if "–" in str(nc["label"]) else _plain_country_label(nc["label"])
        primary_plain = _plain_country_label(tag.title() if tag in centers and len(countries) > 1 else nc["label"])
        clean_nc_label = raw_pair_label if has_bilateral_link else primary_plain
        sample_news = [
            {
                "title": f"News report: {clean_nc_label}",
                "source_url": u,
                "origin": "News coverage",
                "reason": f"News volume up ({nc.get('media_share_ratio')}× normal).",
            }
            for u in sample_urls[:3]
            if u not in seen_urls
        ]
        gdelt_sup = (
            nc["supporting_items"]
            + extra_sup[:6]
            + sample_news
            + ([{"title": f"News volume spike ({nc.get('media_share_ratio')}× normal)", "source_url": (sample_urls or [None])[0], "origin": "News coverage", "reason": "News reporting above recent 28-day average."}] if nc.get("media_share_ratio") and not sample_news else [])
        )
        conf_tier, falsify = _confidence_and_falsification(gdelt_sup, nc["contradicting_items"], "", f"gdelt {clean_nc_label}")
        osint_hits = sum(
            1
            for c in countries
            for sr in social_by_country.get(c, [])
            if not _is_offtopic_social_noise(sr.get("headline"))
            and (
                c == tag
                or _is_bilateral_linked(
                    sr.get("headline"),
                    tag,
                    row_countries=sr.get("countries"),
                    partner_country=c,
                    collection_mode="social",
                )
            )
        )
        primary_area = tag.title() if tag in centers and len(countries) > 1 else nc["label"]
        partner_area = ""
        if has_bilateral_link:
            if "–" in str(nc.get("label") or ""):
                parts = [p.strip() for p in str(nc["label"]).split("–", 1)]
                if len(parts) == 2 and parts[1]:
                    partner_area = parts[1]
            elif len(countries) > 1:
                partner_area = countries[1].title()
        em_title = _infer_plain_event_topic(
            primary_area,
            sup_items=gdelt_sup,
            has_gdelt=True,
            bilateral_partner=partner_area,
        )
        em_signals = _plain_signal_list(sup_items=gdelt_sup, has_gdelt=True)
        topic_phrase = em_title.split(":", 1)[1].strip().lower() if ":" in em_title else em_title.lower()
        g_primary = (
            f"News reporting on {clean_nc_label} indicates {topic_phrase}, backed by real-world signals ({em_signals.lower()})."
            if nc["verdict"] == "corroborated_by_alternative"
            else f"Breaking reporting and social media posts point to {topic_phrase} in {clean_nc_label}, though physical monitors remain partial."
            if extra_sup
            else f"Conflict-related news coverage involving {clean_nc_label} has risen sharply ({nc.get('media_share_ratio')}× normal), with limited physical confirmation so far."
        )
        g_alt = "A short-lived media cycle or localized dispute without wider escalation."
        for sitem in gdelt_sup:
            sitem["origin"] = _plain_origin_label(sitem.get("origin"))
            sitem["reason"] = _plain_evidence_reason(sitem.get("reason"))
        lat_lon = centers.get(tag, (nc.get("lat"), nc.get("lon")))
        pb_em = _score_bucket(gdelt_sup, nc["contradicting_items"], country_hint=tag) if extra_sup else nc["provisional_balance"]
        ratio_val = float(nc.get("media_share_ratio") or 0)
        tier_val = (
            "critical" if (osint_hits >= 6 and nc["verdict"] == "corroborated_by_alternative" and ratio_val >= 3.0) else
            "active" if (osint_hits >= 4 and (nc["verdict"] == "corroborated_by_alternative" or ratio_val >= 2.5)) else
            "high" if (nc["verdict"] == "corroborated_by_alternative" or osint_hits >= 2) else
            "watch"
        )
        tier_lbl = "Critical" if tier_val == "critical" else "Active" if tier_val == "active" else "Escalation" if tier_val == "high" else "Watch"
        emergent_hypotheses.append({
            "id": f"emergent:{nc['id']}",
            "title": em_title,
            "countries": list(countries) if has_bilateral_link else ([tag] if tag else []),
            "trigger_source": em_signals,
            "tier": tier_val,
            "tier_label": tier_lbl,
            "lat": lat_lon[0] if lat_lon else nc.get("lat"),
            "lon": lat_lon[1] if lat_lon else nc.get("lon"),
            "coordinate_precision": "Source-declared country centroid (GDELT lead); NOT incident GPS" if (lat_lon and lat_lon[0]) else "Unlocated country-pair lead",
            "hypothesis_primary": g_primary,
            "hypothesis_alternative": g_alt,
            "event_bluf": f"{g_primary} Alternatively, the spike could reflect {g_alt[0].lower() + g_alt[1:]}",
            "confidence_tier": conf_tier,
            "falsification_criteria": falsify,
            "supporting_items": gdelt_sup[:10],
            "contradicting_items": nc["contradicting_items"],
            "provisional_balance": pb_em,
            "analyst_approved": False,
        })

    # 2B. Cross-examine clustered multi-platform Social OSINT leads vs Physical Sensors & GDELT.
    osint_early_leads = []
    for sc in social_list[:20]:
        country_norm = str(sc.get("country") or "").strip().lower()
        if not country_norm:
            continue
        sensor_matches = []
        seen_sm = set()
        for row in alt_by_country.get(country_norm, []):
            b, reason = _alt_entry_direction(row)
            if b == "supports":
                sig_id = row.get("id") or row.get("title")
                if sig_id not in seen_sm:
                    seen_sm.add(sig_id)
                    sensor_matches.append({
                        "title": _clean(row.get("title"), 160),
                        "mode": row.get("collection_mode"),
                        "source_url": _safe_url(row.get("source_url")),
                        "reason": _clean(reason, 200),
                    })
        in_gdelt = country_norm in gdelt_surge_countries
        has_sensor = bool(sensor_matches)
        cross_verdict = (
            "corroborated_ahead_of_news" if has_sensor and not in_gdelt else
            "corroborated_with_sensors" if has_sensor else
            "social_chatter_ahead_of_news" if not in_gdelt else
            "social_chatter_with_news"
        )
        lead_entry = {
            "id": _clean(sc.get("id"), 80),
            "country": country_norm,
            "domain": sc.get("domain"),
            "headline": _clean(sc.get("headline"), 190),
            "lead_url": _safe_url(sc.get("lead_url")),
            "platforms": sc.get("platforms") or [],
            "signal_quality": sc.get("signal_quality"),
            "independent_claims_count": sc.get("independent_claims_count", 1),
            "raw_mentions_collapsed": sc.get("raw_mentions_collapsed", 1),
            "latest_at": sc.get("latest_at"),
            "cross_verdict": cross_verdict,
            "sensor_matches": sensor_matches[:4],
            "analyst_approved": False,
        }
        osint_early_leads.append(lead_entry)

        has_dynamic_sensor = any(
            m.get("mode") not in ("official", "ooni", "voidly_censorship")
            for m in sensor_matches
        )
        is_crisis_domain = sc.get("domain") in ("kinetic_escalation", "maritime_naval", "comms_blackout", "border_mobilization")
        is_offtopic = _is_offtopic_social_noise(sc.get("headline"))
        high_osint = (
            int(sc.get("independent_claims_count") or 1) >= 3
            or len(social_by_country.get(country_norm, [])) >= 2
        ) and is_crisis_domain
        if (not is_offtopic and (is_crisis_domain or has_dynamic_sensor)) and (
            (cross_verdict == "corroborated_ahead_of_news" and (
                sc.get("platform_count", 1) >= 2 or sc.get("independent_claims_count", 1) >= 2
            )) or (high_osint and f"ev:{country_norm}:False" not in seen_emergent)
        ):
            div_key = f"osint:{country_norm}"
            if cross_verdict == "corroborated_ahead_of_news" and div_key not in seen_div:
                seen_div.add(div_key)
                pre_news_divergences.append({
                    "id": f"pre:{sc.get('id')}",
                    "title": _clean(sc.get("headline"), 180),
                    "country": country_norm,
                    "severity": "high",
                    "tier_label": "OSINT + Sensor Lead",
                    "provider": " + ".join(sc.get("platforms") or ["osint"]) + f" + {sensor_matches[0].get('mode')}",
                    "lat": centers.get(country_norm, (None, None))[0],
                    "lon": centers.get(country_norm, (None, None))[1],
                    "coordinate_precision": "Country theater centroid; root-deduplicated social + sensor match",
                    "observed_at": sc.get("latest_at"),
                    "source_url": _safe_url(sc.get("lead_url")),
                    "reason": f"{sc.get('independent_claims_count', 1)} independent social claims corroborated by {sensor_matches[0].get('mode')}: {sensor_matches[0].get('title')}.",
                    "gdelt_status": "Quiet in GDELT discovery surges; social + physical telemetry lead",
                })
            ekey = f"ev:{country_norm}:False"
            if ekey not in seen_emergent and len(emergent_hypotheses) < 25:
                seen_emergent.add(ekey)
                sup_items = [
                    {
                        "title": m["title"],
                        "source_url": m["source_url"],
                        "origin": f"Alternative feed ({m['mode']})",
                        "reason": m["reason"],
                    }
                    for m in sensor_matches[:4]
                ]
                for sc_extra in social_by_country.get(country_norm, [])[:3]:
                    hl_extra = _clean(sc_extra.get("headline"), 160)
                    if not hl_extra or _is_offtopic_social_noise(hl_extra):
                        continue
                    sup_items.append({
                        "title": hl_extra,
                        "source_url": _safe_url(sc_extra.get("lead_url")),
                        "origin": f"Social OSINT ({', '.join(sc_extra.get('platforms') or [])}; {sc_extra.get('independent_claims_count', 1)} claims)",
                        "reason": f"Collapsed from {sc_extra.get('raw_mentions_collapsed', 1)} raw social posts.",
                    })
                ctr_items = [{
                    "title": "Broader news coverage remains near normal" if not in_gdelt else "Physical monitor confirmation remains partial",
                    "source_url": "https://data.gdeltproject.org/events/",
                    "origin": "News coverage check" if not in_gdelt else "Monitor coverage check",
                    "reason": "Early real-world monitors and social reports appeared before mainstream news." if not in_gdelt else "Social reports surged before full physical confirmation.",
                }]
                lat_lon = centers.get(country_norm, (None, None))
                conf_tier, falsify = _confidence_and_falsification(sup_items, ctr_items, "", f"{country_norm} {sc.get('domain') or ''} {sc.get('headline') or ''}")
                dom_plain = {
                    "kinetic_escalation": "conflict & security",
                    "maritime_naval": "shipping & naval",
                    "comms_blackout": "internet disruption",
                    "border_mobilization": "border & troop",
                    "general_geopolitical": "regional security",
                }.get(str(sc.get("domain") or "").lower(), "security")
                clean_area = _plain_country_label(country_norm.title())
                o_primary = (
                    f"{clean_area} is seeing active {dom_plain} developments backed by independent monitors and social reporting ahead of major news."
                    if sensor_matches
                    else f"{clean_area} is seeing multiple independent {dom_plain} reports across social channels."
                )
                o_alt = "Localized incident or routine baseline activity amplified online."
                osint_domains = [sc.get("domain")] + [
                    sc_extra.get("domain") for sc_extra in social_by_country.get(country_norm, [])[:3]
                ]
                osint_headlines = [sc.get("headline")] + [
                    sc_extra.get("headline") for sc_extra in social_by_country.get(country_norm, [])[:3]
                ]
                osint_title = _infer_plain_event_topic(
                    country_norm.title(),
                    sup_items=sup_items,
                    domains=osint_domains,
                    social_headlines=osint_headlines,
                )
                osint_signals = _plain_signal_list(
                    sup_items=sup_items,
                    extra_modes=["social"] + [str(m.get("collection_mode") or "") for m in sensor_matches],
                )
                for sitem in sup_items:
                    sitem["origin"] = _plain_origin_label(sitem.get("origin"))
                    sitem["reason"] = _plain_evidence_reason(sitem.get("reason"))
                linked_osint_countries = [country_norm]
                for c_hit in match_countries_in_text(sc.get("headline")):
                    if c_hit != country_norm and c_hit in centers and c_hit not in linked_osint_countries and len(linked_osint_countries) < 3:
                        linked_osint_countries.append(c_hit)
                emergent_hypotheses.append({
                    "id": f"emergent:osint:{country_norm}",
                    "title": osint_title,
                    "countries": linked_osint_countries,
                    "trigger_source": osint_signals,
                    "tier": "high",
                    "tier_label": "Escalation",
                    "lat": lat_lon[0],
                    "lon": lat_lon[1],
                    "coordinate_precision": "Source-declared country centroid; NOT incident GPS",
                    "hypothesis_primary": o_primary,
                    "hypothesis_alternative": o_alt,
                    "event_bluf": f"{o_primary} Meanwhile, broader news coverage remains near normal, leaving {o_alt[0].lower() + o_alt[1:]}",
                    "confidence_tier": conf_tier,
                    "falsification_criteria": falsify,
                    "supporting_items": sup_items[:12],
                    "contradicting_items": ctr_items,
                    "provisional_balance": _score_bucket(sup_items, ctr_items, country_hint=country_norm),
                    "analyst_approved": False,
                })

    # 3B. Direct Indicator-Family -> Hypothesis Promotion across ALL dynamic_bins clusters worldwide
    fam_list = [f for f in ((dynamic_families or {}).get("families") or []) if isinstance(f, dict)]
    for fam in fam_list:
        if len(emergent_hypotheses) >= 30:
            break
        if fam.get("state") not in ("emerging", "monitoring"):
            continue
        sfams = sorted({str(x) for x in (fam.get("source_families") or []) if x})
        provs = sorted({str(x) for x in (fam.get("providers") or []) if x})
        roots_n = int(fam.get("information_root_count") or 0)
        dm = fam.get("anomaly_metric") or {}
        z_score = dm.get("z_score") if dm.get("status") == "calibrated_metric" else None
        is_extreme = isinstance(z_score, (int, float)) and abs(z_score) >= 2.0
        # Require either multi-feed convergence or strong novelty + multiple roots
        if not ((len(sfams) >= 2 or len(provs) >= 2 or is_extreme) and (fam.get("new_activity") or is_extreme) and roots_n >= 2):
            continue
        fam_title = _clean(fam.get("title"), 160)
        if not fam_title:
            continue
        c_matches = match_countries_in_text(f"{fam.get('country') or ''} {fam_title}")
        c_norm = c_matches[0] if c_matches else str(fam.get("country") or "").split(",")[0].replace("iso:", "").strip().lower()
        if c_norm and c_norm in ISO2_TO_COUNTRY.values():
            pass
        elif len(c_norm) == 2 and c_norm.upper() in ISO2_TO_COUNTRY:
            c_norm = ISO2_TO_COUNTRY[c_norm.upper()]
        ekey = f"ev:{c_norm}:{bool(is_extreme)}"
        fam_eid = f"emergent:family:{str(fam.get('id') or '')[:32]}"
        if ekey in seen_emergent or any(e.get("id") == fam_eid for e in emergent_hypotheses):
            continue
        seen_emergent.add(ekey)
        sup_items = []
        for s in (fam.get("sources") or [])[:10]:
            if not isinstance(s, dict):
                continue
            sup_items.append({
                "title": _clean(s.get("title") or fam_title, 180),
                "source_url": _safe_url(s.get("source_url")),
                "origin": f"Indicator family ({s.get('collection_mode') or s.get('provider') or 'feed'})",
                "reason": _clean(fam.get("reason") or "Multi-source dynamic cluster activity", 200),
            })
        if not sup_items:
            continue
        ctr_items = []
        for hrow in (hazards_by_country.get(c_norm) or [])[:2]:
            ctr_items.append({
                "title": _clean(hrow.get("title"), 180),
                "source_url": _safe_url(hrow.get("source_url")),
                "origin": f"Environmental confounder ({hrow.get('collection_mode')})",
                "reason": "Co-occurring environmental hazard may explain baseline disruption.",
            })
        if c_norm and c_norm not in gdelt_surge_countries:
            ctr_items.append({
                "title": "GDELT mainstream discovery volume remains near baseline",
                "source_url": "https://data.gdeltproject.org/events/",
                "origin": "GDELT baseline check",
                "reason": "Alternative indicator cluster active ahead of mainstream GDELT surge.",
            })
        lat_lon = centers.get(c_norm, (None, None))
        modes_label = ", ".join(sfams[:3]).replace("_", " ") or "multi-source indicators"
        f_primary = f"Recent {modes_label} cluster activity around {fam_title} reflects an emerging operational development across {len(provs)} providers."
        f_alt = "Routine seasonal operations, scheduled maintenance, or coincidental multi-feed reporting without strategic intent."
        conf_tier, falsify = _confidence_and_falsification(sup_items, ctr_items, f_alt, fam_title)
        clean_fam_title = _infer_plain_event_topic(
            c_norm.title() if c_norm else fam_title,
            sup_items=sup_items,
            domains=sfams,
            extra_hints=fam_title,
        )
        fam_signals = _plain_signal_list(sup_items=sup_items, extra_modes=sfams + provs)
        emergent_hypotheses.append({
            "id": fam_eid,
            "title": clean_fam_title,
            "trigger_source": fam_signals,
            "tier": "active" if (is_extreme or len(sfams) >= 2) else "high",
            "tier_label": "Active" if (is_extreme or len(sfams) >= 2) else "Escalation",
            "lat": lat_lon[0],
            "lon": lat_lon[1],
            "coordinate_precision": "Subject-country centroid or unlocated dynamic cluster; NOT incident GPS",
            "hypothesis_primary": f_primary,
            "hypothesis_alternative": f_alt,
            "event_bluf": f"{f_primary} Competing explanation: {f_alt[0].lower() + f_alt[1:]}",
            "confidence_tier": conf_tier,
            "falsification_criteria": falsify,
            "supporting_items": sup_items,
            "contradicting_items": ctr_items,
            "provisional_balance": _score_bucket(sup_items, ctr_items, country_hint=c_norm),
            "analyst_approved": False,
        })

    # Rank narrative_checks so highest ratio & strongest corroboration rise first.
    narrative_checks.sort(
        key=lambda x: (
            0 if x["kind"] == "gdelt_discovery_surge" else 1,
            -(x.get("alternative_stream_count") or 0),
            -(float(x.get("media_share_ratio") or 0)),
        )
    )

    return {
        "schema": SCHEMA,
        "generated_at": now,
        "analyst_approved": False,
        "probability_claimed": False,
        "summary": {
            "gdelt_claims_checked": len(narrative_checks),
            "gdelt_corroborated_count": sum(1 for x in narrative_checks if x["verdict"] == "corroborated_by_alternative"),
            "gdelt_media_only_count": sum(1 for x in narrative_checks if x["verdict"] == "media_only_uncorroborated"),
            "pre_news_divergences_count": len(pre_news_divergences),
            "emergent_hypotheses_count": len(emergent_hypotheses),
            "osint_clusters_count": len(osint_early_leads[:15]),
            "osint_corroborated_count": sum(1 for x in osint_early_leads[:15] if x["cross_verdict"].startswith("corroborated_")),
            "active_registry_modes": active_registry_modes,
            "active_registry_mode_count": len(active_registry_modes),
        },
        "emergent_hypotheses": emergent_hypotheses,
        "narrative_checks": narrative_checks,
        "pre_news_divergences": pre_news_divergences[:25],
        "osint_early_leads": osint_early_leads[:15],
    }
