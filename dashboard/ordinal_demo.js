/* Synthetic classroom practice only. No access to live records or scores. */
(() => {
"use strict";
const $=id=>document.getElementById(id);
if(!$("ordinalDemo"))return;
// Fixed educational examples only: no external inputs, no real observations,
// no forecasts. The +2/-2 display convention is illustrative, not statistical.
const examples=Object.freeze({
  a:Object.freeze({description:"Fictional classroom reading exercise A.",before:60,after:70}),
  b:Object.freeze({description:"Fictional classroom reading exercise B.",before:70,after:60}),
  c:Object.freeze({description:"Fictional incomplete classroom questionnaire.",before:60,after:null})
});
function classroomExample(record){
  const example=examples[record];
  if(example.after===null)return {original:null,reason:"No fictional follow-up result. No initial rating."};
  const delta=example.after-example.before;
  return {original:delta===10?2:delta===-10?-2:null,
    reason:"Fictional quiz scores: "+example.before+" to "+example.after+
      ". Example convention: +10 points displays +2; −10 points displays −2. Not a statistical inference."};
}
const history=[];
const revisions=new Map();
const fmt=v=>v===null?"Unassessed":v>0?"+"+v:String(v);
function key(){return $("demoRecord").value;}
function draft(){return $("demoUnassessed").checked?null:Number($("demoRating").value);}
function preview(){
  const value=draft();
  $("demoRating").disabled=value===null;
  $("demoCurrent").textContent=fmt(value);
  $("demoMarker").hidden=value===null;
  if(value!==null)$("demoMarker").style.left=((value+5)*10)+"%";
}
function load(){
  const example=examples[key()];
  const initial=classroomExample(key());
  const value=revisions.has(key())?revisions.get(key()):initial.original;
  $("demoDescription").textContent=example.description;
  $("demoOriginal").textContent=fmt(initial.original);
  $("demoInitialReason").textContent=initial.reason;
  $("demoUnassessed").checked=value===null;
  $("demoRating").value=value===null?0:value;
  $("demoRationale").value="";
  $("demoStatus").textContent="";
  preview();
}
function renderHistory(){
  const host=$("demoHistory");host.replaceChildren();
  for(const row of [...history].reverse()){
    const li=document.createElement("li");
    li.textContent=row.record.toUpperCase()+": "+fmt(row.before)+" → "+fmt(row.after)+
      " · "+row.time+" · "+row.rationale;
    host.append(li);
  }
  if(!history.length){
    const li=document.createElement("li");li.textContent="No practice revisions in this session.";host.append(li);
  }
}
$("demoRecord").addEventListener("change",load);
$("demoRating").addEventListener("input",preview);
$("demoUnassessed").addEventListener("change",preview);
$("demoSave").addEventListener("click",()=>{
  const rationale=$("demoRationale").value.trim();
  if(!rationale){$("demoStatus").textContent="Enter a fictional rationale before saving.";$("demoRationale").focus();return;}
  if(history.length>=50){$("demoStatus").textContent="Practice session limit reached. Reset to start a new session.";return;}
  const record=key(),after=draft();
  const before=revisions.has(record)?revisions.get(record):classroomExample(record).original;
  if(after!==null&&(!Number.isInteger(after)||after < -5||after > 5))return;
  revisions.set(record,after);
  history.push({record,before,after,time:new Date().toISOString(),rationale});
  $("demoRationale").value="";
  $("demoStatus").textContent="Practice revision saved for this page session only.";
  renderHistory();
});
$("demoReset").addEventListener("click",()=>{
  revisions.clear();history.length=0;load();renderHistory();
  $("demoStatus").textContent="Practice session cleared. No published data changed.";
});
load();renderHistory();
})();
