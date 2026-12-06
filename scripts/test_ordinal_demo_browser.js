const {chromium}=require("playwright");
const assert=require("node:assert/strict");
const origin="http://127.0.0.1:8765";
(async()=>{
 const browser=await chromium.launch({headless:true});
 try{
  for(const viewport of [{width:1440,height:850},{width:390,height:800}]){
   const page=await browser.newPage({viewport});
   const requests=[],errors=[];
   page.on("request",r=>requests.push(r.url()));
   page.on("pageerror",e=>errors.push(e.message));
   // The educational panel must work without the live hypothesis script.
   await page.route("**/dashboard/hypotheses.js",route=>route.abort());
   await page.goto(origin+"/hypotheses.html",{waitUntil:"load"});
   const initialRequests=requests.length;
   const $=id=>page.locator("#"+id);
   await page.locator("#ordinalDemo > summary").click();
   assert.equal(await $("demoOriginal").innerText(),"+2");
   assert.match(await $("demoInitialReason").innerText(),/60 to 70/);
   await $("demoRating").focus();
   await page.keyboard.press("End");
   assert.equal(await $("demoCurrent").innerText(),"+5");
   assert.equal(await $("demoMarker").evaluate(e=>e.style.left),"100%");
   await $("demoRationale").fill("First fictional practice revision.");
   await $("demoSave").click();
   await $("demoRating").focus();
   await page.keyboard.press("Home");
   assert.equal(await $("demoCurrent").innerText(),"-5");
   assert.equal(await $("demoMarker").evaluate(e=>e.style.left),"0%");
   await $("demoRationale").fill("<b>Second fictional practice revision.</b>");
   await $("demoSave").click();
   assert.equal(await $("demoHistory").locator("li").count(),2);
   assert.match(await $("demoHistory").locator("li").first().textContent(),/\+5 → -5/);
   assert.match(await $("demoHistory").locator("li").last().textContent(),/\+2 → \+5/);
   assert.equal(await $("demoHistory").locator("b").count(),0);
   assert.equal(await $("demoOriginal").innerText(),"+2");
   await $("demoRating").fill("3"); // unsaved
   await $("demoRecord").selectOption("b");
   assert.equal(await $("demoCurrent").innerText(),"-2");
   await $("demoRecord").selectOption("a");
   assert.equal(await $("demoCurrent").innerText(),"-5");
   await $("demoRecord").selectOption("c");
   assert.equal(await $("demoCurrent").innerText(),"Unassessed");
   assert.equal(await $("demoMarker").isVisible(),false);
   await $("demoUnassessed").uncheck();
   assert.equal(await $("demoCurrent").innerText(),"0");
   assert.equal(await $("demoMarker").evaluate(e=>e.style.left),"50%");
   assert.equal(await $("demoMarker").isVisible(),true);
   assert.equal(await $("demoHistory").locator("li").count(),2);
   assert.equal(requests.length,initialRequests,"Practice interactions must not request or submit data");
   await page.reload({waitUntil:"load"});
   await page.locator("#ordinalDemo > summary").click();
   assert.equal(await $("demoCurrent").innerText(),"+2");
   assert.match(await $("demoHistory").textContent(),/No practice revisions/);
   assert.equal(errors.length,0,errors.join("; "));
   console.log("Isolated fictional ordinal practice PASS at "+viewport.width+"px");
   await page.route("https://api.worldbank.org/v2/country/WLD/indicator/**",async route=>{
    const id=route.request().url().split("/indicator/")[1].split("?")[0];
    const rows=Array.from({length:10},(_,i)=>({indicator:{id},countryiso3code:"WLD",date:String(2014+i),value:id==="SP.DYN.LE00.IN"?60+i:80+2*i}));
    await route.fulfill({json:[{pages:1},rows],headers:{"access-control-allow-origin":"*"}});
   });
   await page.goto(origin+"/civilian_research.html",{waitUntil:"load"});
   await page.waitForFunction(()=>document.querySelector("#civilian-status").textContent.startsWith("2 of 2"));
   const sections=page.locator("#civilian-results section");
   assert.equal(await sections.count(),2);
   assert.match(await sections.nth(0).innerText(),/2023\): 69\.00 years/);
   assert.match(await sections.nth(0).innerText(),/2024: 70\.00; last-value baseline: 69\.00/);
   assert.match(await sections.nth(0).innerText(),/recent-drift 0\.00; last-value 1\.00/);
   assert.match(await sections.nth(1).innerText(),/2024: 100\.00; last-value baseline: 98\.00/);
   await page.unroute("https://api.worldbank.org/v2/country/WLD/indicator/**");
   await page.route("https://api.worldbank.org/v2/country/WLD/indicator/**",route=>route.fulfill({status:503,headers:{"access-control-allow-origin":"*"}}));
   await page.reload({waitUntil:"load"});
   await page.waitForFunction(()=>document.querySelector("#civilian-status").textContent.startsWith("0 of 2"));
   assert.equal(await page.getByText("No assessment or projection.",{exact:false}).count(),2);
   assert.equal(await page.getByText("Illustrative projection for",{exact:false}).count(),0);
   assert.equal(errors.length,0,errors.join("; "));
   console.log("Fixed civilian annual statistics automatic assessment and unavailable state PASS at "+viewport.width+"px");
   await page.close();
  }
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1});
