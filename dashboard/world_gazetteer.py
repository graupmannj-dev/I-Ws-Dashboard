"""Global UN / ISO-3166 country & strategic hub gazetteer for dynamic attribution.

Zero external dependencies. Keeps CAIRN free of fixed theater allowlists so
emerging geopolitical, infrastructure, aviation, maritime, and social signals
in any country worldwide can be attributed consistently across collectors.
"""
from __future__ import annotations

import re

# (ISO2, ISO3, canonical_name_lower, extra_aliases_and_capitals)
WORLD_COUNTRIES = (
    ("AF", "AFG", "afghanistan", ("kabul", "kandahar", "torkham")),
    ("AL", "ALB", "albania", ("tirana",)),
    ("DZ", "DZA", "algeria", ("algiers", "oran")),
    ("AO", "AGO", "angola", ("luanda",)),
    ("AR", "ARG", "argentina", ("buenos aires",)),
    ("AM", "ARM", "armenia", ("yerevan",)),
    ("AU", "AUS", "australia", ("canberra", "sydney", "melbourne", "darwin")),
    ("AT", "AUT", "austria", ("vienna",)),
    ("AZ", "AZE", "azerbaijan", ("baku", "nakhchivan")),
    ("BH", "BHR", "bahrain", ("manama",)),
    ("BD", "BGD", "bangladesh", ("dhaka", "chittagong")),
    ("BY", "BLR", "belarus", ("minsk", "brest")),
    ("BE", "BEL", "belgium", ("brussels", "antwerp")),
    ("BZ", "BLZ", "belize", ("belmopan",)),
    ("BJ", "BEN", "benin", ("porto-novo", "cotonou")),
    ("BT", "BTN", "bhutan", ("thimphu",)),
    ("BO", "BOL", "bolivia", ("la paz", "sucre")),
    ("BA", "BIH", "bosnia and herzegovina", ("sarajevo", "bosnia")),
    ("BW", "BWA", "botswana", ("gaborone",)),
    ("BR", "BRA", "brazil", ("brasilia", "sao paulo", "rio de janeiro")),
    ("BN", "BRN", "brunei", ("bandar seri begawan",)),
    ("BG", "BGR", "bulgaria", ("sofia", "varna")),
    ("BF", "BFA", "burkina faso", ("ouagadougou",)),
    ("BI", "BDI", "burundi", ("bujumbura", "gitega")),
    ("KH", "KHM", "cambodia", ("phnom penh", "preah vihear")),
    ("CM", "CMR", "cameroon", ("yaounde", "douala")),
    ("CA", "CAN", "canada", ("ottawa", "toronto", "vancouver")),
    ("CF", "CAF", "central african republic", ("bangui",)),
    ("TD", "TCD", "chad", ("n'djamena", "ndjamena")),
    ("CL", "CHL", "chile", ("santiago", "valparaiso")),
    ("CN", "CHN", "china", ("chinese", "beijing", "shanghai", "guangzhou", "pla", "south china sea", "scarborough", "second thomas")),
    ("CO", "COL", "colombia", ("bogota", "medellin")),
    ("KM", "COM", "comoros", ("moroni",)),
    ("CG", "COG", "republic of the congo", ("brazzaville",)),
    ("CD", "COD", "democratic republic of the congo", ("drc", "dr congo", "kinshasa", "goma", "north kivu", "m23", "congo")),
    ("CR", "CRI", "costa rica", ("san jose",)),
    ("CI", "CIV", "ivory coast", ("cote d'ivoire", "abidjan", "yamoussoukro")),
    ("HR", "HRV", "croatia", ("zagreb",)),
    ("CU", "CUB", "cuba", ("havana", "cuban", "guantanamo", "matanzas", "santiago de cuba", "strait of florida", "florida straits")),
    ("CY", "CYP", "cyprus", ("nicosia", "limassol")),
    ("CZ", "CZE", "czech republic", ("czechia", "prague")),
    ("DK", "DNK", "denmark", ("copenhagen", "kattegat", "skagerrak", "greenland", "nuuk")),
    ("DJ", "DJI", "djibouti", ("bab el-mandeb",)),
    ("DO", "DOM", "dominican republic", ("santo domingo",)),
    ("EC", "ECU", "ecuador", ("quito", "guayaquil")),
    ("EG", "EGY", "egypt", ("cairo", "suez", "suez canal", "sinai", "alexandria")),
    ("SV", "SLV", "el salvador", ("san salvador",)),
    ("GQ", "GNQ", "equatorial guinea", ("malabo",)),
    ("ER", "ERI", "eritrea", ("asmara", "massawa", "assab")),
    ("EE", "EST", "estonia", ("tallinn",)),
    ("SZ", "SWZ", "eswatini", ("mbabane",)),
    ("ET", "ETH", "ethiopia", ("addis ababa", "tigray", "amhara", "oromia")),
    ("FJ", "FJI", "fiji", ("suva",)),
    ("FI", "FIN", "finland", ("helsinki",)),
    ("FR", "FRA", "france", ("french", "paris", "marseille")),
    ("GA", "GAB", "gabon", ("libreville",)),
    ("GM", "GMB", "gambia", ("banjul",)),
    ("GE", "GEO", "georgia", ("tbilisi", "abkhazia", "south ossetia")),
    ("DE", "DEU", "germany", ("german", "berlin", "frankfurt", "munich", "hamburg")),
    ("GH", "GHA", "ghana", ("accra",)),
    ("GR", "GRC", "greece", ("athens", "piraeus", "aegean")),
    ("GT", "GTM", "guatemala", ("guatemala city",)),
    ("GN", "GIN", "guinea", ("conakry",)),
    ("GW", "GNB", "guinea-bissau", ("bissau",)),
    ("GY", "GUY", "guyana", ("georgetown", "essequibo")),
    ("HT", "HTI", "haiti", ("port-au-prince",)),
    ("HN", "HND", "honduras", ("tegucigalpa",)),
    ("HU", "HUN", "hungary", ("budapest",)),
    ("IS", "ISL", "iceland", ("reykjavik",)),
    ("IN", "IND", "india", ("new delhi", "mumbai", "ladakh", "kashmir")),
    ("ID", "IDN", "indonesia", ("jakarta", "natuna", "malacca")),
    ("IR", "IRN", "iran", ("tehran", "hormuz", "strait of hormuz", "bandar abbas", "isfahan", "natanz", "persian gulf", "iranian", "irgc", "иран", "ایران")),
    ("IQ", "IRQ", "iraq", ("iraqi", "baghdad", "basra", "erbil", "kirkuk", "khor mor", "jurf al-sakhar", "kataib hezbollah")),
    ("IE", "IRL", "ireland", ("dublin",)),
    ("IL", "ISR", "israel", ("israeli", "tel aviv", "jerusalem", "haifa", "idf", "negev", "израиль")),
    ("IT", "ITA", "italy", ("italian", "rome", "trieste", "naples")),
    ("JM", "JAM", "jamaica", ("kingston",)),
    ("JP", "JPN", "japan", ("tokyo", "okinawa", "senkaku", "tsushima", "yokosuka")),
    ("JO", "JOR", "jordan", ("jordanian", "amman", "aqaba")),
    ("KZ", "KAZ", "kazakhstan", ("astana", "almaty")),
    ("KE", "KEN", "kenya", ("nairobi", "mombasa", "moyale")),
    ("KW", "KWT", "kuwait", ("kuwait city",)),
    ("KG", "KGZ", "kyrgyzstan", ("bishkek",)),
    ("LA", "LAO", "laos", ("vientiane",)),
    ("LV", "LVA", "latvia", ("riga",)),
    ("LB", "LBN", "lebanon", ("lebanese", "beirut", "litani", "hezbollah", "ливан")),
    ("LS", "LSO", "lesotho", ("maseru",)),
    ("LR", "LBR", "liberia", ("monrovia",)),
    ("LY", "LBY", "libya", ("libyan", "tripoli", "benghazi", "sharara")),
    ("LT", "LTU", "lithuania", ("vilnius", "klaipeda")),
    ("LU", "LUX", "luxembourg", ()),
    ("MG", "MDG", "madagascar", ("antananarivo",)),
    ("MW", "MWI", "malawi", ("lilongwe",)),
    ("MY", "MYS", "malaysia", ("kuala lumpur",)),
    ("ML", "MLI", "mali", ("bamako", "gao", "kidal")),
    ("MT", "MLT", "malta", ("valletta",)),
    ("MR", "MRT", "mauritania", ("nouakchott",)),
    ("MX", "MEX", "mexico", ("mexico city", "veracruz")),
    ("MD", "MDA", "moldova", ("chisinau", "transnistria")),
    ("MN", "MNG", "mongolia", ("ulaanbaatar",)),
    ("ME", "MNE", "montenegro", ("podgorica",)),
    ("MA", "MAR", "morocco", ("rabat", "casablanca", "tangier")),
    ("MZ", "MOZ", "mozambique", ("maputo", "cabo delgado")),
    ("MM", "MMR", "myanmar", ("mya", "burma", "burmese", "yangon", "naypyidaw", "mandalay", "rakhine", "shan state")),
    ("NA", "NAM", "namibia", ("windhoek",)),
    ("NP", "NPL", "nepal", ("kathmandu",)),
    ("NL", "NLD", "netherlands", ("dutch", "amsterdam", "rotterdam", "the hague")),
    ("NZ", "NZL", "new zealand", ("wellington", "auckland")),
    ("NI", "NIC", "nicaragua", ("managua",)),
    ("NE", "NER", "niger", ("niamey", "agadez")),
    ("NG", "NGA", "nigeria", ("abuja", "lagos", "maiduguri")),
    ("KP", "PRK", "north korea", ("dprk", "pyongyang", "north korean")),
    ("MK", "MKD", "north macedonia", ("skopje",)),
    ("NO", "NOR", "norway", ("norwegian", "oslo", "bergen", "tromso", "svalbard")),
    ("OM", "OMN", "oman", ("omani", "muscat", "salalah", "duqm")),
    ("PK", "PAK", "pakistan", ("pakistani", "islamabad", "karachi", "balochistan", "khyber", "gwadar")),
    ("PS", "PSE", "palestine", ("gaza", "rafah", "west bank", "khan younis", "газа")),
    ("PA", "PAN", "panama", ("panama city", "panama canal")),
    ("PG", "PNG", "papua new guinea", ("port moresby",)),
    ("PY", "PRY", "paraguay", ("asuncion",)),
    ("PE", "PER", "peru", ("lima", "callao")),
    ("PH", "PHL", "philippines", ("philippine", "filipino", "manila", "luzon", "west philippine sea", "sabina shoal")),
    ("PL", "POL", "poland", ("polish", "warsaw", "gdansk", "suwalki", "rzeszow")),
    ("PT", "PRT", "portugal", ("lisbon",)),
    ("QA", "QAT", "qatar", ("qatari", "doha", "al udeid")),
    ("RO", "ROU", "romania", ("bucharest", "constanta")),
    ("RU", "RUS", "russia", ("moscow", "kremlin", "kaliningrad", "belgorod", "kursk", "novorossiysk", "murmansk", "sevastopol", "russian", "росси", "москв")),
    ("RW", "RWA", "rwanda", ("kigali",)),
    ("SA", "SAU", "saudi arabia", ("saudi", "riyadh", "jeddah", "yanbu", "jizan", "aramco", "pif tower", "kafd")),
    ("SN", "SEN", "senegal", ("dakar",)),
    ("RS", "SRB", "serbia", ("belgrade",)),
    ("SL", "SLE", "sierra leone", ("freetown",)),
    ("SG", "SGP", "singapore", ("jurong", "tuas", "changi")),
    ("SK", "SVK", "slovakia", ("bratislava",)),
    ("SI", "SVN", "slovenia", ("ljubljana", "koper")),
    ("SO", "SOM", "somalia", ("mogadishu", "somaliland", "berbera", "al-shabaab")),
    ("ZA", "ZAF", "south africa", ("pretoria", "cape town", "durban", "johannesburg")),
    ("KR", "KOR", "south korea", ("seoul", "busan", "panmunjom", "dmz", "rok", "south korean")),
    ("SS", "SSD", "south sudan", ("juba",)),
    ("ES", "ESP", "spain", ("madrid", "algeciras", "gibraltar")),
    ("LK", "LKA", "sri lanka", ("colombo", "hambantota")),
    ("SD", "SDN", "sudan", ("sudanese", "sud", "khartoum", "darfur", "el fasher", "port sudan")),
    ("SR", "SUR", "suriname", ("paramaribo",)),
    ("SE", "SWE", "sweden", ("stockholm", "gotland")),
    ("CH", "CHE", "switzerland", ("zurich", "geneva", "bern")),
    ("SY", "SYR", "syria", ("syrian", "damascus", "aleppo", "latakia", "tartus", "deir ez-zor", "сирия")),
    ("TW", "TWN", "taiwan", ("taipei", "kinmen", "taiwan strait", "bashi", "penghu", "kaohsiung", "taiwanese")),
    ("TJ", "TJK", "tajikistan", ("dushanbe",)),
    ("TZ", "TZA", "tanzania", ("dar es salaam", "dodoma")),
    ("TH", "THA", "thailand", ("thai", "bangkok")),
    ("TL", "TLS", "timor-leste", ("east timor", "dili")),
    ("TG", "TGO", "togo", ("lome",)),
    ("TT", "TTO", "trinidad and tobago", ("port of spain",)),
    ("TN", "TUN", "tunisia", ("tunis",)),
    ("TR", "TUR", "turkey", ("turkish", "türkiye", "turkiye", "ankara", "istanbul", "bosphorus", "dardanelles")),
    ("TM", "TKM", "turkmenistan", ("ashgabat",)),
    ("UG", "UGA", "uganda", ("kampala",)),
    ("UA", "UKR", "ukraine", ("kyiv", "kiev", "kharkiv", "odesa", "odessa", "crimea", "kerch", "donetsk", "zaporizhzhia", "dnipro", "black sea", "ukrainian", "украин", "україн")),
    ("AE", "ARE", "united arab emirates", ("uae", "emirati", "abu dhabi", "dubai", "fujairah", "jebel ali")),
    ("GB", "GBR", "united kingdom", ("uk", "british", "britain", "london", "royal navy", "ukmto", "fcdo")),
    ("US", "USA", "united states of america", ("united states", "american", "usa", "washington", "pentagon", "centcom", "indopacom", "faa")),
    ("UY", "URY", "uruguay", ("montevideo",)),
    ("UZ", "UZB", "uzbekistan", ("tashkent",)),
    ("VE", "VEN", "venezuela", ("caracas", "maracaibo")),
    ("VN", "VNM", "vietnam", ("hanoi", "ho chi minh", "cam ranh", "haiphong")),
    ("YE", "YEM", "yemen", ("yemeni", "sanaa", "houthi", "hodeidah", "aden", "bab el-mandeb", "red sea", "socotra", "йемен")),
    ("ZM", "ZMB", "zambia", ("lusaka",)),
    ("ZW", "ZWE", "zimbabwe", ("harare",)),
)

