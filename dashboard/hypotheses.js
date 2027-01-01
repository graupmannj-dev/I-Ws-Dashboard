/* CAIRN source-honest hypothesis viewer. No implied probability calculation. */
(() => {
"use strict";
const $ = id => document.getElementById(id);
const escapeHtml = value => String(value ?? "").replace(/[&<>"']/g, c =>
  ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const safeUrl = value => {
  try {const u = new URL(value);return u.protocol === "https:" && !u.username && !u.password ? u.href : null;}
  catch {return null;}
};
let rows = [], selected = null, preNewsData = null, backtestData = null, trendData = null, trendWindowDays = 30, selectedGlobalSeriesId = "", selectedCaseSeriesId = "", attributionExpanded = false, trendsDrillOpen = false, radarDrillOpen = false, activeTab = "workbench", radarFilterText = "", evidenceSortOrder = "criticality";
const CASE_SELECTION_KEY="cairn.selected-case.v1";
const WEIGHTS_STORAGE_KEY="cairn.analyst-weights.v1";
const CASE_COUNTRIES={
  horn_ethiopia_eritrea:["ethiopia","eritrea"],
  horn_ethiopia_sudan:["ethiopia","sudan"],
  horn_ethiopia_kenya_moyale:["ethiopia","kenya","moyale"],
  afpak:["afghanistan","pakistan","afpak"],
  drc_rwanda:["democratic republic of the congo","congo","rwanda","drc"],
  thailand_cambodia:["thailand","cambodia"],
  russia_nato:["russia","ukraine","belarus","poland","estonia","latvia","lithuania","kaliningrad","nato"],
  iran_gulf:["iran","hormuz","persian gulf"],
  taiwan:["taiwan","kinmen"],
  korea:["north korea","south korea","korea","korean"]
};
function loadWeights(){
  try{const raw=localStorage.getItem(WEIGHTS_STORAGE_KEY);const d=raw?JSON.parse(raw):{};return d&&typeof d==="object"?d:{};}catch(_){return {};}
}
function getCaseWeights(caseId){
  const all=loadWeights();
  const entry=all[caseId];
  return entry&&typeof entry==="object"?entry:{};
}
function setCaseWeight(caseId,key,val){
  const all=loadWeights();
  if(!all[caseId]||typeof all[caseId]!=="object")all[caseId]={};
  if(val===null)delete all[caseId][key];
  else all[caseId][key]=val;
  try{localStorage.setItem(WEIGHTS_STORAGE_KEY,JSON.stringify(all));}catch(_){}
  void window.CAIRN_PROFILE?.syncAchWeights?.(all);
}
function clearCaseWeights(caseId){
  const all=loadWeights();
  delete all[caseId];
  try{localStorage.setItem(WEIGHTS_STORAGE_KEY,JSON.stringify(all));}catch(_){}
  void window.CAIRN_PROFILE?.syncAchWeights?.(all);
}
const HYPS_STOPWORDS = new Set(["about","above","after","against","along","among","around","because","before","between","could","during","either","every","explain","explains","first","further","likely","might","never","other","rather","represents","should","since","still","their","there","these","those","through","under","until","where","which","while","within","without","would"]);
function hypTokens(text){
  return [...new Set(String(text||"").toLowerCase().split(/[^a-z0-9]+/).filter(w=>w.length>=4&&!HYPS_STOPWORDS.has(w)))];
}
function evaluateHypothesisAgainstFamilies(statement, families, primaryHyp){
  const stmtLow=String(statement||"").toLowerCase();
  const sTokens=hypTokens(stmtLow);
  const deescCue=/\b(routine|exercise|exercises|training|drill|maintenance|benign|de-?escalat|diplomat|withdraw|ceasefire|seasonal|unrelated|false alarm|technical fault|commercial)\b/.test(stmtLow);
  const escCue=/\b(escalat|offensive|strike|attack|mobiliz|blockade|closure|incursion|disrupt|blackout|clampdown|retaliat|surge|kinetic|coerce|coercion)\b/.test(stmtLow);
  const altCue=/\b(third[- ]party|cyber|criminal|accident|smuggl|domestic|economic|political|weather|protest|sanction)\b/.test(stmtLow);
  const out={};
  for(const f of Array.isArray(families)?families:[]){
    if(!f?.evidence_key)continue;
    const fText=[f.title,f.source_mechanism,...(f.sources||[]).map(s=>[s?.title,s?.provider,s?.assessment].join(" "))].join(" ").toLowerCase();
    const shared=sTokens.filter(t=>fText.includes(t));
    const auto=autoAssessmentFor(f,{hypothesis:primaryHyp});
    let w=0, rationale="";
    if(shared.length>=2){
      const negInEvidence=/\b(routine|exercise|no closure|open|reopened|normal|resolved|ceasefire|diplomat)\b/.test(fText);
      if(deescCue&&!negInEvidence&&auto.weight>0){
        w=-1;
        rationale="Observed "+shared.slice(0,2).join("/")+" anomaly conflicts with routine framing.";
      }else{
        w=shared.length>=3?2:1;
        rationale="Shared evidence signals ("+shared.slice(0,3).join(", ")+").";
      }
    }else if(deescCue&&!escCue){
      if(auto.weight<0){w=2;rationale="De-escalatory/alternative indicator supports this explanation.";}
      else if(auto.weight>0){w=-Math.min(2,Math.abs(auto.weight));rationale="Escalatory indicator weakens routine/benign explanation.";}
      else{w=0;rationale="Contextual signal; neutral for routine explanation.";}
    }else if(escCue&&!deescCue){
      if(auto.weight>0){w=Math.min(2,auto.weight);rationale="Elevated warning indicator aligns with escalation COA.";}
      else if(auto.weight<0){w=-Math.min(2,Math.abs(auto.weight));rationale="De-escalatory/normalizing signal weighs against escalation COA.";}
      else if(shared.length===1){w=1;rationale="Keyword overlap ("+shared[0]+") flagged for review.";}
      else{w=0;rationale="Contextual indicator; non-diagnostic for this hypothesis.";}
    }else if(shared.length===1){
      w=altCue&&auto.weight<=0?1:(auto.weight<0?-1:1);
      rationale="Single signal overlap ("+shared[0]+") linked in ACH screen.";
    }else if(auto.weight!==0){
      w=auto.weight>0?-1:1;
      rationale="Default competing contrast against collected directional indicator.";
    }else{
      w=0;rationale="Contextual observation; non-diagnostic for proposed explanation.";
    }
    out[f.evidence_key]={
      direction:w>0?"possibly_consistent":w<0?"possibly_inconsistent":"non_diagnostic",
      weight:w,
      rationale
    };
  }
  return out;
}
function getCaseUserHypotheses(caseId){
  const list=window.CAIRN_PROFILE?.listUserHypotheses?.(caseId);
  return Array.isArray(list)?list:[];
}
function buildStandaloneCases(){
  const allSaved=window.CAIRN_PROFILE?.listUserHypotheses?.(null)||[];
  const standalone=allSaved.filter(h=>h.scope_type==="standalone");
  return standalone.map(uh=>{
    const kws=Array.isArray(uh.countries)&&uh.countries.length?uh.countries:hypTokens(uh.statement+" "+(uh.title||"")).slice(0,8);
    const seenKeys=new Set(),matchedFamilies=[];
    for(const r of rows){
      if(r.origin==="user_custom")continue;
      const caseText=[r.title,r.hypothesis,...(CASE_COUNTRIES[r.id]||[])].join(" ").toLowerCase();
      const caseMatch=kws.some(k=>caseText.includes(k));
      for(const f of r.families||[]){
        if(!f?.evidence_key||seenKeys.has(f.evidence_key))continue;
        const fText=[f.title,f.source_mechanism,...(f.sources||[]).map(s=>s?.title||"")].join(" ").toLowerCase();
        if(caseMatch||kws.some(k=>fText.includes(k))){
          seenKeys.add(f.evidence_key);
          matchedFamilies.push(f);
        }
      }
    }
    const evals=uh.ach_evaluations&&typeof uh.ach_evaluations==="object"?uh.ach_evaluations:
      evaluateHypothesisAgainstFamilies(uh.statement,matchedFamilies,uh.statement);
    let wSup=0,wCtr=0,supC=0,ctrC=0,neuC=0;
    const familiesWithAch=matchedFamilies.map(f=>{
      const ev=evals[f.evidence_key]||{direction:"non_diagnostic",weight:0,rationale:"Contextual"};
      if(ev.weight>0){wSup+=ev.weight;supC++;}
      else if(ev.weight<0){wCtr+=Math.abs(ev.weight);ctrC++;}
      else neuC++;
      return {...f,provisional_assessment:{weight:ev.weight,direction:ev.weight>0?"supports":ev.weight<0?"contradicts":"context",alternative_direction:ev.weight>0?"contradicts":"supports",rationale:ev.rationale}};
    });
    const sc10=shrunkScale10(wSup,wCtr);
    return {
      id:uh.id,
      user_hyp_id:uh.id,
      origin:"user_custom",
      title:uh.title||"Custom Hypothesis",
      hypothesis:uh.statement,
      event_bluf:uh.statement,
      standing_state:"custom",
      alternatives:["Activity reflects routine / unrelated baseline causes"],
      families:familiesWithAch,
      family_count:familiesWithAch.length,
      reviewed_family_count:0,
      balance:{direction:"not_assessed",signed_ordinal_balance:null,reviewed_directional_family_count:0,conflicting_dependency_groups_excluded:0},
      provisional_balance:{
        scale_10:sc10,
        score:sc10!==null?Math.round((sc10/10)*1000)/1000:null,
        direction:sc10===null?"mixed":sc10>=1.25?"leans_support":sc10<=-1.25?"leans_contradict":"mixed",
        support_count:supC,contradict_count:ctrC,ambiguous_count:neuC,
        support_weight:wSup,contradict_weight:wCtr,independent_lineage_count:matchedFamilies.length
      },
      automated_screen:{status:"screened",screened_at:uh.updated_at||uh.created_at,new_matching_records:matchedFamilies.length},
      competing_screen:{summary:{}},
      semantic_review:{status:"not_configured"},
      next_discriminators:"Monitor live evidence families matching "+(kws.join(", ")||"custom keywords")+" and adjust weights (−2 to +2) to refine your ACH."
    };
  });
}
function allCases(){
  return [...buildStandaloneCases(),...rows];
}
function sortTimestamp(v){const n=Date.parse(String(v||""));return Number.isFinite(n)?n:null;}
function familyTimestamp(f){
  let best=null;
  const check=v=>{const t=sortTimestamp(v);if(t!==null&&(best===null||t>best))best=t;};
  for(const s of f?.sources||[])check(s?.observed_at||s?.first_observed_at||s?.published_at);
  check(f?.health?.latest_checked_at||f?.health?.checked_at);
  return best;
}
function caseLatestTimestamp(c){
  let best=sortTimestamp(c?.dossier_asof);
  const check=v=>{const t=sortTimestamp(v);if(t!==null&&(best===null||t>best))best=t;};
  for(const f of c?.families||[]){const ft=familyTimestamp(f);if(ft!==null&&(best===null||ft>best))best=ft;}
  for(const it of [...(c?.provisional_balance?.supporting_items||[]),...(c?.provisional_balance?.contradicting_items||[])])check(it?.observed_at);
  return best;
}
function caseCriticalityScore(c){
  if(c?.origin==="user_custom")return 450;
  const st=String(c?.standing_state||"").toLowerCase();
  const pb=c?.provisional_balance||{};
  const sigCount=(pb.support_count||0)+(pb.contradict_count||0);
  const absBal=typeof pb.score==="number"?Math.abs(pb.score)*12:0;
  const autoNew=c?.automated_screen?.new_matching_records||0;
  const baseTier=st.includes("critical")?260:st.includes("active")?210:st.includes("escalat")||st.includes("high")?155:st.includes("watch")?85:20;
  // Natural cooling decay: quiet standing dossiers without recent or live activity sink below active emergent clusters
  const isQuietLegacy=(c?.origin!=="dynamic_emergent"&&sigCount===0&&autoNew===0);
  const effectiveTier=isQuietLegacy?baseTier*0.25:baseTier;
  const dynBoost=c?.origin==="dynamic_emergent"?(35+Math.min(40,sigCount*4)):0;
  return effectiveTier+dynBoost+sigCount*6+absBal+Math.min(25,autoNew*3)+(c?.family_count||0)*0.1;
}
function autoAssessmentFor(f, c){
  if(!f)return {weight:0,direction:"context",altDirection:"context",rationale:"Context"};
  if(f.provisional_assessment&&typeof f.provisional_assessment.weight==="number"){
    const pa=f.provisional_assessment;
    return {
      weight:pa.weight,
      direction:pa.direction||(pa.weight>0?"supports":pa.weight<0?"contradicts":"context"),
      altDirection:pa.alternative_direction||(pa.weight>0?"contradicts":pa.weight<0?"supports":"context"),
      rationale:pa.rationale||"Auto-assessed source polarity"
    };
  }
  let sup=0,ctr=0;
  const evals=(c?.semantic_review?.evaluations||[]).filter(e=>e.evidence_key===f.evidence_key&&e.hypothesis_index===0);
  for(const ev of evals){
    if(ev.direction==="possibly_consistent")sup++;
    else if(ev.direction==="possibly_inconsistent")ctr++;
  }
  for(const s of f.sources||[]){
    const a=String(s?.assessment||"").toLowerCase();
    if(a.includes("counter"))ctr++;
    else if((a.includes("confirmed")||a.includes("observed in sourced"))&&!a.includes("unconfirmed")&&!a.includes("disputed"))sup++;
  }
  const text=[f.title,f.source_mechanism,...(f.sources||[]).map(s=>s?.title||"")].join(" ").toLowerCase();
  if(sup===0&&ctr===0){
    if(/closure|restriction|warning|outage|jamming|surge|block|alert|strike|troop|mobiliz/.test(text))sup=1;
    else if(/diplom|routine|exercise|de-escalat|withdr|ceasefire/.test(text))ctr=1;
  }
  if(sup>ctr)return {weight:sup>=2?2:1,direction:"supports",altDirection:"contradicts",rationale:"Initial auto-analysis: supports hypothesis"};
  if(ctr>sup)return {weight:ctr>=2?-2:-1,direction:"contradicts",altDirection:"supports",rationale:"Initial auto-analysis: favors alternative"};
  return {weight:0,direction:"context",altDirection:"context",rationale:"Initial auto-analysis: neutral context"};
}
function effectiveWeightFor(f, c, cw){
  const k=f?.evidence_key;
  if(!k)return {weight:null,isManual:false,isCleared:false};
  const v=cw?cw[k]:undefined;
  if(v==="__cleared__")return {weight:null,isManual:true,isCleared:true};
  if(typeof v==="number"&&Number.isFinite(v)&&v>=-2&&v<=2)return {weight:v,isManual:true,isCleared:false};
  const auto=autoAssessmentFor(f,c);
  if(f?.review)return {weight:f.review.direction==="supports"?1:f.review.direction==="contradicts"?-1:0,isManual:false,isCleared:false};
  return {weight:auto.weight,isManual:false,isCleared:false};
}
const EVIDENCE_PRIOR_STRENGTH = 6.0;
function familyLineageKey(f){
  const text=[f?.source_mechanism,f?.title,...(f?.sources||[]).map(s=>s?.collection_mode||"")].join(" ").toLowerCase();
  if(/ooni|voidly/.test(text))return "lineage:ooni_censorship";
  if(/usgs|gdacs|eonet|bmkg|inmet|swpc|nws/.test(text))return "lineage:hazard_env";
  if(/official|advisory|travel advice|state department|fcdo/.test(text))return "lineage:official:"+(f?.source_mechanism||"");
  if(/gdelt/.test(text))return "lineage:gdelt";
  return "fam:"+(f?.evidence_key||f?.source_mechanism||f?.title||"other");
}
function shrunkScale10(supWeight, ctrWeight){
  const total=supWeight+ctrWeight;
  if(total<=0)return null;
  const raw=10.0*(supWeight-ctrWeight)/(total+EVIDENCE_PRIOR_STRENGTH);
  return Math.round(Math.max(-10,Math.min(10,raw))*100)/100;
}
function computeInteractiveBalance(caseOrId, itemKeys){
  if(caseOrId&&typeof caseOrId==="object"&&Array.isArray(caseOrId.families)){
    const c=caseOrId,cw=getCaseWeights(c.id);
    const groups=new Map();
    let rated=0,sup=0,ctr=0,neu=0,manual=0,autoCount=0;
    for(const f of c.families){
      const ew=effectiveWeightFor(f,c,cw);
      if(ew.isManual)manual++;
      if(ew.weight!==null){
        if(!ew.isManual&&ew.weight!==0)autoCount++;
        if(ew.isManual||ew.weight!==0){
          rated++;
          if(ew.weight>0)sup++;else if(ew.weight<0)ctr++;else neu++;
          if(ew.weight!==0){
            const side=ew.weight>0?"sup":"ctr";
            const gKey=familyLineageKey(f)+":"+side;
            if(!groups.has(gKey))groups.set(gKey,{side,vals:[]});
            groups.get(gKey).vals.push(Math.abs(ew.weight));
          }
        }
      }
    }
    const decays=[1.0,0.35,0.15,0.08,0.04];
    let wSup=0,wCtr=0;
    for(const g of groups.values()){
      g.vals.sort((a,b)=>b-a);
      const cap=g.vals[0]*1.65;
      let gSum=0;
      g.vals.forEach((v,i)=>{
        const eff=Math.min(v*(decays[i]??0.02),Math.max(0,cap-gSum));
        gSum+=eff;
      });
      if(g.side==="sup")wSup+=gSum;else wCtr+=gSum;
    }
    const scale10=rated>0?shrunkScale10(wSup,wCtr):null;
    const score=scale10!==null?Math.round((scale10/10)*1000)/1000:null;
    const cls=scale10===null?"not_assessed":scale10>=1.25?"supports":scale10<=-1.25?"contradicts":"context";
    return {score,scale10,supportWeight:Math.round(wSup*100)/100,contradictWeight:Math.round(wCtr*100)/100,rated,sup,ctr,neu,manual,autoCount,cls,weights:cw};
  }
  const cw=getCaseWeights(caseOrId);
  let wSup=0,wCtr=0,rated=0,sup=0,ctr=0,neu=0,manual=0;
  for(const k of itemKeys||[]){
    const w=cw[k];
    if(typeof w==="number"&&Number.isFinite(w)&&w>=-2&&w<=2){
      rated++;manual++;
      if(w>0){sup++;wSup+=w;}else if(w<0){ctr++;wCtr+=Math.abs(w);}else neu++;
    }
  }
  const scale10=rated>0?shrunkScale10(wSup,wCtr):null;
  const score=scale10!==null?Math.round((scale10/10)*1000)/1000:null;
  const cls=scale10===null?"not_assessed":scale10>=1.25?"supports":scale10<=-1.25?"contradicts":"context";
  return {score,scale10,supportWeight:Math.round(wSup*100)/100,contradictWeight:Math.round(wCtr*100)/100,rated,sup,ctr,neu,manual,autoCount:0,cls,weights:cw};
}
function rememberedCase(){
  try{return sessionStorage.getItem(CASE_SELECTION_KEY);}catch(_){return null;}
}
function rememberCase(id){
  try{sessionStorage.setItem(CASE_SELECTION_KEY,id);}catch(_){}
}
const labels = {supports:"Supports hypothesis", contradicts:"Contradicts hypothesis",
  context:"Context / explanation",not_assessed:"Direction not reviewed"};
const order = {supports:0,contradicts:1,context:2,not_assessed:3};

function caseLabel(c) {
  const b=c.balance||{};
  return b.direction==="not_assessed" ? "No reviewed directional evidence yet" :
    b.direction==="leans_support" ? "Analyst review: leans supporting" :
    b.direction==="leans_contradict" ? "Analyst review: leans contradicting" :
    "Analyst review: mixed";
}

function provisionalLabel(pb){
  const d=pb?.direction;
  return d==="leans_support"?"Leans supporting":
    d==="leans_contradict"?"Leans contradicting":
    d==="mixed"?"Mixed evidence":
    "No signals yet";
}

function plainFeedLabel(raw){
  const k=String(raw||"").trim().toLowerCase().replace(/ /g,"_");
  const map={
    gpsjam:"Flight GPS",gnss_interference:"Flight GPS",
    ooni:"Internet blocking",information_controls:"Internet blocking",
    voidly_censorship:"App & web blocking",censorship_index_ooni_derived:"App & web blocking",
    ioda:"Internet outages",internet_reachability:"Internet outages",
    ris_bgp:"Internet routing",internet_routing:"Internet routing",
    official:"Travel advisories",protective_notice:"Travel advisories",
    wiki_chokepoint_revs:"Wikipedia spikes",wiki_edits:"Wikipedia edits",public_attention:"Public attention",
    fx_stress:"Currency rates",currency_stress:"Currency rates",
    sg_mpa:"Port shipping",port_throughput:"Port shipping",
    niord:"Maritime notices",live_maritime:"Maritime notices",nga:"Maritime notices",amsa:"Maritime notices",
    phantom_airspace:"Restricted airspace",live_airspace:"Airspace notices",airspace_restriction:"Airspace notices",
    usgs:"Earthquake monitor",bmkg_quake:"Earthquake monitor",gdacs:"Disaster alerts",
    eonet:"Natural hazards",nws:"Marine weather",swpc:"Space weather",
    coops:"Coastal water gauges",usace:"Waterway notices",
    tw_power:"Power grid usage",ons_br:"Power grid usage",
    cbp_wait:"Border wait times",uk_tenders:"Government contracts",
    commercial:"Trade news",watchlist:"Forecast markets",page_diff:"Official bulletins",
  };
  return map[k]||String(raw||"Monitor").replace(/_/g," ");
}
function cleanSummaryText(txt){
  return String(txt||"").replace(/\s*\(Consistent with alternative:[^)]*\)\s*/gi,"").trim();
}
function twoSentenceBluf(c){
  const raw=String(c.event_bluf||c.overview||c.hypothesis||"Summary not yet available.").replace(/\s+/g," ").trim();
  const sentences=raw.split(/(?<=[.!?])\s+/).filter(Boolean);
  if(!sentences.length)return "Summary not yet available.";
  return sentences.slice(0,2).join(" ");
}
function situationBlufHtml(c){
  const title=escapeHtml(c.title||c.id||"Situation overview");
  const bluf=escapeHtml(twoSentenceBluf(c));
  return '<header class="ach-bluf situation-hero" id="situationBlufHeader">'+
    '<h2>'+title+'</h2>'+
    '<p class="situation-bluf-text"><strong>Summary:</strong> '+bluf+'</p>'+
    '</header>';
}
function computePerHypothesisBars(c, h1Scale10, h1Assessed, iw){
  const cw=getCaseWeights(c.id);
  const families=Array.isArray(c.families)?c.families:[];
  const rawAlts=Array.isArray(c.alternatives)?c.alternatives.slice(0,3):[];
  const analystByIndex=new Map((c.analyst_hypotheses||[]).map(x=>[x.index,x]));
  const semanticEvals=(c.semantic_review&&Array.isArray(c.semantic_review.evaluations))?c.semantic_review.evaluations:[];
  const out=[];

  const h1Val=(typeof h1Scale10==="number"&&Number.isFinite(h1Scale10))?Math.max(-10,Math.min(10,h1Scale10)):null;
  const h1Tag=h1Assessed?"Reviewed":(iw.manual>0?"Working analyst":(iw.rated>0?"Auto-analysis":"Provisional"));
  out.push({
    key:"H1",
    role:"Primary hypothesis",
    statement:c.hypothesis||"Primary escalation / risk hypothesis",
    scale10:h1Val,
    badge:h1Val===null?"Unassessed":h1Tag+" ("+(h1Val>=0?"+":"")+h1Val.toFixed(1)+" / 10)",
    cls:h1Val===null?"neutral":h1Val>=1.25?"supports":h1Val<=-1.25?"contradicts":"mixed",
  });

  rawAlts.forEach((altText,offset)=>{
    const idx=offset+1;
    const entry=analystByIndex.get(idx);
    let supWeight=0,ctrWeight=0;
    for(const f of families){
      const rev=f.ach_reviews?.[String(idx)];
      if(rev){
        if(rev.direction==="supports")supWeight+=Number(rev.strength)||1;
        else if(rev.direction==="contradicts")ctrWeight+=Number(rev.strength)||1;
      }else{
        const ew=effectiveWeightFor(f,c,cw);
        if(typeof ew.weight==="number"&&ew.weight!==0){
          if(ew.weight<0)supWeight+=Math.abs(ew.weight);
          else if(ew.weight>0)ctrWeight+=ew.weight;
        }
      }
    }
    const localSem=[...semanticEvals.filter(x=>x.hypothesis_index===idx),...((entry?.initial_backfill?.evaluations)||[])];
    for(const ev of localSem){
      if(ev.direction==="possibly_consistent")supWeight+=0.5;
      else if(ev.direction==="possibly_inconsistent")ctrWeight+=0.5;
    }
    const altVal=shrunkScale10(supWeight,ctrWeight);
    out.push({
      key:"H"+(idx+1),
      role:entry?"Analyst hypothesis":"Alternative explanation",
      statement:altText,
      scale10:altVal,
      badge:altVal===null?"Unassessed":"Support ("+(altVal>=0?"+":"")+altVal.toFixed(1)+" / 10)",
      cls:altVal===null?"neutral":altVal>=1.25?"supports":altVal<=-1.25?"contradicts":"mixed",
    });
  });

  if(c.origin!=="user_custom"){
    const userHyps=getCaseUserHypotheses(c.id).filter(h=>h.scope_type!=="standalone");
    userHyps.forEach(uh=>{
      const idx=out.length;
      const evals=uh.ach_evaluations&&typeof uh.ach_evaluations==="object"?uh.ach_evaluations:{};
      let supWeight=0,ctrWeight=0;
      for(const f of families){
        const ev=evals[f.evidence_key];
        const w=typeof ev?.weight==="number"?ev.weight:0;
        if(w>0)supWeight+=w;else if(w<0)ctrWeight+=Math.abs(w);
      }
      const val=shrunkScale10(supWeight,ctrWeight);
      out.push({
        key:"H"+(idx+1),
        role:"Your hypothesis",
        statement:uh.statement,
        userHypId:uh.id,
        scale10:val,
        badge:val===null?"Neutral (0.0 / 10)":"Support ("+(val>=0?"+":"")+val.toFixed(1)+" / 10)",
        cls:val===null?"neutral":val>=1.25?"supports":val<=-1.25?"contradicts":"mixed"
      });
    });
  }
  return out;
}
function hypothesesBarsHtml(c, h1Scale10, h1Assessed, iw){
  const list=computePerHypothesisBars(c, h1Scale10, h1Assessed, iw);
  if(!list.length)return "";
  return '<div class="hyp-bars-section" aria-label="Evidence support by hypothesis">'+
    '<div class="hyp-bars-head"><h4>Hypotheses &amp; evidence support</h4><span class="muted">−10 Contradicted · 0 Mixed · +10 Supported</span></div>'+
    '<div class="hyp-bars-list">'+
    list.map(item=>{
      const v=item.scale10;
      let fillStyle="";
      if(typeof v==="number"&&Number.isFinite(v)){
        const halfPct=Math.max(1.5,Math.min(50,(Math.abs(v)/10)*50));
        fillStyle=v>=0?("left:50%;width:"+halfPct.toFixed(1)+"%"):("left:"+(50-halfPct).toFixed(1)+"%;width:"+halfPct.toFixed(1)+"%");
      }
      const delTarget=item.userHypId||(item.key==="H1"&&c.origin==="user_custom"?c.user_hyp_id:null);
      return '<div class="hyp-bar-card">'+
        '<div class="hyp-bar-top"><strong>'+escapeHtml(item.key)+' · '+escapeHtml(item.role)+'</strong>'+
          '<span class="hyp-bar-actions"><span class="pill '+escapeHtml(item.cls==="supports"?"supports":item.cls==="contradicts"?"contradicts":"context")+'">'+escapeHtml(item.badge)+'</span>'+
          (delTarget?'<button type="button" class="btn-hyp-del" data-delete-user-hyp="'+escapeHtml(delTarget)+'">Remove</button>':'')+'</span></div>'+
        '<p class="hyp-bar-stmt">'+escapeHtml(item.statement)+'</p>'+
        '<div class="hyp-bar-track" role="img" aria-label="'+escapeHtml(item.key+' '+item.badge)+'">'+
          '<span class="hyp-bar-mid"></span>'+
          (fillStyle?'<span class="hyp-bar-fill '+escapeHtml(item.cls)+'" style="'+fillStyle+'"></span>':'')+
        '</div></div>';
    }).join("")+
    '</div></div>';
}

function unifiedBalanceSection(c){
  const balance=c.balance||{},signedScore=balance.signed_ordinal_balance;
  const assessed=typeof signedScore==="number"&&Number.isFinite(signedScore);
  const pb=c.provisional_balance;
  const pbScale10=(pb&&typeof pb.scale_10==="number"&&Number.isFinite(pb.scale_10))?pb.scale_10:
    (pb&&typeof pb.score==="number"&&Number.isFinite(pb.score))?Math.round(pb.score*1000)/100:null;
  const iw=computeInteractiveBalance(c);
  const activeScale10=(iw.manual>0&&iw.scale10!==null)?iw.scale10:(assessed?Math.round(signedScore*1000)/100:(pbScale10!==null?pbScale10:iw.scale10));
  const hasMarker=typeof activeScale10==="number"&&Number.isFinite(activeScale10);
  const at=hasMarker?Math.max(3,Math.min(97,50+activeScale10*4.6)):50;
  const fmt10=v=>(v>=0?"+":"")+v.toFixed(1)+" / 10";
  const pbCls=pbScale10!==null?(pbScale10>=1.25?"supports":pbScale10<=-1.25?"contradicts":"context"):"context";
  const statusPill=assessed?pill(caseLabel(c),signedScore>0?"supports":signedScore<0?"contradicts":"context"):
    pill(caseLabel(c),"not_assessed")+(iw.manual>0&&iw.scale10!==null?" "+pill("Working score: "+fmt10(iw.scale10),iw.cls):
    pbScale10!==null?" "+pill(provisionalLabel(pb)+" ("+fmt10(pbScale10)+")",pbCls):
    iw.rated>0&&iw.scale10!==null?" "+pill("Auto-analysis: "+fmt10(iw.scale10),iw.cls):"");
  const markerHtml=assessed?'<span class="balance-marker" style="left:'+at.toFixed(1)+'%"></span>':
    (iw.manual>0&&iw.scale10!==null)?'<span class="interactive-balance-marker '+iw.cls+'" style="left:'+at.toFixed(1)+'%" title="Analyst adjusted working score"></span>':
    pbScale10!==null?'<span class="provisional-balance-marker '+pbCls+'" style="left:'+at.toFixed(1)+'%" title="Weighted collected signal position (−10 to +10)"></span>':
    iw.rated>0?'<span class="interactive-balance-marker '+iw.cls+'" style="left:'+at.toFixed(1)+'%" title="Initial automatic evidence score"></span>':"";
  const sup=Array.isArray(pb?.supporting_items)?pb.supporting_items:[];
  const ctr=Array.isArray(pb?.contradicting_items)?pb.contradicting_items:[];
  const screenedModes=Array.isArray(pb?.screened_source_modes)?pb.screened_source_modes:[];
  const renderList=(items,emptyText)=>!items.length?'<p class="muted">'+escapeHtml(emptyText)+'</p>':
    '<ul class="provisional-list">'+items.slice(0,10).map(it=>{
      const u=safeUrl(it.source_url);
      return '<li><span class="provisional-origin">'+escapeHtml(plainFeedLabel(it.origin||"Source"))+'</span> '+
        (u?'<a href="'+escapeHtml(u)+'" target="_blank" rel="noopener noreferrer">'+escapeHtml(it.title||"Source")+'</a>':escapeHtml(it.title||"Source"))+
        (it.reason?'<small>'+escapeHtml(it.reason)+'</small>':'')+'</li>';
    }).join("")+'</ul>';
  const summaryLine=assessed?
    (escapeHtml(balance.support_strength||0)+' supporting / '+escapeHtml(balance.contradict_strength||0)+' contradicting (analyst review)'):
    (pb&&pbScale10!==null&&iw.manual===0)?
    (fmt10(pbScale10)+' · Auto-scored from collected signals'):
    iw.rated>0?
    ((iw.manual>0?'Working score: ':'Auto-scored: ')+fmt10(iw.scale10)+' (+'+iw.sup+' / −'+iw.ctr+')'):
    'No signals scored yet';
  const screenedPlain=screenedModes.map(plainFeedLabel).filter((v,i,a)=>a.indexOf(v)===i);
  return '<section class="balance ach-first" id="hypothesisDirectionHost">'+
    '<div class="balance-title"><div><h3>Evidence balance</h3></div>'+
      '<div>'+statusPill+'</div></div>'+
    '<div class="balance-track is-clickable" id="balanceTrackTrigger" role="img" tabindex="0" title="Click to see which signals moved this score" aria-label="'+escapeHtml(hasMarker?"Evidence scale "+activeScale10.toFixed(1)+" out of 10":"No signals scored")+'">'+
      '<span class="balance-mid"></span>'+markerHtml+
    '</div>'+
    '<div class="balance-axis"><span>−10 Contradicting</span><span>0 Mixed</span><span>+10 Supporting</span></div>'+
    '<p class="balance-summary">'+summaryLine+'</p>'+
    '<div class="balance-actions">'+
      '<button type="button" class="btn-evidence-jump" id="jumpToEvidenceBtn">Adjust evidence ('+escapeHtml(c.family_count||0)+')</button>'+
      '<button type="button" class="btn-ghost-small" id="toggleAttributionBtn" aria-expanded="'+String(attributionExpanded)+'">What moved score</button>'+
      (iw.manual>0?'<button type="button" class="btn-ghost-small" id="resetWeightsBtn">Reset</button>':"")+
      (iw.rated>0?'<button type="button" class="btn-ghost-small" id="exportWeightsBtn">Copy JSON</button>':"")+
    '</div>'+
    hypothesesBarsHtml(c, activeScale10, assessed, iw)+
    ((sup.length||ctr.length)?'<details class="provisional-breakdown"><summary>View supporting &amp; opposing signals ('+escapeHtml(pb.support_count||0)+' for · '+escapeHtml(pb.contradict_count||0)+' against)</summary>'+
      (screenedPlain.length?'<p class="muted" style="margin:6px 0 8px">Active sources checked: '+escapeHtml(screenedPlain.join(", "))+'</p>':'')+
      '<div class="provisional-columns"><div><h4>Supporting (+'+escapeHtml(pb.support_count||0)+')</h4>'+renderList(sup,"No supporting signals found.")+'</div>'+
      '<div><h4>Opposing / alternative (−'+escapeHtml(pb.contradict_count||0)+')</h4>'+renderList(ctr,"No opposing signals found.")+'</div></div></details>':"")+
    '</section>';
}

const machineLabels = {possible_support:"Possible supporting signpost — unverified",
  possible_counter:"Possible counter-indicator — unverified",
  requires_interpretation:"Ambiguous / source reading required", context:"Context only"};

function indicatorKindTag(f){
  const text=[f.source_mechanism,f.title,...(f.sources||[]).map(s=>s.collection_mode||"")].join(" ").toLowerCase();
  if(/airspace|notam|flight|ads.b|maritime|vessel|navwarn|navtex|cyber|bgp|ioda|outage|wiki|market|polymarket|manifold|grid|energy|oo?ni|gdacs|telegram|bluesky|mastodon/.test(text)){
    return "Non-traditional indicator";
  }
  if(/gdelt|news|press|media/.test(text))return "Traditional / Media context";
  return "Alternative / Multi-source";
}
function computeAttributionRows(c){
  const cw=getCaseWeights(c.id);
  const items=(c.families||[]).map(f=>{
    const ew=effectiveWeightFor(f,c,cw);
    const w=ew.weight;
    return {
      family:f,
      id:f.id||f.evidence_key||f.title||"",
      title:f.title||f.evidence_key||"Unnamed indicator family",
      category:achGroup(f),
      kind:indicatorKindTag(f),
      weight:typeof w==="number"&&Number.isFinite(w)?w:0,
      isRated:typeof w==="number"&&Number.isFinite(w)&&w!==0,
      source:ew.source||"unweighted",
      records:(f.sources||[]).length
    };
  });
  const totalAbs=items.reduce((acc,it)=>acc+Math.abs(it.weight),0);
  items.sort((a,b)=>Math.abs(b.weight)-Math.abs(a.weight)||b.records-a.records);
  return {items,totalAbs};
}
function attributionBreakdownHtml(c){
  const {items,totalAbs}=computeAttributionRows(c);
  const nonZero=items.filter(it=>it.isRated);
  const nonTradAbs=nonZero.filter(it=>it.kind!=="Traditional / Media context").reduce((a,b)=>a+Math.abs(b.weight),0);
  const nonTradShare=totalAbs>0?Math.round((nonTradAbs/totalAbs)*100):0;
  const rowsHtml=nonZero.length?nonZero.map(it=>{
    const sharePct=totalAbs>0?Math.round((Math.abs(it.weight)/totalAbs)*100):0;
    const cls=it.weight>0?"supports":"contradicts";
    const sign=it.weight>0?"+":"";
    return '<div class="attr-row" data-family-id="'+escapeHtml(it.id)+'">'+
      '<div class="attr-row-main"><strong>'+escapeHtml(it.title)+'</strong>'+
        '<small>'+escapeHtml(it.kind)+' · '+escapeHtml(it.category)+' · '+escapeHtml(it.records)+' record(s) · '+escapeHtml(it.source)+'</small></div>'+
      '<div class="attr-bar-wrap" aria-label="Weight '+escapeHtml(sign+it.weight)+' ('+escapeHtml(sharePct)+'% share)">'+
        '<span class="attr-bar-fill '+cls+'" style="width:'+Math.max(8,sharePct)+'%"></span></div>'+
      '<div class="attr-metrics"><span class="pill '+cls+'">'+escapeHtml(sign+it.weight)+'</span><small>'+escapeHtml(sharePct)+'% pull</small></div>'+
      '</div>';
  }).join(""):'<p class="muted">No indicators currently carry non-zero directional weight (−2 to +2). Open the evidence list below to assign weights or inspect unrated alternative signals.</p>';
  return '<div class="attribution-drawer'+(attributionExpanded?' is-open':'')+'" id="attributionDrawer" '+(attributionExpanded?'':'hidden')+'>'+
    '<div class="attr-head"><div><h4>What moved this score</h4>'+
    '<p class="muted">'+escapeHtml(nonZero.length)+' weighted groups · '+escapeHtml(nonTradShare)+'% from alternative sources</p></div>'+
    '<button type="button" class="btn-ghost-small" id="closeAttributionBtn">Hide</button></div>'+
    '<div class="attr-list">'+rowsHtml+'</div></div>';
}
function confidenceFalsificationHtml(c){
  const cf=c.confidence_and_falsification||{};
  const tier=cf.confidence_tier||"Early signal (unverified)";
  const supArr=Array.isArray(cf.supporting_items)?cf.supporting_items:(Array.isArray(cf.supporting_summary)?cf.supporting_summary:[]);
  const ctrArr=Array.isArray(cf.contradicting_items)?cf.contradicting_items:(Array.isArray(cf.contradicting_summary)?cf.contradicting_summary:[]);
  const sup=(supArr.length?supArr.join(" · "):(typeof cf.supporting_summary==="string"?cf.supporting_summary:""))||"None supporting right now.";
  const ctr=(ctrArr.length?ctrArr.join(" · "):(typeof cf.contradicting_summary==="string"?cf.contradicting_summary:""))||"None opposing right now.";
  const falsify=cleanSummaryText(cf.falsification_criteria||c.next_discriminators||"Indicators return to normal baseline.");
  return '<section class="cf-card cf-compact" aria-label="Evidence basis and what would disprove this hypothesis">'+
    '<div class="cf-head"><h3>Evidence basis</h3>'+
      '<span class="pill context">'+escapeHtml(tier)+'</span></div>'+
    '<div class="cf-falsify"><strong>Disproved if:</strong> '+
      '<span>'+escapeHtml(falsify)+'</span></div>'+
    '<details class="cf-drill"><summary>Supporting &amp; opposing breakdown ('+escapeHtml(supArr.length)+' for · '+escapeHtml(ctrArr.length)+' against)</summary>'+
      '<div class="cf-grid">'+
        '<div class="cf-box support"><h4>Supporting indicators</h4><p>'+escapeHtml(sup)+'</p></div>'+
        '<div class="cf-box contradict"><h4>Contradicting / Alternative indicators</h4><p>'+escapeHtml(ctr)+'</p></div>'+
      '</div></details>'+
    '</section>';
}
function filterPointsByWindow(points, days){
  const clean=(Array.isArray(points)?points:[]).filter(p=>p&&p.date&&typeof p.value==="number"&&Number.isFinite(p.value));
  if(!clean.length)return [];
  const parsed=clean.map(p=>({p,t:Date.parse(String(p.date))})).filter(x=>Number.isFinite(x.t));
  if(!parsed.length)return clean.slice(-days);
  const maxT=Math.max(...parsed.map(x=>x.t));
  const cutoff=maxT-(days*86400000);
  const windowed=parsed.filter(x=>x.t>=cutoff).map(x=>x.p);
  return windowed.length>=2?windowed:clean.slice(-days);
}
function renderSvgTrendCard(title, seriesList, selectedId, scopeKey){
  if(!Array.isArray(seriesList)||!seriesList.length){
    return '<div class="analytics-card"><h4>'+escapeHtml(title)+'</h4><p class="muted">Retained multi-day series not yet available for this scope.</p></div>';
  }
  const active=seriesList.find(s=>s.id===selectedId)||seriesList[0];
  const pts=filterPointsByWindow(active.points,trendWindowDays);
  const picker=seriesList.length>1?
    '<select class="trend-select" data-trend-select="'+escapeHtml(scopeKey)+'" aria-label="Select trend series">'+
      seriesList.map(s=>'<option value="'+escapeHtml(s.id)+'"'+(s.id===active.id?' selected':'')+'>'+escapeHtml(s.label||s.id)+'</option>').join("")+
    '</select>':
    '<span class="pill context">'+escapeHtml(active.label||active.id)+'</span>';
  const winBtns=[30,60,90].map(d=>'<button type="button" class="trend-win-btn'+(trendWindowDays===d?' is-active':'')+'" data-trend-window="'+d+'">'+d+'d</button>').join("");
  if(pts.length<2){
    const latest=pts.length===1?pts[0]:null;
    return '<div class="analytics-card"><div class="analytics-head"><div><h4>'+escapeHtml(title)+'</h4></div>'+
      '<div class="trend-controls">'+picker+'<div class="trend-win-group">'+winBtns+'</div></div></div>'+
      '<p class="muted">'+(latest?'Single retained observation: '+escapeHtml(latest.date)+' = '+escapeHtml(latest.value)+' '+escapeHtml(active.unit||""):'Fewer than 2 retained measurements in this '+trendWindowDays+'-day window.')+'</p></div>';
  }
  const vals=pts.map(p=>p.value);
  let minV=Math.min(...vals),maxV=Math.max(...vals);
  if(minV===maxV){minV-=1;maxV+=1;}
  const W=640,H=170,padL=44,padR=16,padT=16,padB=28,plotW=W-padL-padR,plotH=H-padT-padB;
  const coords=pts.map((p,idx)=>{
    const x=padL+(pts.length===1?plotW/2:(idx/(pts.length-1))*plotW);
    const y=padT+plotH-((p.value-minV)/(maxV-minV))*plotH;
    return {x:Math.round(x*10)/10,y:Math.round(y*10)/10,p};
  });
  const linePts=coords.map(c=>c.x+","+c.y).join(" ");
  const areaPts=coords[0].x+","+(padT+plotH)+" "+linePts+" "+coords[coords.length-1].x+","+(padT+plotH);
  const first=pts[0],last=pts[pts.length-1],delta=Math.round((last.value-first.value)*100)/100;
  const circles=coords.map(c=>'<circle cx="'+c.x+'" cy="'+c.y+'" r="3" fill="#38bdf8"><title>'+escapeHtml(c.p.date)+': '+escapeHtml(c.p.value)+' '+escapeHtml(active.unit||"")+'</title></circle>').join("");
  return '<div class="analytics-card"><div class="analytics-head"><div><h4>'+escapeHtml(title)+'</h4>'+
    '<small class="muted">'+escapeHtml(active.category||"")+(active.source_note?' · '+escapeHtml(active.source_note):'')+'</small></div>'+
    '<div class="trend-controls">'+picker+'<div class="trend-win-group" role="group" aria-label="Trend window">'+winBtns+'</div></div></div>'+
    '<div class="trend-stats"><span>Latest ('+escapeHtml(last.date)+'): <strong>'+escapeHtml(last.value)+' '+escapeHtml(active.unit||"")+'</strong></span>'+
    '<span>'+trendWindowDays+'d change: <strong>'+(delta>0?"+":"")+escapeHtml(delta)+' '+escapeHtml(active.unit||"")+'</strong></span>'+
    '<span>Points: <strong>'+pts.length+'</strong></span></div>'+
    '<svg class="trend-svg" viewBox="0 0 '+W+' '+H+'" role="img" aria-label="'+escapeHtml(active.label||title)+' '+trendWindowDays+'-day trend">'+
      '<line x1="'+padL+'" y1="'+padT+'" x2="'+padL+'" y2="'+(padT+plotH)+'" stroke="#334155" stroke-width="1"/>'+
      '<line x1="'+padL+'" y1="'+(padT+plotH)+'" x2="'+(W-padR)+'" y2="'+(padT+plotH)+'" stroke="#334155" stroke-width="1"/>'+
      '<text x="4" y="'+(padT+8)+'" fill="#94a3b8" font-size="10">'+escapeHtml(Math.round(maxV*100)/100)+'</text>'+
      '<text x="4" y="'+(padT+plotH)+'" fill="#94a3b8" font-size="10">'+escapeHtml(Math.round(minV*100)/100)+'</text>'+
      '<text x="'+padL+'" y="'+(H-6)+'" fill="#94a3b8" font-size="10">'+escapeHtml(first.date)+'</text>'+
      '<text x="'+(W-padR)+'" y="'+(H-6)+'" fill="#94a3b8" font-size="10" text-anchor="end">'+escapeHtml(last.date)+'</text>'+
      '<polygon points="'+areaPts+'" fill="rgba(56,189,248,0.14)"/>'+
      '<polyline fill="none" stroke="#38bdf8" stroke-width="2" points="'+linePts+'"/>'+
      circles+
    '</svg></div>';
}
function backtestSectionHtml(episodes, title){
  const list=Array.isArray(episodes)?episodes:[];
  if(!list.length)return "";
  const cards=list.map(ep=>{
    const steps=(Array.isArray(ep.steps)?ep.steps:[]).map(st=>
      '<div class="bt-step bt-'+escapeHtml(st.status||"baseline")+'">'+
        '<span class="bt-offset">'+escapeHtml(st.offset||"T-?")+'</span>'+
        '<strong>'+escapeHtml(st.indicator||"Indicator")+'</strong>'+
        '<span class="bt-val">'+escapeHtml(st.value??"—")+(st.unit?' '+escapeHtml(st.unit):'')+'</span>'+
        '<small>'+escapeHtml(st.date||"")+'</small>'+
      '</div>'
    ).join("");
    return '<article class="bt-card"><header><div><strong>'+escapeHtml(ep.title||ep.id)+'</strong>'+
      '<small>'+escapeHtml(ep.event_date||"")+(ep.lead_hours_observed?' · Observed lead ~'+escapeHtml(ep.lead_hours_observed)+'h':'')+'</small></div>'+
      '<span class="pill context">Retrospective</span></header>'+
      '<p class="muted">'+escapeHtml(ep.outcome||"")+(ep.source_basis?' · '+escapeHtml(ep.source_basis):'')+'</p>'+
      '<div class="bt-steps">'+steps+'</div></article>';
  }).join("");
  return '<div class="analytics-card"><h4>'+escapeHtml(title)+' <span class="pill context">Retrospective</span></h4>'+
    '<div class="bt-grid">'+cards+'</div></div>';
}
function caseTrendsAndBacktestHtml(c){
  const caseSeries=(trendData&&trendData.hypothesis_series&&trendData.hypothesis_series[c.id])||[];
  const globalSeries=(trendData&&Array.isArray(trendData.global_series))?trendData.global_series:[];
  const combined=caseSeries.length?caseSeries:globalSeries;
  const eps=((backtestData&&Array.isArray(backtestData.episodes))?backtestData.episodes:[]).filter(ep=>!ep.case_id||ep.case_id===c.id);
  const btEps=eps.length?eps:(backtestData?.episodes||[]).slice(0,2);
  const btHtml=backtestSectionHtml(btEps,"Historical backtesting / indicator lead timeline");
  const active=(combined.find(s=>s.id===selectedCaseSeriesId)||combined[0]);
  const pts=active?filterPointsByWindow(active.points,trendWindowDays):[];
  const lastPt=pts.length?pts[pts.length-1]:null;
  const summaryTag=(lastPt?(escapeHtml(active.label||"Trend")+': '+escapeHtml(lastPt.value)+' '+escapeHtml(active.unit||"")+' · '):"")+
    escapeHtml(btEps.length)+' backtest episode(s)';
  return '<details class="cairn-drill" data-drill-id="trends"'+(trendsDrillOpen?' open':'')+' aria-label="Trend analysis and historical track record">'+
    '<summary class="cairn-drill-summary"><span><strong>Trends &amp; backtesting</strong></span><span class="muted">'+summaryTag+'</span></summary>'+
    '<section class="analytics-section">'+
    renderSvgTrendCard("30 / 60 / 90-day trend analysis",combined,selectedCaseSeriesId,"case")+
    btHtml+'</section></details>';
}
function globalAnalyticsWorkbenchHtml(){
  const globalSeries=(trendData&&Array.isArray(trendData.global_series))?trendData.global_series:[];
  const eps=(backtestData&&Array.isArray(backtestData.episodes))?backtestData.episodes:[];
  if(!globalSeries.length&&!eps.length)return "";
  return '<section class="analytics-section" aria-label="Market trends and historical backtesting">'+
    renderSvgTrendCard("30 / 60 / 90-day market & attention trends",globalSeries,selectedGlobalSeriesId,"global")+
    backtestSectionHtml(eps,"Historical backtesting / non-traditional indicator track record")+
    '</section>';
}
function bindAnalyticsActions(c){
  const track=document.getElementById("balanceTrackTrigger");
  const toggleBtn=document.getElementById("toggleAttributionBtn");
  const closeBtn=document.getElementById("closeAttributionBtn");
  const toggleDrawer=()=>{
    attributionExpanded=!attributionExpanded;
    const d=document.getElementById("attributionDrawer");
    if(d){d.hidden=!attributionExpanded;d.classList.toggle("is-open",attributionExpanded);}
    if(toggleBtn)toggleBtn.setAttribute("aria-expanded",String(attributionExpanded));
  };
  if(track){
    track.addEventListener("click",toggleDrawer);
    track.addEventListener("keydown",e=>{if(e.key==="Enter"||e.key===" "){e.preventDefault();toggleDrawer();}});
  }
  if(toggleBtn)toggleBtn.addEventListener("click",toggleDrawer);
  if(closeBtn)closeBtn.addEventListener("click",toggleDrawer);
}
if(!window.__cairnAnalyticsDelegated){
  window.__cairnAnalyticsDelegated=true;
  document.addEventListener("click",e=>{
    const winBtn=e.target&&e.target.closest&&e.target.closest("[data-trend-window]");
    if(winBtn){
      const d=Number(winBtn.getAttribute("data-trend-window"));
      if([30,60,90].includes(d)){
        trendWindowDays=d;
        const wbEl=document.getElementById("preNewsWorkbench");
        if(wbEl&&!wbEl.hidden&&preNewsData)renderPreNewsWorkbench(preNewsData);
        else if(selected){trendsDrillOpen=true;showCase(selected);}
      }
    }
  });
  document.addEventListener("change",e=>{
    const sel=e.target&&e.target.closest&&e.target.closest("[data-trend-select]");
    if(sel){
      const scope=sel.getAttribute("data-trend-select");
      if(scope==="global"){
        selectedGlobalSeriesId=sel.value;
        if(preNewsData)renderPreNewsWorkbench(preNewsData);
      }else{
        selectedCaseSeriesId=sel.value;
        if(selected){trendsDrillOpen=true;showCase(selected);}
      }
    }
  });
}

function gdeltSection(c){
  const g=c.gdelt_media_trend||{}, count=g.recent_coded_records;
  if(g.status!=="measured"){
    return '<section class="gdelt-media"><h3>GDELT actor-pair comparison</h3>'+
      '<p class="muted">Not measured: the complete daily event archive or case comparison is unavailable. Missing GDELT is not a zero reading.</p></section>';
  }
  const desc={higher_coded_share:"Higher media-coded share",
    lower_coded_share:"Lower media-coded share",
    equal_coded_share:"Equal media-coded share"}[g.trend]||"Trend unavailable";
  const days=Array.isArray(g.daily_counts)?g.daily_counts.slice(-7):[];
  const daily=days.map(d=>'<span class="gdelt-day"><small>'+escapeHtml(d.date||"")+'</small><strong>'+
    escapeHtml(d.coded_records??"—")+'</strong></span>').join("");
  const u=safeUrl(g.source_url);
  return '<section class="gdelt-media"><h3>GDELT exact actor-pair trend <span class="pill context">Descriptive media-coded data</span></h3>'+
    '<p class="muted">Source through '+escapeHtml(g.source_clock||"unknown")+' · seven complete recent UTC days vs preceding 28 days'+
    ' · actor codes '+escapeHtml((g.matched_actor_pairs||[]).map(x=>x.join("–")).join(", "))+'</p>'+
    '<div class="gdelt-stats"><div><small>Recent coded records (7 days)</small><strong>'+escapeHtml(count??"—")+'</strong></div>'+
    '<div><small>Prior coded records (28 days)</small><strong>'+escapeHtml(g.baseline_coded_records??"—")+'</strong></div>'+
    '<div><small>Recent share / baseline share</small><strong>'+
      escapeHtml((100*g.recent_share).toFixed(3))+'% / '+escapeHtml((100*g.baseline_share).toFixed(3))+'%</strong></div>'+
    '<div><small>Change in media-coded share</small><strong>'+
      escapeHtml(desc)+' ('+escapeHtml(g.media_share_change_percentage_points??"—")+' pp)</strong></div></div>'+
    '<p class="muted">Daily GDELT-coded records, last seven complete UTC days:</p>'+
    '<div class="gdelt-days">'+daily+'</div>'+
    '<p class="muted">This is a directional change in <strong>GDELT media coding</strong>, NOT an analyst-approved direction of the military hypothesis. Coverage, actor coding, duplication, news selection and non-independent reports limit inference. Coded records are not distinct observed events. '+
      (u?'<a href="'+escapeHtml(u)+'" target="_blank" rel="noopener noreferrer">GDELT event archive</a>.':'')+'</p></section>';
}


const interpretationLabels={
  competing_candidates_present:"Candidates associated with both explanations",
  escalation_signposts_nominated:"Escalation-related candidate signposts; alternatives unresolved",
  alternative_signposts_nominated:"Alternative-explanation candidate signposts; escalation not excluded",
  ambiguous_or_context_only:"Only ambiguous/contextual case-associated observations",
  no_matching_case_records_in_window:"No discriminating source-linked observations in this window"
};
function sourceInspection(report){
  const s=report||{};
  if(!s.status||s.status==="not_selected_for_bounded_fetch")
    return '<p class="source-inspection-source">Original document not selected for bounded content inspection; headline remains provisional.</p>';
  if(s.status!=="document_text_inspected")
    return '<p class="source-inspection-source">Original-document check: '+escapeHtml(s.status)+
      (s.reason?' · '+escapeHtml(s.reason):'')+'. No source-text inference is possible.</p>';
  const g=s.geographic_attribution||{},e=g.evidence_span||{};
  return '<div class="source-inspection-source"><strong>Original document opened — text inspected, event NOT independently verified.</strong>'+
    '<p>Title rule in source body: '+escapeHtml(s.text_rule_relation||"not determined")+'</p>'+
    '<p>Reported locality: '+escapeHtml(g.named_place||"Not established")+
      ' · '+escapeHtml(g.status||"unknown")+
      (g.reported_country_or_area?' · '+escapeHtml(g.reported_country_or_area):'')+'</p>'+
    (e.quote_excerpt?'<p>Source-text evidence excerpt: “'+escapeHtml(e.quote_excerpt)+'”</p>':'')+
    '<p class="muted">A text-mentioned place is not a verified event location. Neither source attribution nor independent occurrence is established.</p></div>';
}
function competingSection(c){
  const d=c.competing_screen||{};
  if(d.status!=="screened"){
    return '<section class="competing-screen"><h3>Competing-explanation screen</h3>'+
      '<p class="muted">Source archive is unavailable. No assessment was made; absence of data is not contradictory evidence.</p></section>';
  }
  const summary=d.summary||{},rules=Array.isArray(d.discriminators)?d.discriminators:[],
    coverage=Array.isArray(d.source_baseline_readiness)?d.source_baseline_readiness:[],
    sourceStatus=d.original_source_inspection||{},gdelt=d.gdelt_context||{};
  const ruleCard=r=>{
    const links=(Array.isArray(r.sources)?r.sources:[]).map(x=>{
      const url=safeUrl(x.source_url);
      return '<li><span class="auto-meta">'+escapeHtml(x.screening_bucket||"unclassified")+
        ' · '+escapeHtml(x.event_verification||"not verified")+
        ' · '+escapeHtml(x.case_association||"unverified case association")+'</span>'+
        (url?'<a href="'+escapeHtml(url)+'" target="_blank" rel="noopener noreferrer">'+
          escapeHtml(x.title||"Source document")+'</a>':escapeHtml(x.title||"Source document"))+
        '<small>'+escapeHtml(x.source_mode||"unknown source")+
        ' · First ingested '+escapeHtml(x.first_observed_at||"time unavailable")+'</small>'+
        '<p class="muted">'+escapeHtml(x.reason||"Needs review")+'</p>'+
        sourceInspection(x.original_document_review)+'</li>';
    }).join("");
    return '<details class="discriminator-rule"><summary><strong>'+escapeHtml(r.label||r.id)+'</strong>'+
      '<span class="pill context">'+escapeHtml(r.candidate_count||0)+' nominated · '+
      escapeHtml(r.ambiguous_count||0)+' ambiguous</span></summary>'+
      '<div class="discriminator-content"><p>'+escapeHtml(r.discriminator||"Evidence discriminator not specified")+'</p>'+
      '<p class="muted">'+escapeHtml(r.status||"unassessed")+
      ' · No match does not mean the observation was absent in the theater.</p>'+
      (links?'<ol class="auto-candidates">'+links+'</ol>':
        '<p class="muted">No matching, source-linked observation in the retained window.</p>')+
      '</div></details>';
  };
  const escalation=rules.filter(r=>r.role==="escalation_candidate").map(ruleCard).join("");
  const alternatives=rules.filter(r=>r.role==="alternative_candidate").map(ruleCard).join("");
  const contextual=rules.filter(r=>r.role==="context_candidate").map(ruleCard).join("");
  const coverageRows=coverage.map(v=>'<tr><td>'+escapeHtml(v.mode||"unknown")+
    '</td><td>'+escapeHtml(v.current_source_status||"unknown")+
    '</td><td>'+escapeHtml(v.comparable_days??"not recorded")+
    '</td><td>'+escapeHtml(v.status==="provider_descriptive_baseline_available"?
      "Provider-level comparison only":"Insufficient for baseline")+'</td></tr>').join("");
  return '<section class="competing-screen" aria-label="Machine hypothesis discriminator workbench">'+
    '<h3>Hypothesis-specific discriminator workbench <span class="pill context">Provisional screening</span></h3>'+
    '<p class="muted">Evaluated '+escapeHtml(d.evaluated_at||"unknown")+
      ' · '+escapeHtml(c.discriminator_window_days||7)+'-day source observation window</p>'+
    '<div class="competing-summary"><div><small>Escalation signpost nominations</small><strong>'+
      escapeHtml(summary.escalation_signpost_nominations||0)+'</strong></div>'+
      '<div><small>Alternative-explanation nominations</small><strong>'+
      escapeHtml(summary.alternative_signpost_nominations||0)+'</strong></div>'+
      '<div><small>Ambiguous / unverified nominations</small><strong>'+
      escapeHtml(summary.ambiguous_signpost_nominations||0)+'</strong></div></div>'+
    '<p><strong>Preliminary pattern:</strong> '+
      escapeHtml(interpretationLabels[summary.competing_pattern]||
        "Unclassified source candidates")+'</p>'+
    '<p class="source-inspection-summary"><strong>Original source-text inspection prototype:</strong> '+
      escapeHtml(sourceStatus.status==="bounded_receipts_available"?
        ((sourceStatus.archived_original_documents||[]).length+" original document checks (14-day lookback) · "+
         (sourceStatus.archived_original_documents||[]).filter(r=>r.status==="document_text_inspected").length+
         " original narratives retrieved"):
        "Not collected in this publication")+
      '. Opening a document does not independently establish an incident.</p>'+
    (Array.isArray(sourceStatus.archived_original_documents)&&sourceStatus.archived_original_documents.length?
      '<details class="source-inspection-history"><summary>View original article checks and geographic-text attribution</summary>'+
      '<ol class="auto-candidates">'+sourceStatus.archived_original_documents.map(r=>{
        const url=safeUrl(r.source_url);
        const title=escapeHtml(r.title||"Source document");
        return '<li><span class="auto-meta">'+escapeHtml(r.status||"not inspected")+
          (r.source_text_location?' · Reported place: '+escapeHtml(r.source_text_location):' · Site not established')+
          '</span>'+(url?'<a href="'+escapeHtml(url)+'" target="_blank" rel="noopener noreferrer">'+title+'</a>':title)+
          '<small>First collected: '+escapeHtml(r.first_observed_at||"unknown")+
          ' · '+escapeHtml(r.geography_status||r.reason||"no verified source geography")+'</small></li>';
      }).join("")+'</ol></details>':'')+
    '<p class="muted">Case-linked source documents: '+
      escapeHtml(summary.source_documents_case_associated||0)+
      '. Documents and nominations can overlap. Source independence and incident occurrence have not been established.</p>'+
    '<p class="muted"><strong>Competing explanation:</strong> '+
      escapeHtml(d.alternative_explanation||"No documented alternative")+'</p>'+
    '<div class="discriminator-columns"><div><h4>What might distinguish escalation</h4>'+
      escalation+'</div><div><h4>What might favor alternative explanations</h4>'+
      alternatives+'</div></div>'+
    (contextual?'<div class="discriminator-context"><h4>Context and confounding mechanisms (not directional evidence)</h4>'+
      contextual+'</div>':'')+
    '<details class="coverage-details"><summary>Source-health and baseline readiness ('+
      escapeHtml(coverage.length)+ ' source types)</summary>'+
      '<p class="muted">These are provider-wide collection baselines, NOT calibrated event frequencies in this theater. A stale or incomplete baseline is unknown, not negative evidence.</p>'+
      '<table><thead><tr><th>Source</th><th>Health</th><th>Comparable days</th><th>Baseline</th></tr></thead>'+
      '<tbody>'+coverageRows+'</tbody></table></details>'+
    '<p class="muted">GDELT context: '+escapeHtml(gdelt.status||"unavailable")+
      (gdelt.status==="measured"?' · '+escapeHtml(gdelt.media_coded_share_trend||"no trend"):'' )+
      '. It measures reporting share, not preference for the military-escalation hypothesis.</p>'+
    '<p class="muted"><strong>Interpretation boundary:</strong> No automated claim is a validated event, independent corroboration, attack probability, approved directional review, or operational warning. Read the linked primary source and test the stated alternative before changing a judgment.</p>'+
    '</section>';
}
function evidenceHistory(c){
  const a=c.automated_screen||{}, sources=Array.isArray(a.historical_sources)?a.historical_sources:[];
  const n=a.historical_case_roots||0;
  const rendered=sources.map(r=>{
    const u=safeUrl(r.source_url), name=escapeHtml(r.title||"Source record");
    return '<li><span class="auto-meta">'+escapeHtml(machineLabels[r.preliminary_direction]||"Requires verification")+
      ' · '+escapeHtml(r.provenance||"Unknown provenance")+'</span>'+
      (u?'<a href="'+escapeHtml(u)+'" target="_blank" rel="noopener noreferrer">'+name+'</a>':name)+
      '<small>'+escapeHtml(r.source_mode||"Unclassified source")+' · first collected '+
      escapeHtml(r.first_observed_at||"unknown")+'</small>'+
      '<p>'+escapeHtml(r.rationale||"No source-level validation")+'</p></li>';
  }).join("");
  return '<section class="auto-review"><h3>Rolling case-linked evidence history <span class="pill context">Seven-day source archive</span></h3>'+
    '<p class="muted">'+escapeHtml(n)+' distinct case-associated information roots in the latest archived seven days'+
    ' · '+escapeHtml(a.history_window_hours||168)+'-hour window. Association does not establish a real event or independent corroboration.</p>'+
    (sources.length?'<ol class="auto-candidates">'+rendered+'</ol>':
      '<p class="muted">No source-linked observations matched this hypothesis in the retained archive. This does not mean no relevant real-world observations exist.</p>')+
    (a.historical_sources_truncated?'<p class="muted">More case-linked records exist than shown; this list is capped.</p>':'')+
    '<p class="muted">Public analyst-intake records are distinguishable from collector-verified observations and are not assigned supporting direction without reading the original source.</p></section>';
}
function autoSection(c){
  const a=c.automated_screen||{};
  if(a.status!=="screened")
    return '<section class="auto-review"><h3>Automated incoming-evidence screen</h3>'+
      '<p class="muted">Current source snapshot unavailable. No machine review was completed; absence of a result is not negative evidence.</p></section>';
  const candidates=Array.isArray(a.candidates)?a.candidates:[];
  const links=candidates.map(f=>{
    const u=safeUrl(f.source_url);
    const name=escapeHtml(f.title||"Source observation");
    return '<li><span class="auto-meta">'+escapeHtml(machineLabels[f.preliminary_direction]||"Preliminary context")+
      ' · '+escapeHtml(f.match_basis||"unspecified association")+'</span>'+
      (u?'<a href="'+escapeHtml(u)+'" target="_blank" rel="noopener noreferrer">'+name+'</a>':name)+
      '<small>'+escapeHtml(f.provider||"Provider unknown")+' · First ingested '+
      escapeHtml(f.first_observed_at||"unknown")+' · '+escapeHtml(f.source_health||"health unknown")+'</small>'+
      '<p>'+escapeHtml(f.rationale||"No machine-readable discriminator")+'</p></li>';
  }).join("");
  return '<section class="auto-review"><h3>Automated incoming-evidence screen <span class="pill context">Machine preliminary · not analyst approved</span></h3>'+
    '<p class="muted">Screened '+escapeHtml(a.screened_at||"unknown")+
    ' · new-first-ingested lookback: '+escapeHtml(c.automated_window_hours||9)+' hours'+
    ' · source snapshot: '+escapeHtml(c.automated_source_snapshot_at||"not recorded")+'</p>'+
    '<p>'+escapeHtml(a.new_matching_records||0)+' new eligible source roots associated with this hypothesis'+
    ' · '+escapeHtml(a.possible_support||0)+' possible supporting'+
    ' · '+escapeHtml(a.possible_counter||0)+' possible counter'+
    ' · '+escapeHtml(a.unavailable_source_matches||0)+' matches with unavailable source health.</p>'+
    (candidates.length?'<ol class="auto-candidates">'+links+'</ol>':
      '<p class="muted">No new eligible matching records in this window. This is NOT evidence against the hypothesis or evidence of adequate global coverage.</p>')+
    (a.candidates_truncated?'<p class="muted">Additional candidates omitted from this bounded display.</p>':'')+
    '<p class="muted">Text signposts are investigative leads, not validated events, independent corroboration, probabilities or approved warnings. The analyst-reviewed evidence balance remains separate.</p></section>';
}
function pill(value,cls) {
  return '<span class="pill '+escapeHtml(cls||"")+'">'+escapeHtml(value)+'</span>';
}
function listCases() {
  const cases=allCases();
  const query=$("caseSearch").value.trim().toLowerCase(),filter=$("caseFilter").value;
  const sortOrder=$("caseSort")?$("caseSort").value:"criticality";
  const aor=window.CAIRN_PROFILE?.getActiveAor?.()||null;
  const shown=cases.filter(c=>(filter==="all" ||
      (filter==="custom"&&(c.origin==="user_custom"||getCaseUserHypotheses(c.id).length>0)) ||
      (filter==="dynamic"&&c.origin==="dynamic_emergent") ||
      (filter==="reviewed"&&c.balance.direction!=="not_assessed") ||
      (filter==="unassessed"&&c.balance.direction==="not_assessed") ||
      (filter==="machine"&&(c.automated_screen?.new_matching_records||0)>0) ||
      (filter==="discriminators"&&(
        (c.competing_screen?.summary?.escalation_signpost_nominations||0)+
        (c.competing_screen?.summary?.alternative_signpost_nominations||0)+
        (c.competing_screen?.summary?.ambiguous_signpost_nominations||0)>0))) &&
    (!aor||typeof window.CAIRN_PROFILE?.matchesAor!=="function"||window.CAIRN_PROFILE.matchesAor(aor,{
      text:[c.title,c.hypothesis,c.event_bluf||"",...(c.families||[]).map(f=>[f.title,f.source_mechanism].join(" "))].join(" "),
      severity:c.standing_state||"watch"
    })) &&
    (!query||([c.title,c.hypothesis,c.standing_state,c.origin||"",...c.families.map(f=>f.title)]
      .join(" ").toLowerCase().includes(query))));
  if(sortOrder==="newest"||sortOrder==="oldest"){
    shown.sort((a,b)=>{
      const ta=caseLatestTimestamp(a),tb=caseLatestTimestamp(b);
      if(ta===null&&tb===null)return 0;
      if(ta===null)return 1;if(tb===null)return -1;
      return sortOrder==="newest"?tb-ta:ta-tb;
    });
  }else if(sortOrder==="criticality"){
    shown.sort((a,b)=>caseCriticalityScore(b)-caseCriticalityScore(a));
  }
  $("caseCount").textContent=shown.length+" of "+cases.length+" hypotheses"+(aor?" · AOR: "+aor.name:"");
  const host=$("caseList");host.replaceChildren();
  if(aor){
    const ban=document.createElement("div");ban.className="cairn-active-aor-banner";
    ban.innerHTML='<span>AOR: <strong>'+escapeHtml(aor.name)+'</strong></span><button type="button" id="clearHypAorBtn">Show Global</button>';
    host.appendChild(ban);
    ban.querySelector("#clearHypAorBtn")?.addEventListener("click",()=>{void window.CAIRN_PROFILE?.setActiveAor?.(null);});
  }
  for(const c of shown) {
    const b=document.createElement("button");b.type="button";
    b.className="case-tile"+(selected===c.id?" active":"");
    b.setAttribute("aria-pressed",selected===c.id?"true":"false");
    b.dataset.caseId=c.id;
    const header=document.createElement("strong");header.textContent=c.title||c.id;
    const meta=document.createElement("small");
    const pb=c.provisional_balance;
    const pbVal=(pb&&typeof pb.scale_10==="number")?pb.scale_10:(pb&&typeof pb.score==="number"?pb.score*10:null);
    const originPrefix=c.origin==="user_custom"?"Saved · ":(c.origin==="dynamic_emergent"?"Live · ":"");
    const shortSt=c.balance?.direction!=="not_assessed"?caseLabel(c):(c.standing_state&&c.standing_state!=="Unreviewed"?c.standing_state:"");
    meta.textContent=[originPrefix+(pbVal!==null?((pbVal>=0?"+":"")+pbVal.toFixed(1)+"/10"):""),shortSt,(c.family_count||0)+' groups'].filter(Boolean).join(' · ');
    b.append(header,meta);b.addEventListener("click",()=>{rememberCase(c.id);showCase(c.id);});
    const analystIssues=(c.analyst_hypotheses||[]).filter(x=>analystLimit(x).length);
    if(analystIssues.length){
      const wrap=document.createElement("div");wrap.className="case-tile-row";
      wrap.appendChild(b);
      const hint=document.createElement("span");hint.innerHTML=analystCaution(analystIssues[0]);
      wrap.appendChild(hint);host.appendChild(wrap);
    }else host.appendChild(b);
  }
  if(!shown.length){const p=document.createElement("p");p.className="muted";p.textContent="No matching hypotheses.";host.appendChild(p);}
}
function rateBarHtml(caseId, itemKey, currentWeight){
  const opts=[
    [-2,"Strong −2","ctr"],
    [-1,"Weak −1","ctr"],
    [0,"Neutral 0","neu"],
    [1,"Weak +1","sup"],
    [2,"Strong +2","sup"]
  ];
  return '<div class="analyst-rate-bar" role="group" aria-label="Rate how strongly this evidence supports or contradicts the hypothesis">'+
    '<span>Your weight:</span>'+
    opts.map(([v,lbl,cls])=>'<button type="button" class="rate-btn '+(currentWeight===v?'active '+cls:'')+'" data-rate-case="'+escapeHtml(caseId)+'" data-rate-key="'+escapeHtml(itemKey)+'" data-rate-val="'+v+'">'+lbl+'</button>').join("")+
    '<button type="button" class="rate-btn" data-rate-case="'+escapeHtml(caseId)+'" data-rate-key="'+escapeHtml(itemKey)+'" data-rate-val="">Clear</button></div>';
}
function familyCard(f, caseId, cw, c){
  const health=f.health||{}, review=f.review||{},sources=Array.isArray(f.sources)?f.sources:[];
  const direction=f.direction||"not_assessed";
  const providers=sources.map(s=>s.provider).filter(Boolean);
  const ew=effectiveWeightFor(f,c,cw);
  const auto=autoAssessmentFor(f,c);
  const wVal=ew.weight;
  const statusText=ew.isCleared?"Cleared":ew.isManual?("Analyst: "+(wVal>0?"+":"")+wVal):(wVal!==null?"Auto: "+(wVal>0?"+":"")+wVal:"Auto: Context");
  const statusCls=ew.isCleared?"context":(wVal>0?"supports":wVal<0?"contradicts":"context");
  const reasons=review.rationale?'<p class="review-reason"><strong>Rationale:</strong> '+escapeHtml(review.rationale)+'</p>':
    (auto.rationale?'<p class="review-reason"><strong>Initial analysis:</strong> '+escapeHtml(auto.rationale)+'</p>':'');
  const tier2Links=sources.slice(0,4).map(s=>{
    const u=safeUrl(s.source_url);
    return u?'<a href="'+escapeHtml(u)+'" target="_blank" rel="noopener noreferrer">'+escapeHtml(s.title||"Original source")+'</a>':
      '<span>'+escapeHtml(s.title||"Unlinked source")+'</span>';
  }).join("");
  const healthLabel=s=>s==="current"?"Live":s==="current_partial"?"Partial coverage":s==="historical_reference_not_live"?"Historical reference":s==="stale"?"Outdated":s==="unavailable"?"Unavailable":String(s||"Unknown").replace(/_/g," ");
  const assessLabel=a=>a==="provisional_dynamic_signal"?"Live signal":a==="unverified"?"Pending review":String(a||"Pending review").replace(/_/g," ");
  const links=sources.map(s=>{
    const u=safeUrl(s.source_url);
    return '<li>'+ (u?'<a href="'+escapeHtml(u)+'" target="_blank" rel="noopener noreferrer">'+
      escapeHtml(s.title||"Original source")+'</a>':escapeHtml(s.title||"Unlinked source"))+
      '<span class="source-meta">'+escapeHtml(plainFeedLabel(s.provider||"Source"))+
      ' · '+escapeHtml(s.observed_at||"Date not recorded")+
      ' · '+escapeHtml(assessLabel(s.assessment))+'</span></li>';
  }).join("");
  return '<div class="evidence-item-tier2" data-ev-key="'+escapeHtml(f.evidence_key)+'">'+
    '<div class="evidence-item-head"><strong>'+escapeHtml(f.title||f.evidence_key)+'</strong>'+
    '<div class="evidence-item-pills">'+pill(labels[direction]||"Not reviewed","direction "+direction)+
    pill(statusText,statusCls)+
    pill(healthLabel(health.status),"health "+(health.status||"unknown"))+'</div></div>'+
    '<div class="evidence-item-sub">'+escapeHtml(plainFeedLabel(f.source_mechanism||"Observation"))+
    ' · '+escapeHtml(providers.map(plainFeedLabel).filter((x,i,a)=>a.indexOf(x)===i).join(", ")||"Source link")+'</div>'+
    (tier2Links?'<div class="evidence-item-links">'+tier2Links+'</div>':'')+
    (caseId?rateBarHtml(caseId,f.evidence_key,wVal):"")+
    '<details class="evidence-card"><summary>Metadata &amp; source checks ('+sources.length+')</summary>'+
    '<div class="evidence-body">'+reasons+
    '<dl><dt>Health status</dt><dd>'+escapeHtml(health.status||"unknown")+
    '</dd><dt>Oldest recorded source check</dt><dd>'+escapeHtml(health.checked_at||"No valid live check")+
    '</dd><dt>Latest recorded source check</dt><dd>'+escapeHtml(health.latest_checked_at||"No valid live check")+
    '</dd><dt>Missing / future-dated checks</dt><dd>'+escapeHtml(health.missing_check_count ?? "unknown")+
    ' / '+escapeHtml(health.future_check_count ?? "unknown")+
    (health.source_list_truncated?' · Source list incomplete':'')+
    '</dd><dt>Collection scope</dt><dd>'+escapeHtml(health.coverage||"Unknown")+
    '</dd><dt>Information roots</dt><dd>'+escapeHtml(f.source_root_count ?? "unknown")+
    ' (independence not assumed)</dd><dt>Links to hypotheses</dt><dd>'+
    escapeHtml((f.linked_hypotheses||[]).join(", "))+'</dd></dl>'+
    (review?'<p class="review-meta">Ordinal strength '+escapeHtml(review.strength)+
      '/3 · dependency group '+escapeHtml(review.dependency_group)+
      ' · reviewed '+escapeHtml(review.reviewed_at)+'</p>':'')+
    '<h4>Source records ('+sources.length+')</h4><ul class="source-links">'+links+'</ul></div></details></div>';
}

function achGroup(f){
  const text=[f.source_mechanism,f.title,...(f.sources||[]).map(s=>s.collection_mode||"")].join(" ").toLowerCase();
  if(/airspace|notam|flight restriction|tfr/.test(text))return "Airspace restrictions";
  if(/aircraft|aviation|flight|ads.b/.test(text))return "Aviation activity";
  if(/maritime|vessel|port|shipping|navwarn|navtex/.test(text))return "Maritime activity";
  if(/cyber|internet|network|dns|bgp|outage|telecom/.test(text))return "Infrastructure & networks";
  if(/market|commercial|finance|supply|trade|procure/.test(text))return "Commercial behavior";
  if(/government|diplom|official|statement|policy/.test(text))return "Government actions";
  return "Other observations";
}
function analystLimit(entry){
  const state=entry?.initial_backfill||{};
  const reason=(Array.isArray(state.limitations)?state.limitations:[]).filter(Boolean);
  if(state.status!=="initial_review_complete" && !reason.length){
    reason.push("Initial evidence evaluation is incomplete or pending");
  }
  return reason.slice(0,4);
}
function analystCaution(entry){
  const reasons=analystLimit(entry);
  if(!reasons.length)return "";
  const message=reasons.join(". ");
  return '<details class="analyst-caution"><summary aria-label="Analyst hypothesis evidence limitation: '+
    escapeHtml(message)+'" title="'+escapeHtml(message)+'"><span aria-hidden="true">⚠</span></summary>'+
    '<div class="caution-popover" role="note"><strong>Evidence review limitation</strong>'+
    '<p>'+escapeHtml(message)+'</p></div></details>';
}
function achTable(c){
  const groups=new Map();
  const cw=getCaseWeights(c.id);
  for(const f of c.families||[]){const name=achGroup(f);if(!groups.has(name))groups.set(name,[]);groups.get(name).push(f);}
  const sortList=list=>{
    const arr=list.slice();
    if(evidenceSortOrder==="newest"||evidenceSortOrder==="oldest"){
      arr.sort((a,b)=>{
        const ta=familyTimestamp(a),tb=familyTimestamp(b);
        if(ta===null&&tb===null)return 0;
        if(ta===null)return 1;if(tb===null)return -1;
        return evidenceSortOrder==="newest"?tb-ta:ta-tb;
      });
    }else{
      arr.sort((a,b)=>{
        const wa=Math.abs(effectiveWeightFor(a,c,cw).weight??0);
        const wb=Math.abs(effectiveWeightFor(b,c,cw).weight??0);
        return wb-wa||(b.sources||[]).length-(a.sources||[]).length;
      });
    }
    return arr;
  };
  const userHyps=(c.origin!=="user_custom"?getCaseUserHypotheses(c.id).filter(h=>h.scope_type!=="standalone"):[]);
  const baseHypotheses=[c.hypothesis||"Primary hypothesis",...(c.alternatives||[]).slice(0,3)];
  const hypotheses=[...baseHypotheses,...userHyps.map(uh=>uh.statement)];
  const analystByIndex=new Map((c.analyst_hypotheses||[]).map(x=>[x.index,x]));
  const head=hypotheses.map((h,i)=>{
    const entry=analystByIndex.get(i);
    const userHyp=i>=baseHypotheses.length?userHyps[i-baseHypotheses.length]:null;
    return '<th scope="col"><strong>H'+(i+1)+'</strong>'+
      (entry?'<small class="analyst-origin">Analyst</small>'+analystCaution(entry):'')+
      (userHyp?'<small class="user-hyp-origin">Your hypothesis</small>':'')+
      '<span title="'+escapeHtml(h)+'">'+escapeHtml(h)+'</span></th>';
  }).join("");
  const body=[...groups].map(([name,rawFamilies],i)=>{
    const families=sortList(rawFamilies);
    const reviewed=families.filter(f=>f.review);
    let support=0,oppose=0,hasAny=false;
    for(const f of families){
      if(f.review){
        hasAny=true;
        if(f.direction==="supports")support++;
        else if(f.direction==="contradicts")oppose++;
      }else{
        const ew=effectiveWeightFor(f,c,cw);
        if(ew.weight!==null){
          hasAny=true;
          if(ew.weight>0)support++;
          else if(ew.weight<0)oppose++;
        }
      }
    }
    const isSigned=reviewed.length>0;
    const label=!hasAny?"Not assessed":support&&oppose?"Mixed (auto/working)":support?"Consistent (supports H1)":oppose?"Inconsistent (favors alternative)":"Contextual / neutral";
    const mark=!hasAny?"?":support&&oppose?"±":support?"+":oppose?"−":"—";
    const h1Cls=(support&&oppose)?"has-mixed":support?"has-support":oppose?"has-counter":"";
    return '<tr><th scope="row"><button class="ach-family" type="button" data-ach-group="'+i+'" aria-expanded="false">'+escapeHtml(name)+' <span>'+families.length+' families · '+families.reduce((n,f)=>n+(f.sources||[]).length,0)+' records</span></button></th>'+
      '<td><button type="button" class="ach-cell '+(!isSigned?"ach-provisional ":"")+h1Cls+'" data-ach-group="'+i+'" title="'+escapeHtml(label)+'">'+mark+'<span class="sr-only">'+escapeHtml(label)+'</span></button></td>'+
      hypotheses.slice(1).map((h,j)=>{
        const colIdx=j+1;
        if(colIdx>=baseHypotheses.length){
          const userHyp=userHyps[colIdx-baseHypotheses.length];
          const evals=userHyp?.ach_evaluations||{};
          let uSup=0,uCtr=0;const reasons=[];
          for(const f of families){
            const ev=evals[f.evidence_key];
            if(!ev)continue;
            if(ev.weight>0)uSup++;else if(ev.weight<0)uCtr++;
            if(ev.rationale&&reasons.length<2)reasons.push(ev.rationale);
          }
          const uMark=(uSup&&uCtr)?"±":uSup?"+":uCtr?"−":"—";
          const uCls=(uSup&&uCtr)?"has-mixed":uSup?"has-support":uCtr?"has-counter":"";
          const uLabel=(uSup||uCtr)?("Auto-comparison match (+"+uSup+"/−"+uCtr+"): "+(reasons.join(" ")||"Matched against group")):"Not diagnostic for your hypothesis";
          return '<td><button type="button" class="ach-cell ach-provisional '+uCls+'" data-ach-group="'+i+'" title="'+escapeHtml(uLabel)+'">'+uMark+'</button></td>';
        }
        const rv=families.map(f=>f.ach_reviews?.[String(colIdx)]).filter(Boolean);
        const sup=rv.filter(x=>x.direction==="supports").length;
        const ctr=rv.filter(x=>x.direction==="contradicts").length;
        const analyst=analystByIndex.get(colIdx);
        const initial=(analyst?.initial_backfill?.evaluations||[]);
        const live=(c.semantic_review?.evaluations||[]);
        const provisional=!rv.length ? [...live,...initial].filter(x=>
          (live.includes(x)?x.hypothesis_index===colIdx:x.hypothesis_index===0) &&
          families.some(f=>f.evidence_key===x.evidence_key)):[];
        let pos=provisional.filter(x=>x.direction==="possibly_consistent").length;
        let neg=provisional.filter(x=>x.direction==="possibly_inconsistent").length;
        if(!rv.length&&pos===0&&neg===0&&j===0){
          // Primary competing alternative reflects inverse of working H1 evidence unless reviewed otherwise
          pos=oppose;neg=support;
        }
        const machine=!rv.length && (pos||neg);
        const altMark=rv.length?(sup&&ctr?"±":sup?"+":ctr?"−":"—"):
          machine?(pos&&neg?"±":pos?"+":neg?"−":"—"):hasAny?"—":"?";
        const altCls=rv.length?((sup&&ctr)?"has-mixed":sup?"has-support":ctr?"has-counter":""):
          ((pos&&neg)?"has-mixed":pos?"has-support":neg?"has-counter":"");
        const altLabel=rv.length?"Reviewed judgments: "+rv.length:
          machine?"Automatic competing estimate; click row to adjust":
          "Contextual / unreviewed";
        return '<td><button type="button" class="ach-cell '+(machine?"ach-provisional ":"")+altCls+'" data-ach-group="'+i+'" title="'+escapeHtml(altLabel)+'">'+
          altMark+'</button></td>';
      }).join("")+'</tr>'+
      '<tr class="ach-drill" data-ach-details="'+i+'" hidden><td colspan="'+hypotheses.length+'"><div class="ach-source-list"><h4>'+escapeHtml(name)+'</h4>'+
      families.map(f=>familyCard(f,c.id,cw,c)).join("")+'</div></td></tr>';
  }).join("");
  const pb=c.provisional_balance;
  const provRow=(()=>{
    if(!pb||((pb.support_count||0)+(pb.contradict_count||0)+(pb.ambiguous_count||0)===0))return "";
    const sup=pb.support_count||0,ctr=pb.contradict_count||0;
    const h1Mark=(sup&&ctr)?"≈±":sup?"≈+":ctr?"≈−":"?";
    const h1Cls=(sup&&!ctr)?"has-support":(ctr&&!sup)?"has-counter":"";
    const h2Mark=(sup&&ctr)?"≈±":ctr?"≈+":sup?"≈−":"?";
    const h2Cls=(ctr&&!sup)?"has-support":(sup&&!ctr)?"has-counter":"";
    const itemList=(title,items)=>items.length?'<h5>'+escapeHtml(title)+'</h5><ul class="source-links">'+
      items.map(it=>{
        const u=safeUrl(it.source_url);
        return '<li><span class="provisional-origin">'+escapeHtml(it.origin||"Source")+'</span> '+
          (u?'<a href="'+escapeHtml(u)+'" target="_blank" rel="noopener noreferrer">'+escapeHtml(it.title||"Source")+'</a>':escapeHtml(it.title||"Source"))+
          '<span class="source-meta">'+escapeHtml(it.reason||"")+'</span></li>';
      }).join("")+'</ul>':"";
    return '<tr><th scope="row"><button class="ach-family" type="button" data-ach-group="provisional" aria-expanded="false">Collected signals <span>+'+
      escapeHtml(sup)+' supporting · −'+escapeHtml(ctr)+' contradicting · '+escapeHtml(pb.ambiguous_count||0)+' ambiguous</span></button></th>'+
      '<td><button type="button" class="ach-cell ach-provisional '+h1Cls+'" data-ach-group="provisional" title="Provisional H1 balance: +'+escapeHtml(sup)+' / −'+escapeHtml(ctr)+'">'+h1Mark+'</button></td>'+
      hypotheses.slice(1).map((h,j)=>'<td><button type="button" class="ach-cell ach-provisional '+(j===0?h2Cls:"")+'" data-ach-group="provisional" title="Provisional competing explanation screen">'+(j===0?h2Mark:"?")+'</button></td>').join("")+'</tr>'+
      '<tr class="ach-drill" data-ach-details="provisional" hidden><td colspan="'+hypotheses.length+'"><div class="ach-source-list"><h4>Collected source signals — provisional H1 vs alternative breakdown</h4>'+
      itemList("Supporting H1 ("+sup+")",pb.supporting_items||[])+
      itemList("Contradicting H1 / Supporting alternative ("+ctr+")",pb.contradicting_items||[])+
      itemList("Ambiguous / context ("+(pb.ambiguous_count||0)+")",pb.ambiguous_items||[])+
      '</div></td></tr>';
  })();
  return '<section class="ach-panel" id="achMatrixPanel"><div class="ach-head"><h3>Analysis of competing hypotheses</h3><div class="ach-head-actions"><select id="evidenceSort" class="evidence-sort-select" aria-label="Sort evidence items"><option value="criticality"'+(evidenceSortOrder==="criticality"?' selected':'')+'>Sort: Priority</option><option value="newest"'+(evidenceSortOrder==="newest"?' selected':'')+'>Sort: Newest</option><option value="oldest"'+(evidenceSortOrder==="oldest"?' selected':'')+'>Sort: Oldest</option></select><button type="button" class="btn-ghost-small" id="toggleAllAchBtn">Expand all evidence ('+escapeHtml((c.families||[]).length)+')</button></div></div>'+
    '<div class="ach-scroll"><table class="ach-table"><thead><tr><th scope="col">Evidence families</th>'+head+'</tr></thead><tbody>'+body+provRow+'</tbody></table></div>'+
    '<details class="meta-drill"><summary>Legend &amp; help</summary><p class="ach-legend">+ supports · − opposes · ± mixed · dashed = automatic estimate (click any row to adjust −2 to +2).</p></details>'+
    '<button type="button" class="new-hypothesis" id="addHypothesis">+ Propose a competing explanation</button></section>';
}
function semanticSection(c){
  const d=c.semantic_review||{};
  if(d.status!=="provisional_complete"){
    return '<details class="semantic-status"><summary>AI semantic assessment · '+escapeHtml(
      d.status==="phi_pending"?"Awaiting post-deployment Phi":
      d.status==="phi_stale"?"Phi result stale or does not match this evidence":
      d.status==="not_configured"?"Not configured":
      d.status==="not_selected_in_bounded_run"?"Awaiting scheduled batch":
      d.status==="model_or_validation_failed"?"Review unavailable":"No assessment")+
      '</summary><p class="muted">No validated model-generated ACH judgments are published for this case. The existing source and analyst reviews remain available.</p></details>';
  }
  const rows=Array.isArray(d.interpretations)?d.interpretations:[];
  const evaluations=Array.isArray(d.evaluations)?d.evaluations:[];
  const refs=new Map((d.source_references||[]).map(x=>[x.evidence_key,x]));
  const readable={possibly_consistent:"Possibly consistent",possibly_inconsistent:"Possibly inconsistent",
    non_diagnostic:"Not diagnostic",unresolved:"Unresolved"};
  const html=rows.map((x,i)=>{
    const verdicts=evaluations.filter(y=>y.hypothesis_index===i);
    return '<details class="semantic-hypothesis"><summary><strong>H'+(i+1)+'</strong> '+escapeHtml(x.meaning)+
      ' <span class="pill context">'+verdicts.length+' provisional evaluations</span></summary>'+
      '<p><strong>Discriminator:</strong> '+escapeHtml(x.discriminator)+'</p>'+
      '<ul class="semantic-verdicts">'+verdicts.map(v=>{
        const f=refs.get(v.evidence_key)||{};
        const links=(f.sources||[]).map(source=>{
          const url=safeUrl(source.url);
          return url?'<a href="'+escapeHtml(url)+'" target="_blank" rel="noopener noreferrer">'+
            escapeHtml(source.title||"Original source")+'</a>':'';
        }).filter(Boolean).join(" · ");
        return '<li><strong>'+escapeHtml(f.family_title||v.evidence_key)+'</strong> · '+
          escapeHtml(readable[v.direction]||"Unresolved")+
          '<p>'+escapeHtml(v.rationale)+'</p><div class="semantic-source-links">'+links+'</div></li>';
      }).join("")+'</ul></details>';
  }).join("");
  const localPhi=d.model_family==="phi-4-mini-instruct-q4km-local";
  const isGemini=/^gemini-/i.test(String(d.model_family||""));
  const hasNotes=localPhi||isGemini;
  const heading=isGemini?"Gemini Flash · hypothesis interpretation":localPhi?"Local Phi · hypothesis interpretation":"AI-assisted hypothesis comparison";
  const notes=(Array.isArray(d.evidence_notes)?d.evidence_notes:[]).slice(0,6);
  const leads=notes.map(n=>{
    const f=refs.get(n.evidence_key)||{};
    const links=(f.sources||[]).map(source=>{
      const url=safeUrl(source.url);
      return url?'<a href="'+escapeHtml(url)+'" target="_blank" rel="noopener noreferrer">'+
        escapeHtml(source.title||"Inspect original source")+'</a>':'';
    }).filter(Boolean).join(" · ");
    return '<li><strong>'+escapeHtml(f.family_title||n.evidence_key)+'</strong>'+
      '<p class="muted">'+(n.status==="unverified_original_source_lead"?
        'Original source passage inspected '+escapeHtml(n.inspected_at||"time unknown")+
        ' · source claims unverified':
        'Headline-only inspection lead · original document not verified')+'</p>'+
      '<p>'+escapeHtml(n.observation)+'</p>'+
      '<p><strong>Verify:</strong> '+escapeHtml(n.verification_step)+'</p>'+
      '<div class="semantic-source-links">'+links+'</div></li>';
  }).join("");
  return '<section class="semantic-panel semantic-compact"><div class="ach-head"><h3>'+heading+'</h3>'+
    '<span class="pill context">Provisional</span></div>'+
    '<p class="muted" style="margin:4px 0 8px">'+(hasNotes&&d.model_generated_at?
      'Model generated '+escapeHtml(d.model_generated_at)+' · Source-title screening only; does not change reviewed ACH.':
      'Provisional AI interpretation notes · click a hypothesis to expand; never alters reviewed ACH.')+'</p>'+
    html+(hasNotes&&notes.length?'<details class="semantic-hypothesis"><summary>Source-linked verification leads ('+
       notes.length+')</summary><ul class="semantic-verdicts">'+leads+'</ul></details>':'')+
    '</section>';
}
/* Surface existing review receipts without assigning a new evidence weight.
 * Counts describe the screening process, never a probability or verdict. */
function reviewActivity(c){
  const a=c.automated_screen||{}, d=c.competing_screen||{},
    r=d.original_source_inspection||{};
  const count=v=>Number.isSafeInteger(v)&&v>=0?String(v):"—";
  const available=a.status==="screened";
  const card=(label,value)=>'<div><small>'+escapeHtml(label)+'</small><strong>'+escapeHtml(value)+'</strong></div>';
  const receipt=r.status==="bounded_receipts_available";
  const screenClock=available?(a.screened_at||"Time not recorded"):"Not completed";
  return '<section class="review-activity" aria-label="Automated review activity">'+
    '<div class="balance-title"><h3>Latest scan summary</h3>'+
    pill(available?"Screen completed":"Screen unavailable","context")+'</div>'+
    '<p class="muted">Screen: '+escapeHtml(screenClock)+' · Source snapshot: '+
    escapeHtml(c.automated_source_snapshot_at||"Not recorded")+'</p>'+
    '<div class="review-activity-counts">'+
      card("Associated source roots",available?count(a.new_matching_records):"—")+
      card("Source-health exclusions",available?count(a.unavailable_source_matches):"—")+
      card("Source-rule links inspected",receipt?count(r.source_rule_links_inspected):"—")+
      card("Source-rule links not inspected",receipt?count(r.source_rule_links_not_inspected):"—")+
    '</div>'+
    '<p class="muted">Processing counts (unverified); missing feeds are not counterevidence. '+
      'Reviewed evidence balance is unchanged.</p>'+
    '</section>';
}
/* Explain accounting already performed by the reviewer-gated balance.
 * Never interpret a count of families or exclusions as evidence strength. */
function reviewedEvidenceAccounting(c){
  const b=c.balance||{};
  const valid=n=>Number.isSafeInteger(n)&&n>=0;
  const count=n=>valid(n)?String(n):"—";
  const total=c.family_count, reviewed=c.reviewed_family_count,
    directional=b.reviewed_directional_family_count,
    conflicts=b.conflicting_dependency_groups_excluded;
  const pending=valid(total)&&valid(reviewed)&&reviewed<=total?total-reviewed:null;
  const context=valid(reviewed)&&valid(directional)&&directional<=reviewed?reviewed-directional:null;
  const card=(label,value)=>'<div><small>'+escapeHtml(label)+'</small><strong>'+escapeHtml(count(value))+'</strong></div>';
  return '<section class="review-activity reviewed-accounting" aria-label="Reviewed evidence accounting">'+
    '<h3>Review summary</h3>'+
    '<div class="review-activity-counts">'+
      card("Unreviewed families",pending)+
      card("Context-only reviews",context)+
      card("Directional reviews",directional)+
      card("Conflicting groups excluded",conflicts)+
    '</div>'+
    '<p class="muted">Conflicting dependency groups are excluded from the existing reviewed balance.</p>'+
    '</section>';
}
function caseKeywordsFor(c){
  const mapped=CASE_COUNTRIES[c?.id];
  if(mapped)return mapped;
  const words=String(c?.title||"").toLowerCase().split(/[^a-z]+/).filter(w=>w.length>=4);
  return words;
}
function caseMatchesText(c, text){
  const low=String(text||"").toLowerCase();
  return caseKeywordsFor(c).some(k=>low.includes(k));
}
function caseScopedPreNewsSection(c){
  if(!preNewsData)return "";
  const kws=caseKeywordsFor(c);
  const claims=(Array.isArray(preNewsData.narrative_checks)?preNewsData.narrative_checks:[]).filter(nc=>{
    if(nc.id==="case:"+c.id)return true;
    const cs=(nc.countries||[]).map(x=>String(x).toLowerCase());
    return cs.some(x=>kws.includes(x))||caseMatchesText(c,nc.label);
  });
  const divs=(Array.isArray(preNewsData.pre_news_divergences)?preNewsData.pre_news_divergences:[]).filter(d=>
    d.id==="pre:case:"+c.id||kws.includes(String(d.country||"").toLowerCase())||caseMatchesText(c,d.title));
  const osint=(Array.isArray(preNewsData.osint_early_leads)?preNewsData.osint_early_leads:[]).filter(ol=>
    kws.includes(String(ol.country||"").toLowerCase())||caseMatchesText(c,ol.headline));
  if(!claims.length&&!divs.length&&!osint.length){
    return '<details class="cairn-drill" data-drill-id="radar"'+(radarDrillOpen?' open':'')+'><summary class="cairn-drill-summary"><span><strong>Live news &amp; social matches</strong></span><span class="muted">0 matching alerts</span></summary>'+
      '<section class="case-scoped-radar"><header><h3>News &amp; social signals ('+escapeHtml(c.title||c.id)+')</h3>'+
      '<button type="button" class="btn-ghost-small" data-open-radar="1">Live signals &amp; news checks →</button></header>'+
      '<p class="muted">No matching surges or social clusters right now.</p></section></details>';
  }
  const listItems=[
    ...divs.map(d=>'<li><span class="provisional-origin">Early alert · '+escapeHtml(plainFeedLabel(d.provider||"sensor"))+'</span> '+
      (safeUrl(d.source_url)?'<a href="'+escapeHtml(safeUrl(d.source_url))+'" target="_blank" rel="noopener noreferrer">'+escapeHtml(d.title)+'</a>':escapeHtml(d.title))+
      '<small>'+escapeHtml(d.reason||"")+'</small></li>'),
    ...osint.map(ol=>'<li><span class="provisional-origin">Social media · '+escapeHtml(ol.independent_claims_count||1)+' independent reports</span> '+
      (safeUrl(ol.lead_url)?'<a href="'+escapeHtml(safeUrl(ol.lead_url))+'" target="_blank" rel="noopener noreferrer">'+escapeHtml(ol.headline)+'</a>':escapeHtml(ol.headline))+
      '<small>'+escapeHtml((ol.cross_verdict||"").replace(/_/g," "))+'</small></li>'),
    ...claims.map(nc=>'<li><span class="provisional-origin">News coverage ('+escapeHtml(nc.media_share_ratio??"—")+'× normal)</span> '+
      escapeHtml(nc.label)+' — '+escapeHtml((nc.verdict||"").replace(/_/g," "))+
      '<small>'+escapeHtml(nc.summary||"")+'</small></li>')
  ];
  return '<details class="cairn-drill" data-drill-id="radar"'+(radarDrillOpen?' open':'')+'><summary class="cairn-drill-summary"><span><strong>Live news &amp; social matches</strong></span><span class="muted">'+escapeHtml(listItems.length)+' matching signal(s)</span></summary>'+
    '<section class="case-scoped-radar"><header><h3>Live news &amp; social signals matching '+escapeHtml(c.title||c.id)+'</h3>'+
    '<button type="button" class="btn-ghost-small" data-open-radar="1">Live signals &amp; news checks →</button></header>'+
    '<ul class="provisional-list">'+listItems.join("")+'</ul></section></details>';
}
function refreshAchPanel(c){
  const host=$("caseDetail"),panel=$("achMatrixPanel");
  if(!host||!panel)return;
  const openGroups=new Set([...host.querySelectorAll("[data-ach-details]:not([hidden])")].map(r=>r.getAttribute("data-ach-details")));
  const tmp=document.createElement("div");tmp.innerHTML=achTable(c);
  panel.replaceWith(tmp.firstElementChild);
  openGroups.forEach(idx=>{
    const row=host.querySelector('[data-ach-details="'+idx+'"]');
    if(row)row.hidden=false;
    host.querySelectorAll('[data-ach-group="'+idx+'"]').forEach(b=>b.setAttribute("aria-expanded","true"));
  });
  bindAchAndActions(c);
}
function bindAchAndActions(c){
  const host=$("caseDetail");
  host.querySelectorAll("[data-ach-group]").forEach(btn=>btn.addEventListener("click",()=>{
    const index=btn.getAttribute("data-ach-group"),panel=host.querySelector('[data-ach-details="'+index+'"]');
    panel.hidden=!panel.hidden;
    host.querySelectorAll('[data-ach-group="'+index+'"]').forEach(b=>b.setAttribute("aria-expanded",String(!panel.hidden)));
  }));
  const es=$("evidenceSort");
  if(es)es.addEventListener("change",()=>{evidenceSortOrder=es.value||"criticality";refreshAchPanel(c);});
  const tog=$("toggleAllAchBtn");
  if(tog)tog.addEventListener("click",()=>{
    const rowsList=[...host.querySelectorAll("[data-ach-details]")];
    const anyHidden=rowsList.some(r=>r.hidden);
    rowsList.forEach(r=>{r.hidden=!anyHidden;});
    host.querySelectorAll("[data-ach-group]").forEach(b=>b.setAttribute("aria-expanded",String(anyHidden)));
    tog.textContent=anyHidden?"Collapse evidence":"Expand all evidence ("+(c.families||[]).length+")";
  });
  $("addHypothesis")?.addEventListener("click",()=>proposeHypothesis(c));
  host.querySelectorAll("[data-rate-key]").forEach(btn=>btn.addEventListener("click",()=>{
    const k=btn.getAttribute("data-rate-key"),raw=btn.getAttribute("data-rate-val");
    setCaseWeight(c.id,k,raw===""?"__cleared__":Number(raw));
    const dirHost=$("hypothesisDirectionHost");
    if(dirHost){
      const tmp=document.createElement("div");tmp.innerHTML=unifiedBalanceSection(c);
      dirHost.replaceWith(tmp.firstElementChild);
      bindBalanceActions(c);
    }
    refreshAchPanel(c);
  }));
}
function bindBalanceActions(c){
  const host=$("caseDetail");
  const jump=$("jumpToEvidenceBtn");
  if(jump)jump.addEventListener("click",()=>{
    host.querySelectorAll("[data-ach-details]").forEach(row=>{row.hidden=false;});
    host.querySelectorAll("[data-ach-group]").forEach(btn=>btn.setAttribute("aria-expanded","true"));
    const panel=$("achMatrixPanel");
    if(panel)panel.scrollIntoView({behavior:"smooth",block:"start"});
  });
  const resetBtn=$("resetWeightsBtn");
  if(resetBtn)resetBtn.addEventListener("click",()=>{clearCaseWeights(c.id);showCase(c.id);});
  const expBtn=$("exportWeightsBtn");
  if(expBtn)expBtn.addEventListener("click",()=>{
    const cw=getCaseWeights(c.id);
    const out=JSON.stringify({case_id:c.id,reviewed_at:new Date().toISOString(),weights:cw},null,2);
    if(navigator.clipboard?.writeText)navigator.clipboard.writeText(out).then(()=>{expBtn.textContent="Copied review JSON!";}).catch(()=>{});
    else expBtn.textContent="Ready in local storage";
  });
  host.querySelectorAll("[data-delete-user-hyp]").forEach(btn=>btn.addEventListener("click",async()=>{
    const id=btn.getAttribute("data-delete-user-hyp");
    if(!id)return;
    await window.CAIRN_PROFILE?.deleteUserHypothesis?.(id);
    const nextCases=allCases();
    if(selected===id){
      const nextId=nextCases[0]?.id;
      if(nextId)showCase(nextId);
      else{listCases();$("caseDetail").textContent="Select a hypothesis to examine the original evidence.";}
    }else{
      showCase(c.id);
    }
  }));
}
function bindInteractiveActions(c){
  const host=$("caseDetail");
  bindBalanceActions(c);
  bindAchAndActions(c);
  host.querySelectorAll("[data-open-radar]").forEach(btn=>btn.addEventListener("click",()=>switchWorkspaceTab("radar")));
}
function showCase(id){
  if(selected!==id){trendsDrillOpen=false;radarDrillOpen=false;}
  selected=id;listCases();const c=allCases().find(x=>x.id===id);
  const host=$("caseDetail");if(!c)return;
  const supplementary='<details class="technical-details"><summary>Detailed source diagnostics, discriminators &amp; collection context</summary>'+
    '<section class="signposts"><h3>What would change this assessment?</h3><p>'+escapeHtml(c.next_discriminators||"No discriminating observations specified.")+'</p></section>'+
    gdeltSection(c)+competingSection(c)+autoSection(c)+evidenceHistory(c)+
    '<p class="muted">Collection coverage and machine nominations are not approved directional judgments. Missing data are not counterevidence.</p></details>';
  const achCollapsibleHtml='<details class="ach-collapsible" open><summary class="ach-collapsible-summary">Hypothesis comparison matrix · Click a row to inspect &amp; rate evidence</summary>'+
    achTable(c)+'</details>';
  host.innerHTML=
    situationBlufHtml(c)+
    unifiedBalanceSection(c)+
    attributionBreakdownHtml(c)+
    confidenceFalsificationHtml(c)+
    achCollapsibleHtml+
    caseTrendsAndBacktestHtml(c)+
    caseScopedPreNewsSection(c)+
    '<div class="audit-footer-block">'+
      semanticSection(c)+
      '<div class="audit-pair-grid">'+reviewActivity(c)+reviewedEvidenceAccounting(c)+'</div>'+
    '</div>'+
    supplementary;
  bindInteractiveActions(c);
  bindAnalyticsActions(c);
  host.querySelectorAll('.cairn-drill[data-drill-id]').forEach(el=>el.addEventListener("toggle",()=>{
    const did=el.getAttribute("data-drill-id");
    if(did==="trends")trendsDrillOpen=el.open;
    else if(did==="radar")radarDrillOpen=el.open;
  }));
  host.scrollTop=0;
}
function proposeHypothesis(c){
  const existing=$("analystProposal");
  if(existing){existing.remove();return;}
  const wrapper=document.createElement("section");
  wrapper.id="analystProposal";wrapper.className="analyst-proposal";
  const signedIn=Boolean(window.CAIRN_PROFILE?.getUser?.());
  wrapper.innerHTML='<h3>Propose a competing explanation</h3><label for="analystHypText">What else could explain these signals?</label>'+
    '<textarea id="analystHypText" maxlength="1200" rows="4" placeholder="Describe the alternative explanation and what real-world signals would confirm or rule it out."></textarea>'+
    '<p class="muted">'+(signedIn
      ?'Immediately checks collected evidence, adds a new comparison column and support bar, and saves to your account.'
      :'Immediately checks collected evidence and saves in this browser. Sign in to sync across devices.')+'</p>'+
    '<button type="button" id="submitAnalystHyp">Test &amp; Save Hypothesis</button>';
  $("addHypothesis").after(wrapper);
  $("submitAnalystHyp").addEventListener("click",async()=>{
    const statement=$("analystHypText").value.trim();
    if(statement.length<20){$("analystHypText").setCustomValidity("Enter a testable explanation of at least 20 characters.");$("analystHypText").reportValidity();return;}
    $("analystHypText").setCustomValidity("");
    const btn=$("submitAnalystHyp");
    btn.disabled=true;btn.textContent="Testing with AI…";
    const fams=(c.families||[]).slice(0,30);
    let evals=evaluateHypothesisAgainstFamilies(statement,fams,c.hypothesis);
    const aiRes=await window.CAIRN_PROFILE?.analyzeCustomHypothesisWithAi?.({
      statement,
      case_title:c.title||c.id,
      primary_hypothesis:c.hypothesis||"",
      families:fams.map(f=>({evidence_key:f.evidence_key,title:f.title||"",mechanism:f.source_mechanism||""}))
    });
    if(aiRes&&aiRes.evaluations&&typeof aiRes.evaluations==="object"){
      for(const [k,v] of Object.entries(aiRes.evaluations)){
        if(k in evals&&v&&typeof v.weight==="number")evals[k]=v;
      }
    }
    const shortTitle=statement.split(/[.!?]/)[0].trim().slice(0,72)||("Alternative: "+(c.title||c.id));
    await window.CAIRN_PROFILE?.saveUserHypothesis?.({
      case_id:c.id,
      title:shortTitle,
      statement,
      scope_type:"case_alternative",
      countries:Array.isArray(aiRes?.keywords)&&aiRes.keywords.length?aiRes.keywords:caseKeywordsFor(c),
      ach_evaluations:evals
    });
    wrapper.remove();
    showCase(c.id);
  });
}
function openStandaloneHypothesisCreator(){
  const host=$("caseDetail");
  if(!host)return;
  const signedIn=Boolean(window.CAIRN_PROFILE?.getUser?.());
  host.innerHTML='<section class="custom-hyp-creator" id="customHypCreator">'+
    '<span class="eyebrow">CUSTOM HYPOTHESIS</span>'+
    '<h2>Create a custom hypothesis</h2>'+
    '<p class="muted">CAIRN will immediately screen live monitors, build a comparison matrix, and score support from −10 to +10.</p>'+
    '<label for="customHypTitle">Situation / topic title</label>'+
    '<input id="customHypTitle" type="text" maxlength="120" placeholder="e.g., Red Sea shipping &amp; naval coercion">'+
    '<label for="customHypRegions">Regions, countries, or keywords (comma-separated, optional)</label>'+
    '<input id="customHypRegions" type="text" maxlength="200" placeholder="e.g., yemen, hormuz, red sea, cable, disruption">'+
    '<label for="customHypStmt">Hypothesis (min 20 characters)</label>'+
    '<textarea id="customHypStmt" rows="4" maxlength="1200" placeholder="State the explanation, actors involved, and what observable signals would confirm or disprove it."></textarea>'+
    '<div class="custom-hyp-creator-actions">'+
      '<button type="button" class="btn-evidence-jump" id="saveStandaloneHypBtn">Create &amp; Test Hypothesis</button>'+
      '<button type="button" class="btn-ghost-small" id="cancelStandaloneHypBtn">Cancel</button>'+
      '<span class="muted" style="font-size:12px">'+(signedIn?'Saved privately to your Supabase account.':'Saved locally in this browser (Sign in under Profile to sync).')+'</span>'+
    '</div></section>';
  $("cancelStandaloneHypBtn")?.addEventListener("click",()=>{if(selected)showCase(selected);else showCase(allCases()[0]?.id);});
  $("saveStandaloneHypBtn")?.addEventListener("click",async()=>{
    const title=($("customHypTitle")?.value||"").trim()||"Custom Hypothesis";
    const regRaw=($("customHypRegions")?.value||"").trim();
    const stmt=($("customHypStmt")?.value||"").trim();
    if(stmt.length<20){$("customHypStmt").setCustomValidity("Enter at least 20 characters.");$("customHypStmt").reportValidity();return;}
    $("customHypStmt").setCustomValidity("");
    const btn=$("saveStandaloneHypBtn");
    if(btn){btn.disabled=true;btn.textContent="Analyzing with AI…";}
    const tokenList=regRaw?regRaw.split(/[,;]+/).map(x=>x.trim().toLowerCase()).filter(Boolean):hypTokens(title+" "+stmt).slice(0,6);
    const preCandidates=[];
    for(const r of rows){
      for(const f of r.families||[]){
        if(f?.evidence_key&&preCandidates.length<30)preCandidates.push({evidence_key:f.evidence_key,title:f.title||"",mechanism:f.source_mechanism||""});
      }
    }
    const aiRes=await window.CAIRN_PROFILE?.analyzeCustomHypothesisWithAi?.({
      statement:stmt,
      title,
      families:preCandidates
    });
    const countries=regRaw?tokenList:(Array.isArray(aiRes?.keywords)&&aiRes.keywords.length?[...new Set([...aiRes.keywords,...tokenList])].slice(0,10):tokenList);
    const seen=new Set(),matched=[];
    for(const r of rows){
      const caseHit=countries.some(k=>[r.title,r.hypothesis,...(CASE_COUNTRIES[r.id]||[])].join(" ").toLowerCase().includes(k));
      for(const f of r.families||[]){
        if(!f?.evidence_key||seen.has(f.evidence_key))continue;
        if(caseHit||countries.some(k=>[f.title,f.source_mechanism,...(f.sources||[]).map(s=>s?.title||"")].join(" ").toLowerCase().includes(k))){
          seen.add(f.evidence_key);matched.push(f);
        }
      }
    }
    const evals=evaluateHypothesisAgainstFamilies(stmt,matched,stmt);
    if(aiRes&&aiRes.evaluations&&typeof aiRes.evaluations==="object"){
      for(const [k,v] of Object.entries(aiRes.evaluations)){
        if(k in evals&&v&&typeof v.weight==="number")evals[k]=v;
      }
    }
    const saved=await window.CAIRN_PROFILE?.saveUserHypothesis?.({
      case_id:null,
      title,
      statement:stmt,
      scope_type:"standalone",
      countries,
      keywords:countries,
      ach_evaluations:evals
    });
    if(saved?.id){rememberCase(saved.id);showCase(saved.id);}
    else{listCases();}
  });
}

// The public result branch contains ONLY provisional, source-linked model notes.
// Neither cached GitHub content nor a model response can change reviewed ACH.
const PHI_SIDECAR_URL="https://raw.githubusercontent.com/graupmannj-dev/I-Ws-Dashboard/cairn-phi-results/phi/latest.json";
const PHI_SIDECAR_SCHEMA="cairn.phi-sidecar.v1";
const PHI_MODEL="phi-4-mini-instruct-q4km-local";
const MAX_PHI_AGE_MS=24*60*60*1000;
function isAllowedAiModel(m){
  return m===PHI_MODEL||/^gemini-(?:2\.5|3\.\d)-flash(?:-lite)?$/.test(String(m||""));
}
function validPhiSidecarRow(c, row, now=Date.now()){
  if(!c||typeof c.semantic_input_sha256!=="string"||
     !/^[0-9a-f]{64}$/.test(c.semantic_input_sha256)||
     !row||row.status!=="provisional_complete"||
     row.input_sha256!==c.semantic_input_sha256||
     !isAllowedAiModel(row.model_family)||row.analyst_approved!==false||
     row.interpretation_only!==true||row.source_truth_not_verified!==true||
     !Array.isArray(row.evaluations)||row.evaluations.length!==0)return false;
  const at=Date.parse(row.model_generated_at);
  if(!Number.isFinite(at)||now-at<0||now-at>MAX_PHI_AGE_MS)return false;
  const expected=[c.hypothesis,...(c.alternatives||[]).slice(0,3)];
  if(!Array.isArray(row.interpretations)||
     row.interpretations.length!==expected.length||
     row.interpretations.some((x,i)=>!x||
       x.hypothesis_index!==i||
       typeof x.meaning!=="string"||x.meaning.length<12||
       typeof x.discriminator!=="string"||x.discriminator.length<15))return false;
  const refs=row.source_references;
  if(!Array.isArray(refs)||!Array.isArray(row.evidence_notes)||
     row.evidence_notes.length>6)return false;
  const keys=new Set();
  const publishedUrls=new Set();
  for(const f of c.families||[])
    for(const source of f.sources||[])
      if(source&&source.source_url)publishedUrls.add(source.source_url);
  for(const source of c.automated_screen?.historical_sources||[])
    if(source&&source.source_url)publishedUrls.add(source.source_url);
  for(const entry of c.analyst_hypotheses||[])
    for(const f of entry.initial_backfill?.source_references||[])
      for(const source of f.sources||[])
        if(source&&source.url)publishedUrls.add(source.url);
  for(const ref of refs){
    if(!ref||typeof ref.evidence_key!=="string"||
       !Array.isArray(ref.sources))return false;
    keys.add(ref.evidence_key);
    if(ref.sources.some(s=>!s||typeof s.url!=="string"||
                          !safeUrl(s.url)||!publishedUrls.has(s.url)))return false;
  }
  if(row.evidence_notes.some(n=>!n||
       !keys.has(n.evidence_key)||
       typeof n.observation!=="string"||n.observation.length<15||
       typeof n.verification_step!=="string"||n.verification_step.length<15))return false;
  for(const n of row.evidence_notes){
    if(n.status==="unverified_source_title_lead")continue;
    if(n.status!=="unverified_original_source_lead"||
       row.grounding_mode!=="ephemeral_original_source"||
       typeof n.passage_id!=="string"||
       !/^passage:[a-f0-9]{24}$/.test(n.passage_id)||
       typeof n.source_body_sha256!=="string"||
       !/^[a-f0-9]{64}$/.test(n.source_body_sha256)||
       !Number.isFinite(Date.parse(n.inspected_at))||
       now-Date.parse(n.inspected_at)<0||
       now-Date.parse(n.inspected_at)>MAX_PHI_AGE_MS)return false;
    const family=refs.find(ref=>ref.evidence_key===n.evidence_key);
    if(!family||!family.sources.some(source=>source.url===n.source_url &&
                                              !!safeUrl(n.source_url)))return false;
  }
  return true;
}
function applyPhiSidecar(payload, sidecar, now=Date.now()){
  const good=sidecar&&sidecar.schema===PHI_SIDECAR_SCHEMA&&
    isAllowedAiModel(sidecar.model)&&sidecar.provisional_only===true&&
    sidecar.signed_evidence_modified===false&&
    sidecar.cases&&typeof sidecar.cases==="object"&&!Array.isArray(sidecar.cases);
  return payload.hypotheses.map(c=>{
    const out={...c};
    // A failed source-matching check must never surface a model assessment.
    const row=good?sidecar.cases[c.id]:null;
    if(validPhiSidecarRow(c,row,now)){
      out.semantic_review={...row,source_references:row.source_references};
    }else{
      out.semantic_review={status:row?"phi_stale":"phi_pending",
        evaluations:[],interpretations:[],analyst_approved:false};
    }
    return out;
  });
}
async function retrievePhiSidecar(){
  const response=await fetch(PHI_SIDECAR_URL,{cache:"no-store"});
  if(!response.ok)throw new Error("Phi sidecar not yet available");
  return response.json();
}

function switchWorkspaceTab(tab){
  activeTab=tab==="radar"?"radar":"workbench";
  const wbBtn=$("tabWorkbench"),rdBtn=$("tabGlobalRadar"),wbPane=$("hypWorkbenchPane"),demo=$("ordinalDemo"),rdPane=$("preNewsWorkbench");
  if(wbBtn){wbBtn.classList.toggle("active",activeTab==="workbench");wbBtn.setAttribute("aria-selected",String(activeTab==="workbench"));}
  if(rdBtn){rdBtn.classList.toggle("active",activeTab==="radar");rdBtn.setAttribute("aria-selected",String(activeTab==="radar"));}
  if(wbPane)wbPane.hidden=activeTab!=="workbench";
  if(demo)demo.hidden=activeTab!=="workbench";
  if(rdPane)rdPane.hidden=activeTab!=="radar";
  if(activeTab==="radar"&&rdPane&&!rdPane.innerHTML.trim())renderPreNewsWorkbench(preNewsData);
}
function renderPreNewsWorkbench(syn){
  preNewsData=syn||null;
  const host=$("preNewsWorkbench");
  if(!host)return;
  if(!syn){
    host.innerHTML='<div class="pre-news-head"><div><h2>Live signals &amp; news checks</h2></div></div>'+
      '<p class="muted">No live signals or news checks available in this snapshot yet.</p>';
    host.hidden=activeTab!=="radar";
    return;
  }
  const q=radarFilterText.trim().toLowerCase();
  const aor=window.CAIRN_PROFILE?.getActiveAor?.()||null;
  const matchQ=txt=>{
    const s=String(txt||"");
    if(q&&!s.toLowerCase().includes(q))return false;
    if(aor&&typeof window.CAIRN_PROFILE?.matchesAor==="function")return window.CAIRN_PROFILE.matchesAor(aor,{text:s});
    return true;
  };
  const emergent=(Array.isArray(syn.emergent_hypotheses)?syn.emergent_hypotheses:[]).filter(eh=>
    matchQ([eh.title,eh.hypothesis_primary,eh.trigger_source].join(" ")));
  const claims=(Array.isArray(syn.narrative_checks)?syn.narrative_checks:[]).filter(nc=>
    matchQ([nc.label,nc.summary,...(nc.countries||[])].join(" ")));
  const divergences=(Array.isArray(syn.pre_news_divergences)?syn.pre_news_divergences:[]).filter(d=>
    matchQ([d.title,d.country,d.provider,d.reason].join(" ")));
  const osintLeads=(Array.isArray(syn.osint_early_leads)?syn.osint_early_leads:[]).filter(ol=>
    matchQ([ol.country,ol.domain,ol.headline,...(ol.platforms||[])].join(" ")));
  const rdBtn=$("tabGlobalRadar");
  if(rdBtn){
    const cnt=(syn.summary?.emergent_hypotheses_count||0);
    rdBtn.textContent="Live signals & news checks ("+cnt+")";
  }
  const hasAny=(syn.emergent_hypotheses?.length||syn.narrative_checks?.length||syn.pre_news_divergences?.length||syn.osint_early_leads?.length||trendData?.global_series?.length||backtestData?.episodes?.length);
  if(!hasAny){
    host.innerHTML='<div class="pre-news-head"><div><h2>Live signals &amp; news checks</h2></div></div>'+
      '<p class="muted">No live signals or news checks available in this snapshot yet.</p>';
    host.hidden=activeTab!=="radar";
    return;
  }
  host.hidden=activeTab!=="radar";
  const renderList=(items,emptyMsg)=>items.length?'<ul class="provisional-list">'+items.map(it=>{
    const u=safeUrl(it.source_url);
    return '<li><span class="provisional-origin">'+escapeHtml(it.origin||"Source")+'</span> '+
      (u?'<a href="'+escapeHtml(u)+'" target="_blank" rel="noopener noreferrer">'+escapeHtml(it.title||"Source")+'</a>':escapeHtml(it.title||"Source"))+
      (it.reason?'<small>'+escapeHtml(it.reason)+'</small>':'')+'</li>';
  }).join("")+'</ul>':'<p class="muted">'+escapeHtml(emptyMsg)+'</p>';

  const emergentHtml=emergent.length?'<div class="pre-news-grid">'+emergent.map(eh=>{
    const pb=eh.provisional_balance||{};
    const allItems=[...(eh.supporting_items||[]),...(eh.contradicting_items||[])];
    const itemKeys=allItems.map((it,idx)=>idx+":"+(it.title||"").slice(0,40));
    const iw=computeInteractiveBalance(eh.id,itemKeys);
    const pbScale=typeof pb.scale_10==="number"&&Number.isFinite(pb.scale_10)?pb.scale_10:(typeof pb.score==="number"&&Number.isFinite(pb.score)?pb.score*10:null);
    const activeScale=iw.rated>0?iw.scale10:pbScale;
    const pct=activeScale!==null?Math.max(3,Math.min(97,50+activeScale*4.6)):null;
    const dirCls=activeScale===null?"context":activeScale>=1.25?"supports":activeScale<=-1.25?"contradicts":"context";
    const confTier=eh.confidence_tier||"Early signal (unverified)";
    const supText=(Array.isArray(eh.supporting_signals)&&eh.supporting_signals.length?eh.supporting_signals.join("; "):eh.supporting_summary)||eh.trigger_source||"Multiple unusual signals";
    const ctrArr=(Array.isArray(eh.contradicting_signals)&&eh.contradicting_signals.length?eh.contradicting_signals:[]);
    const rawCtr=ctrArr.join("; ")||eh.contradicting_summary||"";
    const falText=cleanSummaryText(eh.falsification_criteria||"Readings return to normal baseline.");
    return '<article class="emergent-card" data-emergent-id="'+escapeHtml(eh.id)+'"><header><h3>'+escapeHtml(eh.title)+'</h3>'+
      '<span class="pill '+escapeHtml(eh.tier==="active"?"supports":eh.tier==="high"?"contradicts":"context")+'">'+escapeHtml(eh.tier_label||"Watch")+'</span></header>'+
      '<p class="emergent-trigger">'+escapeHtml(eh.trigger_source||"Live detection")+' · '+escapeHtml(confTier)+'</p>'+
      '<p class="emergent-pair"><strong>Main explanation:</strong> '+escapeHtml(eh.hypothesis_primary)+'</p>'+
      '<p class="emergent-pair"><strong>Alternative:</strong> '+escapeHtml(eh.hypothesis_alternative)+'</p>'+
      '<div class="cf-inline"><p><strong>Supporting signals:</strong> '+escapeHtml(supText)+'</p>'+
      (rawCtr&&rawCtr!==eh.hypothesis_alternative?'<p><strong>Opposing:</strong> '+escapeHtml(rawCtr)+'</p>':'')+
      '<p><strong>Disproved if:</strong> '+escapeHtml(falText)+'</p></div>'+
      '<div class="track provisional-track"><span class="mid"></span>'+
      (pct!==null?'<span class="'+(iw.rated>0?"interactive-balance-marker":"provisional-balance-marker")+' '+dirCls+'" style="left:'+pct.toFixed(1)+'%"></span>':'')+
      '</div><div class="axis"><span>−10 Favors alternative</span><span>0 Mixed'+(activeScale!==null?' ('+(activeScale>=0?"+":"")+activeScale.toFixed(1)+'/10)':'')+'</span><span>+10 Supports main ('+
      (iw.rated>0?("Adjusted +"+iw.sup+" vs −"+iw.ctr):escapeHtml(pb.support_count||0)+' vs '+escapeHtml(pb.contradict_count||0))+')</span></div>'+
      '<details class="emergent-evidence-details"><summary>Inspect &amp; rate evidence ('+escapeHtml(pb.support_count||0)+' for · '+escapeHtml(pb.contradict_count||0)+' against)</summary>'+
      allItems.map((it,idx)=>{
        const ik=idx+":"+(it.title||"").slice(0,40);
        const w=iw.weights[ik];
        const u=safeUrl(it.source_url);
        return '<div class="emergent-item-box"><span class="provisional-origin">'+escapeHtml(plainFeedLabel(it.origin||"Source"))+'</span> '+
          (u?'<a href="'+escapeHtml(u)+'" target="_blank" rel="noopener noreferrer">'+escapeHtml(it.title||"Source")+'</a>':escapeHtml(it.title||"Source"))+
          (it.reason?'<small class="muted" style="display:block">'+escapeHtml(it.reason)+'</small>':'')+
          rateBarHtml(eh.id,ik,typeof w==="number"?w:null)+'</div>';
      }).join("")+
      '</details></article>';
  }).join("")+'</div>':'<p class="muted">No live situations match your filter.</p>';

  const verdictLabel={
    corroborated_by_alternative:["Backed by real-world monitors","corroborated"],
    partially_corroborated:["Partially corroborated","partial"],
    media_only_uncorroborated:["News only / monitors quiet","media_only"],
    pre_media_alternative_lead:["Early real-world signal","pre_media"],
  };
  const claimsHtml=claims.length?'<h3>Major news claims vs. real-world signals</h3>'+
    '<p class="muted">Compares breaking news surges against independent flight, shipping, internet, travel, and forecast indicators.</p>'+
    '<div class="claim-table-wrap"><table class="claim-table"><thead><tr><th>News claim / trend</th><th>News volume</th><th>Monitor check</th><th>Supporting vs. opposing signals</th></tr></thead><tbody>'+
    claims.map(nc=>{
      const [vText,vCls]=verdictLabel[nc.verdict]||["Unclassified","partial"];
      const sup=(nc.supporting_items||[]).slice(0,2).map(x=>escapeHtml(plainFeedLabel(x.origin)+": "+x.title)).join("<br>");
      const ctr=(nc.contradicting_items||[]).slice(0,2).map(x=>escapeHtml(plainFeedLabel(x.origin)+": "+x.title)).join("<br>");
      const articles=(nc.sample_article_urls||[]).map((u,i)=>safeUrl(u)?'<a href="'+escapeHtml(u)+'" target="_blank" rel="noopener noreferrer">News '+(i+1)+'</a>':"").filter(Boolean).join(" · ");
      return '<tr><td><strong>'+escapeHtml(nc.label)+'</strong><br><small class="muted">'+escapeHtml(nc.summary||"")+'</small>'+
        (articles?'<div><small>'+articles+'</small></div>':'')+'</td>'+
        '<td>'+escapeHtml(nc.media_share_ratio!=null?nc.media_share_ratio+"× normal":"—")+'<br><small class="muted">'+escapeHtml((nc.recent_count??"—")+" vs "+(nc.baseline_count??"—"))+'</small></td>'+
        '<td><span class="verdict-pill '+vCls+'">'+escapeHtml(vText)+'</span></td>'+
        '<td>'+(sup?'<div><strong>Supports:</strong> '+sup+'</div>':'')+(ctr?'<div class="muted"><strong>Opposes / gap:</strong> '+ctr+'</div>':'')+'</td></tr>';
    }).join("")+'</tbody></table></div>':'';

  const divHtml=divergences.length?'<h3>Early real-world alerts (ahead of major news)</h3>'+
    '<ul class="provisional-list">'+divergences.map(d=>{
      const u=safeUrl(d.source_url);
      return '<li><span class="provisional-origin">'+escapeHtml(d.tier_label||"Watch")+' · '+escapeHtml(plainFeedLabel(d.provider||"monitor"))+'</span> '+
        (u?'<a href="'+escapeHtml(u)+'" target="_blank" rel="noopener noreferrer">'+escapeHtml(d.title)+'</a>':escapeHtml(d.title))+
        '<small>'+escapeHtml(d.reason||"")+'</small></li>';
    }).join("")+'</ul>':'';

  const osintVerdict={
    corroborated_ahead_of_news:["Confirmed ahead of news","corroborated"],
    corroborated_with_sensors:["Backed by physical monitors","partial"],
    social_chatter_ahead_of_news:["Early social reports (unconfirmed)","pre_media"],
    social_chatter_with_news:["Social reports (unverified)","media_only"],
  };
  const osintHtml=osintLeads.length?'<h3>Filtered social &amp; independent reports</h3>'+
    '<p class="muted">Duplicate reposts are collapsed into distinct claims, then checked against physical monitors and news volume.</p>'+
    '<div class="claim-table-wrap"><table class="claim-table"><thead><tr><th>Region &amp; topic</th><th>Unique reports</th><th>Cross-check</th><th>Matched monitors</th></tr></thead><tbody>'+
    osintLeads.map(ol=>{
      const [oText,oCls]=osintVerdict[ol.cross_verdict]||["Unclassified","partial"];
      const plats=(ol.platforms||[]).map(escapeHtml).join(" · ");
      const sensors=(ol.sensor_matches||[]).slice(0,2).map(m=>escapeHtml(plainFeedLabel(m.mode||"monitor")+": "+m.title)).join("<br>");
      const u=safeUrl(ol.lead_url);
      return '<tr><td><strong>'+escapeHtml((ol.country||"").toUpperCase()+" · "+(ol.domain||"").replace(/_/g," "))+'</strong><br><small>'+
        (u?'<a href="'+escapeHtml(u)+'" target="_blank" rel="noopener noreferrer">'+escapeHtml(ol.headline||"Report")+'</a>':escapeHtml(ol.headline||"Report"))+
        '</small></td>'+
        '<td>'+escapeHtml(ol.independent_claims_count||1)+' unique reports<br><small class="muted">'+escapeHtml(plats)+" · from "+escapeHtml(ol.raw_mentions_collapsed||1)+' posts</small></td>'+
        '<td><span class="verdict-pill '+oCls+'">'+escapeHtml(oText)+'</span></td>'+
        '<td>'+(sensors?'<div>'+sensors+'</div>':'<span class="muted">No matching physical alert yet</span>')+'</td></tr>';
    }).join("")+'</tbody></table></div>':'';

  const s=syn.summary||{};
  host.innerHTML='<div class="pre-news-head"><div><h2>Live signals &amp; news checks</h2></div>'+
    '<span class="pill context">'+escapeHtml(s.emergent_hypotheses_count||0)+' live situations · '+escapeHtml(s.gdelt_claims_checked||0)+' news checks · '+escapeHtml(s.pre_news_divergences_count||0)+' early alerts · '+escapeHtml(s.osint_clusters_count||0)+' social clusters</span></div>'+
    '<div class="radar-filter-row"><label for="radarFilter"><strong>Filter:</strong></label><input id="radarFilter" type="search" value="'+escapeHtml(radarFilterText)+'" placeholder="Country, region, or signal...">'+
    (radarFilterText?'<button type="button" class="btn-ghost-small" id="clearRadarFilterBtn">Clear</button>':"")+'</div>'+
    emergentHtml+claimsHtml+divHtml+osintHtml+globalAnalyticsWorkbenchHtml();
  const rf=$("radarFilter");
  if(rf)rf.addEventListener("input",()=>{radarFilterText=rf.value;const pos=rf.selectionStart;renderPreNewsWorkbench(syn);const rf2=$("radarFilter");if(rf2){rf2.focus();rf2.setSelectionRange(pos,pos);}});
  const cf=$("clearRadarFilterBtn");
  if(cf)cf.addEventListener("click",()=>{radarFilterText="";renderPreNewsWorkbench(syn);});
  host.querySelectorAll("[data-rate-key]").forEach(btn=>btn.addEventListener("click",()=>{
    const cid=btn.getAttribute("data-rate-case"),k=btn.getAttribute("data-rate-key"),raw=btn.getAttribute("data-rate-val");
    setCaseWeight(cid,k,raw===""?null:Number(raw));
    renderPreNewsWorkbench(syn);
  }));
}
async function start(){
  try{
    const res=await fetch("hypotheses.json",{cache:"no-store"});
    if(!res.ok)throw Error("HTTP "+res.status);
    const payload=await res.json();
    if(payload.schema!=="cairn.hypothesis-evidence.v1"||!Array.isArray(payload.hypotheses))
      throw Error("Unsupported hypothesis index");
    preNewsData=payload.pre_news_synthesis||null;
    backtestData=payload.historical_backtesting||null;
    trendData=payload.trend_series||null;
    rows=payload.hypotheses.map(c=>({...c,
      automated_window_hours:payload.automated_screen?.window_hours,
      automated_source_snapshot_at:payload.automated_screen?.source_snapshot_at,
      discriminator_window_days:payload.discriminator_screen?.source_lookback_days}));
    const dynCount=rows.filter(c=>c.origin==="dynamic_emergent").length;
    $("snapshotStatus").textContent=(payload.hypothesis_count||0)+" situations"+
      (dynCount?" ("+dynCount+" live)":"")+" · Updated "+
      String(payload.generated_at||"unknown").slice(0,16).replace("T"," ")+" UTC";
    const qs=new URLSearchParams(window.location.search);
    const explicit=qs.get("id")||qs.get("case");
    const wantView=qs.get("view");
    const wantQ=qs.get("q")||qs.get("country")||"";
    if(wantQ)radarFilterText=wantQ;
    const initial=explicit||rememberedCase();
    if(explicit&&rows.some(c=>c.id===explicit))rememberCase(explicit);
    $("caseSearch").addEventListener("input",listCases);
    $("caseFilter").addEventListener("change",listCases);
    $("caseSort")?.addEventListener("change",listCases);
    $("newCustomHypBtn")?.addEventListener("click",openStandaloneHypothesisCreator);
    $("tabWorkbench")?.addEventListener("click",()=>switchWorkspaceTab("workbench"));
    $("tabGlobalRadar")?.addEventListener("click",()=>switchWorkspaceTab("radar"));
    renderPreNewsWorkbench(preNewsData);
    const avail=allCases();
    showCase(avail.some(c=>c.id===initial)?initial:avail[0]?.id);
    window.addEventListener("cairn:aor-change",()=>{
      listCases();
      const aor=window.CAIRN_PROFILE?.getActiveAor?.();
      if(aor){
        const firstBtn=document.querySelector("#caseList .case-tile[data-case-id]");
        if(firstBtn&&firstBtn.dataset.caseId&&firstBtn.dataset.caseId!==selected)showCase(firstBtn.dataset.caseId);
      }
      if(preNewsData)renderPreNewsWorkbench(preNewsData);
    });
    window.addEventListener("cairn:hypotheses-change",()=>{
      const cur=allCases();
      if(selected&&cur.some(x=>x.id===selected))showCase(selected);
      else listCases();
    });
    window.addEventListener("cairn:auth-change",()=>{if(selected)showCase(selected);});
    if(wantView==="radar")switchWorkspaceTab("radar");
    if(initial&&!avail.some(c=>c.id===initial))$("snapshotStatus").textContent+=" · Prior selection unavailable in this publication";
    if(payload.phi_async_enabled===true){
      // The source view is ready without waiting for Phi. A missing/corrupt
      // sidecar is an explicit pending state, never an all-clear or cached fact.
      try{
        const sidecar=await retrievePhiSidecar();
        rows=applyPhiSidecar({hypotheses:rows},sidecar);
      }catch(error){
        rows=applyPhiSidecar({hypotheses:rows},null);
      }
      if(selected)showCase(selected);
    }
  }catch(error){
    $("snapshotStatus").textContent="Hypothesis index unavailable";
    $("caseList").textContent="Source-backed hypothesis data could not be loaded: "+error.message;
    $("caseDetail").textContent="Missing or invalid publication is not an all-clear.";
  }
}
start();
})();
