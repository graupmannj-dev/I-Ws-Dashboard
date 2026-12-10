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

    // 1. Verify Hypotheses workbench + case analytics features
    await page.goto("http://127.0.0.1:8765/hypotheses.html", {
      waitUntil: "domcontentloaded",
      timeout: 30000,
    });
    await page.waitForSelector("#preNewsHost, #casesList");

    // Switch to Emergent Workbench if not active and verify global trends + backtesting + emergent cf-inline
    const wbTab = await page.$('#modeTabWorkbench, [data-mode="workbench"], button:has-text("Emergent")');
    if (wbTab) await wbTab.click();
    await page.waitForFunction(() => !!document.querySelector(".analytics-section"));

    const wbChecks = await page.evaluate(() => {
      const svgs = document.querySelectorAll("svg.trend-svg");
      const btCards = document.querySelectorAll(".bt-card");
      const winBtns = Array.from(document.querySelectorAll("[data-trend-window]")).map((b) => b.getAttribute("data-trend-window"));
      const cfInline = document.querySelectorAll(".emergent-card .cf-inline").length;
      return { svgCount: svgs.length, btCount: btCards.length, winBtns, cfInline };
    });
    assert.ok(wbChecks.svgCount >= 1, `Expected at least 1 SVG trend chart on workbench, got ${wbChecks.svgCount}`);
    assert.ok(wbChecks.btCount >= 1, `Expected at least 1 historical backtest card, got ${wbChecks.btCount}`);
    assert.ok(wbChecks.winBtns.includes("30") && wbChecks.winBtns.includes("60") && wbChecks.winBtns.includes("90"), "Expected 30/60/90 window buttons");

    // Test clicking 60d window button keeps SVG rendered
    const btn60 = await page.$('[data-trend-window="60"]');
    if (btn60) {
      await btn60.click();
      await page.waitForFunction(() => document.querySelector('[data-trend-window="60"]')?.classList.contains("is-active"));
      assert.ok((await page.$$("svg.trend-svg")).length >= 1, "Expected SVG trend chart after 60d toggle");
    }

    // Open first standing hypothesis case and verify Attribution drawer + Confidence/Falsification + Case Trends & Backtest
    const casesTab = await page.$('#modeTabCases, [data-mode="cases"], button:has-text("Cases"), .case-btn');
    if (casesTab) await casesTab.click();
    await page.waitForSelector("#casesList button, #casesList .case-btn, #casesList a", { timeout: 10000 });
    const firstCase = await page.$("#casesList button, #casesList .case-btn");
    if (firstCase) await firstCase.click();
    await page.waitForSelector("#toggleAttributionBtn");

    // Click Signal Attribution toggle button and verify drawer opens
    await page.click("#toggleAttributionBtn");
    await page.waitForFunction(() => {
      const d = document.getElementById("attributionDrawer");
      return d && !d.hidden && d.classList.contains("is-open");
    });

    const caseChecks = await page.evaluate(() => {
      const cfCard = document.querySelector("#caseDetail .cf-card");
      const cfText = cfCard ? cfCard.textContent : "";
      const caseSvg = document.querySelectorAll("#caseDetail svg.trend-svg").length;
      return {
        hasCf: Boolean(cfCard),
        hasFalsify: /Falsification criteria/i.test(cfText),
        caseSvg,
      };
    });
    assert.ok(caseChecks.hasCf && caseChecks.hasFalsify, "Expected Confidence & Falsification section inside case detail");
    assert.ok(caseChecks.caseSvg >= 1, "Expected 30/60/90d SVG trend chart inside case detail");

    // 2. Verify Atlas evidence family Signal Attribution & Trend SVG on click
    await page.route("**/atlas.json", async (route) => {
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
    await page.route("**/aiba-feed-data/**", (route) => route.fulfill({ status: 503, body: "offline test" }));
    await page.goto("http://127.0.0.1:8765/", { waitUntil: "domcontentloaded", timeout: 30000 });
    await page.waitForFunction(() => document.querySelectorAll(".family-card").length === 1);
    await page.click(".family-card");
    await page.waitForSelector(".attr-drill");
    await page.waitForSelector(".atlas-trend-svg");

    assert.equal(errors.length, 0, `Unexpected browser errors: ${errors.join("; ")}`);
    console.log("test_cairn_analytics_browser: PASS");
  } finally {
    await browser.close();
  }
})();
