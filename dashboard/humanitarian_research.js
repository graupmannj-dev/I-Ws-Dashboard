/* Fixed global humanitarian reference, not an operational assessment.
 * Units are hundredths of a million people to avoid rounding ambiguity.
 * No network, external records, forecasting, or generic claim input.
 */
(()=>{
"use strict";
const values=Object.freeze([7838,8149,8823,10722,11636,12325,11783]);
const years=Object.freeze([2019,2020,2021,2022,2023,2024,2025]);
const fmt=n=>(n/100).toFixed(2);
const signed=n=>(n>=0?"+":"")+fmt(n);
const $=id=>document.getElementById(id);
const diffs=values.slice(1).map((v,i)=>v-values[i]);
const first=values[0],last=values[6],prior=values[5];
const rows=[
 {id:"endpoint",claim:"The global stock was larger at end-2025 than at end-2019.",
  consistent:last>first,reason:fmt(first)+" to "+fmt(last)+" million ("+signed(last-first)+" million)."},
 {id:"annual",claim:"The global stock rose in every annual comparison from 2019 through 2025.",
  consistent:diffs.every(n=>n>0),
  reason:diffs.filter(n=>n>0).length+" of "+diffs.length+" comparisons increased. End-2024 to end-2025: "+signed(diffs[5])+" million."},
 {id:"decline",claim:"The global stock was lower at end-2025 than at end-2024.",
  consistent:last<prior,reason:fmt(prior)+" to "+fmt(last)+" million ("+signed(last-prior)+" million)."}
];
for(const item of rows){
 const card=document.createElement("section");card.className="ordinal-demo";card.id="research-"+item.id;
 const heading=document.createElement("h3");heading.textContent=item.claim;
 const status=document.createElement("p");status.className="research-result";
 const strong=document.createElement("strong");strong.textContent=item.consistent?"Consistent with fixed observations":"Inconsistent with fixed observations";status.append(strong);
 const reason=document.createElement("p");reason.textContent=item.reason;
 card.append(heading,status,reason);$("research-results").append(card);
}
for(let i=0;i<years.length;i++){
 const tr=document.createElement("tr");const year=document.createElement("th");year.scope="row";year.textContent=years[i];
 const value=document.createElement("td");value.textContent=fmt(values[i]);tr.append(year,value);$("research-values").append(tr);
}
$("research-status").textContent="3 historical claims checked automatically; 7 fixed annual observations.";
})();
