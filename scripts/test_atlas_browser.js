/* Browser smoke for the public Atlas. Requires npm package playwright and Chromium.
 * Runs against a local copy of the generated GitHub Pages output.
 */
const { chromium } = require("playwright");
const assert = require("node:assert/strict");

(async()=>{
  const browser=await chromium.launch({headless:true, ...(process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH?{executablePath:process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH}:{})});
  const page=await browser.newPage({viewport:{width:1450,height:900},deviceScaleFactor:1});
  const errors=[];
  // Block external GitHub raw fetches in deterministic PR browser tests.
  // The live Atlas polls that public branch; the fixture protects CI from
  // internet latency and tests that untrusted briefing strings are escaped.
  const mockFriction={
    schema_version:1,shadow_mode:true,generated_at:new Date().toISOString(),
    fresh_snapshot:true,coverage_gaps:["nga"],
    executive_summary:"Synthetic source observations: review before escalation.",
    cases:[{id:"taiwan",title:"<img src=x onerror=alert(1)>",
      triage:"source_review",what_changed:"A test-only source observation changed.",
      so_what:"This is not a real conflict indicator.",
      next_signpost:"Seek verified independent confirmation.",
      alternative:"Normal operations",coverage_gaps:["nga"],
      source_evidence:[{title:"Synthetic evidence",url:"https://example.org/test",
        family:"internet_reachability",event_at:"2026-11-08T11:00:00Z",
        first_seen_at:"2026-11-08T11:15:00Z"}]}]
  };
  await page.route('**/aiba-feed-data/observations/latest/friction_briefs.json',
    route=>route.fulfill({json:mockFriction}));
  // Behavioral live source can be unavailable; the static Pages source
  // must remain usable rather than accidentally relying on GitHub uptime.
  await page.route('**/aiba-feed-data/observations/latest/behavioral_fusion.json',
    route=>route.fulfill({status:503,body:"test-only offline behavioral feed"}));
  // PR tests are hermetic. Simulate an expired live feed before testing current
  // source snapshots so production endpoints are never needed by Playwright.
  const staleLive={version:1,kind:"aiba_restriction_snapshot",
    generated_at:"2000-01-01T00:00:00Z",layers:{
      airspace:{status:"unavailable",checked_at:"2000-01-01T00:00:00Z",records:[]},
      maritime:{status:"unavailable",checked_at:"2000-01-01T00:00:00Z",records:[]}}};
  await page.route('**/aiba-feed-data/observations/latest/live_layers.json',
    route=>route.fulfill({json:staleLive}));
  const sampleNow=new Date().toISOString();
  const sampleSignals=[
    {id:'sig:taiwan',title:'Taiwan — <img src=x onerror=alert(1)>',severity:'active',tier_label:'Active',
      lon:121.5,lat:24.0,observed_at:sampleNow,provider:'ioda',category:'internet_reachability',
      detail:'Synthetic global signal for deterministic browser verification.',url:'https://example.org/signal-1'},
    ...Array.from({length:9},(_,i)=>({
      id:`sig:test:${i}`,title:`Global test signal ${i+2}`,
      severity:i<3?'high':i<6?'watch':'low',
      tier_label:i<3?'Escalation':i<6?'Watch':'Other signals',
      lon:20+i*6,lat:25+i*2,observed_at:sampleNow,provider:'gpsjam',category:'gnss_interference',
      detail:`Synthetic signal ${i+2}.`,url:`https://example.org/signal-${i+2}`,
    })),
  ];
  await page.route('**/atlas.json',async route=>{
    const res=await route.fetch();
    const json=await res.json();
    if(!Array.isArray(json.globe_events)||!json.globe_events.length)json.globe_events=sampleSignals;
    const todayIso=sampleNow.slice(0,10);
    json.reports=[...(Array.isArray(json.reports)?json.reports:[]),
      {id:'rep:test:1',hotspot_id:'taiwan',lon:121.5,lat:24.0,date:todayIso,
       category:'Official',title:'Synthetic dated report 1',assessment:'Reported',
       detail:'Test report.',source:'Synthetic source',url:'https://example.org/rep1',
       location_precision:'Test anchor'}];
    await route.fulfill({json});
  });
  page.on("pageerror",err=>errors.push(err.message));
  page.on("console",msg=>{if(msg.type()==="error")errors.push(msg.text());});
  await page.goto("http://127.0.0.1:8765/",{waitUntil:"networkidle",timeout:30000});
  await page.waitForSelector("#watchlist");
  assert.match(await page.title(),/CAIRN/);
  assert.equal(await page.locator("#tabFamilies").count(),0,"Indicator families moved to separate page");
  assert.equal(await page.locator("#familyWorkspace").count(),0,"Indicator families dialog removed from Atlas");
  assert.equal(await page.locator(".panel-more-tabs").count(),0,"Right panel has no extra tabs");
  assert.equal(await page.locator("#frictionBriefing").count(),0,"Right panel shows only filtered events");
  assert.equal(await page.locator("#executiveBrief, #layerHotspots, #layerCommands, #restrictionLiveStatus, .cairn-map-method").count(),0,"Removed top brief bar, legacy example theaters, combatant commands, status pill, and map notes popup");
  await page.waitForFunction(()=>document.querySelectorAll(".watch-card").length>=11,{timeout:15000});
  const withReports=await page.locator(".watch-card").count();
  await page.locator("#layerReports").uncheck();
  assert.equal(await page.locator(".watch-card").count(),10,"Unchecking reporting points removes report cards from right panel");
  await page.locator("#layerGlobalSignals").uncheck();
  assert.equal(await page.locator(".watch-card").count(),0,"Unchecking layer clears its events from right panel");
  await page.locator("#layerReports").check();
  assert.equal(await page.locator(".watch-card").count(),withReports-10,"Checking reporting points adds report items to right panel");
  await page.locator("#layerReports").uncheck();
  await page.locator("#layerGlobalSignals").check();
  assert.equal(await page.locator(".watch-card").count(),10);
  await page.locator("#watchSort").selectOption("newest");
  await page.locator("#watchSort").selectOption("criticality");
  const pixels=await page.locator("#globe").evaluate(canvas=>{
    const context=canvas.getContext("2d"),w=canvas.width,h=canvas.height;
    const samples=[[w/2,h/2],[w/2+40,h/2],[w/2-60,h/2],[w/2,h/2-45]];
    return samples.map(([x,y])=>Array.from(context.getImageData(x|0,y|0,1,1).data));
  });
  assert(pixels.some(p=>p[3]>0),"Globe canvas is blank");
  // Zoom must exceed the former 1.9× limit and reset to the default view.
  for(let i=0;i<6;i++)await page.locator("#zoomIn").click();
  const zoom=parseFloat(await page.locator("#zoomLevel").innerText());
  assert(zoom>1.9&&zoom<=40,"Extended zoom range did not apply");
  for(let i=0;i<8;i++)await page.locator("#zoomIn").click();
  const deepZoom=parseFloat(await page.locator("#zoomLevel").innerText());
  assert(deepZoom>5.5&&deepZoom<=40,"Close-range 40× globe zoom did not apply");
  await page.locator("#northView").click();
  assert.match(await page.locator("#zoomLevel").innerText(),/1\.0/);
  await page.locator("#discoveryToggle").click();
  assert.equal(await page.locator("#discoveryDrawer").isVisible(),true);
  assert.equal(await page.locator("#discoveryToggle").getAttribute("aria-expanded"),"true");
  assert.equal(await page.locator("#sidebar #discoveryLeads").count(),0,
    "Provisional leads must not occupy the left controls");
  await page.keyboard.press("Escape");
  assert.equal(await page.locator("#discoveryDrawer").isHidden(),true);
  await page.locator("#discoveryToggle").click();
  await page.locator("#discoveryClose").click();
  assert.equal(await page.locator("#discoveryDrawer").isHidden(),true);

  await page.locator('[data-severity="critical"]').click();
  assert.equal(await page.locator(".watch-card").count(),0,"Unverified Critical classification should not appear");
  await page.locator('[data-severity="all"]').click();
  assert.equal(await page.locator(".watch-card").count(),10);
  await page.locator("#layerReports").uncheck();
  await page.locator("#layerReports").check();
  await page.locator(".watch-card").first().click();
  await page.locator("#selectedDetail").waitFor({state:"visible"});
  assert.match(await page.locator("#selectedDetail").innerText(),/Open in Hypotheses|Metadata/i);
  await page.locator("#selectedDetail .detail-close").click();
  await page.locator(".watch-card").filter({hasText:"Taiwan"}).click();
  assert.match(await page.locator("#selectedDetail").innerText(),/Taiwan/i);
  assert.equal(await page.locator("#selectedDetail img").count(),0);

  await page.locator("#selectedDetail .detail-close").click();
  await page.locator("#collapseControls").click();
  assert(await page.locator("#sidebar").evaluate(node=>node.classList.contains("sidebar-minimized")));
  await page.locator("#collapseControls").click();
  assert(!(await page.locator("#sidebar").evaluate(node=>node.classList.contains("sidebar-minimized"))));

  await page.locator('#timeWindows [data-days="30"]').click();
  assert.match(await page.locator("#windowLabel").innerText(),/30|calendar day/i);
  const values=async()=>Promise.all([
    page.locator("#timeStart").inputValue(),page.locator("#timeEnd").inputValue()
  ]).then(v=>v.map(Number));
  const [presetStart,presetEnd]=await values();
  assert(presetEnd>=presetStart);
  // Starting/ending handles independently resize inclusive source-date window.
  await page.locator("#timeStart").evaluate(node=>{
    node.value=String(Math.min(Number(node.max),Number(node.value)+3));
    node.dispatchEvent(new Event("input",{bubbles:true}));
  });
  const [resizedStart,resizedEnd]=await values();
  assert.equal(resizedEnd,presetEnd);
  assert(resizedStart>=presetStart);
  assert.match(await page.locator("#windowLabel").innerText(),/Custom/);
  await page.locator("#timeEnd").evaluate(node=>{
    node.value=String(Math.max(Number(node.min),Number(node.value)-2));
    node.dispatchEvent(new Event("input",{bubbles:true}));
  });
  const [s1,e1]=await values();
  assert(e1>=s1,"Handles may not cross");
  // Slide the selected window without changing its duration.
  await page.locator("#stepBack").click();
  const [s2,e2]=await values();
  assert.equal(e2-s2,e1-s1);
  assert(s2<=s1&&e2<=e1);
  await page.locator("#timeSelection").focus();
  await page.keyboard.press("ArrowRight");
  const [s3,e3]=await values();
  assert.equal(e3-s3,e1-s1);
  assert.equal(s3,s1);
  // Pointer dragging the selected blue bar should shift both dates together.
  await page.locator('#timeWindows [data-days="30"]').click();
  const [dragStart,dragEnd]=await values();
  const selection=await page.locator("#timeSelection").boundingBox();
  assert(selection&&selection.width>20);
  const cx=selection.x+selection.width/2,cy=selection.y+selection.height/2;
  await page.mouse.move(cx,cy);
  await page.mouse.down();
  await page.mouse.move(cx-48,cy,{steps:6});
  await page.mouse.up();
  const [movedStart,movedEnd]=await values();
  assert.equal(movedEnd-movedStart,dragEnd-dragStart);
  assert(movedStart<=dragStart);
  assert(await page.locator("#timelineCaption").innerText());
  // Preset 90d max window and single-day handles should remain valid.
  await page.locator('#timeWindows [data-days="all"]').click();
  const [allStart,allEnd]=await values();
  assert.equal(allStart,0);
  assert(allEnd>=0&&allEnd<=89,"Timeline scrubber must be capped at 90 days");
  await page.locator('#timeWindows [data-days="1"]').click();
  const [oneStart,oneEnd]=await values();
  assert.equal(oneStart,oneEnd);

  await page.setViewportSize({width:900,height:850});
  const tabletBoxes=await Promise.all([
    page.locator(".map-area").boundingBox(),
    page.locator(".timeline").boundingBox(),
    page.locator(".watch-panel").boundingBox(),
  ]);
  assert(tabletBoxes[1].y>=tabletBoxes[0].y+tabletBoxes[0].height-2 &&
    tabletBoxes[2].y>=tabletBoxes[1].y+tabletBoxes[1].height-2,
    "At shrunk widths, Time analysis must sit directly below map and above Events");

  await page.setViewportSize({width:390,height:820});
  const mobileBoxes=await Promise.all([
    page.locator(".map-area").boundingBox(),
    page.locator(".timeline").boundingBox(),
    page.locator(".watch-panel").boundingBox(),
  ]);
  assert(mobileBoxes[1].y>=mobileBoxes[0].y+mobileBoxes[0].height-2 &&
    mobileBoxes[2].y>=mobileBoxes[1].y+mobileBoxes[1].height-2,
    "On mobile, Time analysis must sit directly below map and above Events");
  await page.locator("#openControls").click();
  assert(await page.locator("#sidebar").evaluate(node=>node.classList.contains("mobile-open")));
  await page.locator("#openControls").click();
  assert(!(await page.locator("#sidebar").evaluate(node=>node.classList.contains("mobile-open"))));

  await page.setViewportSize({width:1450,height:900});
  await page.reload({waitUntil:"networkidle"});
  await page.waitForFunction(()=>document.querySelectorAll(".watch-card").length>0);
  await page.waitForTimeout(350);
  await page.screenshot({path:"atlas-preview.jpg",type:"jpeg",quality:72});
  console.log("Atlas screenshot saved as atlas-preview.jpg for PR review.");
  // Deterministic feed QA: traffic stays hidden even when the feed contains tracks.
  const now=new Date().toISOString(), future=new Date(Date.now()+3600000).toISOString();
  const past=new Date(Date.now()-3600000).toISOString();
  const oldTenDays=new Date(Date.now()-10*86400000).toISOString();
  const fixture={version:1,layers:{
    aircraft:{status:'snapshot',checked_at:now,records:[
      {id:'fresh',title:'Fresh aircraft',lon:52,lat:20,observed_at:now,heading:90},
      {id:'old',title:'Stale aircraft',lon:52,lat:20,observed_at:past}]},
    ships:{status:'streaming',checked_at:now,records:[
      {id:'ship',title:'<img src=x onerror=alert(1)>',lon:53,lat:20,observed_at:now}]},
    advisories:{status:'snapshot',checked_at:now,records:[{id:'a',country:'Iran',level:4,title:'Iran advisory',url:'https://travel.state.gov/',detail:'Example advisory'}]},
    airspace:{status:'partial',checked_at:now,message:'Incomplete US coverage',records:[
      {id:'closed',title:'Active closure',source:'Synthetic FAA source',url:'https://example.org/closure',
        valid_from:past,valid_until:future,geometry:{type:'Polygon',
          coordinates:[[[50,19],[55,19],[55,23],[50,23],[50,19]]]}},
      {id:'circle',title:'Source-defined circle closure',source:'Synthetic authority',
        url:'https://example.org/circle',valid_from:past,valid_until:future,
        geometry:{type:'Circle',center:[52,20],radius_km:250}},
      {id:'bbox',title:'Source-defined box closure',source:'Synthetic authority',
        url:'https://example.org/box',valid_from:past,valid_until:future,
        geometry:{type:'BBox',coordinates:[[51,18],[54,22]]}},
      {id:'small-tfr',title:'Small FAA TFR perimeter',source:'Synthetic FAA source',
        url:'https://example.org/small-tfr',valid_from:past,valid_until:future,
        geometry:{type:'Polygon',coordinates:[[[-97.5,31.4],[-97.45,31.4],[-97.45,31.45],[-97.5,31.45],[-97.5,31.4]]]}},
      {id:'older-ongoing',title:'Older ongoing closure',source:'Synthetic FAA source',
        url:'https://example.org/older',valid_from:oldTenDays,valid_until:future,
        geometry:{type:'Circle',center:[40,30],radius_km:80}},
      {id:'bad-circle',title:'Invalid geometry',valid_from:past,valid_until:future,
        geometry:{type:'Circle',center:[180,90],radius_km:-12}},
      {id:'unsafe',title:'<img src=x onerror=alert(1)>',valid_from:past,valid_until:future},
      {id:'expired',title:'Expired closure',valid_from:past,valid_until:past},
      {id:'scheduled',title:'Scheduled closure',valid_from:future,valid_until:future}]},
    maritime:{status:'unavailable',checked_at:now,records:[]},
    embassies:{status:'snapshot',checked_at:now,records:[{id:'e',country:'Iran',title:'Departure notice',notice_only:true}]}
  }};
  await page.route('**/layers.json',route=>route.fulfill({json:fixture}));
  await page.reload({waitUntil:'networkidle'});
  assert.equal(await page.locator('#layer-aircraft, #layer-ships').count(),0);
  assert.equal(await page.locator('#measuredLayerControls input').count(),4);
  for(const key of ['advisories','airspace','maritime','embassies'])await page.locator('#layer-'+key).check();
  assert.equal(await page.locator('#layerStatus .feed-notice').count(),0,'Restrictions must appear in right toolbar instead of left sidebar box');
  const watchText=await page.locator('#watchlist').innerText();
  assert(!watchText.includes('Fresh aircraft')&&!watchText.includes('AIS vessels'));
  assert(!watchText.includes('Stale aircraft'));
  assert.match(watchText,/Active closure/);
  assert.match(watchText,/Source-defined circle closure/);
  assert.equal(await page.locator('#watchlist .watch-card.ongoing-dim').filter({hasText:'Older ongoing closure'}).count(),1,'Older still-active closure must render muted');
  assert.equal(await page.locator('#watchlist .watch-card:not(.ongoing-dim)').filter({hasText:'Active closure'}).count(),1,'New closure must stand out brightly');
  await page.locator('#timeWindows [data-days="1"]').click();
  await page.locator('#stepBack').click();
  await page.locator('#stepBack').click();
  assert.equal(await page.locator('#watchlist .watch-card').filter({hasText:'Active closure'}).count(),0,'Future closure relative to scrubbed window must stay hidden');
  assert.equal(await page.locator('#watchlist .watch-card.ongoing-dim').filter({hasText:'Older ongoing closure'}).count(),1,'Older active closure remains visible while dimmed');
  await page.locator('#stepForward').click();
  await page.locator('#stepForward').click();
  await page.locator('#timeWindows [data-days="7"]').click();
  await page.locator('#watchlist .watch-card').filter({hasText:'Source-defined circle closure'}).click();
  await page.locator("#selectedDetail .focus-restriction").click();
  const fitted=parseFloat(await page.locator("#zoomLevel").innerText());
  assert(fitted>5.5&&fitted<=40,"Focusing an official 250 km radius must zoom to legible area");
  assert(await page.locator("#selectedDetail").isHidden());
  await page.locator("#northView").click();
  assert.match(watchText,/Source-defined box closure/);
  assert(!watchText.includes("Invalid geometry"));
  const areaTest=await page.evaluate(()=>{
    const layers=window.AtlasLayers;
    const circle=layers.drawableGeometry({type:"Circle",center:[52,20],radius_km:250});
    const box=layers.drawableGeometry({type:"BBox",coordinates:[[51,18],[54,22]]});
    const antiMeridian=layers.drawableGeometry({type:"Rectangle",coordinates:[[178,10],[-178,15]]});
    return {circle:circle?.coordinates?.[0]?.length,
      box:box?.coordinates?.[0]?.length,
      dateline:antiMeridian?.coordinates?.[0]?.length,
      invalid:layers.validGeometry({type:"Circle",center:[52,20],radius_km:-12})};
  });
  assert(areaTest.circle>=90&&areaTest.box>=5&&areaTest.dateline>=5);
  assert.equal(areaTest.invalid,false);
  // A region without a point anchor must still be selectable on the globe.
  await page.locator("#northView").click();
  await page.waitForTimeout(150);
  const rect=await page.locator("#globe").boundingBox();
  await page.mouse.click(rect.x+rect.width/2,rect.y+rect.height/2);
  assert.match(await page.locator("#selectedDetail").innerText(),/Airspace restrictions|closure/i);
  await page.locator('#watchlist .watch-card').filter({hasText:'Small FAA TFR perimeter'}).click();
  await page.locator("#selectedDetail .focus-restriction").click();
  await page.waitForTimeout(150);
  await page.mouse.click(rect.x+rect.width/2,rect.y+rect.height/2);
  assert.match(await page.locator("#selectedDetail").innerText(),/Small FAA TFR perimeter/i);
  assert(!watchText.includes('Expired closure')&&!watchText.includes('Scheduled closure'));
  const summary=await page.evaluate(()=>window.AtlasLayers.statusSummary());
  assert(summary.layers.some(l=>l.key==='airspace'&&l.status==='partial'));
  assert.equal(await page.locator('#watchlist img').count(),0,'Feed titles must remain escaped');
  assert.equal(await page.evaluate(()=>window.AtlasLayers.countryFill('Iran')),'#ef879b99');
  await page.locator('#layer-embassies').uncheck();
  assert.equal(await page.evaluate(()=>window.AtlasLayers.countryFill('Iran')),'#f0657099');
  await page.locator('#watchlist .watch-card').filter({hasText:'Iran advisory'}).click();
  assert.match(await page.locator('#selectedDetail').innerText(),/State Department Level 4/);
  // Simulate a new source-dated snapshot from GitHub between Pages builds.
  const update={version:1,kind:"aiba_restriction_snapshot",
    generated_at:new Date().toISOString(),layers:{
      airspace:{status:"snapshot",checked_at:new Date().toISOString(),
        message:"Near-current test",records:[{id:"latest",title:"A NEW official sourced boundary",
          source:"Synthetic test authority",url:"https://example.org/latest",
          valid_from:past,valid_until:future,
          geometry:{type:"Circle",center:[52,20],radius_km:110}}]},
      maritime:{status:"unavailable",checked_at:new Date().toISOString(),
        message:"Source unavailable; not zero",records:[]}
    }};
  await page.route('**/aiba-feed-data/observations/latest/live_layers.json',
    route=>route.fulfill({json:update}));
  await page.evaluate(()=>window.AtlasLayers.refresh());
  const stateText=await page.locator("#watchlist").innerText();
  assert.match(stateText,/A NEW official sourced boundary/);
  assert(!stateText.includes("Source-defined circle closure"),
    "A newer source snapshot should replace the older static layer");
  assert.match(await page.evaluate(()=>window.AtlasLayers.statusSummary().sourceStatus),
               /Periodic GitHub snapshot/);
  // Simulate an unresponsive source and ensure the client exposes missingness,
  // not stale static data rebranded as a live provider.
  await page.route('**/aiba-feed-data/observations/latest/live_layers.json',
    route=>route.fulfill({json:staleLive}));
  await page.route('**/layers.json',route=>route.fulfill({status:503,body:'Unavailable'}));
  await page.reload({waitUntil:'networkidle'});
  await page.locator('#layer-airspace').check();
  assert.match(await page.locator('#watchlist').innerText(),/Feed unavailable/);
  // Verify multi-country linked story grouping, badge, and clickable linked location pills.
  await page.route('**/atlas.json',async route=>{
    const res=await route.fetch();
    const json=await res.json();
    const nowIso=new Date().toISOString();
    json.globe_events=[
      {id:'analyst:linked-test',story_id:'analyst:linked-test',linked_countries:['Russia','Ukraine'],
        title:'Russia and Ukraine linked multi-location test signal',severity:'high',tier_label:'Escalation',
        lon:90.87,lat:59.1,observed_at:nowIso,provider:'Reuters',category:'Reported incident',
        detail:'Synthetic dual-country item.',url:'https://example.org/linked'},
      {id:'analyst:linked-test::loc1',story_id:'analyst:linked-test',linked_countries:['Russia','Ukraine'],
        title:'Russia and Ukraine linked multi-location test signal',severity:'high',tier_label:'Escalation',
        lon:30.45,lat:48.69,observed_at:nowIso,provider:'Reuters',category:'Reported incident',
        detail:'Synthetic dual-country item.',url:'https://example.org/linked'}
    ];
    await route.fulfill({json});
  });
  await page.reload({waitUntil:'networkidle'});
  await page.waitForSelector('.watch-card[data-story-id="analyst:linked-test"]');
  assert.equal(await page.locator('.watch-card[data-story-id="analyst:linked-test"]').count(),1,
    "Sibling pins sharing a story_id must collapse into one sidebar card");
  assert.match(await page.locator('.watch-card[data-story-id="analyst:linked-test"] .linked-pin-badge').innerText(),/2 pins/);
  await page.locator('.watch-card[data-story-id="analyst:linked-test"]').click();
  await page.locator('#selectedDetail .linked-loc-pill').first().waitFor({state:'visible'});
  assert.equal(await page.locator('#selectedDetail .linked-loc-pill').count(),2);
  await page.locator('#selectedDetail .linked-loc-pill').nth(1).click();

  // The deliberate network failure is expected; JS runtime errors still fail.
  const unexpected=errors.filter(e=>!e.includes('503'));
  assert.equal(unexpected.length,0,"Console or page errors: "+unexpected.join(" | "));
  console.log("AIBA browser deep globe zoom, source-focus, rolling timeline, near-live fallback and official area shapes PASS");
  await browser.close();
})().catch(e=>{console.error(e);process.exit(1);});
