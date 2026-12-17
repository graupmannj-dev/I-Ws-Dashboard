"""CAIRN nominal source geography and health — what a collector can/does cover.

This is a CAPABILITY ledger, *not* a geographic coverage probability map.
Source-published jurisdiction, issuer origin and sampled observation footprint
must never be conflated. Missing or quiet feeds do NOT mean no risk.
"""
from __future__ import annotations

SCHEMA="cairn.source-geography.v1"

# coverage_class:
# national_sample: a single national jurisdiction with meaningful incompleteness
# regional: bounded multi-country waters or aeronautical regions
# global_bounded: provider indexes worldwide but with threshold/window caps
# global_unlocated: world aggregate without valid incident or country locations
# narrative_only: descriptive reporting without sensor completeness claims
# market_selected: selected market expectations, no full territory claim
# unknown: require supplier documentation before making location assertions
#
# Countries list only *explicit source-jurisdiction codes*, not incident sites,
# satellite/probe locations or geographic extrapolations from headlines.
CATALOG={
 "usgs":("US",[],"global_bounded","Global M4.5+ earthquakes; past-day source cutoff","physical_seismic"),
 "eonet":("US",[],"global_bounded","World natural events; seven-day open-event sample","environmental_catalog"),
 "ioda":("US",[],"global_bounded","World internet-outage discovery; capped country queries","network_measurement"),
 "ripe":("NL",[],"global_unlocated","K-root global public ping cohort only; NOT country availability","network_aggregate"),
 "swpc":("US",[],"global_unlocated","Solar/geomagnetic bulletin context; not a located threat site","official_weather"),
 "commercial":(None,[],"narrative_only","Selected trade news; not observed port flow","media"),
 "official":("US/GB",[],"narrative_only","Selected U.S./U.K. advisories; narrative country coverage","official_notice"),
 "watchlist":(None,[],"market_selected","Selected market contracts only","market_quote"),
 "nga":("US",[],"regional","Maritime notice areas vary by bulletin; not global coverage","official_notice"),
 "amsa":("AU",[],"regional","NAVAREA X only","official_notice"),
 "live_airspace":("US",["US"],"national_sample","FAA U.S. temporary flight restriction sample","official_notice"),
 "live_maritime":("DK",[],"regional","Danish NIORD regional North Sea/Baltic notices","official_notice"),
 "nws":("US",["US"],"national_sample","Florida-area U.S. weather alert sample only","weather_notice"),
 "usace":("US",["US"],"national_sample","U.S. waterway notices in three sampled districts","official_notice"),
 "coops":("US",["US"],"national_sample","Three U.S. monitored port-level water stations","physical_station"),
 "faa_nas":("US",["US"],"national_sample","Selected U.S. FAA NAS system interruptions","aviation_operations"),
 "uk_tenders":("GB",["GB"],"national_sample","UK Find a Tender bounded OCDS releases","public_procurement"),
 "cbp_wait":("US",["US"],"national_sample","U.S. border crossings: port-local commercial wait estimates","transport_delay"),
 "wiki_edits":(None,[],"global_unlocated","14 Wikipedia language editions; language NOT editor origin","attention_proxy"),
 "bmkg_quake":("ID",["ID"],"national_sample","Indonesia BMKG M5+ last 15 earthquakes; overlaps USGS","physical_seismic"),
 "bmkg_nowcast":("ID",["ID"],"national_sample","Indonesia BMKG provincial severe-weather nowcast","weather_notice"),
 "inmet_br":("BR",["BR"],"national_sample","Brazil INMET official weather warnings","weather_notice"),
 "imd_in":("IN",["IN"],"national_sample","India IMD official alerts via WMO relay, no independent event","weather_notice"),
 "saws_za":("ZA",["ZA"],"national_sample","South Africa SAWS alerts via WMO relay","weather_notice"),
 "sg_mpa":("SG",["SG"],"national_sample","Singapore MPA monthly port arrivals, lagged NOT live","physical_maritime_lagged"),
 "ons_br":("BR",["BR"],"national_sample","Brazil ONS verified half-hour electricity load, four macroregions, two-day historical lag; not outages","physical_grid_load_lagged"),
 "tw_power":("TW",["TW"],"national_sample","Taiwan Taipower reported national load; publisher release clock, not localized power disturbance","physical_national_grid_snapshot"),
 "ris_bgp":("NL",[],"global_unlocated","RIPE RIS route activity for six selected non-Western operator ASNs; AS location is NOT affected event site","public_routing_measurement"),
 "ooni":("IT",[],"global_bounded","OONI 7-day WhatsApp and Telegram probe anomaly counts by country; probe-sample dependent, not complete shutdown proof","network_censorship_measurement"),
 "gpsjam":("US",[],"regional","GPSJam daily H3-res4 ADS-B GNSS interference ratios across 12 strategic maritime/border corridors and global manifest","gnss_interference_telemetry"),
 "fx_stress":("DE",[],"global_bounded","ECB/Frankfurter daily USD exchange-rate moves for 12 emerging/strategic currencies vs 20-day robust baseline","currency_reference_market"),
 "gdacs":("EU",[],"global_bounded","UN/EC JRC GDACS global natural-hazard RSS alerts (quakes, cyclones, floods, fires); environmental control only","environmental_catalog"),
 "wiki_chokepoint_revs":(None,[],"global_bounded","English Wikipedia edit counts (24h/72h) on 10 strategic chokepoint/border articles; attention proxy, not military intent","attention_proxy"),
 "voidly_censorship":(None,[],"global_bounded","Voidly Censorship Index (CC BY 4.0): country internet blocking/risk index across 119+ countries; shares OONI lineage with raw ooni feed","information_controls"),
 "phantom_airspace":("GB",[],"regional","Phantom Tide public restricted/special-use airspace crossing telemetry (open API, attribution: Phantom Tide); transponder-dependent","airspace_restriction"),
}

