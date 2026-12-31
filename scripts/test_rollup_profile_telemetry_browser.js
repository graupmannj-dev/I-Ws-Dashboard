/* CAIRN: Browser verification for Briefings top-nav dropdown, bottom Legal/Privacy footer,
 * Email Signup, Cookieless US/EU Analytics compliance, removed Hotspot labels toggle, and Profile Alerts. */
const { chromium } = require("playwright");
const assert = require("node:assert/strict");

(async () => {
  const browser = await chromium.launch({ headless: true });
  try {
    const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
    const errors = [];
    page.on("pageerror", (e) => errors.push(e.message));

    // 1. Check top-nav Briefings dropdown, removed Hotspot labels, cookie-free telemetry & legal footer
    await page.goto("http://127.0.0.1:8765/", { waitUntil: "domcontentloaded", timeout: 30000 });
    await page.waitForSelector("#cairnSiteFooter");
    await page.waitForFunction(() => Boolean(window.CAIRN_TELEMETRY?.getComplianceReport));

    const telemetryState = await page.evaluate(() => ({
      docCookie: document.cookie,
      report: window.CAIRN_TELEMETRY.getComplianceReport(),
      footerText: document.getElementById("cairnSiteFooter")?.innerText || "",
      hasHotspotLabelsToggle: Boolean(document.getElementById("layerLabels")),
      hasBriefingsNav: Boolean(document.querySelector('[data-nav-group="briefings"]')),
    }));
    assert.equal(telemetryState.docCookie, "", "Must set ZERO cookies (US/EU cookie-banner-free requirement)");
    assert.equal(telemetryState.report.cookieCount, 0);
    assert.equal(telemetryState.report.cookie_banner_required, false);
    assert.ok(/0 cookies/i.test(telemetryState.footerText), "Expected explicit cookieless notice in bottom legal footer");
    assert.equal(telemetryState.hasHotspotLabelsToggle, false, "Hotspot labels checkbox should be removed from Atlas left bar");
    assert.equal(telemetryState.hasBriefingsNav, true, "Briefings dropdown must be present in top nav");

    // 2. Open subscription & profile modal via top-nav Briefings dropdown
    await page.click('[data-nav-group="briefings"] summary');
    await page.click('[data-cairn-open="rollup"]');
    await page.waitForSelector("#cairnSubEmail");
    await page.fill("#cairnSubEmail", "watcher@example.org");
    await page.click("#cairnSaveSubBtn");
    await page.waitForSelector("#cairnSubStatus");
    assert.match(await page.locator("#cairnSubStatus").innerText(), /watcher@example\.org/i);

    // Switch to Profile & Shift Thresholds tab inside modal
    await page.click('[data-subtab="profile"]');
    await page.waitForSelector("[data-region-chip]");
    await page.locator('[data-region-chip="Korean Peninsula"]').click();
    await page.fill("#cairnThresholdNumber", "0.15");
    await page.locator("#cairnThresholdNumber").dispatchEvent("change");
    await page.click("#cairnSaveProfileBtn");
    await page.waitForSelector("#cairnProfileStatus");

    const savedProfile = await page.evaluate(() => JSON.parse(localStorage.getItem("cairn_user_profile_v1") || "{}"));
    assert.equal(savedProfile.email, "watcher@example.org");
    assert.ok(savedProfile.regions.includes("Korean Peninsula"));
    assert.equal(savedProfile.threshold, 0.15);

    // Switch to Account & Custom AORs tab inside modal, verify Auth UI & create custom AOR
    await page.click('[data-subtab="aors"]');
    await page.waitForSelector("#cairnAuthForm");
    assert.equal(await page.locator('[data-subtab="leadtimes"]').count(), 0, "Admin Lead-Time Tracker tab must stay hidden for non-admin users");
    assert.equal(await page.locator("#cairnAuthEmail").getAttribute("type"), "text", "Login input must support username like admin or email");
    await page.fill("#aorNameInput", "Hormuz Test");
    await page.fill("#aorCountriesInput", "iran");
    await page.fill("#aorKeywordsInput", "hormuz, maritime");
    await page.click("#cairnSaveAorBtn");
    await page.waitForSelector("#cairnAorStatus");
    const aorState = await page.evaluate(() => ({
      list: JSON.parse(localStorage.getItem("cairn_custom_aors_v1") || "[]"),
      active: window.CAIRN_PROFILE?.getActiveAor?.(),
      hasAccountBar: Boolean(document.getElementById("cairnAccountBar")),
      hasLoginAorAction: Boolean(document.querySelector('[data-nav-group="briefings"] [data-cairn-open="aors"]')),
      cookieStillEmpty: document.cookie,
    }));
    assert.equal(aorState.list.length, 1);
    assert.equal(aorState.active?.name, "Hormuz Test");
    assert.equal(aorState.hasAccountBar, false, "Floating account bar should be removed from sub-header");
    assert.equal(aorState.hasLoginAorAction, true, "AOR management action must live inside Log-In dropdown");
    assert.equal(aorState.cookieStillEmpty, "");
    await page.click('[data-activate-aor]');
    assert.equal(await page.evaluate(() => window.CAIRN_PROFILE?.getActiveAor?.()), null);

    // Close modal & test bottom footer Traffic & Privacy trigger
    await page.click("#cairnCloseModalBtn");
    await page.click("#cairnFooterPrivacyBtn");
    await page.waitForFunction(() => /Cookie-Banner-Free/i.test(document.getElementById("cairnModalBody")?.innerText || ""));
    await page.click("#cairnCloseModalBtn");

    // 3. Verify standalone rollup.html page + feed.xml RSS link
    await page.goto("http://127.0.0.1:8765/rollup.html", { waitUntil: "domcontentloaded", timeout: 30000 });
    await page.waitForSelector("#rollupWorkbenchHost .cairn-rollup-table");
    const rollupCheck = await page.evaluate(() => ({
      title: document.title,
      rssHref: document.querySelector('#rollupWorkbenchHost a[href="feed.xml"]')?.getAttribute("href"),
      rows: document.querySelectorAll(".cairn-rollup-table tbody tr").length,
      cookieAfter: document.cookie,
    }));
    assert.equal(rollupCheck.rssHref, "feed.xml");
    assert.ok(rollupCheck.rows >= 1, "Expected weekly hypothesis mover rows on rollup.html");
    assert.equal(rollupCheck.cookieAfter, "");

    assert.equal(errors.length, 0, `Unexpected page errors: ${errors.join("; ")}`);
    console.log("test_rollup_profile_telemetry_browser: PASS");
  } finally {
    await browser.close();
  }
})();
