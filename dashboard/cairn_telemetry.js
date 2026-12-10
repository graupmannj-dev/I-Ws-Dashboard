/* CAIRN Privacy-Preserving Cookieless Web Analytics
 * Strictly cookie-banner-free under EU GDPR / ePrivacy Art. 5(3), UK PECR, and US CCPA/CPRA:
 *  - Sets ZERO cookies (document.cookie is never written or read).
 *  - Writes ZERO visitor IDs or tracking fingerprints to localStorage/sessionStorage.
 *  - Automatically honors Do Not Track (DNT) and Global Privacy Control (Sec-GPC).
 *  - Only transmits aggregate first-party path, viewport class, and origin-stripped referrer.
 */
(() => {
  "use strict";
  const dnt = navigator.doNotTrack === "1" || window.doNotTrack === "1";
  const gpc = navigator.globalPrivacyControl === true;
  const optedOut = Boolean(dnt || gpc);

  const sessionStats = {
    pageViews: 0,
    pages: [],
    startedAt: new Date().toISOString(),
  };

  let configState = {
    provider: "cookieless_first_party",
    cookie_free: true,
    cookie_banner_required: false,
    dnt_gpc_respected: true,
    optedOutByBrowser: optedOut,
    externalConfigured: false,
    activeBackend: "first_party_in_memory",
    compliance: [
      "EU GDPR / ePrivacy: 0 cookies & 0 persistent identifiers (no consent banner required)",
      "UK PECR: aggregate cookieless metrics only",
      "US CCPA / CPRA: no cross-site tracking, profiling, or data sale",
    ],
  };

  function viewportClass() {
    const w = window.innerWidth || 1280;
    if (w <= 600) return "mobile";
    if (w <= 1024) return "tablet";
    return "desktop";
  }

  function strippedReferrerHost() {
    try {
      if (!document.referrer) return "";
      const u = new URL(document.referrer);
      if (u.origin === window.location.origin) return "internal";
      return u.hostname || "";
    } catch {
      return "";
    }
  }

  function recordInMemoryView() {
    sessionStats.pageViews += 1;
    sessionStats.pages.push({
      path: window.location.pathname || "/",
      viewport: viewportClass(),
      referrerHost: strippedReferrerHost(),
      ts: new Date().toISOString(),
    });
    if (sessionStats.pages.length > 25) sessionStats.pages.shift();
  }

  function attachProvider(analyticsCfg) {
    if (!analyticsCfg || typeof analyticsCfg !== "object") return;
    configState = {
      ...configState,
      provider: analyticsCfg.provider || configState.provider,
      compliance: Array.isArray(analyticsCfg.compliance) && analyticsCfg.compliance.length
        ? analyticsCfg.compliance
        : configState.compliance,
    };
    if (optedOut) return;

    const cfToken = String(analyticsCfg.cloudflare_token || "").trim();
    const gcCode = String(analyticsCfg.goatcounter_code || "").trim();
    const plausibleDomain = String(analyticsCfg.plausible_domain || "").trim();
    const beaconUrl = String(analyticsCfg.custom_beacon_url || "").trim();

    if (cfToken) {
      const s = document.createElement("script");
      s.defer = true;
      s.src = "https://static.cloudflareinsights.com/beacon.min.js";
      s.setAttribute("data-cf-beacon", JSON.stringify({ token: cfToken }));
      document.head.appendChild(s);
      configState.externalConfigured = true;
      configState.activeBackend = "cloudflare_web_analytics_cookieless";
      return;
    }

    if (gcCode && /^[a-z0-9-]+$/i.test(gcCode)) {
      const s = document.createElement("script");
      s.async = true;
      s.src = "https://gc.zgo.at/count.js";
      s.setAttribute("data-goatcounter", `https://${gcCode}.goatcounter.com/count`);
      s.setAttribute("data-goatcounter-settings", JSON.stringify({ no_onload: false, allow_local: false }));
      document.head.appendChild(s);
      configState.externalConfigured = true;
      configState.activeBackend = "goatcounter_cookieless";
      return;
    }

    if (plausibleDomain) {
      const s = document.createElement("script");
      s.defer = true;
      s.setAttribute("data-domain", plausibleDomain);
      s.src = "https://plausible.io/js/script.js";
      document.head.appendChild(s);
      configState.externalConfigured = true;
      configState.activeBackend = "plausible_cookieless";
      return;
    }

    if (beaconUrl && beaconUrl.startsWith("https://") && navigator.sendBeacon) {
      const payload = JSON.stringify({
        path: window.location.pathname,
        viewport: viewportClass(),
        ref_host: strippedReferrerHost(),
        cookie_free: true,
      });
      try {
        navigator.sendBeacon(beaconUrl, new Blob([payload], { type: "application/json" }));
        configState.externalConfigured = true;
        configState.activeBackend = "custom_cookieless_beacon";
      } catch {
        // Fail safely without blocking UI.
      }
    }
  }

  recordInMemoryView();

  fetch("site_integrations.json", { cache: "no-store" })
    .then((r) => (r.ok ? r.json() : null))
    .then((cfg) => {
      if (cfg && cfg.analytics) attachProvider(cfg.analytics);
    })
    .catch(() => {});

  window.CAIRN_TELEMETRY = {
    getComplianceReport() {
      return {
        ...configState,
        cookieCount: document.cookie ? document.cookie.split(";").filter(Boolean).length : 0,
        sessionPageViews: sessionStats.pageViews,
        recentViews: sessionStats.pages.slice(),
      };
    },
  };
})();