# Plain-English title and single-sentence explanation shown on the Coverage & gaps page.
PLAIN_DESCRIPTIONS={
 "usgs":("Global Earthquake Feed","Worldwide magnitude 4.5+ earthquakes tracked over the past 24 hours by the U.S. Geological Survey."),
 "eonet":("NASA Natural Events Tracker","NASA's public 7-day catalog of active wildfires, severe storms, volcanoes, and other natural events worldwide."),
 "ioda":("Global Internet Outage Monitor","Country-level internet outage signals tracked by Georgia Tech's network project (shows connectivity drops, not who caused them)."),
 "ripe":("Global Internet Latency Check","Public response-time pings from global volunteers to an internet root server (tracks global routing health, not single countries)."),
 "swpc":("Solar & Space Weather Alerts","Solar storm and geomagnetic warnings from the U.S. Space Weather Prediction Center to check if radio or GPS glitches come from sun activity."),
 "commercial":("Shipping & Trade News","Selected trade and logistics news articles covering shipping, aviation, and supply-chain disruptions."),
 "official":("U.S. & U.K. Travel Advisories","Official government travel safety notices and security advisories published by the U.S. State Department and U.K. Foreign Office."),
 "watchlist":("Prediction Market Contracts","Live odds from public prediction markets showing trader expectations on selected geopolitical and economic questions."),
 "nga":("U.S. Broadcast Maritime Warnings","Long-range worldwide shipping hazard and safety warnings issued by the U.S. National Geospatial-Intelligence Agency."),
 "amsa":("Australian Maritime Safety Warnings","Official Australian shipping warnings about navigation hazards and restricted sea areas around Australia and nearby waters."),
 "live_airspace":("U.S. Temporary Flight Restrictions","Active U.S. flight restriction zones from the Federal Aviation Administration covering VIP travel, wildfires, exercises, or security."),
 "live_maritime":("North Sea & Baltic Maritime Notices","Regional shipping hazards, naval exercise zones, and navigation warnings in Danish, North Sea, and Baltic waters."),
 "nws":("U.S. Marine Weather Alerts (Florida)","Active coastal and marine severe-weather alerts from the U.S. National Weather Service in the sampled Florida region."),
 "usace":("U.S. Inland Waterway Notices","Lock closures, channel limits, and river navigation notices from the U.S. Army Corps of Engineers across three sampled river districts."),
 "coops":("U.S. Port Water-Level Stations","Live coastal water-level measurements from three U.S. port tide gauges (San Francisco, Key West, and Sewells Point, Virginia)."),
 "faa_nas":("U.S. Airport & Airspace Delays","Live airport ground stops, delay programs, and airspace interruptions reported by the U.S. Federal Aviation Administration."),
 "uk_tenders":("U.K. Government Contract Notices","Recent public procurement and government contracting announcements published through the U.K. Find a Tender service."),
 "cbp_wait":("U.S. Border Crossing Wait Times","Estimated commercial truck and lane wait times at U.S. land border crossings with Canada and Mexico."),
 "wiki_edits":("Global Wikipedia Wiki Edits","Counts how fast public Wikipedia articles are being edited across 14 languages (tracks public attention spikes, not physical location)."),
 "bmkg_quake":("Indonesia Earthquake Feed","Recent magnitude 5.0+ earthquakes reported by Indonesia's geophysics agency (often overlaps with global U.S. earthquake records)."),
 "bmkg_nowcast":("Indonesia Severe Weather Alerts","Short-term provincial severe-weather warnings published in English by Indonesia's meteorology agency."),
 "inmet_br":("Brazil Official Weather Warnings","Severe-weather alerts published by Brazil's national meteorology institute to help distinguish weather outages from other disruptions."),
 "imd_in":("India Official Weather Warnings","Severe-weather warnings issued by India's national weather service and shared through the World Meteorological Organization relay."),
 "saws_za":("South Africa Official Weather Warnings","Severe-weather alerts issued by the South African Weather Service and shared via the World Meteorological Organization relay."),
 "sg_mpa":("Singapore Port Vessel Arrivals","Monthly total ship arrivals by vessel type at the Port of Singapore (official port statistics published with a monthly lag)."),
 "ons_br":("Brazil Regional Electricity Grid Load","Verified electricity demand across Brazil's four main power regions from the national grid operator (published with a 2-day verification lag)."),
 "tw_power":("Taiwan National Electricity Load","Island-wide electricity usage snapshot updated every 10 minutes by Taiwan's power utility (tracks national demand, not local blackouts)."),
 "ris_bgp":("International Internet Routing Updates","Live internet routing table changes for selected major telecom networks in China, India, South Korea, Vietnam, South Africa, and Argentina."),
 "ooni":("App & Website Blocking Probes","Volunteer network tests measuring whether WhatsApp, Telegram, Signal, or news sites are blocked or throttled in specific countries."),
 "gpsjam":("GPS & Flight Navigation Interference","Daily maps of areas where aircraft navigation systems report degraded GPS signals across 12 key maritime and border corridors."),
 "fx_stress":("Emerging-Market Currency Moves","Daily U.S. dollar exchange-rate moves for 12 strategic currencies tracked against 20-day norms using European Central Bank reference rates."),
 "gdacs":("UN Global Disaster Alerts","Global earthquake, cyclone, flood, and wildfire emergency alerts coordinated by the United Nations and European Union."),
 "wiki_chokepoint_revs":("Wikipedia Attention on Strategic Chokepoints","How often English Wikipedia pages for 10 key shipping straits and border chokepoints are edited over 24 to 72 hours."),
 "voidly_censorship":("Country Internet Censorship Index","Country-by-country internet blocking risk scores across 119+ countries (built from the same test network as the app blocking probes)."),
 "phantom_airspace":("Restricted Airspace Crossings","Public aircraft transponder tracking showing planes entering or crossing restricted and special-use airspace zones."),
 "gdelt":("Global News & Event Index","Worldwide news coverage and reported event index used for background context and comparison against alternative signals."),
 "wikipedia":("Wikipedia Public Attention","Measures spikes in public Wikipedia pageviews and attention that need physical or official confirmation."),
}

