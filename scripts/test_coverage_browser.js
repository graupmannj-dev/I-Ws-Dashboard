const {chromium}=require("playwright");
const assert=require("node:assert/strict");
(async()=>{
 const browser=await chromium.launch({headless:true});
 try {
  const page=await browser.newPage({viewport:{width:1380,height:850}});
  const errors=[];page.on("pageerror",e=>errors.push(e.message));
  await page.route("**/aggregate_comparison_history.json",route=>route.fulfill({json:{
    schema:"cairn.aggregate-comparison-history.v1",warnings_approved:0,status:"available",
    snapshot_count:3,invalid_snapshot_count:0,snapshot_limit_reached:true,series_limit_reached:true,series:[{series:"Synthetic aggregate",unit:"units",points:[
      {computed_at:"2026-12-05T08:00:00Z",period:"2026-11",score:-1.5,value:80,status:"descriptive",new_period:true},
      {computed_at:"2026-12-05T11:00:00Z",period:"2026-11",score:-1.5,value:80,status:"descriptive",new_period:false},
      {computed_at:"2026-12-05T14:00:00Z",period:null,score:null,value:null,status:"unavailable",new_period:false}
    ]}]}}));
  await page.route("**/metric_baselines.json",route=>route.fulfill({json:{
    schema:"cairn.metric-cohort-baselines.v1",series_ready_for_descriptive_deviation:2,
    series:[
      {series:"Synthetic defined zero",status:"descriptive_matched_cohort",robust_deviation_score:0,zero_mad_no_division:false,comparable_historical_points:5},
      {series:"Synthetic zero dispersion",status:"descriptive_matched_cohort",robust_deviation_score:null,zero_mad_no_division:true,comparable_historical_points:5}
    ]}}));
  await page.goto("http://127.0.0.1:8765/",{waitUntil:"domcontentloaded"});
  await page.locator(".cairn-nav [data-nav-group='health'] summary").click();
  await page.locator("a.coverage-link").click();
  await page.waitForURL("**/coverage.html");
  await page.waitForFunction(()=>document.querySelectorAll(".source-card").length>=20);
  assert.match(await page.locator("#coverageSummary").innerText(),/Documented source modes/i);
  await page.waitForFunction(()=>document.querySelector("#metricDetails").textContent.includes("1 defined deviations of 2 measured series"));
  assert.match(await page.locator("#metricDetails").textContent(),/2 matched cohorts/);
  assert.match(await page.locator("#metricDetails").textContent(),/zero dispersion, deviation undefined/);
  await page.locator("#aggregateHistory").locator("..").locator("summary").first().click();
  await page.locator(".aggregate-history-series summary").click();
  assert.match(await page.locator("#aggregateHistory").innerText(),/3 retained computation receipts/);
  assert.match(await page.locator("#aggregateHistory").innerText(),/receipt display capped/);
  assert.match(await page.locator("#aggregateHistory").innerText(),/series display capped/);
  assert.equal(await page.locator(".aggregate-history-table tbody tr").count(),3);
  assert.match(await page.locator(".aggregate-history-table tbody tr").nth(0).innerText(),/Unavailable/);
  assert.match(await page.locator(".aggregate-history-table tbody tr").nth(1).innerText(),/Same source period/);
  assert.match(await page.locator(".aggregate-history-table tbody tr").nth(2).innerText(),/-1.50/);
  assert.equal(await page.locator(".disclaimer").isVisible(),false,"Detailed coverage limits collapsed by default");
  await page.locator(".disclaimer").locator("..").locator("summary").click();
  assert.match(await page.locator(".disclaimer").innerText(),/specific falsifiable prediction/i);
  const total=await page.locator(".source-card").count();
  await page.locator("#coverageClass").selectOption("global_unlocated");
  assert.ok((await page.locator(".source-card").count()) < total);
  assert.match(await page.locator("#sourceList").innerText(),/wiki edits/i);
  await page.locator("#coverageClass").selectOption("national_sample");
  await page.locator("#coverageSearch").fill("sg_mpa");
  assert.equal(await page.locator(".source-card").count(),1);
  await page.locator(".source-card summary").first().click();
  assert.match(await page.locator(".source-card").first().innerText(),/What it is:/i);
  assert.match(await page.locator(".source-card").first().innerText(),/Not established/i);
  await page.locator("#coverageSearch").fill("nonmatching-ux-fixture");
  assert.equal(await page.locator(".source-card").count(),0);
  await page.locator("#coverageResetFilters").click();
  assert.equal(await page.locator("#coverageSearch").evaluate(e=>document.activeElement===e),true);
  assert.equal(await page.locator("#coverageResetFilters").isDisabled(),true);
  assert.equal(await page.locator(".source-card").count(),total);
  assert.equal(await page.locator('.source-card[data-source-mode="sg_mpa"]').getAttribute("open"),"");
  assert.equal(await page.locator("#coverageCount").getAttribute("role"),"status");
  await page.unroute("**/aggregate_comparison_history.json");
  await page.route("**/aggregate_comparison_history.json",route=>route.fulfill({json:{
    schema:"cairn.aggregate-comparison-history.v1",warnings_approved:0,status:"unknown",
    snapshot_count:0,invalid_snapshot_count:0,series:[]}}));
  await page.reload({waitUntil:"domcontentloaded"});
  await page.waitForFunction(()=>document.querySelector("#aggregateHistory").textContent.includes("Unsupported history artifact"));
  assert.doesNotMatch(await page.locator("#aggregateHistory").textContent(),/No as-computed history retained yet/);
  for(const fixture of [
    {status:"available",snapshot_count:0,invalid_snapshot_count:0,series:[]},
    {status:"not_yet_retained",snapshot_count:0,invalid_snapshot_count:2,series:[]},
    {status:"invalid_history",snapshot_count:0,invalid_snapshot_count:0,series:[]},
    {status:"available",snapshot_count:2,invalid_snapshot_count:0,series:[{series:"Synthetic",points:[]}]}
  ]){
    await page.unroute("**/aggregate_comparison_history.json");
    await page.route("**/aggregate_comparison_history.json",route=>route.fulfill({json:{
      schema:"cairn.aggregate-comparison-history.v1",warnings_approved:0,...fixture}}));
    await page.reload({waitUntil:"domcontentloaded"});
    await page.waitForFunction(()=>document.querySelector("#aggregateHistory").textContent.includes("Unsupported history artifact"));
    assert.equal(await page.locator(".aggregate-history-series").count(),0);
  }
  assert.equal(errors.length,0,errors.join("; "));
  console.log("CAIRN source geography and missingness browser checks PASS");
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1});