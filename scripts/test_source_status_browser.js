const {chromium}=require("playwright");
const assert=require("node:assert/strict");
(async()=>{
  const browser=await chromium.launch({headless:true});
  try{
    const page=await browser.newPage({viewport:{width:1440,height:860}});
    const errors=[];page.on("pageerror",e=>errors.push(e.message));
    await page.route("**/atlas.json",async route=>{
      const res=await route.fetch(), data=await res.json();
      data.status={...data.status,gdelt:{status:"current",checked_at:"2026-12-05T12:00:00Z"}};
      data.visibility_funnel={
        ...(data.visibility_funnel||{}),
        provider_health:[
          {name:"ioda",status:"current",asof:new Date().toISOString(),
            scope:"IODA limited country sample"},
          {name:"live_maritime",status:"stale_or_unavailable",
            asof:"2020-01-01T00:00:00Z",scope:"NIORD"},
          {name:"nga",status:"current",asof:null,snapshot_at:new Date().toISOString(),scope:"NGA"},
        ],
      };
      await route.fulfill({response:res,json:data});
    });
    await page.goto("http://127.0.0.1:8765/",{waitUntil:"domcontentloaded"});
    await page.waitForSelector("#watchlist");
    assert.equal(await page.locator("#faaNasPanel").count(),0,
      "FAA panel must not consume the evidence rail");
    assert.equal(await page.locator("a.source-health-link").count(),1);
    assert.ok(await page.locator(".watch-heading").evaluate(x=>x.getBoundingClientRect().height)<140,
      "Evidence family navigation should be compact");
    assert.ok(await page.locator("#watchlist").evaluate(x=>x.getBoundingClientRect().height)>=215,
      "The scrollable evidence region must remain readable");
    await page.locator(".cairn-nav [data-nav-group='health'] summary").click();
    await page.locator("a.source-health-link").click();
    await page.waitForURL("**/sources.html");
    await page.waitForFunction(()=>document.querySelectorAll("#sourceRows tr").length>=3);
    const text=await page.locator("#sourceRows").innerText();
    assert.match(text,/IODA connectivity/i);
    assert.match(text,/FAA temporary flight restrictions/i);
    assert.match(text,/GDELT news\/event index/i);
    assert.ok(await page.locator(".source-details").count()>=10);
    assert.equal(await page.locator(".source-details[open]").count(),0,"Source technical context hidden by default");
    await page.locator(".source-details summary").first().click();
    assert.ok(await page.locator(".source-details[open]").count()===1);
    assert.match(await page.locator(".source-details[open]").innerText(),/source|coverage|observations|bulletins|data/i);
    assert.match(text,/Alternative indicator/i);
    assert.match(text,/Context and corroboration/i);
    assert.ok(await page.locator(".source-note > summary").count()===1);
    assert.match(await page.locator("#sourceRows").textContent(),/News\/event-index background|indexes worldwide news coverage/i);
    assert.match(await page.locator("#sourceRows").textContent(),/Selected airport sample|monitored sample/i);
    assert.match(await page.locator(".brand").innerText(),/CAIRN/i);
    assert.ok(await page.locator(".source-description").count()>=10);
    assert.match(text,/Stale \/ unavailable/i);
    assert.match(await page.locator("#sourceAsOf").innerText(),/Health checked in browser.*Published Atlas snapshot/i);
    const gdelt=page.locator('[data-source-mode="gdelt"]');
    assert.match(await gdelt.locator("td").nth(3).innerText(),/2026-12-05/);
    assert.equal(await gdelt.locator("td").nth(4).innerText(),"Unavailable");
    const nga=page.locator('[data-source-mode="nga"]');
    assert.match(await nga.locator(".source-status-pill").innerText(),/Unknown/);
    assert.equal(await nga.locator("td").nth(3).innerText(),"Unavailable");
    assert.notEqual(await nga.locator("td").nth(4).innerText(),"Unavailable");
    const summary=await page.locator("#sourceSummary").innerText();
    const openMode=await page.locator(".source-details[open]").evaluate(e=>e.closest("tr").dataset.sourceMode);
    assert.equal(await page.locator("#sourceResetFilters").isDisabled(),true);
    await page.locator("#sourceSearch").fill("nonmatching-ux-fixture");
    assert.equal(await page.locator("#sourceRows tr[data-source-mode]").count(),0);
    await page.locator("#sourceResetFilters").click();
    assert.equal(await page.locator("#sourceSearch").evaluate(e=>document.activeElement===e),true);
    assert.equal(await page.locator("#sourceResetFilters").isDisabled(),true);
    assert.equal(await page.locator('tr[data-source-mode='+JSON.stringify(openMode)+'] .source-details').getAttribute("open"),"");
    assert.equal(await page.locator(".cairn-scroll-region").getAttribute("tabindex"),"0");
    await page.locator("#sourceSearch").fill("ioda");
    assert.equal(await page.locator("#sourceRows tr[data-source-mode]").count(),1);
    assert.equal(await page.locator("#sourceSummary").innerText(),summary);
    await page.locator("#sourceSearch").fill("");
    await page.locator("#sourceFilter").selectOption("unknown");
    assert.ok(await page.locator("#sourceRows tr[data-source-mode]").count()>0);
    assert.equal(await page.locator("#sourceRows .source-status-pill:not(.unknown)").count(),0);
    await page.locator("#sourceFilter").selectOption("all");
    await page.locator("#sourceRefresh").click();
    await page.waitForFunction(()=>!document.querySelector("#sourceRefresh").disabled);
    const coverage=await (await page.request.get("http://127.0.0.1:8765/coverage.json")).json();
    const link=page.locator('#sourceRows a[href^="coverage.html?source="]');
    assert.ok(await link.count()>0,"Source coverage links missing");
    const hrefs=await link.evaluateAll(nodes=>nodes.map(n=>n.getAttribute("href")));
    const exact=hrefs.find(h=>coverage.sources.some(s=>s.mode===new URL(h,"http://127.0.0.1:8765/").searchParams.get("source")));
    assert.ok(exact,"No exact source identifier shared by status and coverage");
    const mode=new URL(exact,"http://127.0.0.1:8765/").searchParams.get("source");
    await page.locator('#sourceRows a[href='+JSON.stringify(exact)+']').click();
    await page.waitForFunction(()=>document.querySelectorAll(".source-card.selected-source").length===1);
    assert.equal(await page.locator(".source-card").count(),1);
    assert.equal(await page.locator(".selected-source").getAttribute("data-source-mode"),mode);
    assert.equal(await page.locator(".selected-source").getAttribute("open"),"");
    await page.locator(".selected-source a[href^='sources.html?source=']").click();
    await page.waitForFunction(()=>document.querySelectorAll(".selected-source-row").length===1);
    assert.equal(await page.locator(".selected-source-row").getAttribute("data-source-mode"),mode);
    assert.equal(await page.locator("#sourceRows tr[data-source-mode]").count(),1);
    assert.equal(await page.locator(".selected-source-row .source-details").getAttribute("open"),"");
    await page.locator("#sourceClearSelection").click();
    assert.ok(await page.locator("#sourceRows tr[data-source-mode]").count()>1);
    await page.goto("http://127.0.0.1:8765/sources.html?source=synthetic-nonmatching-source",{waitUntil:"domcontentloaded"});
    await page.waitForFunction(()=>!document.querySelector("#sourceRefresh").disabled&&document.querySelector("#sourceSelectionText").textContent.includes("no exact entry"));
    assert.equal(await page.locator("#sourceRows tr[data-source-mode]").count(),0);
    await page.locator("#sourceClearSelection").click();
    assert.ok(await page.locator("#sourceRows tr[data-source-mode]").count()>1);
    await page.goto("http://127.0.0.1:8765/"+exact,{waitUntil:"domcontentloaded"});
    await page.waitForFunction(()=>document.querySelectorAll(".selected-source").length===1);
    await page.locator("#coverageClearSelection").click();
    assert.ok(await page.locator(".source-card").count()>1);
    assert.equal(await page.locator("#coverageSelection").isVisible(),false);
    await page.goto("http://127.0.0.1:8765/coverage.html?source=synthetic-nonmatching-source",{waitUntil:"domcontentloaded"});
    await page.waitForFunction(()=>document.querySelector("#coverageSelectionText").textContent.includes("no exact entry"));
    assert.equal(await page.locator(".source-card").count(),0);
    await page.locator("#coverageClearSelection").click();
    assert.ok(await page.locator(".source-card").count()>1);
    assert.equal(errors.length,0,"Browser JS errors: "+errors.join("; "));
    console.log("Source health page and compact evidence rail PASS");
  }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1});