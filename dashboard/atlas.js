/* CAIRN Atlas / zero external runtime dependencies.
 * Sourced chronology, schematic geography, no invented "Critical" judgments.
 */
(() => {
"use strict";

const $ = id => document.getElementById(id);
const CASE_SELECTION_KEY="cairn.selected-case.v1";
function rememberedCase(){
  try{return sessionStorage.getItem(CASE_SELECTION_KEY);}catch(_){return null;}
}
function rememberCase(id){
  try{sessionStorage.setItem(CASE_SELECTION_KEY,id);}catch(_){}
}
function forgetCase(){
  try{sessionStorage.removeItem(CASE_SELECTION_KEY);}catch(_){}
}
const DEG = Math.PI / 180;
const colors = {
  critical:"#f06570", active:"#ef6b52", high:"#f3a348", watch:"#edc852",
  low:"#57c99b", report:"#aab9cb"
};
const state = {
  atlas:null,countries:null,selected:null,selectedStory:null,hoveredStory:null,selectionType:"hotspot",
  severity:"all",watchTab:"all",watchSort:"criticality",windowDays:7,
  friction:null,frictionShowAll:false,frictionRemoteStatus:"static fallback",
  behavior:null,behaviorRemoteStatus:"published site snapshot",
  dates:[],minDay:0,maxDay:0,startDay:0,endDay:0,
  rangeDrag:null,
  lon:52,lat:20,zoom:1,pins:[],reports:[],hitTargets:[],dimensions:{w:1,h:1,dpr:1,cx:0,cy:0,r:1},
  canvas:null,ctx:null,staticCanvas:null,staticValid:false,drag:null,lastFrame:0,
  animationId:0,showControls:true
};
function safe(value){return String(value??"").replace(/[&<>"']/g,s=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[s]));}
function safeUrl(value){return typeof value==="string"&&/^https:\/\//.test(value)?value:null;}
function dayNum(s){const n=Date.parse(String(s||"").slice(0,10)+"T00:00:00Z");return Number.isFinite(n)?Math.floor(n/86400000):null;}
function eventDayNum(ev){return dayNum(ev?.observed_at||ev?.last_observed_at||ev?.date);}
function sortTimestamp(v){const n=Date.parse(String(v||""));return Number.isFinite(n)?n:null;}
function dayString(n){return new Date(n*86400000).toISOString().slice(0,10);}
function shortDay(n){return new Date(n*86400000).toLocaleDateString("en-US",{timeZone:"UTC",month:"short",day:"numeric",year:"numeric"});}
function clamp(n,a,b){return Math.max(a,Math.min(b,n));}
function lighten(hex,amt){const val=parseInt(hex.slice(1),16),rgb=[val>>16,(val>>8)&255,val&255];return "rgb("+rgb.map(v=>clamp(v+amt,0,255)).join(",")+")";}
function proj(lon,lat){
  const lo=(lon-state.lon)*DEG, la=lat*DEG, ref=state.lat*DEG;
  const c=Math.cos(la),s=Math.sin(la);
  return {x:c*Math.sin(lo),y:Math.cos(ref)*s-Math.sin(ref)*c*Math.cos(lo),
          z:Math.sin(ref)*s+Math.cos(ref)*c*Math.cos(lo)};
}
function xy(p){const d=state.dimensions;return {x:d.cx+p.x*d.r,y:d.cy-p.y*d.r,z:p.z};}
function visible(lon,lat){const p=proj(lon,lat);return p.z>0.015?xy(p):null;}
function resize(){
  const wrap=$("globeWrap"), rect=wrap.getBoundingClientRect();
  const w=Math.max(200,Math.round(rect.width)),h=Math.max(280,Math.round(rect.height));
  const dpr=Math.min(window.devicePixelRatio||1,2);
  const canvas=$("globe");canvas.width=Math.round(w*dpr);canvas.height=Math.round(h*dpr);
  state.canvas=canvas;state.ctx=canvas.getContext("2d");state.ctx.setTransform(dpr,0,0,dpr,0,0);
  state.dimensions={w,h,dpr,cx:w/2,cy:h/2+5,r:Math.min(h*.455,w*.455)*state.zoom};
  $("zoomLevel").textContent=state.zoom.toFixed(1)+"×";
  state.staticCanvas=document.createElement("canvas");
  state.staticCanvas.width=canvas.width;state.staticCanvas.height=canvas.height;
  state.staticValid=false;
}
function radius(){return state.dimensions.r;}
function horizonIntersection(a,b){
  const k=a.z/(a.z-b.z);
  let x=a.x+(b.x-a.x)*k,y=a.y+(b.y-a.y)*k;
  const norm=Math.hypot(x,y)||1;
  return {x:x/norm,y:y/norm,z:0};
}
function clipRing(points){
  const result=[];if(!points.length)return result;
  let prev=points[points.length-1];
  for(const cur of points){
    if((prev.z>=0)!=(cur.z>=0))result.push(horizonIntersection(prev,cur));
    if(cur.z>=0)result.push(cur);
    prev=cur;
  }
  return result;
}
function frontStroke(ctx,ring){
  if(ring.length<2)return;
  let prev=ring[ring.length-1],drawing=false;
  ctx.beginPath();
  for(const cur of ring){
    if(prev.z>=0 && cur.z>=0){
      if(!drawing){const q=xy(prev);ctx.moveTo(q.x,q.y);drawing=true;}
      const q=xy(cur);ctx.lineTo(q.x,q.y);
    }else if(prev.z>=0 && cur.z<0){
      const q=xy(horizonIntersection(prev,cur));
      if(!drawing){const p=xy(prev);ctx.moveTo(p.x,p.y);}
      ctx.lineTo(q.x,q.y);drawing=false;
    }else if(prev.z<0 && cur.z>=0){
      const q=xy(horizonIntersection(prev,cur));
      ctx.moveTo(q.x,q.y);const p=xy(cur);ctx.lineTo(p.x,p.y);drawing=true;
    }else drawing=false;
    prev=cur;
  }
  ctx.stroke();
}
function landGeometry(ctx,feature,fill=null,stroke=null){
  const geometry=feature.geometry;if(!geometry)return;
  const polygons=geometry.type==="Polygon"?[geometry.coordinates]:
                 geometry.type==="MultiPolygon"?geometry.coordinates:[];
  for(const poly of polygons){
    for(const path of poly.slice(0,1)){
      if(path.length<3)continue;
      const ring=path.map(v=>proj(v[0],v[1]));
      const clipped=clipRing(ring);
      if(clipped.length>2){
        ctx.beginPath();
        clipped.forEach((p,i)=>{const q=xy(p);i?ctx.lineTo(q.x,q.y):ctx.moveTo(q.x,q.y);});
        ctx.closePath();
        ctx.fillStyle=fill||window.AtlasLayers.countryFill(feature.properties?.name)||"#263b4d";ctx.fill();
      }
      ctx.strokeStyle=stroke||"rgba(225,237,246,.60)";
      ctx.lineWidth=.67;
      frontStroke(ctx,ring);
    }
  }
}
function drawSourceGeometry(ctx,feature,fill,stroke,key,row,hits,opts={}){
  // Separate sourced restriction geometry from the standing country layer.
  // Native GeoJSON polygons, MultiPolygons and open LineStrings are supported;
  // explicit source radius/bounding boxes are normalized in layers.js.
  const geometry=feature.geometry;if(!geometry)return;
  const muted=Boolean(opts?.muted);
  ctx.save();
  if(muted)ctx.globalAlpha=0.40;
  ctx.lineWidth=muted?1.35:2.4;ctx.strokeStyle=stroke;ctx.fillStyle=fill;
  if(geometry.type==="LineString"){
    lineOfGeography(ctx,geometry.coordinates,stroke,muted?1.5:2.6,[6,3]);
    const points=geometry.coordinates.map(v=>proj(v[0],v[1]));
    let minX=Infinity,maxX=-Infinity,minY=Infinity,maxY=-Infinity,visCount=0,sx=0,sy=0,firstPt=null;
    for(let i=0;i<points.length;i++){
      if(points[i].z>0){
        const pt=xy(points[i]);
        if(!firstPt)firstPt=pt;
        minX=Math.min(minX,pt.x);maxX=Math.max(maxX,pt.x);
        minY=Math.min(minY,pt.y);maxY=Math.max(maxY,pt.y);
        sx+=pt.x;sy+=pt.y;visCount++;
      }
      if(i>0&&points[i-1].z>0&&points[i].z>0){
        hits.push({type:"region",key,segment:[xy(points[i-1]),xy(points[i])],
          record:{...row,layerKey:key}});
      }
    }
    if(visCount>0){
      if(Math.max(maxX-minX,maxY-minY)<14){
        const cx=sx/visCount,cy=sy/visCount;
        ctx.beginPath();ctx.arc(cx,cy,8.5,0,Math.PI*2);
        ctx.fill();ctx.setLineDash([4,3]);ctx.stroke();ctx.setLineDash([]);
        hits.push({type:"region",key,center:{x:cx,y:cy},radius:12,
          record:{...row,layerKey:key}});
      }else if(firstPt){
        ctx.beginPath();ctx.arc(firstPt.x,firstPt.y,3,0,Math.PI*2);
        ctx.fillStyle=stroke;ctx.fill();
      }
    }
  }else{
    const polygons=geometry.type==="Polygon"?[geometry.coordinates]:
                   geometry.type==="MultiPolygon"?geometry.coordinates:[];
    for(const poly of polygons){
      if(!Array.isArray(poly)||!poly.length)continue;
      const clipped=poly.map(ring=>clipRing(ring.map(v=>proj(v[0],v[1]))))
        .filter(v=>v.length>=3);
      if(!clipped.length)continue;
      const projected=clipped.map(ring=>ring.map(xy));
      ctx.beginPath();
      for(const ring of projected){
        ring.forEach((pt,i)=>i?ctx.lineTo(pt.x,pt.y):ctx.moveTo(pt.x,pt.y));
        ctx.closePath();
      }
      ctx.fill("evenodd");
      ctx.setLineDash([6,3]);ctx.stroke();ctx.setLineDash([]);
      let minX=Infinity,maxX=-Infinity,minY=Infinity,maxY=-Infinity;
      for(const pt of projected[0]){
        if(pt.x<minX)minX=pt.x;if(pt.x>maxX)maxX=pt.x;
        if(pt.y<minY)minY=pt.y;if(pt.y>maxY)maxY=pt.y;
      }
      const hit={type:"region",key,polygon:projected[0],holes:projected.slice(1),
        record:{...row,layerKey:key}};
      if(Number.isFinite(minX)&&Number.isFinite(minY)&&Math.max(maxX-minX,maxY-minY)<14){
        const cx=(minX+maxX)/2,cy=(minY+maxY)/2;
        ctx.beginPath();ctx.arc(cx,cy,8.5,0,Math.PI*2);
        ctx.fill();ctx.setLineDash([4,3]);ctx.stroke();ctx.setLineDash([]);
        ctx.beginPath();ctx.arc(cx,cy,2.3,0,Math.PI*2);
        ctx.save();ctx.fillStyle=stroke;ctx.fill();ctx.restore();
        hit.center={x:cx,y:cy};hit.radius=12;
      }
      hits.push(hit);
    }
  }
  ctx.restore();
}
function inScreenRing(point,ring){
  if(!ring||ring.length<3)return false;
  let inside=false;
  for(let i=0,j=ring.length-1;i<ring.length;j=i++){
    const a=ring[i],b=ring[j];
    if(((a.y>point.y)!==(b.y>point.y))&&
      point.x<(b.x-a.x)*(point.y-a.y)/(b.y-a.y)+a.x)inside=!inside;
  }
  return inside;
}
function regionHit(item,x,y){
  if(item.center&&Number.isFinite(item.radius)&&
     Math.hypot(item.center.x-x,item.center.y-y)<=item.radius)return true;
  if(item.polygon)
    return inScreenRing({x,y},item.polygon)&&
      !(item.holes||[]).some(ring=>inScreenRing({x,y},ring));
  if(item.segment){
    const [a,b]=item.segment,dx=b.x-a.x,dy=b.y-a.y;
    const span=dx*dx+dy*dy;
    const t=span?clamp(((x-a.x)*dx+(y-a.y)*dy)/span,0,1):0;
    return Math.hypot(a.x+t*dx-x,a.y+t*dy-y)<=8;
  }
  return false;
}
function lineOfGeography(ctx,points,color,width,dash=[]){
  const ring=points.map(x=>proj(x[0],x[1]));
  ctx.strokeStyle=color;ctx.lineWidth=width;ctx.setLineDash(dash);
  // Deliberately open path: do not connect across the dark hemisphere.
  let prev=null, drawing=false;ctx.beginPath();
  for(const p of ring){
    if(p.z>0){
      const q=xy(p);
      if(prev&&prev.z>0&&drawing){ctx.lineTo(q.x,q.y);}
      else{ctx.moveTo(q.x,q.y);drawing=true;}
    }else drawing=false;
    prev=p;
  }
  ctx.stroke();ctx.setLineDash([]);
}
function label(ctx,text,p,color){
  if(!p)return;
  ctx.save();ctx.font="600 10px Segoe UI, sans-serif";ctx.textAlign="center";
  const metrics=ctx.measureText(text),w=metrics.width+13;
  ctx.fillStyle="#0a1c2cdb";ctx.strokeStyle=color;ctx.lineWidth=.8;
  ctx.beginPath();ctx.roundRect(p.x-w/2,p.y-11,w,20,5);ctx.fill();ctx.stroke();
  ctx.fillStyle=color;ctx.fillText(text,p.x,p.y+3);ctx.restore();
}
function paintStatic(){
  const d=state.dimensions, off=state.staticCanvas,c=off.getContext("2d");
  c.setTransform(d.dpr,0,0,d.dpr,0,0);c.clearRect(0,0,d.w,d.h);
  const r=d.r;
  const halo=c.createRadialGradient(d.cx,d.cy,r*.4,d.cx,d.cy,r*1.25);
  halo.addColorStop(0,"#273c51");halo.addColorStop(.8,"#1a2e43");halo.addColorStop(1,"#0a1726");
  c.fillStyle=halo;c.beginPath();c.arc(d.cx,d.cy,r*1.11,0,Math.PI*2);c.fill();
  const sea=c.createRadialGradient(d.cx-r*.35,d.cy-r*.46,r*.08,d.cx,d.cy,r*1.03);
  sea.addColorStop(0,"#273e52");sea.addColorStop(.60,"#172c3e");sea.addColorStop(.92,"#112232");sea.addColorStop(1,"#071522");
  c.fillStyle=sea;c.beginPath();c.arc(d.cx,d.cy,r,0,2*Math.PI);c.fill();
  c.save();c.beginPath();c.arc(d.cx,d.cy,r,0,2*Math.PI);c.clip();
  // Graticule provides orientation; not a claimed geospatial boundary.
  for(let lat=-60;lat<=60;lat+=30){const path=[];for(let lon=-180;lon<=180;lon+=2)path.push([lon,lat]);lineOfGeography(c,path,"#7b9bb123",.6);}
  for(let lon=-180;lon<=180;lon+=30){const path=[];for(let lat=-90;lat<=90;lat+=2)path.push([lon,lat]);lineOfGeography(c,path,"#7b9bb120",.6);}
  if(state.countries)for(const feature of state.countries.features)landGeometry(c,feature);
  // Slight shadow on right edge supplies slate/3D curvature.
  const shade=c.createLinearGradient(d.cx-r,d.cy,d.cx+r,d.cy);
  shade.addColorStop(0,"#07111c10");shade.addColorStop(.51,"#06122104");shade.addColorStop(1,"#050c18ad");
  c.fillStyle=shade;c.fillRect(d.cx-r,d.cy-r,r*2,r*2);
  c.restore();
  c.strokeStyle="#a8c5db71";c.lineWidth=1.3;c.shadowColor="#85aaca55";c.shadowBlur=16;
  c.beginPath();c.arc(d.cx,d.cy,r,0,2*Math.PI);c.stroke();c.shadowBlur=0;
  state.staticValid=true;
}
function storyKeyOf(ev){return String(ev?.story_id||ev?.id||"");}
function storyEventsForKey(key,includePast=true){
  if(!key||!Array.isArray(state.atlas?.globe_events))return [];
  const all=[...selectedGlobeEvents("current"),...(includePast?selectedGlobeEvents("past"):[])];
  const matched=all.filter(ev=>storyKeyOf(ev)===key);
  if(matched.length)return matched;
  return state.atlas.globe_events.filter(ev=>storyKeyOf(ev)===key);
}
function drawLinkedArc(ctx,aLon,aLat,bLon,bLat,color,dashed=true){
  // Interpolate points along the great circle so arcs wrap naturally around the 3D sphere.
  const toVec=(lo,la)=>[Math.cos(la*DEG)*Math.cos(lo*DEG),Math.cos(la*DEG)*Math.sin(lo*DEG),Math.sin(la*DEG)];
  const v1=toVec(aLon,aLat),v2=toVec(bLon,bLat);
  const dot=clamp(v1[0]*v2[0]+v1[1]*v2[1]+v1[2]*v2[2],-1,1);
  const omega=Math.acos(dot);
  const steps=Math.max(12,Math.min(40,Math.ceil(omega*28)));
  const pts=[];
  for(let i=0;i<=steps;i++){
    const t=i/steps;
    let vx,vy,vz;
    if(omega<1e-4){
      vx=v1[0];vy=v1[1];vz=v1[2];
    }else{
      const s=Math.sin(omega),k1=Math.sin((1-t)*omega)/s,k2=Math.sin(t*omega)/s;
      vx=v1[0]*k1+v2[0]*k2;vy=v1[1]*k1+v2[1]*k2;vz=v1[2]*k1+v2[2]*k2;
    }
    const lat=Math.asin(clamp(vz,-1,1))/DEG;
    const lon=Math.atan2(vy,vx)/DEG;
    pts.push([lon,lat]);
  }
  ctx.save();
  lineOfGeography(ctx,pts,color,dashed?1.8:2.2,dashed?[5,4]:[]);
  ctx.restore();
}
function pointJitter(id){
  // Screen-only separation at an identical theater anchor; NOT geocoding.
  let h=0;for(let i=0;i<id.length;i++)h=(h*33+id.charCodeAt(i))>>>0;
  const a=(h%360)*DEG,rad=17+((h>>9)%22);
  return {x:Math.cos(a)*rad,y:Math.sin(a)*rad};
}
function dayWindow(){
  return {start:clamp(state.startDay,state.minDay,state.maxDay),
          end:clamp(state.endDay,state.minDay,state.maxDay)};
}
function activeAor(){
  return window.CAIRN_PROFILE?.getActiveAor?.()||null;
}
function aorAllows(aor,opts){
  if(!aor||typeof window.CAIRN_PROFILE?.matchesAor!=="function")return true;
  return window.CAIRN_PROFILE.matchesAor(aor,opts);
}
function aorBannerHtml(aor, count){
  if(!aor)return "";
  return '<div class="cairn-active-aor-banner" id="atlasAorBanner"><span>AOR: <strong>'+safe(aor.name)+'</strong> ('+count+' shown)</span><button type="button" id="clearAtlasAorBtn">Show Global</button></div>';
}
function temporalBucket(dayVal){
  if(dayVal===null||!(state.maxDay>0&&state.maxDay>=state.minDay))return "current";
  const {start,end}=dayWindow();
  if(dayVal>end)return "future";
  if(dayVal<start)return "past";
  return "current";
}
function currentReports(){
  const aor=activeAor();
  return state.atlas.reports.filter(r=>{
    const d=dayNum(r.date);
    if(d===null||temporalBucket(d)!=="current")return false;
    return aorAllows(aor,{text:[r.title,r.place,r.source,r.case_hint].join(" "),lon:r.lon,lat:r.lat,severity:r.severity||"low",mode:r.source_mode||r.source||""});
  });
}
function pastReports(){
  const aor=activeAor();
  return state.atlas.reports.filter(r=>{
    const d=dayNum(r.date);
    if(d===null||temporalBucket(d)!=="past")return false;
    return aorAllows(aor,{text:[r.title,r.place,r.source,r.case_hint].join(" "),lon:r.lon,lat:r.lat,severity:r.severity||"low",mode:r.source_mode||r.source||""});
  });
}
function selectedGlobeEvents(bucket="current"){
  const list=Array.isArray(state.atlas?.globe_events)?state.atlas.globe_events:[];
  const aor=activeAor();
  return list.filter(e=>{
    if(state.severity!=="all"&&e.severity!==state.severity)return false;
    if($("changedOnly").checked&&!(e.fresh||e.severity==="high"||e.severity==="active"||e.severity==="critical"))return false;
    if(temporalBucket(eventDayNum(e))!==bucket)return false;
    return aorAllows(aor,{text:[e.title,e.category,e.provider,e.detail].join(" "),lon:e.lon,lat:e.lat,severity:e.severity||"low",mode:e.provider||e.category||""});
  });
}
function drawFrame(timestamp){
  if(!state.canvas||!state.atlas||!state.countries)return;
  if(timestamp-state.lastFrame<30){state.animationId=requestAnimationFrame(drawFrame);return;}
  const delta=state.lastFrame?Math.min(64,timestamp-state.lastFrame):33;
  state.lastFrame=timestamp;
  if($("autoRotate").checked&&!state.drag){
    state.lon+=delta*.0025;state.staticValid=false;
  }
  if(!state.staticValid)paintStatic();
  const d=state.dimensions,c=state.ctx;
  c.clearRect(0,0,d.w,d.h);c.drawImage(state.staticCanvas,0,0,d.w,d.h);
  const hits=[];
  window.AtlasLayers.draw(c,visible,lineOfGeography,hits,drawSourceGeometry);
  const fadedHits=[];
  if($("layerReports").checked){
    for(const report of pastReports()){
      const p=visible(report.lon,report.lat);
      if(!p)continue;
      const j=pointJitter(report.id),x=p.x+j.x,y=p.y+j.y;
      c.save();c.globalAlpha=.30;
      c.fillStyle="#9fb1c3";c.strokeStyle="#cad7e380";c.lineWidth=.7;
      c.beginPath();c.arc(x,y,2.7,0,2*Math.PI);c.fill();c.stroke();
      c.restore();
      fadedHits.push({type:"report",x,y,r:6,record:report});
    }
    for(const report of currentReports()){
      const p=visible(report.lon,report.lat);
      if(!p)continue;
      const j=pointJitter(report.id),x=p.x+j.x,y=p.y+j.y;
      c.fillStyle="#bccbd8cf";c.strokeStyle="#eef4fae0";c.lineWidth=.95;
      c.beginPath();c.arc(x,y,3.9,0,2*Math.PI);c.fill();c.stroke();
      hits.push({type:"report",x,y,r:7.5,record:report});
    }
  }
  const occupied=[];
  if($("layerGlobalSignals")?.checked){
    const activeHighlightStory=state.selectionType==="globe_event"?state.selectedStory:null;
    const hoverHighlightStory=state.hoveredStory&&state.hoveredStory!==activeHighlightStory?state.hoveredStory:null;
    const drawHighlightRing=(x,y,r,col,isPrimary=true)=>{
      c.save();
      c.strokeStyle=isPrimary?"#7fd4ff":"#ffd166";
      c.lineWidth=isPrimary?2.6:1.9;
      c.shadowColor=isPrimary?"#7fd4ff":"#ffd166";
      c.shadowBlur=isPrimary?14:8;
      c.beginPath();c.arc(x,y,r+4.5,0,2*Math.PI);c.stroke();
      c.shadowBlur=0;
      c.strokeStyle=col;c.lineWidth=1.4;
      c.beginPath();c.arc(x,y,r+1.5,0,2*Math.PI);c.stroke();
      c.restore();
    };
    const drawStoryLinks=(storyKey,col,dashed)=>{
      if(!storyKey)return;
      const peers=storyEventsForKey(storyKey,true).filter(ev=>Number.isFinite(ev.lon)&&Number.isFinite(ev.lat));
      if(peers.length<2)return;
      for(let i=0;i<peers.length-1;i++){
        drawLinkedArc(c,peers[i].lon,peers[i].lat,peers[i+1].lon,peers[i+1].lat,col,dashed);
      }
    };
    if(hoverHighlightStory)drawStoryLinks(hoverHighlightStory,"rgba(255,209,102,0.58)",true);
    if(activeHighlightStory)drawStoryLinks(activeHighlightStory,"rgba(127,212,255,0.85)",true);
    // Pre-window events fade into small light-grey reporting dots; future ones stay hidden.
    for(const ev of selectedGlobeEvents("past")){
      const p=visible(ev.lon,ev.lat);if(!p)continue;
      const sKey=storyKeyOf(ev);
      const sel=Boolean(activeHighlightStory&&sKey===activeHighlightStory);
      const hov=Boolean(hoverHighlightStory&&sKey===hoverHighlightStory);
      const j=pointJitter(ev.id);
      const x=p.x+(ev.coordinate_precision?.includes("centroid")?j.x*0.14:0);
      const y=p.y+(ev.coordinate_precision?.includes("centroid")?j.y*0.14:0);
      c.save();c.globalAlpha=sel?1:(hov?.85:.32);
      c.fillStyle=sel?(colors[ev.severity]||"#7fd4ff"):"#9eb0c2";
      c.strokeStyle=sel?"#7fd4ff":"#d2e0ed88";c.lineWidth=sel?2:.8;
      c.beginPath();c.arc(x,y,sel?6.5:2.9,0,2*Math.PI);c.fill();c.stroke();
      c.restore();
      if(sel)drawHighlightRing(x,y,6.5,colors[ev.severity]||"#7fd4ff",true);
      else if(hov)drawHighlightRing(x,y,4.8,"#ffd166",false);
      fadedHits.push({type:"globe_event",x,y,r:sel?10:6.5,record:ev});
    }
    const reduced=window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    for(const ev of selectedGlobeEvents("current")){
      const p=visible(ev.lon,ev.lat);if(!p)continue;
      const col=colors[ev.severity]||colors.low;
      const sKey=storyKeyOf(ev);
      const sel=Boolean(activeHighlightStory&&sKey===activeHighlightStory);
      const hov=Boolean(hoverHighlightStory&&sKey===hoverHighlightStory);
      const isCrisis=String(ev.id||"").startsWith("emergent:")&&(ev.severity==="critical"||ev.severity==="active");
      const j=pointJitter(ev.id);
      const x=p.x+(isCrisis?0:(ev.coordinate_precision?.includes("centroid")?j.x*0.14:0));
      const y=p.y+(isCrisis?0:(ev.coordinate_precision?.includes("centroid")?j.y*0.14:0));
      const r=sel?9.5:(hov?8.6:(isCrisis?8.2:(ev.severity==="low"?(state.severity==="low"?5.2:3.0):(ev.severity==="watch"?5.8:7.4))));
      c.save();
      if(ev.severity==="low"&&!sel&&!hov&&state.severity!=="low")c.globalAlpha=.32;
      if((sel||isCrisis||ev.fresh||ev.severity==="high"||ev.severity==="active"||ev.severity==="critical")&&(ev.severity!=="low"||sel)&&!reduced){
        const phase=((timestamp/(isCrisis||sel?1650:2000))%1);
        c.beginPath();c.arc(x,y,r+2+phase*(isCrisis||sel?20:14),0,2*Math.PI);
        c.strokeStyle=sel?"#7fd4ff":col;c.globalAlpha=(isCrisis||sel?.72:.48)*(1-phase);c.lineWidth=isCrisis||sel?1.8:1.3;c.stroke();
        c.globalAlpha=1;
      }
      if(isCrisis){
        c.shadowBlur=sel?18:10;c.shadowColor=sel?"#7fd4ff":col;
        c.fillStyle="#0d1b28";c.strokeStyle=sel?"#7fd4ff":col;c.lineWidth=sel?3:2.1;
        c.beginPath();c.arc(x,y,r+2.4,0,2*Math.PI);c.fill();c.stroke();
        c.fillStyle=col;c.beginPath();c.arc(x,y,r-2.5,0,2*Math.PI);c.fill();
        c.shadowBlur=0;
        const shortLoc=(ev.title||"").split(":")[0].split("—")[0].split("(")[0].trim().slice(0,18);
        const tagTxt=shortLoc+" · "+(ev.severity==="critical"?"Critical":"Active");
        c.font="700 10.5px Segoe UI, system-ui";c.textAlign="left";
        const tw=c.measureText(tagTxt).width+12;
        const right=x+tw+20<d.w;
        const lx=right?x+13:x-tw-13;
        const ly=y-10;
        const rect={x:lx,y:ly,w:tw,h:19};
        const overlaps=occupied.some(q=>!(rect.x>q.x+q.w+4||rect.x+rect.w+4<q.x||rect.y>q.y+q.h+4||rect.y+rect.h+4<q.y));
        if(!overlaps&&ly>=6&&ly+19<=d.h-8){
          occupied.push(rect);
          c.fillStyle="rgba(16,24,36,.92)";c.strokeStyle=col;c.lineWidth=1;
          c.beginPath();c.roundRect(rect.x,rect.y,rect.w,rect.h,5);c.fill();c.stroke();
          c.fillStyle="#f4f8fc";c.fillText(tagTxt,rect.x+6,rect.y+13.5);
        }
      }else{
        c.fillStyle=col;c.strokeStyle=sel?"#7fd4ff":"#091826";c.lineWidth=sel?2.5:1.1;
        c.beginPath();c.arc(x,y,r,0,2*Math.PI);c.fill();c.stroke();
      }
      c.restore();
      if(sel)drawHighlightRing(x,y,isCrisis?r+2.4:r,col,true);
      else if(hov)drawHighlightRing(x,y,isCrisis?r+2.4:r,"#ffd166",false);
      hits.push({type:"globe_event",x,y,r:Math.max(9,r+4),record:ev});
    }
  }
  // Hit-test live global signals before grey report dots.
  state.hitTargets=hits.filter(h=>h.type==="globe_event").concat(
    hits.filter(h=>h.type==="report"),fadedHits,hits.filter(h=>h.type==="layer"),
    hits.filter(h=>h.type==="region"));
  state.animationId=requestAnimationFrame(drawFrame);
}
function updateDates(){
  const today=Math.max(dayNum(state.atlas.asof)||0,dayNum(state.atlas.generated_at)||0)||Math.floor(Date.now()/86400000);
  const floorDay=today-89;
  const reportDates=state.atlas.reports.map(x=>dayNum(x.date)).filter(x=>x!==null&&x<=today&&x>=floorDay);
  const eventDates=(Array.isArray(state.atlas.globe_events)?state.atlas.globe_events:[])
    .map(eventDayNum).filter(x=>x!==null&&x<=today&&x>=floorDay);
  const evidence=[...reportDates,...eventDates];
  state.minDay=Math.max(floorDay,Math.min(today,...evidence));
  state.maxDay=today;
  state.endDay=today;
  state.startDay=Math.max(state.minDay,today-6);
  const maximum=String(Math.max(1,today-state.minDay));
  for(const id of ["timeStart","timeEnd"]){
    const slider=$(id);slider.min="0";slider.max=maximum;slider.step="1";
  }
  const counts={};
  for(const d of evidence){counts[d]=(counts[d]||0)+1;}
  const maxDayCount=Math.max(1,...Object.values(counts));
  const hist=$("eventDensity");hist.replaceChildren();
  const range=Math.max(1,state.maxDay-state.minDay);
  for(const [day,n] of Object.entries(counts)){
    const bar=document.createElement("span");
    bar.style.left=((Number(day)-state.minDay)/range*100)+"%";
    bar.style.height=clamp(3+Math.round((n/maxDayCount)*9),3,12)+"px";
    hist.appendChild(bar);
  }
  $("timelineStart").textContent=shortDay(state.minDay);
  $("timelineEnd").textContent=shortDay(state.maxDay);
  updateTimeline();
}
function updateTimeline(){
  const w=dayWindow(),extent=Math.max(1,state.maxDay-state.minDay);
  const left=(w.start-state.minDay)/extent*100;
  const right=(w.end-state.minDay)/extent*100;
  $("timeStart").value=String(w.start-state.minDay);
  $("timeEnd").value=String(w.end-state.minDay);
  const selection=$("timeSelection");
  selection.style.left=left+"%";
  selection.style.width=Math.max(0,right-left)+"%";
  selection.setAttribute("aria-valuemin","0");
  selection.setAttribute("aria-valuemax",String(state.maxDay-state.minDay-(w.end-w.start)));
  selection.setAttribute("aria-valuenow",String(w.start-state.minDay));
  selection.setAttribute("aria-valuetext",shortDay(w.start)+" through "+shortDay(w.end));
  $("timeStart").setAttribute("aria-valuetext",shortDay(w.start));
  $("timeEnd").setAttribute("aria-valuetext",shortDay(w.end));
  $("selectedStart").textContent="From "+shortDay(w.start);
  $("selectedEnd").textContent="Through "+shortDay(w.end);
  $("timelineCaption").textContent=shortDay(w.start)+" — "+shortDay(w.end)+" (UTC source dates)";
  const days=w.end-w.start+1;
  $("windowLabel").textContent=days+" calendar day"+(days===1?"":"s")+
    (state.windowDays==="custom"?" · Custom selection":" · "+(state.windowDays==="all"?"90d max window":"Preset window"))+
    " · Drag the blue bar to move it";
  const n=currentReports().length;
  const sigN=selectedGlobeEvents().length;
  $("visibleCount").textContent=n+" dated reports"+(sigN?" · "+sigN+" signals":"")+" visible";
  $("stepBack").disabled=w.start<=state.minDay;
  $("stepForward").disabled=w.end>=state.maxDay;
  for(const b of document.querySelectorAll("#timeWindows button"))
    b.classList.toggle("active",b.dataset.days===String(state.windowDays));
  state.staticValid=false;
  window.AtlasLayers?.setTimeWindow?.({startDay:w.start,endDay:w.end,maxDay:state.maxDay});
  updateWatchlist();
}
function setWindow(w){
  state.windowDays=String(w);
  if(w==="all"){
    state.startDay=state.minDay;
    state.endDay=state.maxDay;
  }else{
    const days=Math.max(1,Math.floor(Number(w)||1));
    state.startDay=Math.max(state.minDay,state.endDay-days+1);
  }
  updateTimeline();
}
function shiftWindow(days){
  if(!Number.isFinite(days)||!days)return;
  const span=state.endDay-state.startDay;
  const start=clamp(state.startDay+Math.round(days),state.minDay,state.maxDay-span);
  state.startDay=start;state.endDay=start+span;
  updateTimeline();
}
function bindTimeRange(){
  $("timeStart").addEventListener("input",e=>{
    state.startDay=Math.min(state.endDay,state.minDay+Number(e.target.value));
    state.windowDays="custom";updateTimeline();
  });
  $("timeEnd").addEventListener("input",e=>{
    state.endDay=Math.max(state.startDay,state.minDay+Number(e.target.value));
    state.windowDays="custom";updateTimeline();
  });
  const bar=$("timeSelection");
  bar.addEventListener("pointerdown",e=>{
    if(e.button!==0)return;
    e.preventDefault();
    state.rangeDrag={x:e.clientX,start:state.startDay,end:state.endDay};
    bar.setPointerCapture(e.pointerId);
  });
  bar.addEventListener("pointermove",e=>{
    if(!state.rangeDrag)return;
    const width=$("timeRange").getBoundingClientRect().width;
    const total=state.maxDay-state.minDay;
    const delta=Math.round((e.clientX-state.rangeDrag.x)/Math.max(1,width)*total);
    const span=state.rangeDrag.end-state.rangeDrag.start;
    state.startDay=clamp(state.rangeDrag.start+delta,state.minDay,state.maxDay-span);
    state.endDay=state.startDay+span;
    updateTimeline();
  });
  const finish=()=>{state.rangeDrag=null;};
  bar.addEventListener("pointerup",finish);
  bar.addEventListener("pointercancel",finish);
  bar.addEventListener("lostpointercapture",finish);
  bar.addEventListener("keydown",e=>{
    let step=0;
    if(e.key==="ArrowLeft"||e.key==="ArrowDown")step=-1;
    if(e.key==="ArrowRight"||e.key==="ArrowUp")step=1;
    if(e.key==="PageDown")step=-7;
    if(e.key==="PageUp")step=7;
    if(e.key==="Home")step=state.minDay-state.startDay;
    if(e.key==="End")step=state.maxDay-state.endDay;
    if(step){
      e.preventDefault();
      shiftWindow(step);
    }
  });
}
function frictionCase(id){return (state.friction?.cases||[]).find(c=>c.id===id)||null;}
function frictionIsReview(id){
  const f=frictionCase(id);
  // A novel source alone is an investigative record, not an executive change.
  return !!f&&f.executive_eligible===true;
}
function frictionSources(c){
  const rows=(c?.source_evidence||[]).slice(0,5);
  if(!rows.length)return '<p class="sub">No new source record passed the change-detection gate.</p>';
  return '<p><b>Evidence and source clocks:</b></p><ul>'+rows.map(r=>
    '<li>'+(safeUrl(r.url)?'<a href="'+safe(r.url)+'" target="_blank" rel="noopener noreferrer">'+safe(r.title)+'</a>':safe(r.title))+
    '<span class="sub"> · '+safe(r.family)+' · original event '+safe(r.event_at||"not dated")+
    ' · captured '+safe(r.first_seen_at||"unknown")+'</span></li>').join("")+'</ul>';
}
function select(h,type="hotspot"){
  if(type==="layer"||type==="region"){window.AtlasLayers.show(h,h.layerKey);return;}
  state.selected=h.id;state.selectionType=type;
  state.selectedStory=type==="globe_event"?storyKeyOf(h):null;
  if(type==="hotspot"){
    rememberCase(h.id);
    state.lon=h.lon;state.lat=clamp(h.lat*.55,-55,65);state.staticValid=false;
  }
  const panel=$("selectedDetail");panel.hidden=false;
  if(type==="hotspot"){
    const link='<a href="ops/">Full source-linked decision brief →</a>';
    const f=frictionCase(h.id);
    const frictionDetail=f?'<div class="friction-detail"><h4>'+
      (f.executive_eligible===true?'Early indicator assessment':'Investigatory source context')+
      ' · Shadow mode</h4>'+
      '<p><b>What changed:</b> '+safe(f.what_changed)+'</p>'+
      '<p><b>Why this matters:</b> '+safe(f.so_what)+'</p>'+
      '<p><b>Baseline comparison:</b> '+safe(f.baseline_context||"Not yet characterized")+'</p>'+
      '<p><b>Materiality basis:</b> '+safe(f.materiality_rationale||"Not assessed")+'</p>'+
      '<p><b>Evidence against / uncertainties:</b> '+safe(f.counter_evidence||"Not yet assessed")+'</p>'+
      '<p><b>Conventional comparison:</b> '+safe(f.traditional_contrast||"No current cross-check")+'</p>'+
      '<p><b>Alternative:</b> '+safe(f.alternative)+'</p>'+
      '<p><b>Next observable signpost:</b> '+safe(f.next_signpost)+'</p>'+
      '<p class="sub">Collection gaps: '+safe((f.coverage_gaps||[]).join(", ")||"None declared")+
      '. No automatic change to standing severity.</p>'+frictionSources(f)+'</div>':'';
    panel.innerHTML=
      '<div class="detail-top"><div><h3>'+safe(h.name)+'</h3><span class="severity-tag '+safe(h.severity)+'">'+safe(h.state)+'</span></div>'+
      '<button class="detail-close" aria-label="Close detail" type="button">×</button></div>'+
      '<p><b>Scenario:</b> '+safe(h.scenario)+'</p>'+
      (h.what_changed?'<p><b>Observed change:</b> '+safe(h.what_changed)+'</p>':'')+
      '<p><b>So what:</b> '+safe(h.so_what||h.description)+'</p>'+
      '<p><b>Next signpost:</b> '+safe(h.next)+'</p>'+
      (h.new_analyst_lead?'<p><b>Unreviewed OSINT lead:</b> '+safe(h.new_analyst_lead_summary)+'</p>':'')+
      frictionDetail+link+
      '<a class="detail-hyp-link" href="hypotheses.html?id='+encodeURIComponent(h.id)+'">Open in Hypotheses →</a>'+
      '<details class="meta-drill"><summary>Alternative explanation &amp; metadata</summary>'+
      '<p><b>Alternative:</b> '+safe(h.alternative)+'</p>'+
      '<p><b>Location precision:</b> '+safe(h.area)+' · '+safe(h.coordinate_precision)+'</p>'+
      '<p><b>Standing snapshot:</b> '+safe(h.baseline_asof)+' · '+safe(h.review_status)+'</p></details>';
  }else if(type==="globe_event"){
    const source=safeUrl(h.url)?'<a href="'+safe(h.url)+'" target="_blank" rel="noopener noreferrer">Open lead source →</a>':'Source link unavailable';
    const qHint=(h.title||"").replace(/^GPSJam\s+/i,"").replace(/^OONI\s+[A-Z]{2}\s+/i,"").split(/[:—-]/)[0].trim();
    const radarHref='hypotheses.html?view=radar&q='+encodeURIComponent(qHint);
    const hypHref='hypotheses.html?view=situations&q='+encodeURIComponent(qHint);
    const peers=storyEventsForKey(storyKeyOf(h),true).filter(ev=>Number.isFinite(ev.lon)&&Number.isFinite(ev.lat));
    const linkedLabels=Array.isArray(h.linked_countries)&&h.linked_countries.length?h.linked_countries:[];
    const linkedHtml=peers.length>1?'<div class="detail-linked-locs"><strong>Linked locations ('+peers.length+' markers highlighted):</strong> '+
      peers.map((peer,idx)=>'<button type="button" class="linked-loc-pill'+(peer.id===h.id?' active':'')+'" data-lon="'+peer.lon+'" data-lat="'+peer.lat+'" data-peer-id="'+safe(peer.id)+'">'+safe(linkedLabels[idx]||("Location "+(idx+1)))+'</button>').join(" ")+'</div>':'';
    const newsItems=(Array.isArray(h.related_news)?h.related_news:[]).filter(n=>safeUrl(n?.url));
    const newsHtml=newsItems.length?'<div class="detail-news-box"><strong>Latest reporting &amp; sources</strong><ul class="detail-news-list">'+
      newsItems.slice(0,5).map(n=>'<li><a href="'+safe(n.url)+'" target="_blank" rel="noopener noreferrer">'+safe(n.title||n.url)+'</a>'+
      (n.origin?'<span> · '+safe(n.origin)+'</span>':'')+'</li>').join("")+'</ul></div>':'';
    panel.innerHTML='<div class="detail-top"><div><h3>'+safe(h.title)+'</h3><span class="severity-tag '+safe(h.severity||"low")+'">'+safe(h.tier_label||"Other signals")+'</span></div>'+
      '<button class="detail-close" aria-label="Close detail" type="button">×</button></div>'+
      linkedHtml+
      '<p>'+safe(h.detail||"Unreviewed source observation.")+'</p>'+newsHtml+
      '<div class="detail-actions-row">'+source+' <a class="detail-hyp-link" href="'+hypHref+'">Open in Hypotheses →</a> <a class="detail-hyp-link" href="'+radarHref+'">See all news checks →</a></div>'+
      '<details class="meta-drill"><summary>Metadata &amp; timestamps</summary>'+
      '<p><b>Category:</b> '+safe(humanTag(h.category||"Live signal"))+' · <b>Provider:</b> '+safe(humanTag(h.provider||"source"))+'</p>'+
      '<p><b>Observed:</b> '+safe(h.observed_at||"time not supplied")+' · <b>Geolocation:</b> '+safe(h.coordinate_precision||"Source-declared location")+'</p></details>';
    panel.querySelectorAll(".linked-loc-pill").forEach(btn=>{
      btn.addEventListener("click",()=>{
        const lo=Number(btn.dataset.lon),la=Number(btn.dataset.lat);
        if(Number.isFinite(lo)&&Number.isFinite(la))centerOnPosition(lo,la);
        const matchPeer=peers.find(p=>p.id===btn.dataset.peerId);
        if(matchPeer){
          state.selected=matchPeer.id;
          panel.querySelectorAll(".linked-loc-pill").forEach(b=>b.classList.toggle("active",b===btn));
        }
      });
    });
  }else{
    const source=safeUrl(h.url)?'<a href="'+safe(h.url)+'" target="_blank" rel="noopener noreferrer">Open original source →</a>':'Source link unavailable';
    panel.innerHTML='<div class="detail-top"><h3>'+safe(h.title)+'</h3><button class="detail-close" aria-label="Close detail" type="button">×</button></div>'+
      '<p>'+safe(h.detail)+'</p>'+source+
      '<details class="meta-drill"><summary>Metadata &amp; source details</summary>'+
      '<p><b>Date:</b> '+safe(h.date)+' · <b>Category:</b> '+safe(h.category)+' · <b>Assessment:</b> '+safe(h.assessment)+'</p>'+
      '<p><b>Geolocation:</b> '+safe(h.location_precision)+' · <b>Source:</b> '+safe(h.source)+' (Single source root)</p></details>';
  }
  panel.querySelector(".detail-close").addEventListener("click",()=>{panel.hidden=true;if(state.selectionType==="hotspot")forgetCase();state.selected=null;state.selectedStory=null;updateWatchlist();});
  updateWatchlist();
}
function validFriction(value){
  return !!value&&value.schema_version===1&&value.shadow_mode===true&&
    Array.isArray(value.cases)&&value.cases.length<=100&&
    value.cases.every(c=>c&&typeof c.id==="string"&&typeof c.triage==="string");
}
function renderFriction(){
  const f=state.friction;
  const summary=$("frictionSummary"),time=$("frictionTime");
  const list=$("frictionHighlights"),expand=$("frictionExpand");
  if(!summary||!time||!list||!expand)return;
  if(!validFriction(f)){
    summary.textContent="Structural-friction briefing unavailable.";
    time.textContent="Coverage unavailable.";
    list.replaceChildren();expand.hidden=true;return;
  }
  const stamp=Date.parse(f.generated_at||"");
  const age=Number.isFinite(stamp)?(Date.now()-stamp)/3600000:Infinity;
  const fresh=age>=0&&age<=3&&f.fresh_snapshot!==false;
  const gaps=Array.isArray(f.coverage_gaps)?f.coverage_gaps:[];
  const review=f.cases.filter(c=>c.executive_eligible===true);
  const investigatory=f.cases.filter(c=>["multi_stream_review","source_review","baseline_review"].includes(c.triage)&&!c.executive_eligible);
  summary.textContent=f.executive_summary||(review.length?review.length+" early indicator(s)":investigatory.length+" investigatory leads");
  const skill=f.validation?.status||"not_estimable";
  time.textContent=(fresh?"Source briefing: ":"STALE SOURCE BRIEFING: ")+
    (f.generated_at||"unknown")+" · "+state.frictionRemoteStatus+
    " · "+(gaps.length?"Gaps: "+gaps.join(", "):"Monitored feeds reported")+
    " · Skill: "+(skill==="not_estimable"?"not estimable":"descriptive only");
  const shown=state.frictionShowAll?f.cases:review.slice(0,3);
  if(!shown.length){
    list.innerHTML='<div class="friction-highlight"><span class="sub">No promoted indicators; '+investigatory.length+' investigatory leads.</span></div>';
  }else{
    list.innerHTML=shown.map(c=>
      '<div class="friction-highlight"><strong>'+safe(c.title)+'</strong>'+
      '<span class="sub">'+safe(c.executive_eligible?'Multi-source signal':'Early lead')+'</span>'+
      '<span class="sub"><b>Change:</b> '+safe(c.what_changed)+'</span>'+
      '<span class="sub"><b>So what:</b> '+safe(c.so_what)+'</span>'+
      '<span class="sub"><b>Next signpost:</b> '+safe(c.next_signpost)+'</span></div>').join("");
  }
  expand.hidden=!f.cases.length;
  expand.textContent=state.frictionShowAll?"Collapse":"All ("+f.cases.length+")";
  expand.setAttribute("aria-expanded",state.frictionShowAll?"true":"false");
  $("frictionBriefing").classList.toggle("expanded",state.frictionShowAll);
}
async function refreshFriction(){
  const url=state.atlas?.friction_live_url;
  if(!safeUrl(url))return;
  try{
    const opts={cache:"no-store"};
    if(typeof AbortSignal!=="undefined"&&typeof AbortSignal.timeout==="function")
      opts.signal=AbortSignal.timeout(12000);
    const response=await fetch(url,opts);
    if(!response.ok)throw Error("source status "+response.status);
    const fresh=await response.json();
    if(!validFriction(fresh))throw Error("invalid source schema");
    const before=Date.parse(state.friction?.generated_at||"");
    const after=Date.parse(fresh.generated_at||"");
    if(!Number.isFinite(after))throw Error("missing generation timestamp");
    if(!Number.isFinite(before)||after>=before){
      state.friction=fresh;
      state.frictionRemoteStatus="public evidence branch snapshot";
      renderFriction();updateWatchlist();updateKpis();
    }else{
      state.frictionRemoteStatus="site snapshot is newer than public branch";
      renderFriction();
    }
  }catch(error){
    state.frictionRemoteStatus="static fallback (live source unavailable)";
    renderFriction();
  }
}
/* Unified global behavioral discovery, read-only shadow-mode source evidence.
 * Never infer an incident point, approved warning, foreign actor or attack date.
 */
function validReportRelations(value){
  if(value==null)return true; // Older published source snapshots
  const statuses=["shared_source_document_unreviewed",
    "possible_same_source_story_unreviewed",
    "possible_same_event_unreviewed","related_reporting_unreviewed"];
  return value.schema==="aiba.report-event-resolution-shadow.v1"&&
    value.status==="unreviewed_report_relationships_only"&&
    value.source_independence_unverified===true&&
    value.reporting_origins_are_not_event_locations===true&&
    value.not_a_preparations_sensor_or_warning===true&&
    value.automatic_alerts_created===0&&
    value.automatic_severity_changes===0&&value.forecast_probability===null&&
    Number.isInteger(value.records_examined)&&value.records_examined>=0&&
    Number.isInteger(value.eligible_event_reporting_records)&&
    Number.isInteger(value.routine_notice_market_or_measurement_records_excluded_from_text_event_matching)&&
    value.eligible_event_reporting_records+
      value.routine_notice_market_or_measurement_records_excluded_from_text_event_matching===
      value.records_examined&&
    Array.isArray(value.candidate_groups)&&value.candidate_groups.length<=20&&
    value.candidate_groups.every(g=>g&&statuses.includes(g.status)&&
      g.independent_corroboration_established===false&&
      g.warning_level_change===false&&
      g.reporting_origin_used_as_event_site===false&&
      Array.isArray(g.source_reports)&&g.source_reports.length>=2&&
      g.source_reports.length<=8&&g.source_reports.every(x=>
        x&&x.status==="unreviewed_source_report"));
}
function validBehavior(value){
  return !!value&&value.schema==="aiba.behavioral-convergence-shadow.v1"&&
    value.status==="read_only_shadow_evidence"&&
    value.approved_warning_count===0&&value.automated_severity_changes===0&&
    value.forecast_probability==null&&value.source_continuity_proven===false&&
    value.map_coordinates_inferred===false&&
    typeof value.source_generated_at==="string"&&
    Array.isArray(value.review_groups)&&value.review_groups.length<=25&&
    value.review_groups.every(g=>g&&g.status==="cross_family_cooccurrence_unreviewed"&&g.warning_level_change===false)&&
    Array.isArray(value.new_single_source_leads)&&value.new_single_source_leads.length<=50&&
    value.new_single_source_leads.every(l=>l&&l.status==="single_source_unreviewed")&&
    (value.discovery_visibility==null||(
      value.discovery_visibility.schema==="aiba.behavioral-discovery-visibility.v1"&&
      value.discovery_visibility.source_coverage_is_globally_complete===false))&&
    (value.recent_source_observations==null||(
      Array.isArray(value.recent_source_observations)&&
      value.recent_source_observations.length<=24&&
      value.recent_source_observations.every(l=>l&&
        l.status==="recent_source_observation_unreviewed"&&
        Number.isFinite(Date.parse(l.first_observed_at)))))&&
    validReportRelations(value.report_relationships)&&
    typeof value.collection_coverage==="object"&&value.collection_coverage!==null;
}
function normalizeLiveBehavior(raw){
  // Existing source-separated fusion output, never an approved warning.
  if(!raw||raw.schema!=="aiba.behavioral-convergence-shadow.v1"||
     raw.approved_warning_count!==0||raw.automated_severity_changes!==0||
     raw.forecast_probability!=null||raw.prediction_horizon!=null||
     !Array.isArray(raw.review_groups)||raw.review_groups.length>25||
     !Array.isArray(raw.new_single_source_leads)||raw.new_single_source_leads.length>50||
     !raw.collection_coverage||typeof raw.collection_coverage!=="object"||
     Array.isArray(raw.collection_coverage)||Object.keys(raw.collection_coverage).length>30)
    return null;
  const vis=raw.discovery_visibility;
  const recent=raw.recent_source_observations;
  if(vis!=null || recent!=null){
    if(!vis||vis.schema!=="aiba.behavioral-discovery-visibility.v1"||
       vis.source_coverage_is_globally_complete!==false||
       vis.new_or_collocated_not_same_as_verified_threat!==true||
       !Array.isArray(recent)||recent.length>24||
       vis.recent_observations_sampled!==recent.length ||
       !["latest_registry_record_count","latest_registry_newly_observed_count",
         "recent_unique_record_count_72h","recent_unlocated_count_72h",
         "latest_unlocated_record_count",
         "shared_exact_geography_keys_across_behavior_families"].every(
           key=>Number.isInteger(vis[key])&&vis[key]>=0&&vis[key]<=100000) ||
       recent.some(x=>!x||x.status!=="recent_source_observation_unreviewed"))
      return null;
  }
  const at=Date.parse(raw.generated_at||"");
  const registryAt=Date.parse(raw.registry_asof||"");
  if(!Number.isFinite(at)||!Number.isFinite(registryAt)||
      !/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$/.test(raw.generated_at)||
      !/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$/.test(raw.registry_asof)||
      at>Date.now()+120000||at<registryAt||at-registryAt>900000)return null;
  const groupTotal=raw.review_groups_count_total;
  const leadTotal=raw.new_single_source_count_total;
  if(!Number.isInteger(groupTotal)||groupTotal<raw.review_groups.length||groupTotal>100000||
     !Number.isInteger(leadTotal)||leadTotal<raw.new_single_source_leads.length||leadTotal>100000)return null;
  for(const g of raw.review_groups){
    if(!g||g.status!=="cross_family_cooccurrence_unreviewed"||
       g.warning_level_change!==false||!Array.isArray(g.distinct_source_families)||
       g.distinct_source_families.length<2||!Array.isArray(g.source_links)||
       Date.parse(g.last_observed_at||"")>at)return null;
  }
  for(const l of raw.new_single_source_leads){
    if(!l||l.status!=="single_source_unreviewed"||
       Date.parse(l.first_observed_at||"")>at)return null;
  }
  const limited=v=>typeof v==="string"?v.slice(0,800):"";
  const geo=v=>({
    label:limited(v?.label||"Location not verified"),
    scope_key:limited(v?.key||"")||null,
    precision:limited(v?.precision||"not_geocoded"),
    verified_iso:v?.verified_iso===true,
    // Deliberately omit lat/lon even where another upstream field contains
    // a centroid. A source-defined region is NOT a verified incident point.
  });
  const groups=raw.review_groups.map(g=>({
    id:limited(g.id),geography:geo(g.geography),status:g.status,
    warning_level_change:false,assessment:limited(g.assessment),
    source_family_count:Number(g.source_family_count)||g.distinct_source_families.length,
    distinct_source_families:g.distinct_source_families.slice(0,12).map(limited),
    distinct_provider_count:Number(g.distinct_provider_count)||0,
    source_root_count:Number(g.source_root_count)||0,
    first_observed_at:limited(g.first_observed_at),
    last_observed_at:limited(g.last_observed_at),
    source_links:g.source_links.slice(0,12).map(x=>({
      url:safeUrl(x?.url),provider:limited(x?.provider),family:limited(x?.family),
      first_observed_at:limited(x?.first_observed_at),
      published_at:limited(x?.published_at),
    })),
  }));
  const leads=raw.new_single_source_leads.map(l=>({
    observation_id:limited(l.observation_id),title:limited(l.title),
    source_family:limited(l.source_family),source_url:safeUrl(l.source_url),
    first_observed_at:limited(l.first_observed_at),
    source_published_at:limited(l.source_published_at),
    geography:geo(l.geography),
    requires_geolocation:l.requires_geolocation===true,
    status:"single_source_unreviewed",
  }));
  const safeRecent=Array.isArray(recent)?recent.map(l=>({
    observation_id:limited(l.observation_id),title:limited(l.title),
    source_family:limited(l.source_family),provider:limited(l.provider),
    source_url:safeUrl(l.source_url),
    first_observed_at:limited(l.first_observed_at),
    source_published_at:limited(l.source_published_at),
    geography:geo(l.geography),
    requires_geolocation:l.requires_geolocation===true,
    status:"recent_source_observation_unreviewed",
  })):[];
  if(safeRecent.some(l=>!Number.isFinite(Date.parse(l.first_observed_at))||
       Date.parse(l.first_observed_at)>at))return null;
  const safeVis=vis?{
    schema:"aiba.behavioral-discovery-visibility.v1",
    latest_registry_record_count:vis.latest_registry_record_count,
    latest_registry_newly_observed_count:vis.latest_registry_newly_observed_count,
    recent_unique_record_count_72h:vis.recent_unique_record_count_72h,
    recent_unlocated_count_72h:vis.recent_unlocated_count_72h,
    latest_unlocated_record_count:vis.latest_unlocated_record_count,
    shared_exact_geography_keys_across_behavior_families:
      vis.shared_exact_geography_keys_across_behavior_families,
    recent_observations_sampled:safeRecent.length,
    exact_geography_match_required_for_cross_family:true,
    new_this_collection_required_for_cross_family_nomination:true,
    source_coverage_is_globally_complete:false,
  }:null;
  let relationship=null;
  const incoming=raw.report_relationships;
  if(incoming!=null){
    if(!incoming||incoming.schema!=="aiba.report-event-resolution-shadow.v1"||
       incoming.status!=="unreviewed_report_relationships_only"||
       incoming.source_independence_unverified!==true||
       incoming.reporting_origins_are_not_event_locations!==true||
       incoming.not_a_preparations_sensor_or_warning!==true||
       incoming.automatic_alerts_created!==0||
       incoming.automatic_severity_changes!==0||
       incoming.forecast_probability!=null||
       !Array.isArray(incoming.candidate_groups)||incoming.candidate_groups.length>20)return null;
    const statusSet=["shared_source_document_unreviewed",
      "possible_same_source_story_unreviewed",
      "possible_same_event_unreviewed","related_reporting_unreviewed"];
    const safeCandidates=[];
    for(const g of incoming.candidate_groups){
      if(!g||!statusSet.includes(g.status)||
         g.independent_corroboration_established!==false||
         g.warning_level_change!==false||
         g.reporting_origin_used_as_event_site!==false||
         !Array.isArray(g.source_reports)||g.source_reports.length<2||
         g.source_reports.length>8)return null;
      const reports=[];
      for(const r of g.source_reports){
        if(!r||r.status!=="unreviewed_source_report"||
           Date.parse(r.first_observed_at||"")>at ||
           !Number.isFinite(Date.parse(r.first_observed_at||"")))return null;
        reports.push({
          observation_id:limited(r.observation_id),title:limited(r.title),
          source_family:limited(r.source_family),provider:limited(r.provider),
          source_url:safeUrl(r.source_url),geography:geo(r.geography),
          reporting_origin:limited(r.reporting_origin),
          first_observed_at:limited(r.first_observed_at),
          source_published_at:limited(r.source_published_at),
          status:"unreviewed_source_report",
        });
      }
      const distance=g.reported_event_site_separation_km;
      const sim=g.semantic_similarity;
      if((distance!=null&&(!Number.isFinite(distance)||distance<0||distance>20020))||
         (sim!=null&&(!Number.isFinite(sim)||sim<0||sim>1)))return null;
      safeCandidates.push({
        id:limited(g.id),status:g.status,match_basis:limited(g.match_basis),
        semantic_similarity:sim==null?null:sim,
        reported_event_site_separation_km:distance==null?null:distance,
        reported_event_site_comparison_available:
          g.reported_event_site_comparison_available===true,
        shared_information_root:g.shared_information_root===true,
        independent_corroboration_established:false,
        warning_level_change:false,reporting_origin_used_as_event_site:false,
        source_reports:reports,
      });
    }
    const count=x=>Number.isInteger(x)&&x>=0&&x<=100000?x:null;
    const examined=count(incoming.records_examined);
    const eligible=count(incoming.eligible_event_reporting_records);
    const excluded=count(incoming.routine_notice_market_or_measurement_records_excluded_from_text_event_matching);
    if(examined===null||eligible===null||excluded===null||eligible+excluded!==examined)
      return null;
    relationship={
      schema:incoming.schema,status:incoming.status,
      records_examined:examined,
      eligible_event_reporting_records:eligible,
      routine_notice_market_or_measurement_records_excluded_from_text_event_matching:excluded,
      same_document_group_count_total:count(incoming.same_document_group_count_total),
      possible_same_source_story_count_total:count(incoming.possible_same_source_story_count_total),
      possible_same_event_count_total:count(incoming.possible_same_event_count_total),
      related_reporting_count_total:count(incoming.related_reporting_count_total),
      input_truncated:incoming.input_truncated===true,
      pairwise_comparisons_capped:incoming.pairwise_comparisons_capped===true,
      candidate_groups_truncated:incoming.candidate_groups_truncated===true,
      reporting_origins_are_not_event_locations:true,
      source_independence_unverified:true,
      not_a_preparations_sensor_or_warning:true,
      automatic_alerts_created:0,automatic_severity_changes:0,
      forecast_probability:null,candidate_groups:safeCandidates,
    };
  }
  const health={};
  for(const [name,row] of Object.entries(raw.collection_coverage)){
    if(!row||typeof row!=="object"||Array.isArray(row))return null;
    health[limited(name)]={
      status:limited(row.status||"unknown"),
      missingness:limited(row.missingness||"unknown"),
      source_scope:limited(row.source_scope||"unverified scope"),
      snapshot_at:limited(row.snapshot_at),
    };
  }
  return {
    schema:raw.schema,status:"read_only_shadow_evidence",
    source_generated_at:raw.generated_at,site_snapshot_fresh:false,
    cross_family_count_total:groupTotal,single_source_count_total:leadTotal,
    review_groups:groups,new_single_source_leads:leads,
    collection_coverage:health,
    provider_baselines:state.behavior?.provider_baselines||{},
    discovery_visibility:safeVis,recent_source_observations:safeRecent,
    report_relationships:relationship,
    approved_warning_count:0,automated_severity_changes:0,
    source_continuity_proven:false,forecast_probability:null,
    map_coordinates_inferred:false,
  };
}
async function refreshBehavior(){
  const url=state.atlas?.behavior_live_url;
  if(!safeUrl(url))return;
  try{
    const opts={cache:"no-store"};
    if(typeof AbortSignal!=="undefined"&&typeof AbortSignal.timeout==="function")
      opts.signal=AbortSignal.timeout(12000);
    const response=await fetch(url,opts);
    if(!response.ok)throw Error("behavioral source response "+response.status);
    const raw=await response.json(),candidate=normalizeLiveBehavior(raw);
    if(!validBehavior(candidate))throw Error("invalid behavioral evidence schema");
    const previous=Date.parse(state.behavior?.source_generated_at||"");
    const next=Date.parse(candidate.source_generated_at);
    if(!Number.isFinite(previous)||next>previous){
      state.behavior=candidate;
      state.behaviorRemoteStatus="public evidence branch snapshot";
      updateBehaviorTabCount();
      if(state.watchTab==="behavior"||state.watchTab==="evaluation")updateWatchlist();
    }else{
      state.behaviorRemoteStatus="published site snapshot retained";
      if(state.watchTab==="behavior"||state.watchTab==="evaluation")updateWatchlist();
    }
  }catch(error){
    state.behaviorRemoteStatus="source branch refresh unavailable; last published snapshot retained";
    if(state.watchTab==="behavior")renderBehaviorList();
  }
}
function behaviorAge(){
  const then=Date.parse(state.behavior?.source_generated_at||"");
  return Number.isFinite(then)?(Date.now()-then)/60000:Infinity;
}
function updateBehaviorTabCount(){
  const el=$("behaviorTabCount");
  if(!el)return;
  const b=state.behavior;
  const total=b?(b.cross_family_count_total||0)+(b.single_source_count_total||0):0;
  const observed=b?.discovery_visibility?.recent_unique_record_count_72h;
  el.textContent=b?(
    Number.isInteger(observed)?"("+total+" new / "+observed+" observed)":"("+total+")"):"";
}
function behaviorHealthTable(b){
  const health=b.collection_coverage||{};
  const baselines=b.provider_baselines||{};
  const rows=Object.entries(health).map(([name,info])=>{
    const base=baselines[name]||{};
    const degraded=info.status!=="current"||info.missingness!=="none";
    return '<tr><th scope="row">'+safe(name)+'</th><td>'+safe(info.status||"unknown")+
      (degraded?' · bounded/unavailable':'')+'</td><td>'+safe(info.source_scope||"not established")+
      '</td><td>'+safe(base.comparable_days??"—")+
      ' days; median '+safe(base.median_records??"unavailable")+
      '</td></tr>';
  }).join("");
  return '<details class="behavior-health"><summary>Source coverage and reference baselines ('+
    Object.keys(health).length+' providers)</summary>'+
    '<p>Provider completeness is not verified; partial or missing observations are never treated as a zero-event interval.</p>'+
    '<div class="behavior-table-scroll"><table><thead><tr><th>Feed</th><th>Status</th><th>Scope</th><th>Baseline</th></tr></thead><tbody>'+
    (rows||'<tr><td colspan="4">No source health available.</td></tr>')+
    '</tbody></table></div></details>';
}
function selectBehavior(row,kind){
  const panel=$("selectedDetail");panel.hidden=false;
  const isGroup=kind==="group";
  const area=row.geography||{};
  const named=area.label||"Location not independently verified";
  const age=behaviorAge();
  const freshness=age>=0&&age<=90?"recent source snapshot":"historical or stale source snapshot";
  const title=isGroup?("Cross-family review · "+named):(row.title||row.observation_id||"Single-source lead");
  const links=isGroup?(row.source_links||[]):[{url:row.source_url,provider:row.source_family,
    first_observed_at:row.first_observed_at,published_at:row.source_published_at}];
  const details=links.slice(0,12).map(item=>
    '<li>'+(safeUrl(item.url)?'<a href="'+safe(item.url)+'" target="_blank" rel="noopener noreferrer">'+
      safe(item.provider||item.family||"Original source")+'</a>':safe(item.provider||"Source unlinked"))+
    '<span class="sub"> · observed '+safe(item.first_observed_at||"unknown")+
    ' · published '+safe(item.published_at||"unknown")+'</span></li>').join("");
  panel.innerHTML='<div class="detail-top"><div><h3>'+safe(title)+'</h3>'+
    '<span class="behavior-status">UNREVIEWED · '+safe(freshness)+'</span></div>'+
    '<button class="detail-close" type="button" aria-label="Close behavioral detail">×</button></div>'+
    '<p><b>Source-defined geography:</b> '+safe(named)+
    ' · '+safe(area.precision||"not geocoded")+'</p>'+
    '<p>'+safe(isGroup?row.assessment:
      "One source observation only. Additional independent evidence is needed before a hypothesis can be issued.")+'</p>'+
    (isGroup?'<p><b>Evidence families:</b> '+safe((row.distinct_source_families||[]).join(", "))+
      ' · '+safe(row.source_root_count||"unknown")+' distinct reported source roots (causal independence not verified).</p>':'')+
    '<p><b>First observed:</b> '+safe(row.first_observed_at||"unknown")+
    ' · <b>Last observed:</b> '+safe(row.last_observed_at||row.first_observed_at||"unknown")+'</p>'+
    '<p class="sub">No automatic change to standing severity or warning probability. '+
    'A provider-declared geographic scope is not a confirmed event position; no map marker inferred.</p>'+
    '<ul>'+details+'</ul>'+
    '<a href="behavior/">Detailed behavioral source coverage →</a>';
  panel.querySelector(".detail-close").addEventListener("click",()=>{panel.hidden=true;state.selected=null;});
}
function openReportRelationship(group){
  const panel=$("selectedDetail");panel.hidden=false;
  const names={
    shared_source_document_unreviewed:"One shared source document",
    possible_same_source_story_unreviewed:"Possibly the same syndicated article",
    possible_same_event_unreviewed:"Possible reports of the same event",
    related_reporting_unreviewed:"Related reports — event identity uncertain",
  };
  const sourceRows=group.source_reports||[];
  const articles=sourceRows.map(r=>'<li><strong>'+safe(r.title||"Untitled report")+
    '</strong> · '+safe(r.provider||"Unknown provider")+
    (safeUrl(r.source_url)?' · <a target="_blank" rel="noopener noreferrer" href="'+
      safe(r.source_url)+'">Original source</a>':'')+
    '<small>Source observed '+safe(r.first_observed_at||"unknown")+
    ' · publisher origin '+safe(r.reporting_origin||"unrecorded")+
    ' · source geography '+safe(r.geography?.label||"not verified")+'</small></li>').join("");
  const loc=group.reported_event_site_comparison_available?
    ('Source-declared event sites approximately '+safe(group.reported_event_site_separation_km)+
      ' km apart (not independently located).'):
    'No two explicitly source-declared event sites were available to measure proximity.';
  panel.innerHTML='<div class="detail-top"><div><h3>'+
    safe(names[group.status]||"Unreviewed source relationship")+'</h3>'+
    '<span class="behavior-status">POSSIBLE · NOT VERIFIED</span></div>'+
    '<button type="button" class="detail-close" aria-label="Close possible relationship">×</button></div>'+
    '<p><b>Why surfaced:</b> '+safe(group.match_basis||"Unverified relationship")+'</p>'+
    '<p>'+loc+'</p><p><b>Publisher location does not identify event location.</b> '+
    'Shared subjects, overlapping geography or a shared source URL never establish independent corroboration or military intent.</p>'+
    '<ul>'+articles+'</ul>'+
    '<p class="sub">Analyst must compare primary sources, actual incident chronology, geographic claims and alternative explanations. '+
    'Standing watch severity and issued warning counts are unchanged.</p>';
  panel.querySelector(".detail-close").addEventListener("click",()=>{panel.hidden=true;});
}
function restrictionAnchor(row){
  if(Number.isFinite(row?.lon)&&Number.isFinite(row?.lat))return [row.lon,row.lat];
  const g=row?.geometry;
  if(!g)return null;
  if(g.type==="Circle"&&Array.isArray(g.center))return g.center;
  const pts=[];
  (function walk(p){
    if(!Array.isArray(p))return;
    if(p.length===2&&typeof p[0]==="number"&&typeof p[1]==="number")pts.push(p);
    else for(const c of p)walk(c);
  })(g.coordinates);
  return pts.length?geographicCenter(pts):null;
}
function layerSeverity(key,row){
  if(key==="airspace")return {severity:"high",tier:"Airspace"};
  if(key==="maritime")return {severity:"high",tier:"Maritime"};
  if(key==="embassies")return {severity:"active",tier:"Embassy"};
  if(key==="advisories"){
    const lvl=Number(row?.level)||1;
    const sev=lvl===4?"critical":lvl===3?"high":lvl===2?"watch":"low";
    return {severity:sev,tier:"Level "+lvl};
  }
  return {severity:"low",tier:"Notice"};
}
function updateWatchlist(){
  if(!state.atlas)return;
  const list=$("watchlist");
  list.classList.remove("behavior-view","evaluation-view");
  list.replaceChildren();
  const titleEl=$("watchPanelTitle");
  if(titleEl?.firstChild)titleEl.firstChild.textContent="Events ";
  const showGlobal=$("layerGlobalSignals")?.checked!==false;
  const showReports=Boolean($("layerReports")?.checked);
  const aor=activeAor();
  const rank={critical:0,active:1,high:2,watch:3,low:4,report:5};
  const combined=[];
  if(showGlobal){
    const byStory=new Map();
    for(const ev of selectedGlobeEvents()){
      const sId=storyKeyOf(ev);
      if(byStory.has(sId)){
        byStory.get(sId).linkedRecords.push(ev);
        continue;
      }
      const linkedC=Array.isArray(ev.linked_countries)&&ev.linked_countries.length>1?ev.linked_countries:null;
      const baseSub=eventSubtitle(ev);
      const subTxt=linkedC?linkedC.join(" · ")+(baseSub?" · "+baseSub:""):baseSub;
      const entry={
        kind:"globe_event",
        id:ev.id,
        storyId:sId,
        severity:ev.severity||"low",
        tier_label:ev.tier_label||"Other signals",
        title:ev.title||"Signal",
        sub:subTxt,
        ts:sortTimestamp(ev.observed_at),
        emergent:String(ev.id||"").startsWith("emergent:"),
        record:ev,
        linkedRecords:[ev],
      };
      byStory.set(sId,entry);
      combined.push(entry);
    }
  }
  if(showReports){
    for(const r of currentReports()){
      if(state.severity!=="all")continue;
      combined.push({
        kind:"report",
        id:r.id,
        severity:"report",
        tier_label:"Report",
        title:r.title||"Report",
        sub:[r.source||r.category,r.date].filter(Boolean).join(" · "),
        ts:sortTimestamp(r.date),
        emergent:false,
        record:r,
      });
    }
  }
  const layerSummary=window.AtlasLayers?.statusSummary?.()||{layers:[]};
  const activeLayerItems=window.AtlasLayers?.activeItems?.()||[];
  const recentCut=Date.now()-48*3600*1000;
  for(const entry of activeLayerItems){
    const row=entry.row;
    const {severity,tier}=layerSeverity(entry.key,row);
    if(state.severity!=="all"&&severity!==state.severity)continue;
    const anchor=restrictionAnchor(row);
    if(!aorAllows(aor,{
      text:[row.title,row.country,row.source,row.detail].join(" "),
      lon:anchor?.[0],lat:anchor?.[1],severity,mode:entry.key
    }))continue;
    const ts=sortTimestamp(row.valid_from||row.observed_at||row.date||entry.checked_at);
    if($("changedOnly")?.checked&&entry.key!=="advisories"&&ts!==null&&ts<recentCut)continue;
    combined.push({
      kind:"layer_item",
      layerKey:entry.key,
      id:entry.key+":"+(row.id||row.country||row.title),
      severity,
      tier_label:tier,
      ongoing:entry.temporal==="ongoing",
      title:row.title||row.country||entry.layerTitle,
      sub:[row.source,(row.valid_from||row.observed_at||row.date||"").slice(0,10),entry.temporal==="ongoing"?"Ongoing (active)":""].filter(Boolean).join(" · "),
      ts,
      emergent:(entry.key==="airspace"||entry.key==="maritime"||entry.key==="embassies")&&entry.temporal!=="ongoing",
      record:row,
    });
  }
  if(state.watchSort==="newest"||state.watchSort==="oldest"){
    combined.sort((a,b)=>{
      if(a.ts===null&&b.ts===null)return (rank[a.severity]??5)-(rank[b.severity]??5);
      if(a.ts===null)return 1;if(b.ts===null)return -1;
      return state.watchSort==="newest"?b.ts-a.ts:a.ts-b.ts;
    });
  }else{
    combined.sort((a,b)=>(rank[a.severity]??5)-(rank[b.severity]??5)||
      ((a.emergent?0:1)-(b.emergent?0:1))||
      ((a.ongoing?1:0)-(b.ongoing?1:0))||
      ((b.ts??0)-(a.ts??0)));
  }
  if($("watchCount"))$("watchCount").textContent="("+combined.length+")";
  const hasAnyLayer=showGlobal||showReports||layerSummary.layers.length>0;
  if($("watchFoot")){
    $("watchFoot").textContent=(!hasAnyLayer)
      ?"No event layers enabled on left"
      :combined.length+" matching item"+(combined.length===1?"":"s");
  }
  if(aor){
    const ban=document.createElement("div");ban.innerHTML=aorBannerHtml(aor,combined.length);
    if(ban.firstElementChild)list.appendChild(ban.firstElementChild);
    list.querySelector("#clearAtlasAorBtn")?.addEventListener("click",()=>{void window.CAIRN_PROFILE?.setActiveAor?.(null);});
  }
  const unavailableLayers=(layerSummary.layers||[]).filter(l=>l.failed||l.status==="unavailable"||String(l.status).startsWith("Stale"));
  if(unavailableLayers.length){
    const note=document.createElement("div");note.className="layer-notice-banner";
    note.textContent=unavailableLayers.map(l=>l.title+": "+l.status).join(" · ");
    list.appendChild(note);
  }
  if(!combined.length){
    const emptyMsg=document.createElement("p");emptyMsg.className="empty";
    emptyMsg.textContent=(!hasAnyLayer)
      ?"Enable a layer on the left to list events."
      :aor?"No items match the active AOR and left-side filters."
      :"No items match the active left-side filters and time window.";
    list.appendChild(emptyMsg);
    return;
  }
  for(const item of combined.slice(0,250)){
    const b=document.createElement("button");b.type="button";
    const isSel=item.kind==="globe_event"
      ?(state.selectionType==="globe_event"&&((state.selectedStory&&state.selectedStory===item.storyId)||state.selected===item.id))
      :(state.selected===item.id&&state.selectionType===item.kind);
    b.className="watch-card"+(item.ongoing?" ongoing-dim":"")+(isSel?" selected":"");
    if(item.kind==="hotspot")b.dataset.caseId=item.id;
    if(item.storyId)b.dataset.storyId=item.storyId;
    b.setAttribute("aria-pressed",String(isSel));
    const pinBadge=item.linkedRecords&&item.linkedRecords.length>1?' <span class="linked-pin-badge">'+item.linkedRecords.length+' pins</span>':"";
    b.innerHTML='<div class="watch-card-head"><strong>'+safe(item.title)+'</strong>'+
      '<span class="severity-tag '+safe(item.severity)+'">'+safe(item.tier_label)+'</span></div>'+
      '<div class="watch-sub">'+safe(item.sub||"")+pinBadge+'</div>';
    b.addEventListener("click",()=>{
      if(item.kind==="globe_event"){
        const peers=storyEventsForKey(item.storyId,true).filter(ev=>Number.isFinite(ev.lon)&&Number.isFinite(ev.lat));
        if(peers.length>1){
          const ctr=geographicCenter(peers.map(p=>[p.lon,p.lat]));
          const firstDot=peers[0];
          const maxSpan=Math.max(...peers.map(p=>Math.hypot(p.lon-firstDot.lon,p.lat-firstDot.lat)));
          if(ctr&&maxSpan<85)centerOnPosition(ctr[0],ctr[1]);
          else centerOnPosition(item.record.lon,item.record.lat);
        }else{
          centerOnPosition(item.record.lon,item.record.lat);
        }
        select(item.record,"globe_event");
      }else if(item.kind==="report"){
        centerOnPosition(item.record.lon,item.record.lat);
        select(item.record,"report");
      }else if(item.kind==="layer_item"){
        focusRestriction(item.record);
        window.AtlasLayers.show(item.record,item.layerKey);
        state.selected=item.id;state.selectedStory=null;state.selectionType="layer_item";
      }else{
        select(item.record);
      }
      updateWatchlist();
    });
    list.appendChild(b);
  }
}
function canvasPick(clientX,clientY){
  const rect=state.canvas.getBoundingClientRect(),x=clientX-rect.left,y=clientY-rect.top;
  for(const p of state.hitTargets){
    if(p.type==="region"){
      if(regionHit(p,x,y))return p;
    }else if(Math.hypot(p.x-x,p.y-y)<=p.r)return p;
  }
  return null;
}
function attachCanvas(){
  const wrap=$("globeWrap"),c=$("globe");
  c.addEventListener("pointerdown",event=>{
    if(event.button!==0)return;
    wrap.classList.add("dragging");
    state.drag={x:event.clientX,y:event.clientY,lon:state.lon,lat:state.lat,moved:false};
    c.setPointerCapture(event.pointerId);
  });
  c.addEventListener("pointermove",event=>{
    if(state.drag){
      const dx=event.clientX-state.drag.x,dy=event.clientY-state.drag.y;
      if(Math.abs(dx)+Math.abs(dy)>4)state.drag.moved=true;
      if(state.drag.moved){
        state.lon=state.drag.lon-dx/Math.max(radius(),1)*80;
        state.lat=clamp(state.drag.lat+dy/Math.max(radius(),1)*65,-89.5,89.5);
        state.staticValid=false;
      }
      $("mapTooltip").hidden=true;
      return;
    }
    const found=canvasPick(event.clientX,event.clientY);
    state.hoveredStory=found&&found.type==="globe_event"?storyKeyOf(found.record):null;
    const tip=$("mapTooltip");tip.hidden=!found;
    if(found){
      const rect=wrap.getBoundingClientRect();
      tip.style.left=clamp(event.clientX-rect.left+14,8,rect.width-255)+"px";
      tip.style.top=clamp(event.clientY-rect.top-20,8,rect.height-95)+"px";
      const obj=found.record;
      const linkedC=found.type==="globe_event"&&Array.isArray(obj.linked_countries)&&obj.linked_countries.length>1
        ?" · Linked: "+obj.linked_countries.join(", "):"";
      tip.innerHTML=found.type==="hotspot"
        ?'<b>'+safe(obj.name)+'</b><span>'+safe(obj.state)+' · Approximate theater</span>'
        :found.type==="globe_event"
          ?'<b>'+safe(obj.title)+'</b><span>'+safe(obj.tier_label||"Signal")+' · '+safe(eventSubtitle(obj))+safe(linkedC)+'</span>'
        :'<b>'+safe(obj.title)+'</b><span>'+safe(obj.observed_at||obj.date||obj.valid_from||"")+
          ' · '+(found.type==="region"?"Source-defined restriction area":found.type==="layer"?"Source observation":"Theater-associated report")+'</span>';
    }
  });
  c.addEventListener("pointerup",event=>{
    if(!state.drag)return;
    const moved=state.drag.moved;
    state.drag=null;wrap.classList.remove("dragging");
    if(!moved){const found=canvasPick(event.clientX,event.clientY);if(found)select(found.record,found.type);}
  });
  c.addEventListener("pointercancel",()=>{state.drag=null;wrap.classList.remove("dragging");});
  c.addEventListener("pointerleave",()=>{state.hoveredStory=null;$("mapTooltip").hidden=true;});
  c.addEventListener("wheel",event=>{
    event.preventDefault();
    const multiplier=clamp(Math.exp(-event.deltaY*.0015),.82,1.22);
    changeZoom(multiplier);
  },{passive:false});
  c.addEventListener("dblclick",event=>{
    event.preventDefault();
    // Keep the clicked geographic location in view while zooming.
    const point=geographicPointAt(event.clientX,event.clientY);
    if(point)centerOnPosition(point[0],point[1],state.zoom*1.65);
    else changeZoom(1.65);
  });
}
function geographicPointAt(clientX,clientY){
  const rect=state.canvas.getBoundingClientRect(),d=state.dimensions;
  const xp=(clientX-rect.left-d.cx)/d.r;
  const yp=(d.cy-(clientY-rect.top))/d.r;
  const rho=Math.hypot(xp,yp);
  if(rho>1)return null;
  const centerLat=state.lat*DEG;
  const surface=Math.sqrt(Math.max(0,1-rho*rho));
  const latitude=Math.asin(clamp(surface*Math.sin(centerLat)+yp*Math.cos(centerLat),-1,1));
  const longitude=state.lon*DEG+
    Math.atan2(xp,surface*Math.cos(centerLat)-yp*Math.sin(centerLat));
  return [longitude/DEG,latitude/DEG];
}
function changeZoom(multiplier){
  const next=clamp(state.zoom*multiplier,.65,40);
  if(Math.abs(next-state.zoom)<.001)return;
  state.zoom=next;
  resize();
}
function centerOnPosition(lon,lat,zoom=null){
  if(!Number.isFinite(lon)||!Number.isFinite(lat)||
     Math.abs(lon)>180||Math.abs(lat)>90)return;
  state.lon=((lon+180)%360+360)%360-180;
  state.lat=clamp(lat,-89.5,89.5);
  if(Number.isFinite(zoom))state.zoom=clamp(zoom,.65,40);
  resize();
}
function geographicCenter(points){
  // Spherical vector mean prevents antimeridian polygons averaging to 0E.
  let x=0,y=0,z=0;
  for(const [lon,lat] of points){
    if(!Number.isFinite(lon)||!Number.isFinite(lat))continue;
    const lo=lon*DEG,la=lat*DEG;
    x+=Math.cos(la)*Math.cos(lo);
    y+=Math.cos(la)*Math.sin(lo);
    z+=Math.sin(la);
  }
  const len=Math.hypot(x,y,z);
  if(len<1e-6)return points[0]||null;
  return [Math.atan2(y,x)/DEG,Math.atan2(z,Math.hypot(x,y))/DEG];
}
function focusRestriction(row){
  const source=row?.geometry;
  const geometry=window.AtlasLayers.drawableGeometry(source);
  const points=[];
  function walk(part){
    if(!Array.isArray(part))return;
    if(part.length===2&&typeof part[0]==="number"&&typeof part[1]==="number")
      points.push(part);
    else for(const child of part)walk(child);
  }
  if(geometry)walk(geometry.coordinates);
  if(!points.length&&Number.isFinite(row.lon)&&Number.isFinite(row.lat))
    points.push([row.lon,row.lat]);
  if(!points.length)return;
  const center=geographicCenter(points);
  if(!center)return;
  // Geometric angular extent, not invented positions. Pick a zoom that makes
  // the actual published outline occupy a legible fraction of the canvas.
  const lon=center[0]*DEG,lat=center[1]*DEG;
  let theta=0;
  for(const [lo,la] of points){
    const cos=Math.sin(lat)*Math.sin(la*DEG)+
              Math.cos(lat)*Math.cos(la*DEG)*Math.cos((lo*DEG)-lon);
    theta=Math.max(theta,Math.acos(clamp(cos,-1,1)));
  }
  const desired=clamp(.36/Math.max(.00002,Math.sin(Math.min(theta,Math.PI/2))),1,40);
  centerOnPosition(center[0],center[1],desired);
}
function setDiscoveryDrawer(open){
  $("discoveryDrawer").hidden=!open;
  $("discoveryToggle").setAttribute("aria-expanded",String(open));
  $("discoveryToggle").setAttribute("aria-label",
    open?"Hide unlocated discovery leads":"Show unlocated discovery leads");
}
function bindControls(){
  $("discoveryToggle").addEventListener("click",()=>{
    setDiscoveryDrawer($("discoveryDrawer").hidden);
  });
  $("discoveryClose").addEventListener("click",()=>{
    setDiscoveryDrawer(false);$("discoveryToggle").focus();
  });
  document.addEventListener("keydown",event=>{
    if(event.key==="Escape"&&!$("discoveryDrawer").hidden){
      setDiscoveryDrawer(false);$("discoveryToggle").focus();
    }
  });
  for(const id of ["layerGlobalSignals","layerReports","changedOnly"]){
    $(id)?.addEventListener("change",()=>{state.staticValid=false;updateWatchlist();});
  }
  $("autoRotate")?.addEventListener("change",()=>{});
  document.querySelectorAll("#severityControls [data-severity]").forEach(button=>{
    button.addEventListener("click",()=>{
      state.severity=button.dataset.severity;
      document.querySelectorAll("#severityControls [data-severity]").forEach(x=>x.classList.toggle("active",x===button));
      updateWatchlist();
    });
  });
  for(const b of document.querySelectorAll("#timeWindows [data-days]"))
    b.addEventListener("click",()=>setWindow(b.dataset.days));
  bindTimeRange();
  $("stepBack").addEventListener("click",()=>shiftWindow(-1));
  $("stepForward").addEventListener("click",()=>shiftWindow(1));
  $("watchSort")?.addEventListener("change",e=>{state.watchSort=e.target.value||"criticality";updateWatchlist();});
  const reset=()=>{state.lon=52;state.lat=20;state.zoom=1;resize();};
  $("resetView").addEventListener("click",reset);
  $("northView").addEventListener("click",reset);
  $("zoomIn").addEventListener("click",()=>changeZoom(1.28));
  $("zoomOut").addEventListener("click",()=>changeZoom(1/1.28));
  $("openControls")?.addEventListener("click",()=>{
    const on=$("sidebar").classList.toggle("mobile-open");
    $("openControls")?.setAttribute("aria-expanded",on?"true":"false");
  });
  $("collapseControls").addEventListener("click",()=>{
    if(window.innerWidth<=690){
      $("sidebar").classList.remove("mobile-open");
      $("openControls")?.setAttribute("aria-expanded","false");
    }else{
      const collapsed=$("sidebar").classList.toggle("sidebar-minimized");
      document.querySelector(".workspace").classList.toggle("sidebar-collapsed",collapsed);
      $("collapseControls").textContent=collapsed?"»":"«";
      $("collapseControls").setAttribute("aria-label",collapsed?"Expand controls":"Collapse controls");
      setTimeout(resize,0);
    }
  });
}
function humanTag(raw){
  const text=String(raw||"").trim();
  const key=text.toLowerCase().replace(/ /g,"_");
  const labels={
    gnss_interference:"Flight GPS interference",gpsjam:"Flight GPS interference",
    information_controls:"Internet blocking",ooni:"Internet blocking checks",
    internet_reachability:"Network outages",ioda:"Internet outage monitors",
    internet_routing:"Internet traffic routing",ris_bgp:"Internet traffic routing",
    censorship_index_ooni_derived:"App & web blocking",voidly_censorship:"App & web blocking",
    currency_stress:"Currency exchange rates",fx_stress:"Currency exchange rates",
    airspace_restriction:"Airspace notice",live_airspace:"Airspace notice",phantom_airspace:"Restricted airspace flights",
    maritime_restriction:"Maritime notice",live_maritime:"Maritime notice",niord:"Maritime notice",nga:"Maritime notice",amsa:"Maritime notice",
    protective_notice:"Government travel advisories",official:"Government travel advisories",
    commercial_media:"Trade & shipping news",commercial:"Trade & shipping news",
    market_expectation:"Forecast markets",watchlist:"Forecast markets",
    public_attention:"Wikipedia traffic spikes",wiki_chokepoint_revs:"Wikipedia traffic spikes",wiki_edits:"Wikipedia traffic spikes",
    environmental_context:"Disaster alerts",gdacs:"Disaster alerts",usgs:"Earthquake monitors",bmkg_quake:"Earthquake monitors",eonet:"Natural hazard monitors",nws:"Marine weather alerts",swpc:"Space weather",
    port_throughput:"Port shipping arrivals",sg_mpa:"Port shipping arrivals",
    grid_load:"Power grid usage",ons_br:"Power grid usage",tw_power:"Power grid usage",
    waterway_restriction:"Waterway notices",usace:"Waterway notices",
    port_conditions:"Coastal water gauges",coops:"Coastal water gauges",
    border_transport_delay:"Border crossing waits",cbp_wait:"Border crossing waits",
    public_procurement:"Government contracts",uk_tenders:"Government contracts",
    matched_cohort_sensor:"",
    multi_source_activity:"",
    multi_signal_escalation:"",
    synthesized:"",
  };
  if(key in labels)return labels[key];
  // Already a comma-separated plain-English signal summary from synthesis: return cleaned.
  return text.replace(/_/g," ");
}
function eventSubtitle(ev){
  const titleLow=String(ev?.title||"").toLowerCase();
  const prov=String(ev?.provider||"").trim();
  const cat=String(ev?.category||"").trim();
  const provLow=prov.toLowerCase();
  const catLow=cat.toLowerCase();
  if(provLow.includes(",")||String(ev?.id||"").startsWith("emergent:")){
    // Synthesized events already carry a plain-English comma list of acting-unusual signals.
    const clean=prov
      .replace(/\bOSINT\b/gi,"social media")
      .replace(/\bGDELT\b/gi,"news coverage")
      .replace(/\bGNSS\b/gi,"flight GPS");
    if(clean)return clean;
  }
  const hCat=humanTag(cat);
  const hProv=humanTag(prov);
  if(provLow==="gpsjam"||catLow.includes("gnss")){
    return titleLow.includes("gps")?"Flight navigation GPS":"Flight GPS interference";
  }
  const parts=[];
  if(hCat&&!titleLow.includes(hCat.toLowerCase()))parts.push(hCat);
  if(hProv&&hProv.toLowerCase()!==hCat.toLowerCase()&&!titleLow.includes(hProv.toLowerCase())){
    // Skip broad category when a specific plain-English sensor is present.
    if(catLow==="environmental_context"||catLow==="environmental context")return hProv;
    parts.push(hProv);
  }
  return parts.join(" · ")||hProv||hCat||"Unusual activity monitor";
}
function renderEvidenceIntake(){
  const a=state.atlas;
  const discoveries=$("discoveryLeads");
  if(!discoveries)return;
  const candidate=[...(a.unlocated_analyst_leads||[]).map(x=>({title:x.title,summary:x.summary,
    source_url:x.source_url,kind:"Analyst intake · unreviewed"})),
    ...(a.discovery_leads||[]).map(x=>({title:x.title,summary:x.summary,
    kind:"GDELT · unlocated media-coded lead"}))];
  if($("discoveryCount"))$("discoveryCount").textContent=String(candidate.length);
  discoveries.innerHTML=candidate.length?candidate.slice(0,35).map(x=>
    '<div class="intake-discovery"><strong>'+safe(x.title)+'</strong>'+
    '<span class="sub">'+safe(x.kind)+'</span>'+
    '<span class="sub">'+safe(x.summary)+'</span>'+
    (safeUrl(x.source_url)?'<a href="'+safe(x.source_url)+'" target="_blank" rel="noopener noreferrer">Original source</a>':'<a href="classic.html">Original GDELT context</a>')+
    '</div>').join(""):'No unlocated leads in this publication.';
}
function updateKpis(){
  const a=state.atlas;
  $("dataNotice").textContent=a.geographic_notice+" "+a.algorithmic_caveat;
  if(a.algorithmic_unlocated_count) $("dataNotice").textContent+=" ("+a.algorithmic_unlocated_count+" unlocated GDELT leads).";
  if(state.priorCaseNotice) $("dataNotice").textContent+=state.priorCaseNotice;
  renderEvidenceIntake();
}
async function init(){
  bindControls();
  attachCanvas();
  try{
    const [data,geo]=await Promise.all([
      fetch("atlas.json",{cache:"no-cache"}).then(r=>{if(!r.ok)throw Error("atlas.json "+r.status);return r.json();}),
      fetch("dashboard/countries.geojson").then(r=>{if(!r.ok)throw Error("countries.geojson "+r.status);return r.json();})
    ]);
    if(!Array.isArray(data.hotspots)||!Array.isArray(data.reports)||!Array.isArray(geo.features))throw Error("Unexpected feed schema");
    state.atlas=data;state.countries=geo;
    state.friction=validFriction(data.friction_briefs)?data.friction_briefs:null;
    state.behavior=validBehavior(data.behavioral_discovery)?data.behavioral_discovery:null;
    void refreshBehavior();
    setInterval(refreshBehavior,300000);
    renderFriction();
    void refreshFriction();
    setInterval(refreshFriction,300000);
    window.AtlasLayers.init(data.layer_feed,()=>{state.staticValid=false;updateWatchlist();},focusRestriction);
    updateKpis();updateDates();resize();
    window.AtlasLayers?.setTimeWindow?.({startDay:dayWindow().start,endDay:dayWindow().end,maxDay:state.maxDay});
    updateWatchlist();
    const prior=rememberedCase();
    if(prior){
      const match=data.hotspots.find(h=>h.id===prior);
      if(match){
        state.priorCaseNotice="";
        state.staticValid=false;
        select(match);
      }else{
        state.priorCaseNotice=" · Prior case selection has no matching published Atlas entry.";
        $("dataNotice").textContent+=state.priorCaseNotice;
      }
    }
    if(typeof ResizeObserver==="function"){
      new ResizeObserver(()=>resize()).observe($("globeWrap"));
    }else window.addEventListener("resize",resize);
    window.addEventListener("cairn:aor-change",(ev)=>{
      const aor=ev.detail||activeAor();
      state.staticValid=false;
      updateKpis();
      updateWatchlist();
      if(aor){
        const evs=selectedGlobeEvents();
        const pts=evs.filter(x=>Number.isFinite(x?.lon)&&Number.isFinite(x?.lat)).map(x=>[x.lon,x.lat]);
        if(pts.length){
          const ctr=geographicCenter(pts);
          if(ctr)centerOnPosition(ctr[0],ctr[1],Math.max(state.zoom,2.1));
        }else if(aor.bbox&&typeof aor.bbox.minLon==="number"&&typeof aor.bbox.maxLon==="number"&&typeof aor.bbox.minLat==="number"&&typeof aor.bbox.maxLat==="number"){
          centerOnPosition((aor.bbox.minLon+aor.bbox.maxLon)/2,(aor.bbox.minLat+aor.bbox.maxLat)/2,2.2);
        }
      }else{
        resize();
      }
    });
    state.animationId=requestAnimationFrame(drawFrame);
  }catch(err){
    $("watchlist").innerHTML='<p class="empty">Map data unavailable. The classic watchboard remains accessible.</p>';
    $("dataNotice").textContent="Atlas collection error: "+String(err.message||err);
    $("timelineCaption").textContent="Timeline unavailable: source data could not be loaded.";
  }
}
/* FAA NAS official operational disruption monitor. Do not interpret disruption
 * or multi-airport impact as evidence of military, cyber or foreign activity.
 * Never show green/all-clear when the upstream source is missing or stale. */
async function refreshFaaNas() {
  const heading=$("faaNasSummary"), line=$("faaNasTime");
  if(!heading||!line)return;
  const set=(message,detail)=>{heading.textContent=message;line.textContent=detail;};
  // Offline browser tests and local previews have no persisted FAA NAS data branch.
  // Do not initiate external fetches or create false error alerts in that mode.
  if(location.hostname==="127.0.0.1"||location.hostname==="localhost"){
    set("FAA NAS source is not connected in this offline preview",
        "Live source status is available on the published site after the first collector run");
    return;
  }
  const base="https://raw.githubusercontent.com/graupmannj-dev/I-Ws-Dashboard/aiba-feed-data/observations/";
  try {
    const [sourceResponse,healthResponse]=await Promise.all([
      fetch(base+"latest/faa_nas.json",{cache:"no-store"}),
      fetch(base+"health/faa_nas.json",{cache:"no-store"})
    ]);
    if(!sourceResponse.ok||!healthResponse.ok)throw Error("sensor not available on public evidence branch");
    const data=await sourceResponse.json(),health=await healthResponse.json();
    if(!data||data.schema!=="aiba.faa-nas-systemic-disruption.v1"||
       !health||health.schema!=="aiba.faa-nas-health.v1"||
       typeof data.monitored_airport_count!=="number"||
       typeof data.national_stop_airports!=="number"||
       !Array.isArray(data.airports)||data.hostile_actor_evidence!==false||
       data.military_warning_level_change!==false)throw Error("unrecognized sensor payload");
    const sampleTime=Date.parse(String(data.checked_at||""));
    const healthTime=Date.parse(String(health.checked_at||""));
    const age=Date.now()-sampleTime;
    const recentlyCollected=Number.isFinite(sampleTime)&&age>=-300000&&age<=25*60000;
    const sourceHealthy=health.status==="collected"&&Number.isFinite(healthTime)&&
                        (Date.now()-healthTime)<=25*60000;
    if(!recentlyCollected||!sourceHealthy){
      set("FAA sensor stale or unavailable; no all-clear inference",
          "Last valid sample: "+String(data.checked_at||"unknown")+
          " · last source check: "+String(health.checked_at||"unknown"));
      return;
    }
    let title;
    if(data.status==="multi_airport_national_stop_language"){
      title="FAA NAS: NATIONAL STOP language in "+data.national_stop_airports+
          " monitored airport records — systemic disruption requires review";
    }else if(data.status==="single_airport_national_stop_language"){
      title="FAA NAS: national-stop language reported at one monitored airport";
    }else if(data.status==="multiple_airport_ground_stops"){
      title="FAA NAS: simultaneous ground-stop records at "+data.active_ground_stop_airports+" monitored airports";
    }else if(data.status==="no_systemic_disruption_in_monitored_sample"){
      title="No cross-airport disruption pattern in this FAA sample (not a national all-clear)";
    }else{
      throw Error("unknown systemic disruption category");
    }
    set(title,"Observed "+String(data.checked_at)+
        " · "+data.monitored_airport_count+" monitored airports · FAA single-source operational effect, cause unknown");
  } catch(_err){
    set("FAA NAS sensor unavailable; no all-clear inference",
        "Independent source status unavailable — consult the official FAA NAS feed");
  }
}
if(document.readyState==="loading")document.addEventListener("DOMContentLoaded",init);else init();
// FAA health is accessible through sources.html; no additional source poll here.
})();