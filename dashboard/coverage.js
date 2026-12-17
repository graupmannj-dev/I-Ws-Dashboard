/* CAIRN conservative geographic-coverage inventory: no all-clear. */
(() => {
"use strict";
const $=id=>document.getElementById(id);
const statuses=new Set(["current","current_partial"]);
const esc=value=>String(value??"").replace(/[&<>"']/g,ch=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[ch]));
const friendly={national_sample:"National sample",regional:"Regional source",
  global_bounded:"Worldwide bounded source",global_unlocated:"Global aggregate (no country pin)",
  narrative_only:"News & advisory context",market_selected:"Prediction markets",unknown:"Source footprint unreviewed"};
const MECHANISM_LABELS={
  physical_seismic:"Earthquake monitoring",
  environmental_catalog:"Natural disaster tracking",
  network_measurement:"Internet outage tracking",
  network_aggregate:"Global internet speed check",
  official_weather:"Space weather alerts",
  media:"Shipping & trade news",
  official_notice:"Government advisories & safety notices",
  market_quote:"Prediction markets",
  weather_notice:"Weather warnings",
  physical_station:"Port water-level gauges",
  aviation_operations:"Airport & flight delays",
  public_procurement:"Government contract notices",
  transport_delay:"Border wait times",
  attention_proxy:"Public attention (Wikipedia)",
  physical_maritime_lagged:"Monthly port shipping counts",
  physical_grid_load_lagged:"Regional power grid load",
  physical_national_grid_snapshot:"National power grid load",
  public_routing_measurement:"Internet traffic routing",
  network_censorship_measurement:"Messaging & app blocking",
  gnss_interference_telemetry:"GPS signal interference",
  currency_reference_market:"Foreign currency moves",
  information_controls:"Country internet blocking index",
  airspace_restriction:"Restricted airspace crossings",
  unclassified:"General data feed",
};
const VISIBILITY_LABELS={
  sampled_observations_present:"Active with recent records",
  bounded_sample_zero_not_global_all_clear:"Checked recently, zero matching items (does not mean all-clear)",
  sample_count_unknown:"Checked recently, record count unavailable",
  missing_or_stale_not_measured:"Stale or unavailable (not treated as zero)",
};
const visibleStatus=r=>statuses.has(r.publisher_health)?r.publisher_health:"stale_or_unavailable";
let rows=[],countries=[];
const expandedSources=new Map();
let selectedSource=new URLSearchParams(location.search).get("source");
if(selectedSource!==null&&!/^[a-zA-Z0-9_-]{1,100}$/.test(selectedSource))selectedSource="";
function clearSelection(){
  selectedSource=null;
  $("coverageSearch").value="";
  $("coverageClass").value="all";
  $("coverageStatus").value="all";
  const url=new URL(location.href);url.searchParams.delete("source");
  history.replaceState(null,"",url);
  render();
}
function render(){
  const needle=$("coverageSearch").value.trim().toLowerCase();
  const kind=$("coverageClass").value,health=$("coverageStatus").value;
  $("coverageResetFilters").disabled=selectedSource===null&&kind==="all"&&health==="all"&&!needle;
  const hits=rows.filter(r=>{
    if(selectedSource!==null&&r.mode!==selectedSource)return false;
    if(kind!=="all"&&r.coverage_class!==kind)return false;
    if(health==="current"&&!statuses.has(r.publisher_health))return false;
    if(health==="missing"&&statuses.has(r.publisher_health))return false;
    if(health==="zero"&&r.visibility!=="bounded_sample_zero_not_global_all_clear")return false;
    return !needle||[
       r.mode,r.plain_name,r.what_it_is,r.issuer_origin,r.mechanism,MECHANISM_LABELS[r.mechanism],
       r.coverage_description,r.coverage_class,...(r.declared_country_jurisdictions||[])].join(" ").toLowerCase().includes(needle);
  });
  $("coverageCount").textContent=hits.length+" / "+rows.length+" source mechanisms shown";
  const notice=$("coverageSelection");
  notice.hidden=selectedSource===null;
  if(selectedSource!==null){
    const matchedRow=rows.find(r=>r.mode===selectedSource);
    $("coverageSelectionText").textContent=matchedRow?
      "Selected source: "+(matchedRow.plain_name||selectedSource.replace(/_/g," ")):
      "Selected source has no exact entry in this published coverage inventory.";
  }
  const host=$("sourceList");
  for(const card of host.querySelectorAll(".source-card[data-source-mode]"))expandedSources.set(card.dataset.sourceMode,card.open);
  host.replaceChildren();
  for(const r of hits){
    const card=document.createElement("details");card.className="source-card";
    card.dataset.sourceMode=r.mode;
    const focused=selectedSource!==null&&r.mode===selectedSource;
    card.open=expandedSources.has(r.mode)?expandedSources.get(r.mode):focused;
    if(focused)card.classList.add("selected-source");
    const title=document.createElement("summary");
    const status=visibleStatus(r);
    const statusLabel=({current_partial:"Partial coverage",unavailable:"Unavailable",stale:"Stale",current:"Current",current_full:"Current"})[status]||status.replace(/_/g," ");
    const displayName=r.plain_name||r.mode.replace(/_/g," ");
    const mechanismLabel=MECHANISM_LABELS[r.mechanism]||r.mechanism.replace(/_/g," ");
    const whatItIs=r.what_it_is||r.coverage_description||"External data source.";
    const visibilityLabel=VISIBILITY_LABELS[r.visibility]||r.visibility.replace(/_/g," ");
    title.innerHTML='<span class="source-head"><strong>'+esc(displayName)+
      '</strong><span class="pill '+esc(status)+'">'+esc(statusLabel)+'</span></span>'+
      '<span class="source-sub">'+esc(mechanismLabel)+' · '+esc(friendly[r.coverage_class]||"Coverage unreviewed")+'</span>';
    const body=document.createElement("div");body.className="source-body";
    const count=r.recent_source_records===null?"Unavailable / not measured":r.recent_source_records+" records in bounded latest sample";
    const scopeLine=r.coverage_description&&r.coverage_description!==whatItIs?
      '<p class="muted source-scope"><strong>Scope &amp; limits:</strong> '+esc(r.coverage_description)+'</p>':"";
    body.innerHTML='<p class="source-what"><strong>What it is:</strong> '+esc(whatItIs)+'</p>'+scopeLine+
      '<dl><dt>Publisher origin</dt><dd>'+esc(r.issuer_origin||"Unverified")+'</dd>'+
      '<dt>Jurisdiction labels</dt><dd>'+esc((r.declared_country_jurisdictions||[]).join(", ")||"Not country located")+'</dd>'+
      '<dt>Current count</dt><dd>'+esc(count)+'</dd>'+
      '<dt>Observation status</dt><dd>'+esc(visibilityLabel)+'</dd>'+
      '<dt>Source last checked</dt><dd>'+esc(r.source_checked_at||"Not checked")+'</dd>'+
      '<dt>Coverage completeness</dt><dd>Not established; declared source jurisdiction only</dd></dl>';
    const note=document.createElement("details");note.className="cairn-secondary-detail";
    const noteTitle=document.createElement("summary");noteTitle.textContent="Interpretation limits";
    const noteText=document.createElement("p");noteText.className="muted";
    noteText.textContent="Source age and event occurrence are separate. Missing, zero, or regional snapshots do not establish normal conditions.";
    const statusLink=document.createElement("a");
    statusLink.href="sources.html?"+new URLSearchParams({source:r.mode}).toString();
    statusLink.textContent="View source health & clocks";
    statusLink.setAttribute("aria-label","View source health and clocks for "+r.mode);
    body.appendChild(statusLink);
    note.append(noteTitle,noteText);body.appendChild(note);card.append(title,body);host.appendChild(card);
  }
  if(!hits.length){const empty=document.createElement("p");empty.className="muted";empty.textContent="No matching source modes. This is a filtered inventory, not an all-clear.";host.appendChild(empty);}
  const countryCodes=new Set(hits.flatMap(r=>r.declared_country_jurisdictions||[]));
  const country=$("countryList");country.replaceChildren();
  for(const code of [...countryCodes].sort()){
    const badge=document.createElement("span");badge.className="country";
    const n=hits.filter(r=>(r.declared_country_jurisdictions||[]).includes(code)).length;
    badge.textContent=code+" · "+n+" sources";country.appendChild(badge);
  }
  if(!country.childElementCount){const p=document.createElement("p");p.className="muted";p.textContent="No declared national jurisdictions in this filter.";country.appendChild(p);}
}
async function load(){
  try{
    const res=await fetch("coverage.json",{cache:"no-store"});
    if(!res.ok)throw Error("HTTP "+res.status);
    const data=await res.json();
    if(data.schema!=="cairn.source-geography.v1"||!Array.isArray(data.sources)||data.sources.length>400)
      throw Error("Unsupported or oversized geographic inventory");
    rows=data.sources;countries=data.country_jurisdictions||[];
    $("coverageCount").setAttribute("role","status");
    const numbers=[
      [data.source_modes_total,"Documented source modes"],
      [data.currently_checked_modes,"Recently checked sources"],
      [data.sampled_modes_with_records,"Recent samples with observations"],
      [data.monitored_country_jurisdiction_count,"Declared national jurisdictions (not complete coverage)"],
    ];
    const summary=$("coverageSummary");summary.replaceChildren();
    for(const [value,label] of numbers){
      const item=document.createElement("div");item.className="metric";
      const strong=document.createElement("strong");strong.textContent=value??"Unknown";
      const span=document.createElement("span");span.textContent=label;
      item.append(strong,span);summary.append(item);
    }
    $("coverageClearSelection").addEventListener("click",()=>{clearSelection();$("coverageSearch").focus();});
    $("coverageResetFilters").addEventListener("click",()=>{clearSelection();$("coverageSearch").focus();});
    $("coverageSearch").addEventListener("input",render);
    $("coverageClass").addEventListener("change",render);
    $("coverageStatus").addEventListener("change",render);
    render();
  }catch(e){
    $("coverageSummary").textContent="Coverage index unavailable — "+e.message;
    $("sourceList").textContent="Missing coverage data must not be interpreted as no observed risk.";
    $("countryList").textContent="Source coverage unavailable.";
  }
}
async function showPhysicalBaselines(){
  const target=$("metricDetails");
  try{
    const res=await fetch("metric_baselines.json",{cache:"no-store"});
    if(!res.ok)throw Error("HTTP "+res.status);
    const data=await res.json();
    if(data.schema!=="cairn.metric-cohort-baselines.v1"||
       !Array.isArray(data.series)||data.series.length>300)
      throw Error("Unsupported metric baseline artifact");
    target.replaceChildren();
    const summary=document.createElement("p");summary.className="muted";
    const matched=data.series.filter(r=>r.status==="descriptive_matched_cohort").length;
    const defined=data.series.filter(r=>r.status==="descriptive_matched_cohort"&&
      typeof r.robust_deviation_score==="number"&&Number.isFinite(r.robust_deviation_score)).length;
    summary.textContent=defined+" defined deviations of "+data.series.length+
      " measured series · "+matched+" matched cohorts. Historical comparison is not a conflict-warning score.";
    target.append(summary);
    for(const record of data.series.slice(0,40)){
      const line=document.createElement("div");line.className="metric-row";
      const a=document.createElement("strong");a.textContent=record.series||"unknown series";
      const desc=document.createElement("span");
      const status=record.zero_mad_no_division===true?
        "matched cohort; zero dispersion, deviation undefined":(record.status||"unassessed");
      desc.textContent=status+
        " · "+(record.comparable_historical_points??0)+" matched prior periods"+
        " · latest "+(record.source_clock||"unavailable");
      line.append(a,desc);target.append(line);
    }
  }catch(error){
    target.textContent="Matched source history not available: "+error.message+
      ". No uncertainty or missingness is treated as a normal condition.";
  }
}
async function showAggregateHistory(){
  const target=$("aggregateHistory");
  try{
    const response=await fetch("aggregate_comparison_history.json",{cache:"no-store"});
    if(!response.ok)throw Error("HTTP "+response.status);
    const d=await response.json();
    if(d.schema!=="cairn.aggregate-comparison-history.v1"||d.warnings_approved!==0||
       !["available","invalid_history","not_yet_retained"].includes(d.status)||
       !Number.isInteger(d.snapshot_count)||d.snapshot_count<0||d.snapshot_count>120||
       !Number.isInteger(d.invalid_snapshot_count)||d.invalid_snapshot_count<0||
       !Array.isArray(d.series)||d.series.length>32||
       (d.status==="available"&&d.snapshot_count===0)||
       (d.status==="invalid_history"&&(d.snapshot_count!==0||d.invalid_snapshot_count===0))||
       (d.status==="not_yet_retained"&&(d.snapshot_count!==0||d.invalid_snapshot_count!==0))||
       (d.snapshot_count===0&&d.series.length!==0)||
       d.series.some(s=>!s||!Array.isArray(s.points)||s.points.length!==d.snapshot_count))
      throw Error("Unsupported history artifact");
    target.replaceChildren();
    const summary=document.createElement("p");summary.className="muted";
    summary.textContent=d.status==="available"?
      String(d.snapshot_count)+" retained computation receipts · "+String(d.invalid_snapshot_count)+
      " invalid receipts excluded"+(d.snapshot_limit_reached?" · receipt display capped":"")+
      (d.series_limit_reached?" · series display capped":""):
      d.status==="invalid_history"?String(d.invalid_snapshot_count)+" invalid receipts excluded; no valid retained history.":
      "No as-computed history retained yet. This is not a zero reading.";
    target.appendChild(summary);
    for(const series of d.series){
      if(!Array.isArray(series.points)||series.points.length>120)continue;
      const details=document.createElement("details");details.className="aggregate-history-series";
      const label=document.createElement("summary");label.textContent=series.series||"Unknown series";
      const table=document.createElement("table");table.className="aggregate-history-table";
      const head=document.createElement("thead"),tr=document.createElement("tr");
      for(const column of ["Computed UTC","Source period","Observed ("+String(series.unit||"source units")+")","Robust units","Receipt"]){
        const th=document.createElement("th");th.scope="col";th.textContent=column;tr.appendChild(th);
      }
      head.appendChild(tr);table.appendChild(head);
      const body=document.createElement("tbody");
      for(const p of [...series.points].reverse()){
        const row=document.createElement("tr"),usable=p.status==="descriptive"&&
          typeof p.score==="number"&&Number.isFinite(p.score)&&
          typeof p.value==="number"&&Number.isFinite(p.value);
        for(const v of [p.computed_at||"Unknown",p.period||"Unknown",usable?String(p.value):"—",
          usable?(p.score>0?"+":"")+p.score.toFixed(2):"—",
          usable?(p.new_period?"First retained comparison of period":"Same source period"):"Unavailable"]){
          const cell=document.createElement("td");cell.textContent=v;row.appendChild(cell);
        }
        body.appendChild(row);
      }
      table.appendChild(body);
      const wrapper=document.createElement("div");wrapper.className="aggregate-history-scroll";
      wrapper.appendChild(table);details.append(label,wrapper);target.appendChild(details);
    }
  }catch(error){
    target.textContent="Retained comparison history unavailable: "+error.message+". No zero inferred.";
  }
}
async function showSourceDependencies(){
  const target=$("dependencyDetails");
  try {
    const res=await fetch("source_dependency_audit.json",{cache:"no-store"});
    if(!res.ok)throw Error("HTTP "+res.status);
    const d=await res.json();
    if(d.schema!=="cairn.source-dependency-audit.v1")
      throw Error("Unsupported source-dependency audit");
    target.replaceChildren();
    const p=document.createElement("p");p.className="muted";
    p.textContent=d.comparison_available ?
      (d.candidate_common_event_pairs||[]).length+
      " possible shared physical earthquakes; "+(d.ambiguous_pair_candidates||[]).length+
      " ambiguous candidates. All require review. None automatically adds independent security evidence.":
      "Comparative USGS/BMKG observation coverage unavailable or stale; no implication of no earthquakes.";
    target.appendChild(p);
    for(const row of (d.candidate_common_event_pairs||[]).slice(0,25)){
      const line=document.createElement("div");line.className="metric-row";
      line.textContent=(row.source_ids||[]).join(" / ")+
        " · "+row.epicenter_distance_km+" km · "+
        row.origin_time_difference_seconds+" seconds · possible same quake, unreviewed";
      target.appendChild(line);
    }
  } catch(error){
    target.textContent="Cross-publisher audit not available: "+error.message+
      ". Missing assessment is not proof of independent events.";
  }
}
showSourceDependencies();
showPhysicalBaselines();
showAggregateHistory();
load();
})();