ISO2_TO_COUNTRY_FULL = {iso2: canon for iso2, _iso3, canon, _aliases in WORLD_COUNTRIES}

COUNTRY_ALIASES_FULL = {}
for _iso2, _iso3, _canon, _aliases in WORLD_COUNTRIES:
    COUNTRY_ALIASES_FULL[_iso2.lower()] = _canon
    COUNTRY_ALIASES_FULL[_iso3.lower()] = _canon
    COUNTRY_ALIASES_FULL[_canon] = _canon
    for _al in _aliases:
        COUNTRY_ALIASES_FULL[_al.lower()] = _canon

COUNTRY_ALIASES_FULL["united states"] = "united states of america"
COUNTRY_ALIASES_FULL["sahel"] = "mali"

# Title-cased forms matching official heading conventions in topic_families.py
COUNTRIES_TITLE_SET = frozenset(
    " ".join(w.capitalize() if w not in ("and", "of", "the") else w for w in canon.split())
    for _i2, _i3, canon, _al in WORLD_COUNTRIES
) | frozenset({"United States", "United Kingdom", "Dr Congo", "Ivory Coast"})

# Regex matching canonical country names and unambiguous strategic capitals/hubs (>= 4 chars)
_SEARCH_TERMS = sorted(
    {
        term
        for _i2, _i3, canon, aliases in WORLD_COUNTRIES
        for term in (canon, *aliases)
        if len(term) >= 4 and term not in ("centcom", "indopacom", "ukmto", "fcdo", "royal navy", "west bank")
    },
    key=len,
    reverse=True,
)
_TERM_REGEX = re.compile(r"(?<!\w)(" + "|".join(re.escape(t) for t in _SEARCH_TERMS) + r")(?!\w)", re.I)


def resolve_country(text: str | None) -> str | None:
    """Resolve an ISO code, country name, or known capital/alias to canonical lowercase name."""
    raw = str(text or "").strip().lower()
    if not raw:
        return None
    return COUNTRY_ALIASES_FULL.get(raw)


_US_ABBREV_RX = re.compile(r"\bU\.S\.|\bFAA\b|\bUS\s+(?=[A-Z]|military|navy|shipping|forces|embassy|officials|aid|strikes|troops)")
_UAE_ABBREV_RX = re.compile(r"\bU\.A\.E\.|\bUAE\b")


def match_countries_in_text(text: str | None) -> list[str]:
    """Return ordered list of canonical lowercase countries mentioned in free text."""
    raw = str(text or "")
    seen: list[str] = []
    for match in _TERM_REGEX.finditer(raw):
        canon = COUNTRY_ALIASES_FULL.get(match.group(1).lower())
        if canon and canon not in seen:
            seen.append(canon)
    if "united states of america" not in seen and _US_ABBREV_RX.search(raw):
        seen.append("united states of america")
    if "united arab emirates" not in seen and _UAE_ABBREV_RX.search(raw):
        seen.append("united arab emirates")
    return seen
