/* Public CAIRN source health, no threat classification or all-clear claims. */
(() => {
"use strict";
const $=id=>document.getElementById(id);
const BASE="https://raw.githubusercontent.com/graupmannj-dev/I-Ws-Dashboard/aiba-feed-data/observations/";
const NAMES={amsa:"AMSA NAVAREA X",commercial:"Commercial media sampling",
  ioda:"IODA connectivity",live_airspace:"FAA temporary flight restrictions",
  live_maritime:"Danish NIORD maritime notices",nga:"NGA broadcast warnings",
  official:"U.S. / U.K. official advisories",watchlist:"Prediction-market contracts",
  faa_nas:"FAA NAS airport operations",
  gdelt:"GDELT news/event index",wikipedia:"Wikipedia public attention",
  usgs:"USGS earthquake measurements",eonet:"NASA EONET natural events",
  nws:"NOAA/NWS marine weather alerts",usace:"USACE navigation notices",
  coops:"NOAA CO-OPS monitored port stations",
  swpc:"NOAA space-weather alerts",ripe:"RIPE Atlas public network aggregate",
  uk_tenders:"UK Find a Tender releases",wiki_edits:"Wikipedia public edits",
  cbp_wait:"CBP border wait estimates",
  sg_mpa:"Singapore MPA monthly vessel arrivals",
  ons_br:"Brazil ONS verified electric-grid load",
  tw_power:"Taiwan Taipower public national load",
  ris_bgp:"RIPE RIS public AS routing updates",
  bmkg_quake:"BMKG Indonesian earthquakes",
  bmkg_nowcast:"BMKG Indonesian nowcast warnings",
  inmet_br:"INMET Brazil weather warnings",
  imd_in:"India IMD weather warnings (WMO relay)",
  saws_za:"South African weather warnings (WMO relay)",
  ooni:"OONI internet censorship probes",
  gpsjam:"GPSJam GNSS/ADS-B interference",
  fx_stress:"Frankfurter/ECB currency stress",
  gdacs:"GDACS natural-hazard alerts",
  wiki_chokepoint_revs:"Wikipedia chokepoint edit velocity",
  voidly_censorship:"Voidly Censorship Index (CC BY 4.0)",
  phantom_airspace:"Phantom Tide restricted-airspace crossings"};
const FRESH_HOURS={amsa:6,commercial:48,ioda:6,live_airspace:2,live_maritime:2,
  nga:6,official:12,watchlist:12,faa_nas:25/60,gdelt:48,wikipedia:72,
  usgs:8,eonet:8,nws:8,usace:12,coops:8,swpc:8,ripe:8,
  uk_tenders:8,wiki_edits:8,cbp_wait:8,sg_mpa:8,ons_br:8,tw_power:8,ris_bgp:8,
  bmkg_quake:8,bmkg_nowcast:8,inmet_br:8,imd_in:8,saws_za:8,
  ooni:12,gpsjam:36,fx_stress:36,gdacs:12,wiki_chokepoint_revs:12,
  voidly_censorship:12,phantom_airspace:6};
// A source's ROLE and its HEALTH are separate. News can corroborate a lead,
// but syndicated reports do not by themselves constitute independent sensors.
const SOURCE_META={
  amsa:{role:"Alternative indicator",description:
    "The Australian Maritime Safety Authority publishes navigational warnings for NAVAREA X. Its notices document navigation hazards or restrictions within a regional coverage area, not globally."},
  commercial:{role:"Context and corroboration",description:
    "Samples trade press and syndicated reports about shipping, aviation and commercial risk. Articles provide leads and background, but repeated reporting is not independently observed activity."},
  ioda:{role:"Alternative indicator",description:
    "Georgia Tech's IODA system detects unusual internet connectivity changes using network measurements. A connectivity anomaly does not establish its cause, intentional interference or attribution."},
  live_airspace:{role:"Alternative indicator",description:
    "FAA Temporary Flight Restrictions describe officially restricted U.S. airspace and affected periods. Restrictions may be routine; the feed is U.S.-only and does not establish preparations or hostile intent."},
  live_maritime:{role:"Alternative indicator",description:
    "Danish Maritime Authority NIORD notices describe maritime hazards, exercise areas and navigation restrictions in nearby waters. Different notices may refer to separate exercises and should not be counted as independent corroboration of one event."},
  nga:{role:"Alternative indicator",description:
    "U.S. National Geospatial-Intelligence Agency maritime navigational warnings identify hazards and restrictions communicated for safe navigation. Collector availability and geographic coverage may be incomplete."},
  official:{role:"Context and corroboration",description:
    "U.S. State Department and U.K. FCDO advisories summarize travel and safety concerns. These official statements offer institutional context but are not direct evidence that a specific operational event occurred."},
  watchlist:{role:"Alternative indicator",description:
    "Selected prediction-market contracts provide prices and timelines reflecting participants' expectations about specific outcomes. Prices are neither objective conflict probabilities nor independent evidence that an event occurred."},
  faa_nas:{role:"Alternative indicator",description:
    "The FAA National Airspace System feed reports selected U.S. airport operational events such as ground stops and disruption notices. It is a monitored sample, not national completeness or an assessment of cause."},
  usgs:{role:"Environmental context / independent physical mechanism",description:
    "The US Geological Survey provides timestamped worldwide earthquake measurements from a magnitude-filtered past-day feed. Seismic activity can explain infrastructure disturbances but does not establish any hostile action."},
  eonet:{role:"Environmental context / competing explanation",description:
    "NASA EONET catalogs natural events and supporting imagery links. This seven-day bounded feed is incomplete and does not establish a military cause."},
  nws:{role:"Environmental context / competing explanation",description:
    "National Weather Service marine alerts describe active U.S. weather hazards that may explain restrictions, outages or maritime diversion. This bounded marine subset is not worldwide weather monitoring."},
  usace:{role:"Alternative indicator — official navigation restrictions",description:
    "U.S. Army Corps of Engineers navigation notices describe restrictions affecting inland waterways and locks. A notice is not evidence that actual vessel throughput changed."},
  coops:{role:"Alternative indicator — selected physical port telemetry",description:
    "NOAA CO-OPS supplies observed water levels for three selected U.S. stations. Readings have no anomaly classification until comparable station-specific baselines exist."},
  swpc:{role:"Environmental explanation",description:
    "NOAA SWPC issues solar and geomagnetic warnings that can provide benign context for communications or navigation anomalies. These bulletins are not direct evidence of hostile preparations."},
  ripe:{role:"Public network measurement",description:
    "RIPE Atlas publishes public ping results to a global reference target; CAIRN keeps only aggregate latency and the public sampled-probe denominator. This is not country-level connectivity coverage or an attributable outage."},
  uk_tenders:{role:"Institutional procurement proxy",description:
    "UK Find a Tender publishes official OCDS public contract releases. This bounded update sample is not all UK purchasing, a measurement of urgency, or proof that goods or services were delivered."},
  wiki_edits:{role:"Public attention/context",description:
    "Wikipedia public mainspace edits are aggregated in bounded three-hour samples from fourteen language editions including Arabic, Russian, Indonesian, Japanese, Hindi, Chinese and Swahili. Language edition is NOT editor location or geographic coverage; edits alone do not establish an event."},
  tw_power:{role:"Taiwan public grid aggregate",description:
    "Taipower publishes a ten-minute-updated national load snapshot and source release clock. CAIRN records the national aggregate only, with release time explicitly distinguished from load measurement time. This cannot identify local grid outages or intent."},
  ris_bgp:{role:"Global routing context, sampled non-Western operator ASNs",description:
    "RIPE RIS publishes recent BGP announcement activity for selected China, India, Korea, Vietnam, South Africa, and Argentina network ASNs. AS operator geography is not measurement location, network outage, or country-wide connectivity coverage; ASN withdrawals are unavailable."},
  ons_br:{role:"Brazil physical electricity-system measurement",description:
    "Brazil's ONS publishes verified half-hourly system electricity load for four macroregions. CAIRN samples a two-day-old verified interval per region; load changes alone do not demonstrate power outages, infrastructure damage or malicious activity. Units MWmed, UTC source clock; see Coverage & gaps for current matched-history availability."},
  sg_mpa:{role:"Singapore physical port aggregate — lagged",description:
    "The Maritime and Port Authority of Singapore publishes monthly vessel arrivals >75 GT by vessel category. Counts are actual port statistics but are published with a lag; they are not near-live AIS or global shipping movements. Source: data.gov.sg (Singapore Open Data Licence)."},
  cbp_wait:{role:"Transportation friction proxy",description:
    "CBP directly publishes U.S. northern and southern border commercial-lane wait estimates and crossing status. Wait times depend on inspection practices and staffing; they do not measure truck traffic volume, military movements or border-wide throughput."},
  bmkg_quake:{role:"Indonesian physical hazard context",description:
    "Indonesia's BMKG publishes 15 recent M5+ earthquakes with source UTC times and epicenters. The same earthquakes can appear in USGS; they are not two independently caused events and cannot establish hostile preparations."},
  bmkg_nowcast:{role:"Indonesian official weather warning",description:
    "BMKG publishes provincial severe-weather nowcasts in English. These are issued warning documents rather than directly observed military behavior or comprehensive Southeast Asia coverage."},
  inmet_br:{role:"Brazilian official weather warning",description:
    "INMET publishes Brazil severe-weather RSS bulletins. These offer weather explanations for disruption; feed presence and alert counts do not prove infrastructure effects."},
  imd_in:{role:"Indian weather authority via WMO relay",description:
    "India's Meteorological Department issues CAP warnings republished by WMO Alert Hub. Republishing is not independent observation; the monitored feed only covers the publisher's stated jurisdiction."},
  saws_za:{role:"South African authority via WMO relay",description:
    "South African Weather Service CAP warnings relayed by WMO Alert Hub. This is authority-issued environmental context, not independently observed conflict evidence or continent-wide African coverage."},
  gdelt:{role:"Context and corroboration",description:
    "GDELT indexes worldwide news coverage, reported events and media attention. CAIRN uses it primarily to establish background and compare developing reporting, not as a direct operational sensor or independently verified event record."},
  wikipedia:{role:"Alternative attention proxy",description:
    "Measures public Wikipedia attention spikes; indirect signal that requires physical or source corroboration."},
  ooni:{role:"Alternative indicator",description:
    "7-day OONI country censorship anomaly rates across WhatsApp, Telegram, Signal, and news web probes."},
  gpsjam:{role:"Alternative indicator",description:
    "Daily H3 ADS-B GNSS interference ratios across 12 strategic corridors and global telemetry manifest."},
  fx_stress:{role:"Alternative indicator",description:
    "ECB/Frankfurter daily USD currency moves across 12 emerging/strategic currencies vs 20-day robust baseline."},
  gdacs:{role:"Environmental context / competing explanation",description:
    "UN/EC JRC GDACS global disaster alerts (earthquakes, cyclones, floods, fires) for environmental attribution control."},
  wiki_chokepoint_revs:{role:"Alternative attention proxy",description:
    "24h/72h Wikipedia editing velocity on 10 strategic maritime chokepoint and border articles."},
  voidly_censorship:{role:"Alternative indicator (CC BY 4.0)",description:
    "Country-level internet blocking risk scores (Voidly / OONI-derived; shares probe lineage with raw OONI)."},
  phantom_airspace:{role:"Alternative indicator",description:
    "Geolocated ADS-B crossings of restricted and special-use airspace (attribution: Phantom Tide / James Sawyer)."},
};

const parseTime=v=>typeof v==="string"&&/(?:Z|[+-][0-9]{2}:[0-9]{2})$/i.test(v)&&Number.isFinite(Date.parse(v))?Date.parse(v):null;
const format=v=>parseTime(v)===null?"Unavailable":new Date(v).toISOString().replace("T"," ").replace(".000Z"," UTC");
const statusOf=(raw,at)=>{
  const checked=parseTime(raw.checked_at);
  const age=checked===null?Infinity:(at-checked)/3600000;
  if(checked===null)return "unknown";
  if(age < 0 || age > (FRESH_HOURS[raw.mode]||2))return "stale";
  if(raw.status==="current_partial"||raw.truncated_or_partial||raw.provider_status==="partial")return "partial";
  if(raw.status==="current"||raw.status==="collected")return "good";
  return "stale";
};
let focus=new URLSearchParams(location.search).get("source");
if(focus!==null&&!/^[a-zA-Z0-9_-]{1,100}$/.test(focus))focus="";
let lastRows={},lastSource="",lastChecked=null;
const expandedSources=new Map();
function rememberExpanded(host){
  for(const row of host.querySelectorAll("tr[data-source-mode]")){
    const details=row.querySelector(".source-details");
    if(details)expandedSources.set(row.dataset.sourceMode,details.open);
  }
}
function clearFocus(){
  focus=null;
  $("sourceSearch").value="";
  $("sourceFilter").value="all";
  const url=new URL(location.href);url.searchParams.delete("source");
  history.replaceState(null,"",url);
  draw(lastRows,lastSource,lastChecked);
}
function draw(rows,source,checkedAt){
  lastRows=rows;lastSource=source;lastChecked=checkedAt;
  const host=$("sourceRows");rememberExpanded(host);host.replaceChildren();
  const counts={good:0,partial:0,stale:0,unknown:0};
  const now=Date.now();
  let shown=0;
  const filter=$("sourceFilter").value;
  const needle=$("sourceSearch").value.trim().toLowerCase();
  $("sourceResetFilters").disabled=focus===null&&filter==="all"&&!needle;
  const focusNotice=$("sourceSelection");
  focusNotice.hidden=focus===null;
  if(focus!==null)$("sourceSelectionText").textContent=Object.hasOwn(rows,focus)?
    "Selected source: "+(NAMES[focus]||focus):
    "Selected source has no exact entry in this status inventory.";
  for(const [mode,item] of Object.entries(rows).sort(([a],[b])=>a.localeCompare(b))){
    const r={...item,mode};
    const code=statusOf(r,now);counts[code]++;
    if(focus!==null&&mode!==focus)continue;
    if(filter!=="all"&&filter!==code)continue;
    if(needle&&![mode,NAMES[mode],r.source_scope].join(" ").toLowerCase().includes(needle))continue;
    shown++;
    const tr=document.createElement("tr");
    tr.dataset.sourceMode=mode;
    if(mode===focus)tr.classList.add("selected-source-row");
    const meta=SOURCE_META[mode]||{role:"Unclassified source",description:
      "No verified description for this collector is available."};
    const name=document.createElement("td");
    const nameLabel=document.createElement("strong");
    nameLabel.textContent=NAMES[mode]||mode;
    const role=document.createElement("span");role.className="source-role";
    role.textContent=meta.role;
    const description=document.createElement("span");
    description.className="source-description";
    description.textContent=meta.description;
    const details=document.createElement("details");details.className="source-details";
    const detailTitle=document.createElement("summary");detailTitle.textContent="Source purpose & limitations";
    details.append(detailTitle,description);
    details.open=expandedSources.has(mode)?expandedSources.get(mode):mode===focus;
    name.append(nameLabel,role,details);
    const scope=document.createElement("td");scope.textContent=r.source_scope||"Coverage not characterized";
    const st=document.createElement("td"),pill=document.createElement("span");
    pill.className="source-status-pill "+code;
    pill.textContent={good:"Recent check",partial:"Partial / sampled",stale:"Stale / unavailable",unknown:"Unknown"}[code];
    st.appendChild(pill);
    const detail=document.createElement("span");detail.className="source-sub";
    const statusMap={current:"Current",current_partial:"Partial sample",collected:"Collected",partial:"Partial sample",stale_or_unavailable:"Stale or unavailable",unavailable:"Unavailable"};
    const missMap={partial_sampling_not_worldwide_exhaustive:"Sampled region or subset (not global)",provider_bounded_not_exhaustive:"Bounded provider feed",not_measured_not_zero:"Unavailable (not measured as zero)",none:"Nominal"};
    const stNice=statusMap[r.provider_status||r.status]||String(r.provider_status||r.status||"Unknown").replace(/_/g," ");
    const missNice=missMap[r.missingness]||String(r.missingness||"Coverage partial").replace(/_/g," ");
    detail.textContent=stNice+" · "+missNice;
    details.appendChild(detail);
    const coverage=document.createElement("a");
    coverage.href="coverage.html?"+new URLSearchParams({source:mode}).toString();
    coverage.className="source-sub";
    coverage.textContent="View coverage & limitations";
    coverage.setAttribute("aria-label","View coverage and limitations for "+(NAMES[mode]||mode));
    name.appendChild(coverage);
    const check=document.createElement("td");check.textContent=format(r.checked_at);
    // A successful check is not proof that a usable sample was captured.
    const sample=document.createElement("td");sample.textContent=format(r.snapshot_at);
    tr.append(name,scope,st,check,sample);host.appendChild(tr);
  }
  if(!host.children.length){
    const tr=document.createElement("tr"),td=document.createElement("td");
    td.colSpan=5;td.textContent="No source rows match this selection or filter.";
    tr.appendChild(td);host.appendChild(tr);
  }
  const summary=$("sourceSummary");summary.replaceChildren();
  for(const [code,label] of [["good","Recent"],["partial","Partial"],["stale","Stale"],["unknown","Unknown"]]){
    const item=document.createElement("span");
    item.textContent=label+": "+counts[code];
    summary.appendChild(item);
  }
  $("sourceCount").textContent=shown+" of "+Object.keys(rows).length+" source rows shown · totals above cover the full inventory";
  $("sourceAsOf").textContent="Health checked in browser: "+format(checkedAt)+" · "+source+
    ". Provider check and collected-snapshot clocks are listed separately.";
}
async function get(url){
  const response=await fetch(url,{cache:"no-store"});
  if(!response.ok)throw new Error("Source status HTTP "+response.status);
  return response.json();
}
async function refresh(){
  $("sourceRefresh").disabled=true;
  const rows={};let note="Published Atlas snapshot unavailable";
  try{
    const atlas=await get("atlas.json");
    note="Published Atlas snapshot";
    if(atlas.status?.gdelt){
      const gd=atlas.status.gdelt;
      const checked=typeof gd==="object"?(gd.checked_at||gd.collected_at||gd.fetched_at):null;
      rows.gdelt={mode:"gdelt",status:typeof gd==="object"?(gd.status||"unknown"):String(gd),
        provider_status:"historical_media_context",
        checked_at:checked||null,snapshot_at:typeof gd==="object"?(gd.snapshot_at||null):null,
        source_scope:"News/event-index background; not a direct physical sensor",
        missingness:"Collection timestamps are unknown unless explicitly provided"};
    }
    if(atlas.status?.wikipedia){
      rows.wikipedia={mode:"wikipedia",status:String(atlas.status.wikipedia),
        provider_status:String(atlas.status.wikipedia),
        source_scope:"Public attention context; scope and timing vary",
        missingness:"No source timestamp provided in this summary"};
    }
    for(const entry of atlas.visibility_funnel?.provider_health||[]){
      if(entry&&typeof entry.name==="string")rows[entry.name]={
        status:entry.status,provider_status:entry.status,checked_at:entry.asof,
        snapshot_at:entry.snapshot_at||null,source_scope:entry.scope,
        missingness:"Published snapshot; may now be stale"};
    }
  }catch(_){}
  // Current sensor checks may be newer than the last Pages publication.
  if(location.hostname!=="localhost"&&location.hostname!=="127.0.0.1"){
    const [registry,faa]=await Promise.allSettled([
      get(BASE+"latest/behavioral_registry.json"),get(BASE+"health/faa_nas.json")]);
    if(registry.status==="fulfilled"&&registry.value?.schema==="aiba.behavioral-observations.v1"){
      for(const [name,health] of Object.entries(registry.value.source_health||{})){
        if(health&&typeof health==="object"&&name in FRESH_HOURS){
          rows[name]={...health,mode:name};
        }
      }
      note="live public evidence-branch collector health";
    }
    if(faa.status==="fulfilled"&&faa.value?.schema==="aiba.faa-nas-health.v1"){
      const f=faa.value;
      rows.faa_nas={status:f.status,provider_status:f.status,checked_at:f.checked_at,
        snapshot_at:null,source_scope:f.source_scope,
        missingness:"Selected airport sample; no all-clear inference",mode:"faa_nas"};
    }else{
      rows.faa_nas={status:"unavailable",provider_status:"unavailable",mode:"faa_nas",
        source_scope:"FAA NAS monitored U.S. airport records",missingness:"No current health record"};
    }
  }
  // Legacy GDELT/Wikipedia build context is represented explicitly, even
  // when Atlas has no source-verified last collection timestamp.
  // Do not substitute publication time for a successful source pull.
  // Missing provider rows are coverage gaps, not an absent surveillance need.
  for(const mode of Object.keys(FRESH_HOURS)){
    if(!(mode in rows)){
      rows[mode]={mode,status:"unavailable",provider_status:"never_checked_or_missing",
        source_scope:"No validated source scope in this snapshot",
        missingness:"not_measured_not_zero"};
    }
  }
  draw(rows,note,new Date().toISOString());
  $("sourceRefresh").disabled=false;
}
$("sourceRefresh").addEventListener("click",refresh);
$("sourceClearSelection").addEventListener("click",()=>{clearFocus();$("sourceSearch").focus();});
$("sourceResetFilters").addEventListener("click",()=>{clearFocus();$("sourceSearch").focus();});
$("sourceSearch").addEventListener("input",()=>draw(lastRows,lastSource,lastChecked));
$("sourceFilter").addEventListener("change",()=>draw(lastRows,lastSource,lastChecked));
refresh();
})();