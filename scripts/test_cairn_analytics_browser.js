/* CAIRN: Browser verification for Signal Attribution, Historical Backtesting,
 * Hypothesis Confidence & Falsification Criteria, and 30/60/90d Trend Graphs. */
const { chromium } = require("playwright");
const assert = require("node:assert/strict");

(async () => {
  const browser = await chromium.launch({ headless: true });
  try {
    const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
    const errors = [];
    page.on("pageerror", (e) => errors.push(e.message));

    // 1. Verify Hypotheses standing case view + Signal Attribution + Falsification + 30/60/90d Trends + Backtesting
    await page.goto("http://127.0.0.1:8765/hypotheses.html", {
      waitUntil: "domcontentloaded",
      timeout: 30000,
    });
    await page.waitForSelector("#caseList button, #caseList .case-btn", { timeout: 15000 });
    await page.click("#caseList button, #caseList .case-btn");
    await page.waitForSelector("#toggleAttributionBtn");

    // Click Signal Attribution toggle button and verify drawer opens
    await page.click("#toggleAttributionBtn");
    await page.waitForFunction(() => {
      const d = document.getElementById("attributionDrawer");
      return d && !d.hidden && d.classList.contains("is-open");
    });

    const caseChecks = await page.evaluate(() => {
      const bluf = document.getElementById("situationBlufHeader");
      const dirHost = document.getElementById("hypothesisDirectionHost");
      const achDet = document.querySelector("#caseDetail .ach-collapsible");
      const hypBars = document.querySelectorAll("#caseDetail .hyp-bar-card").length;
      const blufBeforeBars = Boolean(bluf && dirHost && (bluf.compareDocumentPosition(dirHost) & Node.DOCUMENT_POSITION_FOLLOWING));
      const barsBeforeAch = Boolean(dirHost && achDet && (dirHost.compareDocumentPosition(achDet) & Node.DOCUMENT_POSITION_FOLLOWING));
      const cfCard = document.querySelector("#caseDetail .cf-card");
      const cfText = cfCard ? cfCard.textContent : "";
      const caseSvg = document.querySelectorAll("#caseDetail svg.trend-svg").length;
      const btCards = document.querySelectorAll("#caseDetail .bt-card").length;
      const winBtns = Array.from(document.querySelectorAll("#caseDetail [data-trend-window]")).map((b) => b.getAttribute("data-trend-window"));
      return {
        blufBeforeBars,
        barsBeforeAch,
        hypBars,
        hasCf: Boolean(cfCard),
        hasFalsify: /Disproved if:/i.test(cfText),
        caseSvg,
        btCards,
        winBtns,
      };
    });
    assert.ok(caseChecks.blufBeforeBars && caseChecks.barsBeforeAch, "Expected Situation BLUF -> Hypothesis bars -> Expandable ACH order");
    assert.ok(caseChecks.hypBars >= 2, `Expected per-hypothesis bars for H1 + alternatives, got ${caseChecks.hypBars}`);
    assert.ok(caseChecks.hasCf && caseChecks.hasFalsify, "Expected Confidence & Falsification section inside case detail");
    assert.ok(caseChecks.caseSvg >= 1, "Expected 30/60/90d SVG trend chart inside case detail");
    assert.ok(caseChecks.btCards >= 1, "Expected retrospective backtesting timeline card inside case detail");
    assert.ok(caseChecks.winBtns.includes("30") && caseChecks.winBtns.includes("60") && caseChecks.winBtns.includes("90"), "Expected 30/60/90 window buttons");

    // Expand Trends & Backtesting drilldown (collapsed by default) before testing 60d window button
    await page.click('#caseDetail .cairn-drill[data-drill-id="trends"] > summary');
    await page.waitForSelector('#caseDetail [data-trend-window="60"]');
    await page.click('#caseDetail [data-trend-window="60"]');
    await page.waitForFunction(() => document.querySelector('#caseDetail [data-trend-window="60"]')?.classList.contains("is-active"));
    assert.ok((await page.$$("#caseDetail svg.trend-svg")).length >= 1, "Expected SVG trend chart after 60d toggle");

    // 2. Switch to Live signals & news checks tab and verify #hypWorkbenchPane actually hides (not overridden by display:grid)
    assert.equal(await page.locator("#hypWorkbenchPane").isVisible(), true, "Expected Monitored situations pane visible initially");
    await page.click("#tabGlobalRadar");
    await page.waitForFunction(() => {
      const wb = document.getElementById("preNewsWorkbench");
      return wb && !wb.hidden && Boolean(wb.querySelector(".analytics-section"));
    });
    assert.equal(await page.locator("#hypWorkbenchPane").isVisible(), false, "Expected Monitored situations pane hidden when Live signals tab is active");
    assert.equal(await page.locator("#preNewsWorkbench").isVisible(), true, "Expected Live signals pane visible");
    const wbChecks = await page.evaluate(() => ({
      svgCount: document.querySelectorAll("#preNewsWorkbench svg.trend-svg").length,
      btCount: document.querySelectorAll("#preNewsWorkbench .bt-card").length,
    }));
    assert.ok(wbChecks.svgCount >= 1, `Expected SVG trend chart on workbench, got ${wbChecks.svgCount}`);
    assert.ok(wbChecks.btCount >= 1, `Expected historical backtest card on workbench, got ${wbChecks.btCount}`);
    // Verify switching back to Monitored situations works on mobile viewport too
    await page.setViewportSize({ width: 390, height: 800 });
    await page.click("#tabWorkbench");
    assert.equal(await page.locator("#hypWorkbenchPane").isVisible(), true, "Expected Monitored situations pane visible on mobile after switching back");
    assert.equal(await page.locator("#preNewsWorkbench").isVisible(), false, "Expected Live signals pane hidden on mobile after switching back");
    await page.click("#tabGlobalRadar");
    assert.equal(await page.locator("#hypWorkbenchPane").isVisible(), false, "Expected Monitored situations pane hidden on mobile when Live signals tab clicked");
    assert.equal(await page.locator("#preNewsWorkbench").isVisible(), true, "Expected Live signals pane visible on mobile");
    await page.setViewportSize({ width: 1440, height: 900 });

    // 3. Verify Atlas evidence family Signal Attribution & Trend SVG on a fresh page
    const atlasPage = await browser.newPage({ viewport: { width: 1440, height: 900 } });
    atlasPage.on("pageerror", (e) => errors.push(e.message));
    await atlasPage.route("**/atlas.json", async (route) => {
      const response = await route.fetch();
      const data = await response.json();
      data.dynamic_bins = {
        schema: "aiba.dynamic-evidence-bins.v1",
        registry_status: "available",
        candidate_count_total: 1,
        candidate_count_displayed: 1,
        truncated: false,
        emerging_count: 1,
        monitoring_count: 0,
        quiet_count: 0,
        families: [
          {
            id: "family:test-attr",
            kind: "source_root_candidate",
            title: "Synthetic maritime shipping divergence",
            state: "emerging",
            first_observed_at: "2026-11-18T12:00:00Z",
            last_observed_at: "2026-12-08T12:00:00Z",
            information_root_count: 2,
            source_record_count: 3,
            source_families: ["maritime_restriction"],
            providers: ["Maritime Feed"],
            case_hints: ["hormuz"],
            geography_label: "Strait of Hormuz",
            geography_precision: "country_or_sea",
            map_eligible: false,
            source_independence_established: false,
            event_occurrence_verified: false,
            warning_approved: false,
            anomaly_metric: {
              status: "calibrated_metric",
              z_score: 3.4,
              metric: "Transit delay",
              unit: "hours",
              source_id: "synthetic",
              axis_limit: 5,
              observed: 14,
              mean: 4,
              sd: 2.94,
            },
            descriptive_metric: {
              status: "descriptive_matched_cohort",
              robust_deviation_score: 2.8,
              current_period: "2026-12-08",
              comparable_periods: 30,
              source_health: "fresh",
            },
            descriptive_change: {
              status: "new_measurement_period",
              score_delta: 1.2,
              points: [
                { computed_at: "2026-12-06T00:00:00Z", period: "2026-12-06", status: "descriptive", score: 0.9 },
                { computed_at: "2026-12-07T00:00:00Z", period: "2026-12-07", status: "descriptive", score: 1.6 },
                { computed_at: "2026-12-08T00:00:00Z", period: "2026-12-08", status: "descriptive", score: 2.8 },
              ],
            },
            evidence_facets: {
              profile: "general",
              values: [{ key: "delay", label: "AIS transit delay", status: "supported" }],
            },
            reason: "Synthetic test attribution",
            sources: [],
          },
        ],
      };
      await route.fulfill({ response, json: data });
    });
    await atlasPage.route("**/aiba-feed-data/**", (route) => route.fulfill({ status: 503, body: "offline test" }));
    await atlasPage.goto("http://127.0.0.1:8765/", { waitUntil: "domcontentloaded", timeout: 30000 });
    const tabFamilies = await atlasPage.$("#tabFamilies");
    if (tabFamilies) await tabFamilies.click();
    await atlasPage.waitForSelector(".family-card", { timeout: 15000 });
    await atlasPage.locator(".family-card", { hasText: "Synthetic maritime shipping divergence" }).first().click();
    await atlasPage.waitForSelector(".attr-drill");
    await atlasPage.waitForSelector(".atlas-trend-svg");

    assert.equal(errors.length, 0, `Unexpected browser errors: ${errors.join("; ")}`);
    console.log("test_cairn_analytics_browser: PASS");
  } finally {
    await browser.close();
  }
})();