def build(registry,generated_at=None):
    if not isinstance(registry,dict):registry={}
    statuses=registry.get("source_health") or {}
    counts=registry.get("snapshot_counts_by_mode") or {}
    if not isinstance(statuses,dict):statuses={}
    if not isinstance(counts,dict):counts={}
    all_modes=sorted(set(CATALOG)|set(statuses))
    rows=[]
    for mode in all_modes:
        origin,countries,kind,description,mechanism=CATALOG.get(mode,
            (None,[],"unknown","Publisher footprint unreviewed","unclassified"))
        plain_name,what_it_is=PLAIN_DESCRIPTIONS.get(
            mode,
            (mode.replace("_"," "),description if description!="Publisher footprint unreviewed" else "External data feed whose source details have not been documented yet."),
        )
        record=statuses.get(mode,{})
        if not isinstance(record,dict):record={}
        status=record.get("status","not_measured")
        sampled_count=counts.get(mode)
        if type(sampled_count) is not int or sampled_count<0:
            sampled_count=None
        current=status in ("current","current_partial")
        if current and sampled_count is not None:
            visibility=("sampled_observations_present" if sampled_count>0
                        else "bounded_sample_zero_not_global_all_clear")
        elif current:
            visibility="sample_count_unknown"
        else:
            visibility="missing_or_stale_not_measured"
        rows.append({
            "mode":mode,
            "plain_name":plain_name,
            "what_it_is":what_it_is,
            "issuer_origin":origin,
            "declared_country_jurisdictions":countries,
            "coverage_class":kind,
            "coverage_description":description,
            "mechanism":mechanism,
            "publisher_health":status,
            "recent_source_records":sampled_count if current else None,
            "visibility":visibility,
            "source_checked_at":record.get("checked_at"),
            "scope_declared_not_completeness":True,
            "supports_absence_of_threat_inference":False,
            "has_event_site_coordinates":False,
        })
    country_map={}
    for row in rows:
        for code in row["declared_country_jurisdictions"]:
            country_map.setdefault(code,[]).append(row["mode"])
    country_index=[{"iso2":code,"source_modes":sorted(modes),
                   "source_mode_count":len(modes),
                   "country_coverage_verified":False}
                   for code,modes in sorted(country_map.items())]
    return {"schema":SCHEMA,"generated_at":generated_at,
            "status":"declared_capabilities_not_verified_completeness",
            "source_modes_total":len(rows),
            "currently_checked_modes":sum(x["publisher_health"] in ("current","current_partial") for x in rows),
            "sampled_modes_with_records":sum(x["visibility"]=="sampled_observations_present" for x in rows),
            "monitored_country_jurisdiction_count":len(country_index),
            "sources":rows,"country_jurisdictions":country_index,
            "unknown_or_unlocated_global_modes":[x["mode"] for x in rows if
                x["coverage_class"] in ("global_unlocated","narrative_only","market_selected")],
            "interpretation":[
               "Country lists identify authority-described jurisdiction, not data completeness or a live event location.",
               "A globally bounded feed is not dense monitoring of every country, town or point.",
               "Issuer origin is not geographic event coverage. WMO RSS relays are not second observers.",
               "A zero count in a bounded healthy sample is NOT an all-clear or proof against a hypothesis.",
               "Missing collectors cannot be recorded as zero observations or contradicting evidence.",
               "Neither more source modes nor more titles establishes independently observed physical mechanisms."
            ]}
