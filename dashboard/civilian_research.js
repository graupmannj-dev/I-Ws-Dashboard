/* Fixed civilian world aggregates only. No custom input or case linkage. */
(()=>{
"use strict";
const definitions=Object.freeze([
 Object.freeze({id:"SP.DYN.LE00.IN",title:"World life expectancy at birth",unit:"years",max:120}),
 Object.freeze({id:"SE.PRM.CMPT.ZS",title:"World primary completion rate",unit:"percentage points",max:200})
]);
const $=id=>document.getElementById(id);
const decimal=n=>n.toFixed(2);
const append=(parent,tag,value)=>{const e=document.createElement(tag);e.textContent=value;parent.append(e);return e;};
const valid=(v,d)=>typeof v==="number"&&Number.isFinite(v)&&v>=0&&v<=d.max;
const clamp=(v,d)=>Math.max(0,Math.min(d.max,v));
function estimate(d,points,i){
 // Mean of the three latest consecutive annual differences.
 return clamp(points[i].value+(points[i].value-points[i-3].value)/3,d);
}
async function load(d,section){
 const url="https://api.worldbank.org/v2/country/WLD/indicator/"+d.id+"?format=json&date=2000:2050&per_page=100";
 const controller=new AbortController();
 const timer=setTimeout(()=>controller.abort(),12000);
 try{
  const response=await fetch(url,{cache:"no-store",signal:controller.signal,credentials:"omit"});
  if(!response.ok)throw Error("Provider unavailable");
  const raw=await response.text();
  if(raw.length>200000)throw Error("Oversized provider response");
  const payload=JSON.parse(raw);
  if(!Array.isArray(payload)||payload.length!==2||Number(payload[0]?.pages)!==1||!Array.isArray(payload[1])||payload[1].length>100)throw Error("Unexpected response");
  const seen=new Set(),points=[];
  for(const row of payload[1]){
   if(row?.indicator?.id!==d.id||row.countryiso3code!=="WLD"||!/^\d{4}$/.test(row.date))throw Error("Unexpected indicator or geography");
   const year=Number(row.date);
   if(seen.has(year)||year<2000||year>2050)throw Error("Unexpected annual identity");
   seen.add(year);
   if(row.value===null)continue;
   if(year>=new Date().getUTCFullYear()||!valid(row.value,d))throw Error("Invalid annual observation");
   points.push({year,value:row.value});
  }
  points.sort((a,b)=>a.year-b.year);
  if(!points.length)throw Error("No observations");
  const latest=points.at(-1);
  // Use only the most recent uninterrupted annual sequence.
  let start=points.length-1;
  while(start>0&&points[start-1].year===points[start].year-1)start--;
  const series=points.slice(start);
  section.replaceChildren();
  append(section,"h2",d.title);
  append(section,"p","Latest available annual observation ("+latest.year+"): "+decimal(latest.value)+(d.id==="SE.PRM.CMPT.ZS"?"%":" years"));
  if(series.length<2)append(section,"p","Annual comparison unavailable: missing preceding year.");
  else{
   const delta=latest.value-series.at(-2).value;
   append(section,"p","Observed comparison with "+(latest.year-1)+": "+(delta>0?"Increase":delta<0?"Decrease":"Unchanged")+" ("+(delta>0?"+":"")+decimal(delta)+" "+d.unit+").");
  }
  if(series.length<8)append(section,"p","Projection withheld: fewer than eight consecutive annual observations.");
  else{
   let drift=0,naive=0,n=0;
   for(let i=3;i<series.length-1;i++){
    drift+=Math.abs(estimate(d,series,i)-series[i+1].value);
    naive+=Math.abs(series[i].value-series[i+1].value);
    n++;
   }
   const projected=estimate(d,series,series.length-1);
   append(section,"p","Illustrative projection for "+(latest.year+1)+": "+decimal(projected)+"; last-value baseline: "+decimal(latest.value)+".");
   append(section,"p","Historical one-step mean absolute error ("+n+" comparisons): recent-drift "+decimal(drift/n)+"; last-value "+decimal(naive/n)+" "+d.unit+".");
   append(section,"p","Projection target is the next annual observation after the latest published year, which may already have elapsed.");
  }
  const disclosure=document.createElement("details");append(disclosure,"summary","Inspect "+series.length+" consecutive annual observations");
  const list=document.createElement("ul");
  for(const p of [...series].reverse())append(list,"li",p.year+": "+decimal(p.value));
  disclosure.append(list);section.append(disclosure);
  const source=document.createElement("a");source.href=url;source.textContent="Original World Bank response";section.append(source);
  return true;
 }catch(error){
  section.replaceChildren();
  append(section,"h2",d.title);
  append(section,"p","Unavailable: "+(error.name==="AbortError"?"provider request timed out.":"missing, invalid or inaccessible provider data.")+" No assessment or projection.");
  return false;
 }finally{clearTimeout(timer);}
}
let running=false;
async function refresh(){
 if(running)return;
 running=true;
 $("civilian-status").textContent="Retrieving public annual statistics…";
 const host=$("civilian-results");host.replaceChildren();
 const cards=definitions.map(d=>{const s=document.createElement("section");s.className="ordinal-demo";append(s,"h2",d.title);append(s,"p","Retrieving…");host.append(s);return s;});
 try{
  const results=await Promise.all(definitions.map((d,i)=>load(d,cards[i])));
  $("civilian-status").textContent=results.filter(Boolean).length+" of 2 series retrieved · checked "+new Date().toISOString();
 }finally{running=false;}
}
refresh();
setInterval(refresh,3600000);
})();
