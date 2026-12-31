/* Stable four-page CAIRN navigation and mobile Atlas controls. */
const {chromium}=require("playwright");
const assert=require("node:assert/strict");

const pages=[
  {url:"/", key:"atlas"},
  {url:"/hypotheses.html", key:"hypotheses"},
  {url:"/families.html", key:"families"},
  {url:"/sources.html", key:"sources"},
  {url:"/coverage.html", key:"coverage"}
];
const expected=[
  {key:"atlas",href:"./",text:"Atlas"},
  {key:"hypotheses",href:"hypotheses.html",text:"Hypotheses"},
  {key:"sources",href:"sources.html",text:"Sources & status"},
  {key:"coverage",href:"coverage.html",text:"Coverage & gaps"}
];
const origin="http://127.0.0.1:8765";
(async()=>{
  const browser=await chromium.launch({headless:true});
  try {
    for(const viewport of [{width:1440,height:850},{width:760,height:850},{width:390,height:800}]){
      const page=await browser.newPage({viewport});
      const errors=[];page.on("pageerror",e=>errors.push(e.message));
      const positions=[];
      for(const target of pages){
        const started=performance.now();
        await page.goto(origin+target.url,{waitUntil:"domcontentloaded"});
        const domReadyMs=Math.round(performance.now()-started);
        // Time basic rendered-content availability, not the quality of any
        // assessment or a human's ability to interpret it. Local fixture only.
        const readySelector={atlas:"#watchlist button, #watchlist .empty",hypotheses:".case-tile",
          families:"#familyWorkspaceList",sources:"#sourceRows tr[data-source-mode]",coverage:".source-card"}[target.key];
        await page.locator(readySelector).first().waitFor({state:"attached",timeout:15000});
        const contentReadyMs=Math.round(performance.now()-started);
        console.log("CAIRN offline UX timing "+JSON.stringify({
          page:target.key,viewport:viewport.width,domReadyMs,contentReadyMs}));
        const skip=page.locator(".cairn-skip-link");
        assert.equal(await skip.count(),1,"One keyboard bypass");
        assert.equal(await page.locator("main#cairn-main").count(),1,"One main landmark");
        await page.keyboard.press("Tab");
        assert.equal(await skip.evaluate(e=>document.activeElement===e),true,"Keyboard bypass first");
        assert.ok(await skip.evaluate(e=>e.getBoundingClientRect().top>=0),"Focused bypass is visible");
        await page.keyboard.press("Enter");
        assert.equal(await page.locator("#cairn-main").evaluate(e=>document.activeElement===e),true,"Bypass focuses main");
        const links=page.locator(".cairn-topbar nav.cairn-nav a[data-nav]");
        assert.equal(await links.count(),5,"Five navigation destinations across Atlas, Analysis, and Data health");
        assert.equal(await page.locator(".cairn-nav[aria-label='Primary navigation']").count(),1);
        assert.equal(await page.locator(".cairn-nav [data-nav='atlas']").isVisible(),true);
        assert.equal(await page.locator(".cairn-nav [data-nav-group='analysis'] summary").isVisible(),true);
        assert.equal(await page.locator(".cairn-nav [data-nav-group='health'] summary").isVisible(),true);
        assert.equal(await page.locator(".cairn-nav [aria-current='page']").count(),1);
        assert.equal(await page.locator(".cairn-nav [aria-current='page']").getAttribute("data-nav"),target.key);
        const geom=await page.locator(".cairn-nav").evaluate(e=>{
          const r=e.getBoundingClientRect();
          const h=e.closest(".cairn-topbar").getBoundingClientRect();
          return {x:r.x,y:r.y,width:r.width,height:r.height,
                  relativeX:r.x-h.x,relativeY:r.y-h.y,headerHeight:h.height};
        });
        positions.push(geom);
        assert.ok(geom.width>250,"Navigation too narrow");
        assert.ok(geom.x>=0&&geom.x+geom.width<=viewport.width+2,
                  "Navigation clipped horizontally");
        // Ensure no visual page-specific header metrics shift the primary navigation.
        if(target.key==="atlas"){
          assert.equal(await page.locator("#collectorHealth").count(),0,
                       "Duplicated source health should not exist in Atlas sidebar");
          assert.equal(await page.getByText("Collection health and source times").count(),0);
          assert.equal(await page.locator(".atlas-meta").count(),0,
                       "Atlas-specific sub-header bar should be removed for a cleaner top view");
          assert.equal(await page.locator("#discoveryLeads").count(),1,
                       "Unlocated discovery UI must still load");
          if(viewport.width<=480){
            await page.locator("#openControls").click();
            assert.equal(await page.locator("#sidebar").isVisible(),true);
            await page.locator("#openControls").click();
            assert.equal(await page.locator("#sidebar").isVisible(),false);
          }
        }
      }
      for(const geo of positions.slice(1)){
        assert.ok(Math.abs(geo.relativeX-positions[0].relativeX)<=2,
                  "Navigation x shifts relative to header: "+JSON.stringify(positions));
        assert.ok(Math.abs(geo.relativeY-positions[0].relativeY)<=2,
                  "Navigation y shifts relative to header: "+JSON.stringify(positions));
        assert.ok(Math.abs(geo.headerHeight-positions[0].headerHeight)<=2,
                  "Header heights differ: "+JSON.stringify(positions));
        assert.ok(Math.abs(geo.width-positions[0].width)<=2,
                  "Navigation width shifts: "+JSON.stringify(positions));
      }
      // Direct, bidirectional cross-page navigation from Sources to Hypotheses via dropdowns.
      await page.goto(origin+"/sources.html",{waitUntil:"domcontentloaded"});
      await page.locator(".cairn-nav [data-nav-group='analysis'] summary").click();
      await page.locator(".cairn-nav [data-nav='hypotheses']").click();
      await page.waitForURL("**/hypotheses.html");
      assert.equal(await page.locator(".cairn-nav [aria-current='page']").getAttribute("data-nav"),
                   "hypotheses");
      await page.locator(".cairn-nav [data-nav-group='health'] summary").click();
      await page.locator(".cairn-nav [data-nav='sources']").click();
      await page.waitForURL("**/sources.html");
      assert.equal(await page.locator(".cairn-nav [aria-current='page']").getAttribute("data-nav"),
                   "sources");
      assert.deepEqual(errors,[],"Browser page errors: "+errors.join("; "));
      await page.close();
    }
    const page=await browser.newPage({viewport:{width:1440,height:850}});
    await page.goto(origin+"/hypotheses.html",{waitUntil:"domcontentloaded"});
    const atlas=await (await page.request.get(origin+"/atlas.json")).json();
    const hypotheses=await (await page.request.get(origin+"/hypotheses.json")).json();
    const shared=hypotheses.hypotheses.filter(c=>atlas.hotspots.some(h=>h.id===c.id));
    assert.ok(shared.length>0,"No exact shared case identity to test");
    const id=shared[shared.length-1].id;
    await page.locator(".case-tile").first().waitFor();
    await page.locator('.case-tile[data-case-id='+JSON.stringify(id)+']').click();
    await page.locator(".cairn-nav [data-nav='atlas']").click();
    await page.waitForFunction(id=>Array.from(document.querySelectorAll(".watch-card.selected")).some(x=>x.dataset.caseId===id),id);
    assert.equal(await page.locator("#selectedDetail").isVisible(),true);
    await page.locator(".cairn-nav [data-nav-group='analysis'] summary").click();
    await page.locator(".cairn-nav [data-nav='hypotheses']").click();
    await page.waitForFunction(id=>Array.from(document.querySelectorAll(".case-tile[aria-pressed=true]")).some(x=>x.dataset.caseId===id),id);
    await page.locator(".cairn-nav [data-nav='atlas']").click();
    await page.waitForFunction(id=>Array.from(document.querySelectorAll(".watch-card.selected")).some(x=>x.dataset.caseId===id),id);
    const other=atlas.hotspots.find(h=>h.id!==id&&shared.some(c=>c.id===h.id));
    if(other){
      await page.locator('.watch-card[data-case-id='+JSON.stringify(other.id)+']').click();
      await page.locator(".cairn-nav [data-nav-group='analysis'] summary").click();
      await page.locator(".cairn-nav [data-nav='hypotheses']").click();
      await page.waitForFunction(id=>Array.from(document.querySelectorAll(".case-tile[aria-pressed=true]")).some(x=>x.dataset.caseId===id),other.id);
    }
    await page.evaluate(()=>sessionStorage.setItem("cairn.selected-case.v1","synthetic-nonmatching-case"));
    await page.locator(".cairn-nav [data-nav='atlas']").click();
    await page.waitForFunction(()=>document.querySelector("#dataNotice").textContent.includes("no matching published Atlas entry"));
    assert.equal(await page.locator(".watch-card.selected").count(),0);
    assert.equal(await page.locator("#selectedDetail").isVisible(),false);
    await page.close();
    console.log("CAIRN shared navigation: desktop/tablet/phone, position stable, active states, source-hypothesis links, sidebar dedup, mobile Layers PASS");
  } finally {await browser.close();}
})().catch(error=>{console.error(error);process.exitCode=1});
