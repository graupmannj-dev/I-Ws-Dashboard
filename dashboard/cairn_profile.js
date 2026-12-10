/* CAIRN Weekly Roll-Up viewer, Email Signup, User Profile Alert Thresholds, & Traffic Compliance UI */
(() => {
  "use strict";
  const PROFILE_KEY = "cairn_user_profile_v1";
  const SEEN_SCORES_KEY = "cairn_last_seen_scores_v1";

  const DEFAULT_REGIONS = [
    "Middle East / Iran & Gulf",
    "Taiwan Strait / Indo-Pacific",
    "Eastern Europe / Russia-NATO",
    "Korean Peninsula",
    "Horn of Africa",
    "South Asia (Af-Pak)",
    "Great Lakes (DRC-Rwanda)",
    "Southeast Asia",
    "Americas & Arctic",
  ];

  const DEFAULT_TOPICS = [
    "Maritime & Chokepoints",
    "Aviation & Airspace",
    "Internet / BGP Outages",
    "Prediction Markets",
    "Official Advisories",
    "OSINT Social Radar",
    "Media vs. Alt Divergence",
  ];

  function esc(v) {
    return String(v ?? "").replace(/[&<>"']/g, (ch) => (
      { "&": "&amp;", "<": "&lt;", ">": "&gt;", "\"": "&quot;", "'": "&#39;" }[ch]
    ));
  }

  function loadProfile() {
    try {
      const raw = localStorage.getItem(PROFILE_KEY);
      if (raw) {
        const parsed = JSON.parse(raw);
        if (parsed && typeof parsed === "object") {
          return {
            email: String(parsed.email || ""),
            weekly_rollup: parsed.weekly_rollup !== false,
            alerts_enabled: parsed.alerts_enabled !== false,
            regions: Array.isArray(parsed.regions) ? parsed.regions : [],
            topics: Array.isArray(parsed.topics) ? parsed.topics : [],
            threshold: Number.isFinite(Number(parsed.threshold)) ? Number(parsed.threshold) : 0.20,
            saved_at: parsed.saved_at || null,
          };
        }
      }
    } catch {
      // Ignore storage errors cleanly.
    }
    return {
      email: "",
      weekly_rollup: true,
      alerts_enabled: true,
      regions: ["Middle East / Iran & Gulf", "Taiwan Strait / Indo-Pacific"],
      topics: ["Maritime & Chokepoints", "Internet / BGP Outages"],
      threshold: 0.20,
      saved_at: null,
    };
  }

  function saveProfile(profile) {
    const clean = {
      ...profile,
      saved_at: new Date().toISOString(),
    };
    try {
      localStorage.setItem(PROFILE_KEY, JSON.stringify(clean));
    } catch {
      // Fail gracefully if storage disabled.
    }
    return clean;
  }

  function loadSeenScores() {
    try {
      const raw = localStorage.getItem(SEEN_SCORES_KEY);
      return raw ? JSON.parse(raw) : {};
    } catch {
      return {};
    }
  }

  function saveSeenScores(movers) {
    const map = {};
    for (const m of movers || []) {
      if (m.id && typeof m.current_score === "number") map[m.id] = m.current_score;
    }
    try {
      localStorage.setItem(SEEN_SCORES_KEY, JSON.stringify(map));
    } catch {
      // Ignore storage failures cleanly.
    }
  }

  let cachedRollup = null;
  let cachedIntegrations = null;
  let activeSubTab = "rollup";
  let statusNotice = "";

  async function ensureDataLoaded() {
    if (!cachedRollup) {
      try {
        const res = await fetch("weekly_rollup.json", { cache: "no-store" });
        if (res.ok) cachedRollup = await res.json();
      } catch {
        // Optional when offline.
      }
    }
    if (!cachedIntegrations) {
      try {
        const res = await fetch("site_integrations.json", { cache: "no-store" });
        if (res.ok) cachedIntegrations = await res.json();
      } catch {
        // Optional when offline.
      }
    }
  }

  function matchingMovers(profile, rollup) {
    const movers = Array.isArray(rollup?.hypothesis_movers) ? rollup.hypothesis_movers : [];
    const regs = new Set(profile.regions || []);
    const tops = new Set(profile.topics || []);
    const lastSeen = loadSeenScores();
    const out = [];
    for (const m of movers) {
      const mRegs = Array.isArray(m.regions) ? m.regions : [];
      const mTops = Array.isArray(m.topics) ? m.topics : [];
      const regMatch = !regs.size || regs.has("Global") || mRegs.some((r) => regs.has(r));
      const topMatch = !tops.size || mTops.some((t) => tops.has(t));
      if (!regMatch || !topMatch) continue;
      const prevSeen = typeof lastSeen[m.id] === "number" ? lastSeen[m.id] : m.prior_score;
      const delta = (typeof m.current_score === "number" && typeof prevSeen === "number")
        ? Math.round((m.current_score - prevSeen) * 1000) / 1000
        : m.delta_score;
      const absD = typeof delta === "number" ? Math.abs(delta) : 0;
      out.push({
        ...m,
        local_delta: delta,
        exceeds_threshold: typeof delta === "number" && absD >= Number(profile.threshold || 0.2),
      });
    }
    return out;
  }

  function renderPanelContent(container) {
    const profile = loadProfile();
    const rollup = cachedRollup;
    const integrations = cachedIntegrations || {};
    const subCfg = integrations.subscriptions || {};
    const regionChoices = (rollup?.region_options?.length ? rollup.region_options : DEFAULT_REGIONS);
    const topicChoices = (rollup?.topic_options?.length ? rollup.topic_options : DEFAULT_TOPICS);
    const telemetry = window.CAIRN_TELEMETRY?.getComplianceReport?.() || {
      cookieCount: 0,
      cookie_banner_required: false,
      dnt_gpc_respected: true,
      optedOutByBrowser: false,
      activeBackend: "first_party_in_memory",
      sessionPageViews: 1,
      compliance: [
        "EU GDPR / ePrivacy: 0 cookies & 0 persistent identifiers",
        "US CCPA / CPRA: no cross-site tracking or sale",
      ],
    };

    const tabsHtml =
      '<div class="cairn-subtabs" role="tablist">' +
      `<button type="button" class="cairn-subtab ${activeSubTab === "rollup" ? "is-active" : ""}" data-subtab="rollup">Sunday Roll-Up &amp; Email Signup</button>` +
      `<button type="button" class="cairn-subtab ${activeSubTab === "profile" ? "is-active" : ""}" data-subtab="profile">Profile &amp; Shift Threshold Alerts</button>` +
      `<button type="button" class="cairn-subtab ${activeSubTab === "traffic" ? "is-active" : ""}" data-subtab="traffic">Cookie-Free Traffic Privacy</button>` +
      "</div>";

    let bodyHtml = "";
    if (activeSubTab === "rollup") {
      const bullets = (rollup?.biggest_developments || ["Weekly roll-up data will populate after build."])
        .map((b) => `<li>${esc(b)}</li>`)
        .join("");
      const moversRows = (rollup?.hypothesis_movers || []).slice(0, 8).map((m) => {
        const sc = typeof m.current_score === "number" ? (m.current_score > 0 ? "+" : "") + m.current_score.toFixed(2) : "—";
        const dlt = typeof m.delta_score === "number" ? (m.delta_score > 0 ? "+" : "") + m.delta_score.toFixed(2) : "—";
        return `<tr><td><strong>${esc(m.title)}</strong><br><small class="muted">${esc((m.regions || []).join(", "))}</small></td>` +
          `<td>${esc(sc)}</td><td>${esc(dlt)}</td><td>${esc(m.confidence_tier || "")}</td></tr>`;
      }).join("");
      bodyHtml =
        '<div class="cairn-card-box">' +
        `<h3>${esc(rollup?.period_label || "Sunday Evening Weekly Roll-Up")}</h3>` +
        `<p class="muted">${esc(subCfg.sunday_rollup_label || "Generated automatically every Sunday evening (~6:00 PM EST / 23:00 UTC)")} · <a href="feed.xml" target="_blank" rel="noopener noreferrer">RSS feed</a></p>` +
        `<ul class="cairn-bullet-list">${bullets}</ul>` +
        (moversRows
          ? '<table class="cairn-rollup-table"><thead><tr><th>Hypothesis</th><th>Score</th><th>7d Δ</th><th>Confidence</th></tr></thead>' +
            `<tbody>${moversRows}</tbody></table>`
          : "") +
        "</div>" +
        '<div class="cairn-card-box">' +
        "<h4>Subscribe your email for the Sunday Evening Roll-Up</h4>" +
        '<form id="cairnSignupForm">' +
        '<div class="cairn-field-row">' +
        `<input class="cairn-input" id="cairnSubEmail" type="email" required placeholder="analyst@example.org" value="${esc(profile.email)}" aria-label="Email address for Sunday Roll-Up and threshold alerts">` +
        '<button type="submit" class="cairn-util-btn" id="cairnSaveSubBtn">Subscribe &amp; Save Profile</button>' +
        "</div>" +
        `<label class="cairn-field-row"><input type="checkbox" id="cairnOptRollup" ${profile.weekly_rollup ? "checked" : ""}> <span>Receive the Sunday evening Weekly Roll-Up digest</span></label>` +
        `<label class="cairn-field-row"><input type="checkbox" id="cairnOptAlerts" ${profile.alerts_enabled ? "checked" : ""}> <span>Also email me when hypotheses in my Regions/Topics cross my shift threshold</span></label>` +
        "</form>" +
        (statusNotice ? `<p class="cairn-alert-hit" id="cairnSubStatus">${esc(statusNotice)}</p>` : "") +
        "</div>";
    } else if (activeSubTab === "profile") {
      const matched = matchingMovers(profile, rollup);
      const hitsHtml = matched.length
        ? matched.slice(0, 8).map((m) => {
          const dStr = typeof m.local_delta === "number" ? (m.local_delta > 0 ? "+" : "") + m.local_delta.toFixed(2) : "baseline set";
          const sc = typeof m.current_score === "number" ? (m.current_score > 0 ? "+" : "") + m.current_score.toFixed(2) : "—";
          return `<div class="cairn-alert-hit ${m.exceeds_threshold ? "" : "calm"}">` +
            `<strong>${esc(m.title)}</strong> (${esc((m.regions || []).join(", "))}) · Score <strong>${esc(sc)}</strong> · Change: <strong>${esc(dStr)}</strong>` +
            (m.exceeds_threshold ? " — <strong>Exceeds threshold!</strong>" : " — Watching") +
            "</div>";
        }).join("")
        : '<p class="muted">No hypotheses match your selected Region + Topic filters yet.</p>';

      const regChips = regionChoices.map((r) => {
        const on = (profile.regions || []).includes(r);
        return `<button type="button" class="cairn-chip ${on ? "is-selected" : ""}" data-region-chip="${esc(r)}" aria-pressed="${on}">${esc(r)}</button>`;
      }).join("");

      const topChips = topicChoices.map((t) => {
        const on = (profile.topics || []).includes(t);
        return `<button type="button" class="cairn-chip ${on ? "is-selected" : ""}" data-topic-chip="${esc(t)}" aria-pressed="${on}">${esc(t)}</button>`;
      }).join("");

      const exportEntry = JSON.stringify({
        email: profile.email || "you@example.org",
        weekly_rollup: profile.weekly_rollup,
        alerts_enabled: profile.alerts_enabled,
        regions: profile.regions,
        topics: profile.topics,
        threshold: profile.threshold,
      }, null, 2);

      bodyHtml =
        '<div class="cairn-card-box">' +
        "<h3>1. Geographic regions of interest</h3>" +
        `<div class="cairn-chip-group">${regChips}</div>` +
        "<h3>2. Indicator topics of interest</h3>" +
        `<div class="cairn-chip-group">${topChips}</div>` +
        "<h3>3. Hypothesis shift alert threshold</h3>" +
        '<div class="cairn-threshold-row">' +
        `<input type="range" id="cairnThresholdRange" min="0.05" max="1.00" step="0.05" value="${esc(profile.threshold)}">` +
        `<input type="number" class="cairn-input" style="max-width:96px;flex:0" id="cairnThresholdNumber" min="0.05" max="1.00" step="0.05" value="${esc(profile.threshold)}">` +
        `<span class="muted">Trigger alert when evidence balance shifts by ≥ <strong>${esc(Number(profile.threshold).toFixed(2))}</strong> (scale −1.0 to +1.0)</span>` +
        "</div>" +
        '<div class="cairn-field-row">' +
        '<button type="button" class="cairn-util-btn" id="cairnSaveProfileBtn">Save Region &amp; Threshold Profile</button>' +
        '<button type="button" class="cairn-util-btn secondary" id="cairnMarkBaselineBtn">Set Current Scores as My Baseline</button>' +
        '<button type="button" class="cairn-util-btn secondary" id="cairnCopyProfileBtn">Copy Subscriber JSON</button>' +
        "</div>" +
        (statusNotice ? `<p class="cairn-alert-hit" id="cairnProfileStatus">${esc(statusNotice)}</p>` : "") +
        "</div>" +
        '<div class="cairn-card-box">' +
        `<h4>Matching hypotheses for your profile (${matched.length})</h4>` +
        hitsHtml +
        "</div>" +
        '<div class="cairn-card-box">' +
        "<h4>Zero-cost GitHub Actions Email Relay Payload</h4>" +
        '<p class="muted">Because GitHub Pages is static, add this profile entry to your private <code>CAIRN_SUBSCRIBERS_JSON</code> GitHub Secret (or connect a webhook in <code>data/site_integrations.json</code>) alongside <code>SMTP_*</code> or <code>RESEND_API_KEY</code> secrets.</p>' +
        `<pre class="cairn-code-preview">${esc(exportEntry)}</pre>` +
        "</div>";
    } else {
      const compList = (telemetry.compliance || []).map((c) => `<li>${esc(c)}</li>`).join("");
      bodyHtml =
        '<div class="cairn-card-box">' +
        "<h3>US &amp; EU Cookie-Banner-Free Traffic Tracker</h3>" +
        `<p><strong>Cookies set by tracker:</strong> ${esc(telemetry.cookieCount)} · ` +
        `<strong>Cookie banner required:</strong> ${telemetry.cookie_banner_required ? "Yes" : "No"} · ` +
        `<strong>DNT / GPC browser signal:</strong> ${telemetry.optedOutByBrowser ? "Opted out by browser" : "Active (cookieless)"}</p>` +
        `<p><strong>Active telemetry backend:</strong> <code>${esc(telemetry.activeBackend)}</code> · ` +
        `<strong>In-memory session views:</strong> ${esc(telemetry.sessionPageViews)}</p>` +
        `<ul class="cairn-bullet-list">${compList}</ul>` +
        '<p class="muted">To persist global visitor counts in a free dashboard with zero cookies in both US &amp; EU, add your free <code>cloudflare_token</code> (Cloudflare Web Analytics) or <code>goatcounter_code</code> into <code>data/site_integrations.json</code>.</p>' +
        "</div>";
    }

    container.innerHTML = tabsHtml + bodyHtml;
    bindPanelEvents(container, subCfg);
  }

  function bindPanelEvents(container, subCfg) {
    container.querySelectorAll("[data-subtab]").forEach((btn) => {
      btn.addEventListener("click", () => {
        activeSubTab = btn.getAttribute("data-subtab") || "rollup";
        statusNotice = "";
        renderPanelContent(container);
      });
    });

    container.querySelectorAll("[data-region-chip]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const prof = loadProfile();
        const val = btn.getAttribute("data-region-chip");
        const set = new Set(prof.regions || []);
        if (set.has(val)) set.delete(val);
        else set.add(val);
        prof.regions = [...set];
        saveProfile(prof);
        renderPanelContent(container);
      });
    });

    container.querySelectorAll("[data-topic-chip]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const prof = loadProfile();
        const val = btn.getAttribute("data-topic-chip");
        const set = new Set(prof.topics || []);
        if (set.has(val)) set.delete(val);
        else set.add(val);
        prof.topics = [...set];
        saveProfile(prof);
        renderPanelContent(container);
      });
    });

    const rng = container.querySelector("#cairnThresholdRange");
    const num = container.querySelector("#cairnThresholdNumber");
    const syncThreshold = (raw) => {
      const v = Math.max(0.05, Math.min(1.0, Number(raw) || 0.2));
      const prof = loadProfile();
      prof.threshold = v;
      saveProfile(prof);
      if (rng) rng.value = String(v);
      if (num) num.value = String(v);
    };
    if (rng) rng.addEventListener("change", () => { syncThreshold(rng.value); renderPanelContent(container); });
    if (num) num.addEventListener("change", () => { syncThreshold(num.value); renderPanelContent(container); });

    const signupForm = container.querySelector("#cairnSignupForm");
    if (signupForm) {
      signupForm.addEventListener("submit", async (e) => {
        e.preventDefault();
        const emailInput = container.querySelector("#cairnSubEmail");
        const optRoll = container.querySelector("#cairnOptRollup");
        const optAlert = container.querySelector("#cairnOptAlerts");
        const email = (emailInput?.value || "").trim().toLowerCase();
        if (!email || !email.includes("@")) {
          statusNotice = "Enter a valid email address.";
          renderPanelContent(container);
          return;
        }
        const prof = saveProfile({
          ...loadProfile(),
          email,
          weekly_rollup: optRoll ? optRoll.checked : true,
          alerts_enabled: optAlert ? optAlert.checked : true,
        });
        if (cachedRollup?.hypothesis_movers) saveSeenScores(cachedRollup.hypothesis_movers);
        const ep = String(subCfg.subscribe_endpoint || "").trim();
        if (ep.startsWith("https://")) {
          try {
            const resp = await fetch(ep, {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify(prof),
            });
            statusNotice = resp.ok
              ? `Subscribed ${email} remotely and saved local profile.`
              : `Saved local profile for ${email}; remote relay returned HTTP ${resp.status}.`;
          } catch {
            statusNotice = `Saved local profile for ${email}; configure a relay endpoint in site_integrations.json for remote sync.`;
          }
        } else {
          statusNotice = `Saved subscription profile for ${email} locally. Open the Profile tab to copy JSON for your CAIRN_SUBSCRIBERS_JSON GitHub Secret.`;
        }
        renderPanelContent(container);
      });
    }

    const saveProfBtn = container.querySelector("#cairnSaveProfileBtn");
    if (saveProfBtn) {
      saveProfBtn.addEventListener("click", () => {
        const prof = loadProfile();
        saveProfile(prof);
        statusNotice = `Profile saved (${prof.regions.length} region(s), ${prof.topics.length} topic(s), threshold ≥ ${Number(prof.threshold).toFixed(2)}).`;
        renderPanelContent(container);
      });
    }

    const baselineBtn = container.querySelector("#cairnMarkBaselineBtn");
    if (baselineBtn) {
      baselineBtn.addEventListener("click", () => {
        if (cachedRollup?.hypothesis_movers) saveSeenScores(cachedRollup.hypothesis_movers);
        statusNotice = "Current hypothesis scores saved as your browser baseline for shift comparisons.";
        renderPanelContent(container);
      });
    }

    const copyBtn = container.querySelector("#cairnCopyProfileBtn");
    if (copyBtn) {
      copyBtn.addEventListener("click", async () => {
        const prof = loadProfile();
        const text = JSON.stringify(prof, null, 2);
        try {
          await navigator.clipboard.writeText(text);
          statusNotice = "Subscriber JSON copied to clipboard.";
        } catch {
          statusNotice = "Copy ready in the preview box below.";
        }
        renderPanelContent(container);
      });
    }
  }

  function ensureModal() {
    let backdrop = document.getElementById("cairnProfileModal");
    if (backdrop) return backdrop;
    backdrop = document.createElement("div");
    backdrop.id = "cairnProfileModal";
    backdrop.className = "cairn-modal-backdrop";
    backdrop.hidden = true;
    backdrop.innerHTML =
      '<div class="cairn-modal-panel" role="dialog" aria-modal="true" aria-labelledby="cairnModalTitle">' +
      '<div class="cairn-modal-head">' +
      '<div><h2 id="cairnModalTitle">Weekly Roll-Up, Email Alerts &amp; Profile</h2>' +
      '<p class="muted" style="margin:4px 0 0">Cookieless analytics · Zero consent banner needed (US &amp; EU)</p></div>' +
      '<button type="button" class="cairn-close-btn" id="cairnCloseModalBtn">Close</button>' +
      "</div>" +
      '<div id="cairnModalBody">Loading…</div>' +
      "</div>";
    document.body.appendChild(backdrop);
    backdrop.addEventListener("click", (e) => {
      if (e.target === backdrop) backdrop.hidden = true;
    });
    backdrop.querySelector("#cairnCloseModalBtn")?.addEventListener("click", () => {
      backdrop.hidden = true;
    });
    return backdrop;
  }

  async function openModal(tab = "rollup") {
    activeSubTab = tab;
    statusNotice = "";
    const backdrop = ensureModal();
    backdrop.hidden = false;
    await ensureDataLoaded();
    const body = backdrop.querySelector("#cairnModalBody");
    if (body) renderPanelContent(body);
  }

  function mountSiteFooter() {
    if (document.getElementById("cairnSiteFooter")) return;
    const footer = document.createElement("footer");
    footer.id = "cairnSiteFooter";
    footer.className = "cairn-site-footer";
    footer.setAttribute("aria-label", "Legal, privacy, and cookieless traffic compliance notice");
    footer.innerHTML =
      '<div class="cairn-footer-meta">' +
      '<span>CAIRN Open-Source Strategic I&amp;W Research · Not an operational conflict forecast</span>' +
      '<span class="cairn-compliance-note">· 0 cookies · No consent banner required (US &amp; EU)</span>' +
      "</div>" +
      '<div class="cairn-footer-links">' +
      '<button type="button" class="cairn-footer-link" id="cairnFooterPrivacyBtn" data-cairn-open="traffic">Traffic &amp; Privacy</button>' +
      '<a href="rollup.html" class="cairn-footer-link">Sunday Roll-Up</a>' +
      '<a href="feed.xml" class="cairn-footer-link" target="_blank" rel="noopener noreferrer">RSS</a>' +
      "</div>";
    document.body.appendChild(footer);
  }

  function bindGlobalTriggers() {
    if (window.__cairnProfileTriggersBound) return;
    window.__cairnProfileTriggersBound = true;
    document.addEventListener("click", (e) => {
      const btn = e.target && e.target.closest ? e.target.closest("[data-cairn-open]") : null;
      if (!btn) return;
      const tab = btn.getAttribute("data-cairn-open") || "rollup";
      openModal(tab);
    });
  }

  async function initStandaloneRollupPage() {
    const host = document.getElementById("rollupWorkbenchHost");
    if (!host) return;
    await ensureDataLoaded();
    renderPanelContent(host);
  }

  function boot() {
    bindGlobalTriggers();
    mountSiteFooter();
    initStandaloneRollupPage();
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", boot);
  } else {
    boot();
  }
})();
