/* CAIRN Account Auth, Persistent Custom AORs, Cross-Device Sync, Weekly Roll-Up & Cookieless Telemetry UI */
(() => {
  "use strict";
  const PROFILE_KEY = "cairn_user_profile_v1";
  const SEEN_SCORES_KEY = "cairn_last_seen_scores_v1";
  const LOCAL_AORS_KEY = "cairn_custom_aors_v1";
  const ACTIVE_AOR_KEY = "cairn_active_aor_id_v1";
  const SESSION_KEY = "cairn.supabase.session.v1";
  const WEIGHTS_STORAGE_KEY = "cairn.analyst-weights.v1";
  const LOCAL_HYPS_KEY = "cairn.user-hypotheses.v1";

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

  const AOR_PRESETS = [
    {
      label: "Red Sea & Hormuz",
      name: "Red Sea & Hormuz Corridor",
      countries: ["iran", "yemen", "israel", "egypt", "oman"],
      keywords: ["hormuz", "red sea", "bab-el-mandeb", "maritime", "vessel", "gpsjam", "shipping"],
      bbox: { minLat: 10, maxLat: 33, minLon: 31, maxLon: 62 },
    },
    {
      label: "Baltic & Ukraine",
      name: "Eastern Europe & Baltic",
      countries: ["russia", "ukraine", "poland", "belarus", "estonia", "latvia", "lithuania", "finland"],
      keywords: ["baltic", "kaliningrad", "suwalki", "black sea", "gpsjam", "nato", "drone"],
      bbox: { minLat: 43, maxLat: 66, minLon: 14, maxLon: 46 },
    },
    {
      label: "Taiwan & Indo-Pacific",
      name: "Taiwan Strait & Western Pacific",
      countries: ["taiwan", "china", "philippines", "japan", "south korea", "north korea"],
      keywords: ["taiwan", "kinmen", "adiz", "plaf", "strait", "scmp", "south china sea"],
      bbox: { minLat: 8, maxLat: 42, minLon: 112, maxLon: 146 },
    },
    {
      label: "Horn of Africa",
      name: "Horn of Africa & Sudan",
      countries: ["ethiopia", "eritrea", "sudan", "somalia", "kenya", "djibouti"],
      keywords: ["tigray", "rama", "moyale", "al fashaga", "rsf", "port sudan"],
      bbox: { minLat: -4, maxLat: 22, minLon: 22, maxLon: 52 },
    },
  ];

  const COUNTRY_ALIASES = {
    iran: ["iran", "hormuz", "persian gulf", "tehran"],
    yemen: ["yemen", "houthi", "red sea", "bab-el-mandeb", "aden"],
    israel: ["israel", "gaza", "levant", "idf", "tel aviv"],
    ukraine: ["ukraine", "kyiv", "crimea", "black sea", "kerch"],
    russia: ["russia", "moscow", "kaliningrad", "suwalki", "baltic"],
    taiwan: ["taiwan", "taipei", "kinmen", "matsu", "taipower", "strait"],
    china: ["china", "beijing", "prc", "pla", "south china sea"],
    "united kingdom": ["united kingdom", "uk", "britain", "fcdo"],
    "united states": ["united states", "usa", "us ", "faa", "cbp", "usace"],
    "united states of america": ["united states", "usa", "us ", "faa", "cbp", "usace"],
    "south korea": ["south korea", "seoul", "korean peninsula", "rok", "panmunjom"],
    "north korea": ["north korea", "pyongyang", "dprk", "korean peninsula"],
    korea: ["korea", "seoul", "pyongyang", "dmz"],
    pakistan: ["pakistan", "islamabad", "torkham", "afpak", "durand"],
    afghanistan: ["afghanistan", "kabul", "torkham", "spin boldak", "afpak"],
    "democratic republic of the congo": ["congo", "drc", "goma", "north kivu", "m23"],
    ethiopia: ["ethiopia", "tigray", "addis", "rama", "moyale", "fashaga"],
  };

  function esc(v) {
    return String(v ?? "").replace(/[&<>"']/g, (ch) => (
      { "&": "&amp;", "<": "&lt;", ">": "&gt;", "\"": "&quot;", "'": "&#39;" }[ch]
    ));
  }

  function safeJsonParse(raw, fallback) {
    try {
      const p = raw ? JSON.parse(raw) : fallback;
      return p === undefined ? fallback : p;
    } catch {
      return fallback;
    }
  }

  function loadProfile() {
    const parsed = safeJsonParse(localStorage.getItem(PROFILE_KEY), null);
    if (parsed && typeof parsed === "object") {
      return {
        email: String(parsed.email || ""),
        display_name: String(parsed.display_name || ""),
        weekly_rollup: parsed.weekly_rollup !== false,
        alerts_enabled: parsed.alerts_enabled !== false,
        regions: Array.isArray(parsed.regions) ? parsed.regions : [],
        topics: Array.isArray(parsed.topics) ? parsed.topics : [],
        threshold: Number.isFinite(Number(parsed.threshold)) ? Number(parsed.threshold) : 0.20,
        saved_at: parsed.saved_at || null,
      };
    }
    return {
      email: "",
      display_name: "",
      weekly_rollup: true,
      alerts_enabled: true,
      regions: ["Middle East / Iran & Gulf", "Taiwan Strait / Indo-Pacific"],
      topics: ["Maritime & Chokepoints", "Internet / BGP Outages"],
      threshold: 0.20,
      saved_at: null,
    };
  }

  function saveProfile(profile) {
    const clean = { ...profile, saved_at: new Date().toISOString() };
    try {
      localStorage.setItem(PROFILE_KEY, JSON.stringify(clean));
    } catch {
      // Ignore storage limits gracefully.
    }
    return clean;
  }

  function loadSeenScores() {
    return safeJsonParse(localStorage.getItem(SEEN_SCORES_KEY), {}) || {};
  }

  function saveSeenScores(movers) {
    const map = {};
    for (const m of movers || []) {
      if (m.id && typeof m.current_score === "number") map[m.id] = m.current_score;
    }
    try {
      localStorage.setItem(SEEN_SCORES_KEY, JSON.stringify(map));
    } catch {
      // Ignore storage errors cleanly.
    }
  }

  function loadLocalAors() {
    const arr = safeJsonParse(localStorage.getItem(LOCAL_AORS_KEY), []);
    return Array.isArray(arr) ? arr : [];
  }

  function saveLocalAors(list) {
    try {
      localStorage.setItem(LOCAL_AORS_KEY, JSON.stringify(Array.isArray(list) ? list : []));
    } catch {
      // Ignore storage limits.
    }
  }

  function getActiveAorId() {
    try {
      return localStorage.getItem(ACTIVE_AOR_KEY) || null;
    } catch {
      return null;
    }
  }

  function storeActiveAorId(id) {
    try {
      if (id) localStorage.setItem(ACTIVE_AOR_KEY, String(id));
      else localStorage.removeItem(ACTIVE_AOR_KEY);
    } catch {
      // Ignore storage errors cleanly.
    }
  }

  function loadSession() {
    const s = safeJsonParse(localStorage.getItem(SESSION_KEY), null);
    return s && typeof s === "object" && s.access_token ? s : null;
  }

  function saveSession(session) {
    try {
      if (session && session.access_token) localStorage.setItem(SESSION_KEY, JSON.stringify(session));
      else localStorage.removeItem(SESSION_KEY);
    } catch {
      // Zero cookies: only localStorage session persistence.
    }
  }

  let cachedRollup = null;
  let cachedIntegrations = null;
  let cloudAors = null;
  let cloudHypotheses = null;
  let isAdminUser = false;
  let cloudLeadTimes = [];
  let leadFilterStatus = "all";
  let showAddLeadForm = false;
  let editingAorId = null;
  let activeSubTab = "rollup";
  let authMode = "signin"; // 'signin' | 'signup' | 'magic'
  let statusNotice = "";
  let authNotice = "";
  let sessionReady = false;

  async function ensureDataLoaded() {
    if (!cachedIntegrations) {
      try {
        const res = await fetch("site_integrations.json", { cache: "no-store" });
        if (res.ok) cachedIntegrations = await res.json();
      } catch {
        // Optional offline fallback.
      }
    }
    if (!cachedRollup) {
      try {
        const res = await fetch("weekly_rollup.json", { cache: "no-store" });
        if (res.ok) cachedRollup = await res.json();
      } catch {
        // Optional offline fallback.
      }
    }
  }

  function sbConfig() {
    const sb = cachedIntegrations?.supabase || {};
    const url = String(sb.url || "").replace(/\/+$/, "");
    const key = String(sb.publishable_key || sb.anon_key || "").trim();
    return url && key ? { url, key } : null;
  }

  async function sbFetch(path, { method = "GET", body = null, useAuth = true, headers = {} } = {}) {
    const cfg = sbConfig();
    if (!cfg) throw new Error("Supabase integration not configured.");
    const sess = loadSession();
    const h = {
      apikey: cfg.key,
      "Content-Type": "application/json",
      ...headers,
    };
    if (useAuth && sess?.access_token) {
      h.Authorization = `Bearer ${sess.access_token}`;
    } else if (!useAuth && headers.Authorization) {
      h.Authorization = headers.Authorization;
    }
    const resp = await fetch(`${cfg.url}${path}`, {
      method,
      headers: h,
      body: body !== null ? JSON.stringify(body) : undefined,
    });
    const text = await resp.text();
    let json = null;
    try {
      json = text ? JSON.parse(text) : null;
    } catch {
      json = null;
    }
    if (!resp.ok) {
      const msg = json?.msg || json?.error_description || json?.message || `HTTP ${resp.status}`;
      const err = new Error(msg);
      err.status = resp.status;
      throw err;
    }
    return json;
  }

  async function refreshSessionIfNeeded() {
    const cfg = sbConfig();
    const sess = loadSession();
    if (!cfg || !sess) return null;
    const nowSec = Math.floor(Date.now() / 1000);
    if (sess.expires_at && sess.expires_at > nowSec + 60) return sess;
    if (!sess.refresh_token) {
      saveSession(null);
      return null;
    }
    try {
      const refreshed = await sbFetch("/auth/v1/token?grant_type=refresh_token", {
        method: "POST",
        useAuth: false,
        body: { refresh_token: sess.refresh_token },
      });
      if (refreshed?.access_token) {
        const next = {
          access_token: refreshed.access_token,
          refresh_token: refreshed.refresh_token || sess.refresh_token,
          expires_at: Math.floor(Date.now() / 1000) + Number(refreshed.expires_in || 3600),
          user: refreshed.user || sess.user,
        };
        saveSession(next);
        return next;
      }
    } catch {
      saveSession(null);
    }
    return null;
  }

  async function absorbAuthCallbackFromHash() {
    const hash = String(window.location.hash || "");
    if (!hash.includes("access_token=")) return false;
    const params = new URLSearchParams(hash.replace(/^#/, ""));
    const access_token = params.get("access_token");
    const refresh_token = params.get("refresh_token");
    const expires_in = Number(params.get("expires_in") || 3600);
    if (!access_token) return false;
    try {
      await ensureDataLoaded();
      const user = await sbFetch("/auth/v1/user", {
        useAuth: false,
        headers: { Authorization: `Bearer ${access_token}` },
      });
      saveSession({
        access_token,
        refresh_token: refresh_token || "",
        expires_at: Math.floor(Date.now() / 1000) + expires_in,
        user,
      });
      authNotice = `Signed in as ${user?.email || "authenticated user"}.`;
      if (window.history?.replaceState) {
        window.history.replaceState(null, "", window.location.pathname + window.location.search);
      }
      return true;
    } catch (err) {
      authNotice = `Could not verify login link: ${err.message}`;
      return false;
    }
  }

  function listAors() {
    return Array.isArray(cloudAors) ? cloudAors : loadLocalAors();
  }

  function getActiveAor() {
    const id = getActiveAorId();
    if (!id) return null;
    return listAors().find((a) => String(a.id) === String(id)) || null;
  }

  function notifyAorChanged() {
    updateAccountBanner();
    window.dispatchEvent(new CustomEvent("cairn:aor-change", { detail: getActiveAor() }));
  }

  function notifyAuthChanged() {
    updateAccountBanner();
    window.dispatchEvent(new CustomEvent("cairn:auth-change", { detail: loadSession()?.user || null }));
  }

  async function syncProfileFromCloud() {
    const sess = await refreshSessionIfNeeded();
    if (!sess?.user?.id) {
      cloudAors = null;
      return;
    }
    const uid = sess.user.id;
    try {
      const rows = await sbFetch(`/rest/v1/user_profiles?user_id=eq.${encodeURIComponent(uid)}&select=*`);
      let cloudProf = Array.isArray(rows) ? rows[0] : null;
      if (!cloudProf) {
        const localProf = loadProfile();
        const localWeights = safeJsonParse(localStorage.getItem(WEIGHTS_STORAGE_KEY), {});
        const inserted = await sbFetch("/rest/v1/user_profiles", {
          method: "POST",
          headers: { Prefer: "return=representation" },
          body: {
            user_id: uid,
            email: sess.user.email || localProf.email || "",
            display_name: localProf.display_name || "",
            weekly_rollup: localProf.weekly_rollup,
            alerts_enabled: localProf.alerts_enabled,
            regions: localProf.regions,
            topics: localProf.topics,
            threshold: Number(localProf.threshold || 0.2),
            ach_weights: localWeights && typeof localWeights === "object" ? localWeights : {},
          },
        });
        cloudProf = Array.isArray(inserted) ? inserted[0] : null;
      }
      if (cloudProf) {
        saveProfile({
          email: cloudProf.email || sess.user.email || "",
          display_name: cloudProf.display_name || "",
          weekly_rollup: cloudProf.weekly_rollup !== false,
          alerts_enabled: cloudProf.alerts_enabled !== false,
          regions: Array.isArray(cloudProf.regions) ? cloudProf.regions : [],
          topics: Array.isArray(cloudProf.topics) ? cloudProf.topics : [],
          threshold: Number(cloudProf.threshold ?? 0.2),
        });
        if (cloudProf.ach_weights && typeof cloudProf.ach_weights === "object") {
          const curLocal = safeJsonParse(localStorage.getItem(WEIGHTS_STORAGE_KEY), {});
          const merged = { ...cloudProf.ach_weights, ...(curLocal || {}) };
          try {
            localStorage.setItem(WEIGHTS_STORAGE_KEY, JSON.stringify(merged));
          } catch {
            // Ignore local storage errors.
          }
        }
        if (cloudProf.active_aor_id) storeActiveAorId(cloudProf.active_aor_id);
      }

      // Sync AORs and migrate any guest-created local AORs if cloud has none yet.
      let aorRows = await sbFetch(`/rest/v1/user_aors?user_id=eq.${encodeURIComponent(uid)}&order=created_at.asc&select=*`);
      const guestLocal = loadLocalAors().filter((x) => String(x.id || "").startsWith("local-"));
      if (Array.isArray(aorRows) && aorRows.length === 0 && guestLocal.length > 0) {
        for (const item of guestLocal) {
          await sbFetch("/rest/v1/user_aors", {
            method: "POST",
            body: {
              user_id: uid,
              name: item.name,
              description: item.description || "",
              countries: item.countries || [],
              keywords: item.keywords || [],
              source_modes: item.source_modes || [],
              bbox: item.bbox || null,
              min_severity: item.min_severity || "all",
              alert_enabled: item.alert_enabled !== false,
              alert_threshold: Number(item.alert_threshold || 1.5),
            },
          });
        }
        aorRows = await sbFetch(`/rest/v1/user_aors?user_id=eq.${encodeURIComponent(uid)}&order=created_at.asc&select=*`);
      }
      cloudAors = Array.isArray(aorRows) ? aorRows : [];
      saveLocalAors(cloudAors);

      // Sync custom user hypotheses (and migrate any guest-created local hypotheses)
      let hypRows = await sbFetch(`/rest/v1/user_hypotheses?user_id=eq.${encodeURIComponent(uid)}&order=created_at.asc&select=*`);
      const guestHyps = loadLocalUserHypotheses().filter((x) => String(x.id || "").startsWith("local-hyp-"));
      if (Array.isArray(hypRows) && hypRows.length === 0 && guestHyps.length > 0) {
        for (const hItem of guestHyps) {
          await sbFetch("/rest/v1/user_hypotheses", {
            method: "POST",
            body: {
              user_id: uid,
              case_id: hItem.case_id,
              title: hItem.title || "",
              statement: hItem.statement,
              scope_type: hItem.scope_type || "alternative",
              countries: hItem.countries || [],
              keywords: hItem.keywords || [],
              ach_evaluations: hItem.ach_evaluations || {},
            },
          });
        }
        hypRows = await sbFetch(`/rest/v1/user_hypotheses?user_id=eq.${encodeURIComponent(uid)}&order=created_at.asc&select=*`);
      }
      cloudHypotheses = Array.isArray(hypRows) ? hypRows : [];
      saveLocalUserHypotheses(cloudHypotheses);

      // Check RLS-enforced admin role & private lead-time examples
      try {
        const admRows = await sbFetch(`/rest/v1/admin_users?user_id=eq.${encodeURIComponent(uid)}&select=username,role&limit=1`);
        isAdminUser = Boolean(Array.isArray(admRows) && admRows.length > 0);
        if (isAdminUser) {
          const ltRows = await sbFetch("/rest/v1/lead_time_examples?select=*&order=first_detected_at.desc&limit=120");
          cloudLeadTimes = Array.isArray(ltRows) ? ltRows : [];
        } else {
          cloudLeadTimes = [];
        }
      } catch {
        isAdminUser = false;
        cloudLeadTimes = [];
      }

      notifyAuthChanged();
      notifyAorChanged();
      window.dispatchEvent(new CustomEvent("cairn:hypotheses-change", { detail: listUserHypotheses() }));
    } catch {
      // Fall back silently to local storage if offline.
    }
  }

  function loadLocalUserHypotheses() {
    const arr = safeJsonParse(localStorage.getItem(LOCAL_HYPS_KEY), []);
    return Array.isArray(arr) ? arr : [];
  }

  function saveLocalUserHypotheses(list) {
    try {
      localStorage.setItem(LOCAL_HYPS_KEY, JSON.stringify(Array.isArray(list) ? list : []));
    } catch {
      // Ignore local storage errors.
    }
  }

  function listUserHypotheses(caseId = null) {
    const all = Array.isArray(cloudHypotheses) ? cloudHypotheses : loadLocalUserHypotheses();
    if (!caseId) return all;
    return all.filter((h) => h && h.case_id === caseId);
  }

  async function saveUserHypothesis(payload) {
    const stmt = String(payload?.statement || "").trim().slice(0, 1200);
    const scope = payload?.scope_type === "standalone" ? "standalone" : "alternative";
    const cid = String(payload?.case_id || "").trim().slice(0, 120);
    if ((scope !== "standalone" && !cid) || stmt.length < 15) {
      throw new Error("Hypothesis statement must be at least 15 characters.");
    }
    const clean = {
      case_id: cid || null,
      title: String(payload?.title || "").trim().slice(0, 180),
      statement: stmt,
      scope_type: scope,
      countries: Array.isArray(payload?.countries) ? payload.countries.filter(Boolean) : [],
      keywords: Array.isArray(payload?.keywords) ? payload.keywords.filter(Boolean) : [],
      ach_evaluations: (payload?.ach_evaluations && typeof payload.ach_evaluations === "object") ? payload.ach_evaluations : {},
    };
    const sess = await refreshSessionIfNeeded();
    let saved = null;
    if (sess?.user?.id) {
      if (payload?.id && !String(payload.id).startsWith("local-hyp-")) {
        const res = await sbFetch(`/rest/v1/user_hypotheses?id=eq.${encodeURIComponent(payload.id)}`, {
          method: "PATCH",
          headers: { Prefer: "return=representation" },
          body: clean,
        });
        saved = Array.isArray(res) ? res[0] : null;
      } else {
        const res = await sbFetch("/rest/v1/user_hypotheses", {
          method: "POST",
          headers: { Prefer: "return=representation" },
          body: { user_id: sess.user.id, ...clean },
        });
        saved = Array.isArray(res) ? res[0] : null;
      }
      if (saved) {
        const cur = listUserHypotheses().filter((x) => String(x.id) !== String(saved.id) && String(x.id) !== String(payload?.id || ""));
        cur.push(saved);
        cloudHypotheses = cur;
        saveLocalUserHypotheses(cur);
      }
    } else {
      const cur = loadLocalUserHypotheses();
      const id = payload?.id || `local-hyp-${Date.now().toString(36)}`;
      saved = { id, ...clean, created_at: new Date().toISOString(), updated_at: new Date().toISOString() };
      const idx = cur.findIndex((x) => String(x.id) === String(id));
      if (idx >= 0) cur[idx] = saved;
      else cur.push(saved);
      saveLocalUserHypotheses(cur);
    }
    window.dispatchEvent(new CustomEvent("cairn:hypotheses-change", { detail: listUserHypotheses() }));
    return saved;
  }

  async function deleteUserHypothesis(id) {
    const sess = await refreshSessionIfNeeded();
    if (sess?.user?.id && !String(id).startsWith("local-hyp-")) {
      await sbFetch(`/rest/v1/user_hypotheses?id=eq.${encodeURIComponent(id)}`, { method: "DELETE" });
    }
    const next = listUserHypotheses().filter((x) => String(x.id) !== String(id));
    if (Array.isArray(cloudHypotheses)) cloudHypotheses = next;
    saveLocalUserHypotheses(next);
    window.dispatchEvent(new CustomEvent("cairn:hypotheses-change", { detail: next }));
  }

  async function pushProfileToCloud(overrides = {}) {
    const sess = await refreshSessionIfNeeded();
    if (!sess?.user?.id) return;
    const prof = loadProfile();
    try {
      await sbFetch(`/rest/v1/user_profiles?user_id=eq.${encodeURIComponent(sess.user.id)}`, {
        method: "PATCH",
        body: {
          email: prof.email || sess.user.email || "",
          display_name: prof.display_name || "",
          weekly_rollup: prof.weekly_rollup,
          alerts_enabled: prof.alerts_enabled,
          regions: prof.regions,
          topics: prof.topics,
          threshold: Number(prof.threshold || 0.2),
          active_aor_id: getActiveAorId() || null,
          ...overrides,
        },
      });
    } catch {
      // Offline resilient.
    }
  }

  async function syncAchWeights(allWeights) {
    if (!allWeights || typeof allWeights !== "object") return;
    await pushProfileToCloud({ ach_weights: allWeights });
  }

  async function saveAorRecord(payload) {
    const clean = {
      name: String(payload.name || "").trim().slice(0, 80),
      description: String(payload.description || "").trim().slice(0, 400),
      countries: Array.isArray(payload.countries) ? payload.countries.filter(Boolean) : [],
      keywords: Array.isArray(payload.keywords) ? payload.keywords.filter(Boolean) : [],
      source_modes: Array.isArray(payload.source_modes) ? payload.source_modes.filter(Boolean) : [],
      bbox: payload.bbox || null,
      min_severity: payload.min_severity || "all",
      alert_enabled: payload.alert_enabled !== false,
      alert_threshold: Math.max(0.05, Math.min(10, Number(payload.alert_threshold) || 1.5)),
    };
    if (!clean.name) throw new Error("Enter an AOR name.");
    const sess = await refreshSessionIfNeeded();
    let savedRow = null;
    if (sess?.user?.id) {
      if (payload.id && !String(payload.id).startsWith("local-")) {
        const res = await sbFetch(`/rest/v1/user_aors?id=eq.${encodeURIComponent(payload.id)}`, {
          method: "PATCH",
          headers: { Prefer: "return=representation" },
          body: clean,
        });
        savedRow = Array.isArray(res) ? res[0] : null;
      } else {
        const res = await sbFetch("/rest/v1/user_aors", {
          method: "POST",
          headers: { Prefer: "return=representation" },
          body: { user_id: sess.user.id, ...clean },
        });
        savedRow = Array.isArray(res) ? res[0] : null;
      }
      await syncProfileFromCloud();
    } else {
      const list = loadLocalAors();
      const id = payload.id || `local-${Date.now().toString(36)}`;
      const idx = list.findIndex((x) => x.id === id);
      savedRow = { id, ...clean, updated_at: new Date().toISOString() };
      if (idx >= 0) list[idx] = savedRow;
      else list.push(savedRow);
      saveLocalAors(list);
    }
    if (savedRow?.id) {
      storeActiveAorId(savedRow.id);
      await pushProfileToCloud({ active_aor_id: savedRow.id });
    }
    notifyAorChanged();
    return savedRow;
  }

  async function deleteAorRecord(id) {
    const sess = await refreshSessionIfNeeded();
    if (sess?.user?.id && !String(id).startsWith("local-")) {
      await sbFetch(`/rest/v1/user_aors?id=eq.${encodeURIComponent(id)}`, { method: "DELETE" });
      if (getActiveAorId() === id) storeActiveAorId(null);
      await syncProfileFromCloud();
    } else {
      const next = loadLocalAors().filter((x) => String(x.id) !== String(id));
      saveLocalAors(next);
      if (getActiveAorId() === id) storeActiveAorId(null);
      notifyAorChanged();
    }
  }

  async function setActiveAor(idOrNull) {
    storeActiveAorId(idOrNull || null);
    await pushProfileToCloud({ active_aor_id: idOrNull || null });
    notifyAorChanged();
  }

  function matchesAor(aor, { text = "", lon = null, lat = null, severity = "low", mode = "" } = {}) {
    if (!aor) return true;
    const minRank = { all: 0, watch: 1, high: 2, active: 3, critical: 4 };
    const evRank = { low: 0, watch: 1, high: 2, active: 3, critical: 4 };
    const needRank = minRank[String(aor.min_severity || "all").toLowerCase()] ?? 0;
    const curRank = evRank[String(severity || "low").toLowerCase()] ?? 0;
    if (curRank < needRank) return false;

    const reqModes = Array.isArray(aor.source_modes) ? aor.source_modes.map((m) => String(m).toLowerCase()) : [];
    if (reqModes.length && mode) {
      const mLow = String(mode).toLowerCase();
      if (!reqModes.some((m) => mLow.includes(m))) return false;
    }

    const box = aor.bbox;
    if (box && typeof lon === "number" && typeof lat === "number" && Number.isFinite(lon) && Number.isFinite(lat)) {
      if (
        typeof box.minLat === "number" && typeof box.maxLat === "number" &&
        typeof box.minLon === "number" && typeof box.maxLon === "number"
      ) {
        if (lat >= box.minLat && lat <= box.maxLat && lon >= box.minLon && lon <= box.maxLon) return true;
      }
    }

    const low = String(text || "").toLowerCase();
    const countries = Array.isArray(aor.countries) ? aor.countries : [];
    const keywords = Array.isArray(aor.keywords) ? aor.keywords : [];
    if (!countries.length && !keywords.length && !box) return true;

    for (const c of countries) {
      const cLow = String(c).trim().toLowerCase();
      if (!cLow) continue;
      if (low.includes(cLow)) return true;
      const aliases = COUNTRY_ALIASES[cLow];
      if (aliases && aliases.some((a) => low.includes(a))) return true;
    }
    for (const k of keywords) {
      const kLow = String(k).trim().toLowerCase();
      if (kLow && low.includes(kLow)) return true;
    }
    return false;
  }

  function matchingMovers(profile, rollup) {
    const movers = Array.isArray(rollup?.hypothesis_movers) ? rollup.hypothesis_movers : [];
    const regs = new Set(profile.regions || []);
    const tops = new Set(profile.topics || []);
    const lastSeen = loadSeenScores();
    const activeAor = getActiveAor();
    const out = [];
    for (const m of movers) {
      const mRegs = Array.isArray(m.regions) ? m.regions : [];
      const mTops = Array.isArray(m.topics) ? m.topics : [];
      const regMatch = !regs.size || regs.has("Global") || mRegs.some((r) => regs.has(r));
      const topMatch = !tops.size || mTops.some((t) => tops.has(t));
      const aorMatch = activeAor
        ? matchesAor(activeAor, { text: `${m.title || ""} ${mRegs.join(" ")} ${mTops.join(" ")}` })
        : false;
      if (!aorMatch && (!regMatch || !topMatch)) continue;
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

  function updateAccountBanner() {
    const sess = loadSession();
    const activeAor = getActiveAor();
    const briefDropdown = document.querySelector('.cairn-nav [data-nav-group="briefings"] .cairn-dropdown');
    if (briefDropdown && !briefDropdown.querySelector('[data-cairn-open="aors"]')) {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "cairn-nav-action";
      btn.setAttribute("data-cairn-open", "aors");
      btn.textContent = sess?.user ? `My AORs (${sess.user.email?.split("@")[0] || "Account"})` : "Sign in / My AORs";
      briefDropdown.insertBefore(btn, briefDropdown.firstChild);
    } else if (briefDropdown) {
      const existing = briefDropdown.querySelector('[data-cairn-open="aors"]');
      if (existing) {
        existing.textContent = sess?.user ? `My AORs (${sess.user.email?.split("@")[0] || "Account"})` : "Sign in / My AORs";
      }
    }

    // Compact live AOR ribbon on Atlas / Hypotheses workspaces (never touches .cairn-nav geometry)
    const stripHost =
      document.querySelector(".atlas-meta") ||
      document.querySelector(".hero") ||
      document.getElementById("rollupWorkbenchHost");
    if (!stripHost) return;
    let bar = document.getElementById("cairnAccountBar");
    if (!bar) {
      bar = document.createElement("div");
      bar.id = "cairnAccountBar";
      bar.className = "cairn-account-bar";
      stripHost.appendChild(bar);
    }
    const aors = listAors();
    const displayIdent = isAdminUser ? "admin" : sess?.user?.email;
    const userLabel = sess?.user?.email
      ? `<span class="cairn-acct-pill is-signed-in" title="Synced with Supabase">${esc(displayIdent)}</span>`
      : `<button type="button" class="cairn-acct-pill" data-cairn-open="aors">Sign in</button>`;
    const adminBtn = isAdminUser
      ? `<button type="button" class="cairn-admin-pill" data-cairn-open="leadtimes">Admin · Lead Times (${cloudLeadTimes.filter((x) => x.status === "strong_lead" || x.status === "confirmed_lead").length})</button>`
      : "";
    const options = aors
      .map((a) => `<option value="${esc(a.id)}"${activeAor && String(activeAor.id) === String(a.id) ? " selected" : ""}>${esc(a.name)}</option>`)
      .join("");
    const selectHtml = aors.length
      ? `<label class="cairn-aor-picker"><span>AOR:</span><select id="cairnQuickAorSelect" aria-label="Select Active Area of Responsibility"><option value="">Global (All)</option>${options}</select></label>`
      : "";
    const manageBtn = `<button type="button" class="cairn-acct-manage" data-cairn-open="aors">${aors.length ? "Manage AORs" : "+ Create AOR"}</button>`;
    bar.innerHTML = `${userLabel}${adminBtn}${selectHtml}${manageBtn}`;
    bar.querySelector("#cairnQuickAorSelect")?.addEventListener("change", (e) => {
      void setActiveAor(e.target.value || null);
    });
  }

  function renderAorsTab(container) {
    const sess = loadSession();
    const aors = listAors();
    const activeId = getActiveAorId();
    const editing = editingAorId ? aors.find((a) => String(a.id) === String(editingAorId)) : null;

    const authCard = sess?.user
      ? '<div class="cairn-card-box">' +
        `<div class="cairn-field-row" style="justify-content:space-between">` +
        `<div><strong>Signed in as ${esc(sess.user.email)}</strong>` +
        `<p class="muted" style="margin:3px 0 0">Your custom AORs, topic keywords, alert settings, and ACH evidence weights automatically sync across web and mobile devices via Supabase (Row-Level Security isolated).</p></div>` +
        `<button type="button" class="cairn-util-btn secondary" id="cairnSignOutBtn">Sign out</button></div>` +
        (authNotice ? `<p class="cairn-alert-hit calm" id="cairnAuthNotice">${esc(authNotice)}</p>` : "") +
        "</div>"
      : '<div class="cairn-card-box">' +
        "<h3>Sign in</h3>" +
        '<p class="muted">Save custom AORs, watchlists, and evidence reviews across devices.</p>' +
        '<div class="cairn-subtabs" style="margin:10px 0">' +
        `<button type="button" class="cairn-subtab ${authMode === "signin" ? "is-active" : ""}" data-auth-mode="signin">Sign in</button>` +
        `<button type="button" class="cairn-subtab ${authMode === "signup" ? "is-active" : ""}" data-auth-mode="signup">Create account</button>` +
        `<button type="button" class="cairn-subtab ${authMode === "magic" ? "is-active" : ""}" data-auth-mode="magic">Email Magic Link</button>` +
        "</div>" +
        '<form id="cairnAuthForm">' +
        '<div class="cairn-field-row">' +
        '<input class="cairn-input" id="cairnAuthEmail" type="text" autocomplete="username" required placeholder="Username (e.g. admin) or email" aria-label="Account username or email">' +
        (authMode !== "magic"
          ? '<input class="cairn-input" id="cairnAuthPassword" type="password" required minlength="6" placeholder="Password (min 6 chars)" aria-label="Account password">'
          : "") +
        `<button type="submit" class="cairn-util-btn" id="cairnAuthSubmitBtn">${authMode === "signup" ? "Create Account" : authMode === "magic" ? "Send Magic Link" : "Sign In"}</button>` +
        "</div></form>" +
        (authNotice ? `<p class="cairn-alert-hit calm" id="cairnAuthNotice">${esc(authNotice)}</p>` : "") +
        "</div>";

    const presetBtns = AOR_PRESETS.map((p, i) =>
      `<button type="button" class="cairn-chip" data-aor-preset="${i}">+ ${esc(p.label)}</button>`
    ).join("");

    const savedRows = aors.length
      ? aors.map((a) => {
        const isActive = activeId && String(a.id) === String(activeId);
        const countriesTxt = (a.countries || []).join(", ") || "Any";
        const kwTxt = (a.keywords || []).join(", ") || "Any";
        return `<div class="cairn-aor-card ${isActive ? "is-active" : ""}">` +
          `<div class="cairn-field-row" style="justify-content:space-between;margin:0 0 6px">` +
          `<strong>${esc(a.name)}${isActive ? ' <span class="cairn-aor-badge">Active on Dashboard</span>' : ""}</strong>` +
          `<div class="cairn-field-row" style="margin:0;gap:6px">` +
          `<button type="button" class="cairn-util-btn" data-activate-aor="${esc(a.id)}">${isActive ? "Clear Filter" : "Apply AOR"}</button>` +
          `<button type="button" class="cairn-util-btn secondary" data-edit-aor="${esc(a.id)}">Edit</button>` +
          `<button type="button" class="cairn-util-btn secondary" data-delete-aor="${esc(a.id)}">Delete</button>` +
          "</div></div>" +
          `<small class="muted">Countries: ${esc(countriesTxt)} · Keywords: ${esc(kwTxt)} · Min severity: ${esc(a.min_severity || "all")} · Alert Δ ≥ ${esc(a.alert_threshold ?? 1.5)}/10</small>` +
          "</div>";
      }).join("")
      : '<p class="muted">No custom AORs yet. Click a quick preset or create your own below.</p>';

    const formCard =
      '<div class="cairn-card-box">' +
      `<h3>${editing ? "Edit AOR: " + esc(editing.name) : "Create Custom Area of Responsibility (AOR) / Topic"}</h3>` +
      '<p class="muted">Active AORs automatically filter live signals &amp; reports on Atlas, focus matching Hypotheses, and filter Roll-Up alerts.</p>' +
      `<div class="cairn-chip-group"><span class="muted" style="font-size:12px;align-self:center">Quick templates:</span>${presetBtns}</div>` +
      '<form id="cairnAorForm">' +
      '<div class="cairn-field-row">' +
      `<input class="cairn-input" id="aorNameInput" required maxlength="80" placeholder="AOR Name (e.g. Black Sea Energy & Cables)" value="${esc(editing?.name || "")}">` +
      `<select class="cairn-input" id="aorMinSevInput" style="max-width:190px;flex:0.5">` +
      ["all", "watch", "high", "active", "critical"].map((s) =>
        `<option value="${s}"${(editing?.min_severity || "all") === s ? " selected" : ""}>Severity: ${s === "all" ? "All tiers" : s}</option>`
      ).join("") +
      "</select></div>" +
      '<div class="cairn-field-row">' +
      `<input class="cairn-input" id="aorCountriesInput" placeholder="Countries (comma-separated, e.g. iran, yemen, ukraine)" value="${esc((editing?.countries || []).join(", "))}">` +
      `<input class="cairn-input" id="aorKeywordsInput" placeholder="Topic keywords (e.g. hormuz, gpsjam, pipeline, airspace)" value="${esc((editing?.keywords || []).join(", "))}">` +
      "</div>" +
      '<div class="cairn-field-row">' +
      `<input class="cairn-input" id="aorModesInput" placeholder="Optional feed filter (e.g. gpsjam, ooni, phantom_airspace, ris_bgp)" value="${esc((editing?.source_modes || []).join(", "))}">` +
      `<input class="cairn-input" id="aorThreshInput" type="number" min="0.05" max="10" step="any" style="max-width:170px;flex:0.4" value="${esc(editing?.alert_threshold ?? 1.5)}" title="Email shift alert threshold on -10 to +10 scale">` +
      '<button type="submit" class="cairn-util-btn" id="cairnSaveAorBtn">' + (editing ? "Update &amp; Apply AOR" : "Save &amp; Apply AOR") + "</button>" +
      (editing ? '<button type="button" class="cairn-util-btn secondary" id="cairnCancelEditAorBtn">Cancel</button>' : "") +
      "</div></form>" +
      (statusNotice ? `<p class="cairn-alert-hit" id="cairnAorStatus">${esc(statusNotice)}</p>` : "") +
      "</div>" +
      `<div class="cairn-card-box"><h4>Your Saved AORs (${aors.length})</h4>${savedRows}</div>`;

    return authCard + formCard;
  }

  function normalizeAuthIdentifier(raw) {
    const cleaned = String(raw || "").trim().toLowerCase();
    if (cleaned === "admin") return "admin@cairn.internal";
    return cleaned;
  }

  async function scanSnapshotForLeadTimes() {
    if (!isAdminUser) throw new Error("Admin login required.");
    const res = await fetch("hypotheses.json", { cache: "no-store" });
    if (!res.ok) throw new Error(`HTTP ${res.status} loading hypotheses.json`);
    const payload = await res.json();
    const syn = payload?.pre_news_synthesis || {};
    const nowIso = new Date().toISOString();
    const nowMs = Date.parse(nowIso);
    const existingByFp = new Map((cloudLeadTimes || []).map((x) => [x.fingerprint, x]));

    // Build lookup of current GDELT surges by country
    const surgeByCountry = new Map();
    for (const nc of syn.narrative_checks || []) {
      const ratio = Number(nc.media_share_ratio);
      if (!(ratio >= 1.8 || String(nc.verdict || "").startsWith("corroborated"))) continue;
      for (const c of nc.countries || []) {
        const cn = String(c || "").trim().toLowerCase();
        if (cn && !surgeByCountry.has(cn)) surgeByCountry.set(cn, nc);
      }
    }

    const upserts = [];
    // 1. Check existing open pre-media watches against current GDELT surges (T0 -> T1 match!)
    for (const row of cloudLeadTimes || []) {
      if (row.status !== "pre_news_open" || !row.country) continue;
      const surge = surgeByCountry.get(String(row.country).toLowerCase());
      if (!surge) continue;
      const t0Ms = Date.parse(row.first_detected_at);
      const hrs = Number.isFinite(t0Ms) ? Math.max(0.5, Math.round(((nowMs - t0Ms) / 3600000) * 10) / 10) : 0;
      upserts.push({
        fingerprint: row.fingerprint,
        title: row.title,
        country: row.country,
        topic: row.topic,
        status: hrs >= 6 ? "strong_lead" : "confirmed_lead",
        first_detected_at: row.first_detected_at,
        mainstream_matched_at: nowIso,
        lead_hours: hrs,
        alt_sources: row.alt_sources || [],
        gdelt_status: `GDELT surged (${surge.media_share_ratio ?? "—"}×) matching prior CAIRN watch`,
        gdelt_ratio: Number.isFinite(Number(surge.media_share_ratio)) ? Number(surge.media_share_ratio) : null,
        evidence_urls: [...new Set([...(row.evidence_urls || []), ...(surge.sample_urls || [])])].slice(0, 6),
        summary: `${row.summary || ""} Confirmed by GDELT surge ${hrs}h after CAIRN pre-media alert.`.trim(),
        updated_at: nowIso,
      });
    }

    // 2. Seed current Pre-Media Divergences (T0 open)
    for (const d of syn.pre_news_divergences || []) {
      const country = String(d.country || "").trim().toLowerCase();
      if (!country) continue;
      const fp = `pre:${country}:${String(d.provider || "alt").toLowerCase()}:${String(d.title || "").slice(0, 48).toLowerCase()}`;
      if (existingByFp.has(fp)) continue;
      upserts.push({
        fingerprint: fp,
        title: String(d.title || `${country.toUpperCase()} pre-media signal`).slice(0, 180),
        country,
        topic: String(d.provider || "alternative_sensor"),
        status: "pre_news_open",
        first_detected_at: d.observed_at || payload.generated_at || nowIso,
        alt_sources: [String(d.provider || "sensor")],
        gdelt_status: d.gdelt_status || "Quiet in GDELT discovery surges",
        evidence_urls: d.source_url ? [d.source_url] : [],
        summary: String(d.reason || "Alternative indicator active while GDELT remains quiet.").slice(0, 400),
        updated_at: nowIso,
      });
    }

    // 3. Seed current Emergent OSINT + Sensor & Multi-Source Family Leads
    for (const eh of syn.emergent_hypotheses || []) {
      const fp = `eh:${String(eh.id || eh.title || "").slice(0, 96)}`;
      if (existingByFp.has(fp)) continue;
      const srcs = (eh.supporting_items || []).map((x) => String(x.origin || "").split("(")[0].trim()).filter(Boolean);
      const urls = (eh.supporting_items || []).map((x) => x.source_url).filter(Boolean).slice(0, 5);
      upserts.push({
        fingerprint: fp,
        title: String(eh.title || "Emergent cluster").slice(0, 180),
        country: (eh.id || "").includes(":") ? String(eh.id).split(":").pop() : null,
        topic: String(eh.trigger_source || "emergent_hypothesis").slice(0, 90),
        status: "pre_news_open",
        first_detected_at: payload.generated_at || nowIso,
        alt_sources: [...new Set(srcs)].slice(0, 8),
        gdelt_status: "Pre-media emergent hypothesis watch",
        evidence_urls: urls,
        summary: String(eh.event_bluf || eh.hypothesis_primary || "").slice(0, 420),
        updated_at: nowIso,
      });
    }

    // 4. Import paired empirical historical archive pairs (when explicitly backed by CSV archive)
    for (const ep of payload?.historical_backtesting?.episodes || []) {
      if (String(ep.id || "").startsWith("backtest:dossier:")) continue;
      const fp = `hist:${ep.id}`;
      if (existingByFp.has(fp)) continue;
      const hrs = Number(ep.lead_time_hours);
      upserts.push({
        fingerprint: fp,
        title: String(ep.title || "Historical lead episode").slice(0, 180),
        country: String(ep.country || "").toLowerCase() || null,
        topic: String(ep.signal_basis || "historical_archive").slice(0, 100),
        status: "historical_verified",
        first_detected_at: `${ep.event_date || "2026-11-04"}T00:00:00Z`,
        mainstream_matched_at: `${ep.event_date || "2026-11-04"}T00:00:00Z`,
        lead_hours: Number.isFinite(hrs) ? hrs : null,
        alt_sources: ["wikipedia_attention", "prediction_markets"],
        gdelt_status: String(ep.outcome || "Verified retrospective archive window"),
        evidence_urls: [],
        summary: String(ep.outcome || "").slice(0, 420),
        updated_at: nowIso,
      });
    }

    const normalizeLeadRow = (raw) => ({
      fingerprint: String(raw.fingerprint || ""),
      title: String(raw.title || "CAIRN lead").slice(0, 180),
      country: raw.country ? String(raw.country).trim().toLowerCase() : null,
      topic: raw.topic ? String(raw.topic).slice(0, 100) : null,
      status: String(raw.status || "pre_news_open"),
      first_detected_at: raw.first_detected_at || nowIso,
      mainstream_matched_at: raw.mainstream_matched_at || null,
      lead_hours: Number.isFinite(Number(raw.lead_hours)) && raw.lead_hours !== null ? Number(raw.lead_hours) : null,
      alt_sources: Array.isArray(raw.alt_sources) ? raw.alt_sources.filter(Boolean) : [],
      gdelt_status: raw.gdelt_status ? String(raw.gdelt_status).slice(0, 220) : null,
      gdelt_ratio: Number.isFinite(Number(raw.gdelt_ratio)) && raw.gdelt_ratio !== null ? Number(raw.gdelt_ratio) : null,
      evidence_urls: Array.isArray(raw.evidence_urls) ? raw.evidence_urls.filter(Boolean) : [],
      summary: raw.summary ? String(raw.summary).slice(0, 420) : null,
      updated_at: nowIso,
    });

    const normalizedUpserts = upserts.slice(0, 40).map(normalizeLeadRow);
    if (normalizedUpserts.length) {
      await sbFetch("/rest/v1/lead_time_examples?on_conflict=fingerprint", {
        method: "POST",
        headers: { Prefer: "resolution=merge-duplicates,return=representation" },
        body: normalizedUpserts,
      });
    }
    const ltRows = await sbFetch("/rest/v1/lead_time_examples?select=*&order=first_detected_at.desc&limit=120");
    cloudLeadTimes = Array.isArray(ltRows) ? ltRows : [];
    return upserts.length;
  }

  async function updateLeadTimeRecord(id, patch) {
    if (!isAdminUser) throw new Error("Admin required.");
    await sbFetch(`/rest/v1/lead_time_examples?id=eq.${encodeURIComponent(id)}`, {
      method: "PATCH",
      body: { ...patch, updated_at: new Date().toISOString() },
    });
    const ltRows = await sbFetch("/rest/v1/lead_time_examples?select=*&order=first_detected_at.desc&limit=120");
    cloudLeadTimes = Array.isArray(ltRows) ? ltRows : [];
    updateAccountBanner();
  }

  async function deleteLeadTimeRecord(id) {
    if (!isAdminUser) throw new Error("Admin required.");
    await sbFetch(`/rest/v1/lead_time_examples?id=eq.${encodeURIComponent(id)}`, { method: "DELETE" });
    cloudLeadTimes = (cloudLeadTimes || []).filter((x) => String(x.id) !== String(id));
    updateAccountBanner();
  }

  function renderLeadTimesTab() {
    if (!isAdminUser) {
      return '<div class="cairn-card-box"><h3>Admin Access Required</h3><p class="muted">Sign in with your administrator account under Account &amp; Custom AORs to access the private Lead-Time Examples Tracker.</p></div>';
    }
    const all = Array.isArray(cloudLeadTimes) ? cloudLeadTimes : [];
    const confirmed = all.filter((x) => x.status === "strong_lead" || x.status === "confirmed_lead");
    const openWatches = all.filter((x) => x.status === "pre_news_open");
    const leadHoursList = confirmed.map((x) => Number(x.lead_hours)).filter((n) => Number.isFinite(n) && n > 0).sort((a, b) => a - b);
    const medianLead = leadHoursList.length ? leadHoursList[Math.floor(leadHoursList.length / 2)] : null;
    const shown = leadFilterStatus === "all" ? all : all.filter((x) => x.status === leadFilterStatus);

    const statusLabels = {
      strong_lead: ["Strong Lead", "strong"],
      confirmed_lead: ["Confirmed Lead", "confirmed"],
      historical_verified: ["Historical Verified", "confirmed"],
      pre_news_open: ["Pre-Media Watch (T0 Open)", ""],
      false_positive: ["False Positive", "fp"],
    };

    const cardsHtml = shown.length
      ? shown.map((item) => {
        const [lbl, cls] = statusLabels[item.status] || [item.status, ""];
        const hrsTxt = typeof item.lead_hours === "number" || (typeof item.lead_hours === "string" && item.lead_hours !== "")
          ? ` · +${Number(item.lead_hours).toFixed(1)}h lead time`
          : "";
        const linksHtml = (item.evidence_urls || []).slice(0, 3).map((u, i) => {
          try {
            const p = new URL(u);
            return p.protocol === "https:" ? `<a href="${esc(p.href)}" target="_blank" rel="noopener noreferrer">Source ${i + 1}</a>` : "";
          } catch {
            return "";
          }
        }).filter(Boolean).join(" · ");
        return `<div class="cairn-lead-card ${item.status === "strong_lead" ? "is-strong" : item.status === "confirmed_lead" ? "is-confirmed" : ""}">` +
          `<div class="cairn-lead-head"><strong>${esc(item.title)}</strong>` +
          `<span class="cairn-lead-badge ${cls}">${esc(lbl)}${esc(hrsTxt)}</span></div>` +
          `<div class="cairn-lead-meta">${esc((item.country || "global").toUpperCase())} · Feeds: ${esc((item.alt_sources || []).join(", ") || item.topic || "sensor")} · Detected T0: ${esc(String(item.first_detected_at || "").slice(0, 16))}${item.mainstream_matched_at ? " · Matched T1: " + esc(String(item.mainstream_matched_at).slice(0, 16)) : ""}</div>` +
          (item.summary ? `<p style="margin:4px 0;font-size:12.5px;color:#d6e7f7">${esc(item.summary)}</p>` : "") +
          (item.gdelt_status ? `<div class="cairn-lead-meta">Media status: ${esc(item.gdelt_status)}${linksHtml ? " · " + linksHtml : ""}</div>` : "") +
          `<div class="cairn-lead-actions">` +
          `<input class="cairn-lead-note-input" data-lead-note-input="${esc(item.id)}" value="${esc(item.analyst_notes || "")}" placeholder="Analyst note (what did CAIRN catch ahead of news?)">` +
          `<button type="button" class="cairn-util-btn secondary" data-lead-save-note="${esc(item.id)}">Save Note</button>` +
          `<button type="button" class="cairn-util-btn" data-lead-status="${esc(item.id)}:strong_lead">Strong Lead</button>` +
          (item.status === "pre_news_open" ? `<button type="button" class="cairn-util-btn secondary" data-lead-confirm-now="${esc(item.id)}">Confirm News Now</button>` : "") +
          `<button type="button" class="cairn-util-btn secondary" data-lead-status="${esc(item.id)}:false_positive">Dismiss</button>` +
          `<button type="button" class="cairn-util-btn secondary" data-lead-delete="${esc(item.id)}">Delete</button>` +
          `</div></div>`;
      }).join("")
      : '<p class="muted" style="margin-top:10px">No recorded lead-time items in this view yet. Click "Scan Live Snapshot" to capture active pre-media signals and match GDELT catch-up events.</p>';

    const addFormHtml = showAddLeadForm
      ? '<form id="cairnManualLeadForm" class="cairn-card-box" style="margin-top:10px">' +
        '<h4>Log a Custom Lead-Time Example</h4>' +
        '<div class="cairn-field-row">' +
        '<input class="cairn-input" id="leadTitleInput" required placeholder="Headline / development caught early">' +
        '<input class="cairn-input" id="leadCountryInput" placeholder="Country (e.g. iran, taiwan)" style="max-width:190px">' +
        '</div><div class="cairn-field-row">' +
        '<input class="cairn-input" id="leadSourcesInput" placeholder="CAIRN indicators (e.g. gpsjam, ooni, bluesky)">' +
        '<input class="cairn-input" id="leadHoursInput" type="number" step="0.5" min="0.5" placeholder="Measured lead hours (e.g. 24)" style="max-width:190px">' +
        '</div><div class="cairn-field-row">' +
        '<input class="cairn-input" id="leadSummaryInput" placeholder="Brief summary of CAIRN lead vs mainstream coverage">' +
        '<button type="submit" class="cairn-util-btn">Save Strong Lead</button>' +
        '</div></form>'
      : "";

    return '<div class="cairn-card-box">' +
      '<h3>Private Admin Lead-Time Examples Tracker</h3>' +
      '<p class="muted">Tracks timestamped pre-media CAIRN detections (T0) against subsequent mainstream GDELT discovery surges (T1) strictly inside your admin RLS-protected Supabase vault.</p>' +
      '<div class="cairn-lead-kpis">' +
      `<div class="cairn-lead-kpi"><small>Confirmed / Strong Leads</small><strong>${confirmed.length}</strong></div>` +
      `<div class="cairn-lead-kpi"><small>Historical Verified</small><strong>${all.filter((x) => x.status === "historical_verified").length}</strong></div>` +
      `<div class="cairn-lead-kpi"><small>Active T0 Pre-Media Watches</small><strong>${openWatches.length}</strong></div>` +
      `<div class="cairn-lead-kpi"><small>Median Verified Lead</small><strong>${medianLead !== null ? "+" + medianLead.toFixed(1) + "h" : "—"}</strong></div>` +
      '</div>' +
      '<div class="cairn-field-row">' +
      '<button type="button" class="cairn-util-btn" id="cairnScanLeadsBtn">Scan Live Snapshot for Lead Times</button>' +
      `<button type="button" class="cairn-util-btn secondary" id="cairnToggleAddLeadBtn">${showAddLeadForm ? "Hide Form" : "+ Log Custom Lead"}</button>` +
      '<button type="button" class="cairn-util-btn secondary" id="cairnExportLeadsMdBtn">Export Markdown Report</button>' +
      '<select class="cairn-input" id="cairnLeadFilterSelect" style="max-width:210px">' +
      [["all", "All (" + all.length + ")"], ["strong_lead", "Strong Leads"], ["confirmed_lead", "Confirmed T0→T1"], ["historical_verified", "Historical Verified"], ["pre_news_open", "Pre-Media T0 Open"], ["false_positive", "Dismissed"]].map(([k, l]) =>
        `<option value="${k}"${leadFilterStatus === k ? " selected" : ""}>${esc(l)}</option>`
      ).join("") +
      '</select></div>' +
      (statusNotice ? `<p class="cairn-alert-hit" id="cairnLeadStatus">${esc(statusNotice)}</p>` : "") +
      addFormHtml +
      cardsHtml +
      '</div>';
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
      `<button type="button" class="cairn-subtab ${activeSubTab === "rollup" ? "is-active" : ""}" data-subtab="rollup">Weekly Roll-Up</button>` +
      `<button type="button" class="cairn-subtab ${activeSubTab === "aors" ? "is-active" : ""}" data-subtab="aors">Account &amp; AORs</button>` +
      `<button type="button" class="cairn-subtab ${activeSubTab === "profile" ? "is-active" : ""}" data-subtab="profile">Alert Profile</button>` +
      (isAdminUser ? `<button type="button" class="cairn-subtab ${activeSubTab === "leadtimes" ? "is-active" : ""}" data-subtab="leadtimes">Lead Times</button>` : "") +
      `<button type="button" class="cairn-subtab ${activeSubTab === "traffic" ? "is-active" : ""}" data-subtab="traffic">Privacy</button>` +
      "</div>";

    let bodyHtml = "";
    if (activeSubTab === "leadtimes") {
      bodyHtml = renderLeadTimesTab();
    } else if (activeSubTab === "aors") {
      bodyHtml = renderAorsTab(container);
    } else if (activeSubTab === "rollup") {
      const safeRelHref = (u, rel) => {
        if (typeof rel === "string" && /^hypotheses\.html(\?|$)/.test(rel)) return rel;
        try {
          const p = new URL(u);
          if (p.protocol === "https:") return p.href;
        } catch {}
        return "";
      };
      const items = Array.isArray(rollup?.biggest_development_items) ? rollup.biggest_development_items : [];
      const bullets = items.length
        ? items.map((it) => {
          const href = safeRelHref(it.url, it.rel_url);
          const linkHtml = it.link_text
            ? (href ? `<a href="${esc(href)}">${esc(it.link_text)}</a>` : `<strong>${esc(it.link_text)}</strong>`)
            : "";
          return `<li>${esc(it.prefix || "")}${linkHtml}${esc(it.suffix || "")}</li>`;
        }).join("")
        : (rollup?.biggest_developments || ["Weekly roll-up data will populate after build."])
          .map((b) => `<li>${esc(b)}</li>`)
          .join("");
      const moversRows = (rollup?.hypothesis_movers || []).slice(0, 8).map((m) => {
        const scVal = typeof m.scale_10 === "number" ? m.scale_10 : (typeof m.current_score === "number" ? m.current_score * 10 : null);
        const dlVal = typeof m.delta_scale_10 === "number" ? m.delta_scale_10 : (typeof m.delta_score === "number" ? m.delta_score * 10 : null);
        const sc = scVal !== null ? (scVal > 0 ? "+" : "") + scVal.toFixed(1) : "—";
        const dlt = dlVal !== null ? (dlVal > 0 ? "+" : "") + dlVal.toFixed(1) : "—";
        const href = safeRelHref(m.url, m.rel_url) || `hypotheses.html?case=${encodeURIComponent(m.id || "")}`;
        return `<tr><td><a href="${esc(href)}"><strong>${esc(m.title)}</strong></a><br><small class="muted">${esc((m.regions || []).join(", "))}</small></td>` +
          `<td>${esc(sc)}</td><td>${esc(dlt)}</td><td>${esc(m.confidence_tier || "")}</td></tr>`;
      }).join("");
      bodyHtml =
        '<div class="cairn-card-box">' +
        `<h3>${esc(rollup?.period_label || "Sunday Weekly Roll-Up")}</h3>` +
        `<p class="muted">${esc(subCfg.sunday_rollup_label || "Sundays ~6:00 PM EST (23:00 UTC)")} · <a href="feed.xml" target="_blank" rel="noopener noreferrer">RSS</a></p>` +
        `<ul class="cairn-bullet-list">${bullets}</ul>` +
        (moversRows
          ? '<table class="cairn-rollup-table"><thead><tr><th>Situation</th><th>Support</th><th>7d Move</th><th>Evidence Basis</th></tr></thead>' +
            `<tbody>${moversRows}</tbody></table>`
          : "") +
        "</div>" +
        '<div class="cairn-card-box">' +
        "<h4>Weekly digest &amp; email alerts</h4>" +
        '<form id="cairnSignupForm">' +
        '<div class="cairn-field-row">' +
        `<input class="cairn-input" id="cairnSubEmail" type="email" required placeholder="you@example.org" value="${esc(profile.email)}" aria-label="Email address for weekly roll-up and threshold alerts">` +
        '<button type="submit" class="cairn-util-btn" id="cairnSaveSubBtn">Save</button>' +
        "</div>" +
        `<label class="cairn-field-row"><input type="checkbox" id="cairnOptRollup" ${profile.weekly_rollup ? "checked" : ""}> <span>Sunday evening Weekly Roll-Up email</span></label>` +
        `<label class="cairn-field-row"><input type="checkbox" id="cairnOptAlerts" ${profile.alerts_enabled ? "checked" : ""}> <span>Threshold alerts for my Regions / AORs</span></label>` +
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
        `<span class="muted">Trigger alert when normalized score shifts by ≥ <strong>${esc(Number(profile.threshold).toFixed(2))}</strong> (≈ <strong>${esc((Number(profile.threshold) * 10).toFixed(1))}</strong> pts on −10/+10 scale)</span>` +
        "</div>" +
        '<div class="cairn-field-row">' +
        '<button type="button" class="cairn-util-btn" id="cairnSaveProfileBtn">Save Region &amp; Threshold Profile</button>' +
        '<button type="button" class="cairn-util-btn secondary" id="cairnMarkBaselineBtn">Set Current Scores as My Baseline</button>' +
        '<button type="button" class="cairn-util-btn secondary" id="cairnCopyProfileBtn">Export Profile JSON</button>' +
        "</div>" +
        (statusNotice ? `<p class="cairn-alert-hit" id="cairnProfileStatus">${esc(statusNotice)}</p>` : "") +
        "</div>" +
        '<div class="cairn-card-box">' +
        `<h4>Matching hypotheses for your profile (${matched.length})</h4>` +
        hitsHtml +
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
        '<p class="muted">Zero tracking cookies are stored. Supabase sessions live strictly in functional localStorage only when you choose to sign in.</p>' +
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
        authNotice = "";
        renderPanelContent(container);
      });
    });

    container.querySelectorAll("[data-auth-mode]").forEach((btn) => {
      btn.addEventListener("click", () => {
        authMode = btn.getAttribute("data-auth-mode") || "signin";
        authNotice = "";
        renderPanelContent(container);
      });
    });

    const authForm = container.querySelector("#cairnAuthForm");
    if (authForm) {
      authForm.addEventListener("submit", async (e) => {
        e.preventDefault();
        const rawIdent = String(container.querySelector("#cairnAuthEmail")?.value || "").trim().toLowerCase();
        const email = normalizeAuthIdentifier(rawIdent);
        const password = String(container.querySelector("#cairnAuthPassword")?.value || "");
        const submitBtn = container.querySelector("#cairnAuthSubmitBtn");
        if ((authMode === "magic" || authMode === "signup") && !rawIdent.includes("@")) {
          authNotice = "Enter a valid email address for new accounts or magic links.";
          renderPanelContent(container);
          return;
        }
        if (submitBtn) submitBtn.disabled = true;
        try {
          await ensureDataLoaded();
          if (authMode === "magic") {
            await sbFetch("/auth/v1/otp", {
              method: "POST",
              useAuth: false,
              body: {
                email,
                create_user: true,
                email_redirect_to: window.location.origin + window.location.pathname,
              },
            });
            authNotice = `Magic link sent to ${email}. Click the link in your inbox to finish signing in.`;
          } else if (authMode === "signup") {
            const res = await sbFetch("/auth/v1/signup", {
              method: "POST",
              useAuth: false,
              body: {
                email,
                password,
                options: { emailRedirectTo: window.location.origin + window.location.pathname },
              },
            });
            if (res?.access_token) {
              saveSession({
                access_token: res.access_token,
                refresh_token: res.refresh_token || "",
                expires_at: Math.floor(Date.now() / 1000) + Number(res.expires_in || 3600),
                user: res.user,
              });
              await syncProfileFromCloud();
              authNotice = `Account created and signed in as ${email}.`;
            } else {
              authNotice = `Verification link sent to ${email}. Confirm your email, then sign in here.`;
            }
          } else {
            const res = await sbFetch("/auth/v1/token?grant_type=password", {
              method: "POST",
              useAuth: false,
              body: { email, password },
            });
            saveSession({
              access_token: res.access_token,
              refresh_token: res.refresh_token || "",
              expires_at: Math.floor(Date.now() / 1000) + Number(res.expires_in || 3600),
              user: res.user,
            });
            await syncProfileFromCloud();
            authNotice = isAdminUser
              ? "Signed in as Administrator. Private Lead-Time Examples Tracker unlocked."
              : `Signed in as ${email}. Your AORs & ACH weights are now synced.`;
          }
        } catch (err) {
          authNotice = `Auth error: ${err.message}`;
        } finally {
          if (submitBtn) submitBtn.disabled = false;
          renderPanelContent(container);
        }
      });
    }

    container.querySelector("#cairnSignOutBtn")?.addEventListener("click", async () => {
      try {
        await sbFetch("/auth/v1/logout", { method: "POST" });
      } catch {
        // Proceed with local sign-out cleanly.
      }
      saveSession(null);
      cloudAors = null;
      cloudHypotheses = null;
      isAdminUser = false;
      cloudLeadTimes = [];
      if (activeSubTab === "leadtimes") activeSubTab = "aors";
      authNotice = "Signed out cleanly.";
      notifyAuthChanged();
      notifyAorChanged();
      renderPanelContent(container);
    });

    container.querySelector("#cairnLeadFilterSelect")?.addEventListener("change", (e) => {
      leadFilterStatus = e.target.value || "all";
      renderPanelContent(container);
    });

    container.querySelector("#cairnToggleAddLeadBtn")?.addEventListener("click", () => {
      showAddLeadForm = !showAddLeadForm;
      renderPanelContent(container);
    });

    container.querySelector("#cairnScanLeadsBtn")?.addEventListener("click", async () => {
      try {
        const count = await scanSnapshotForLeadTimes();
        statusNotice = `Scanned live snapshot: processed ${count} lead-time update(s) into your admin vault.`;
      } catch (err) {
        statusNotice = `Lead scan error: ${err.message}`;
      }
      updateAccountBanner();
      renderPanelContent(container);
    });

    container.querySelector("#cairnManualLeadForm")?.addEventListener("submit", async (e) => {
      e.preventDefault();
      try {
        const title = String(container.querySelector("#leadTitleInput")?.value || "").trim();
        const country = String(container.querySelector("#leadCountryInput")?.value || "").trim().toLowerCase() || null;
        const alt_sources = String(container.querySelector("#leadSourcesInput")?.value || "").split(",").map((x) => x.trim()).filter(Boolean);
        const hrsRaw = container.querySelector("#leadHoursInput")?.value;
        const hrs = hrsRaw ? Number(hrsRaw) : null;
        const summary = String(container.querySelector("#leadSummaryInput")?.value || "").trim();
        const nowIso = new Date().toISOString();
        const fp = `manual:${Date.now().toString(36)}:${title.slice(0, 32).toLowerCase()}`;
        await sbFetch("/rest/v1/lead_time_examples", {
          method: "POST",
          body: {
            fingerprint: fp,
            title,
            country,
            topic: "manual_admin_entry",
            status: "strong_lead",
            first_detected_at: Number.isFinite(hrs) && hrs > 0 ? new Date(Date.now() - hrs * 3600000).toISOString() : nowIso,
            mainstream_matched_at: nowIso,
            lead_hours: Number.isFinite(hrs) ? hrs : null,
            alt_sources,
            gdelt_status: "Admin-verified lead-time case study",
            summary,
          },
        });
        const ltRows = await sbFetch("/rest/v1/lead_time_examples?select=*&order=first_detected_at.desc&limit=120");
        cloudLeadTimes = Array.isArray(ltRows) ? ltRows : [];
        showAddLeadForm = false;
        statusNotice = "Saved strong lead-time example to your private vault.";
      } catch (err) {
        statusNotice = `Could not save example: ${err.message}`;
      }
      updateAccountBanner();
      renderPanelContent(container);
    });

    container.querySelectorAll("[data-lead-save-note]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const id = btn.getAttribute("data-lead-save-note");
        const val = container.querySelector(`[data-lead-note-input="${CSS.escape(id)}"]`)?.value || "";
        await updateLeadTimeRecord(id, { analyst_notes: val });
        statusNotice = "Saved analyst note.";
        renderPanelContent(container);
      });
    });

    container.querySelectorAll("[data-lead-status]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const [id, st] = String(btn.getAttribute("data-lead-status") || "").split(":");
        if (!id || !st) return;
        await updateLeadTimeRecord(id, { status: st });
        statusNotice = `Updated status to ${st.replace(/_/g, " ")}.`;
        renderPanelContent(container);
      });
    });

    container.querySelectorAll("[data-lead-confirm-now]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const id = btn.getAttribute("data-lead-confirm-now");
        const row = (cloudLeadTimes || []).find((x) => String(x.id) === String(id));
        if (!row) return;
        const nowIso = new Date().toISOString();
        const t0 = Date.parse(row.first_detected_at);
        const hrs = Number.isFinite(t0) ? Math.max(0.5, Math.round(((Date.now() - t0) / 3600000) * 10) / 10) : null;
        await updateLeadTimeRecord(id, {
          status: "confirmed_lead",
          mainstream_matched_at: nowIso,
          lead_hours: hrs,
          gdelt_status: "Confirmed by admin against mainstream coverage",
        });
        statusNotice = `Confirmed lead${hrs !== null ? " (+" + hrs + "h)" : ""}.`;
        renderPanelContent(container);
      });
    });

    container.querySelectorAll("[data-lead-delete]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const id = btn.getAttribute("data-lead-delete");
        await deleteLeadTimeRecord(id);
        statusNotice = "Deleted lead-time entry.";
        renderPanelContent(container);
      });
    });

    container.querySelector("#cairnExportLeadsMdBtn")?.addEventListener("click", async () => {
      const strong = (cloudLeadTimes || []).filter((x) => x.status !== "false_positive");
      const lines = ["# CAIRN Verified & Tracked Lead-Time Examples", ""];
      for (const x of strong) {
        lines.push(`- **[${x.status}] ${x.title}** (${(x.country || "global").toUpperCase()})` +
          (x.lead_hours != null ? ` — **+${x.lead_hours}h lead**` : "") +
          ` · Sources: ${(x.alt_sources || []).join(", ") || "alt"}`);
        if (x.summary) lines.push(`  - Summary: ${x.summary}`);
        if (x.analyst_notes) lines.push(`  - Notes: ${x.analyst_notes}`);
      }
      try {
        await navigator.clipboard.writeText(lines.join("\n"));
        statusNotice = `Copied Markdown report (${strong.length} entries) to clipboard.`;
      } catch {
        statusNotice = "Could not access clipboard in this browser.";
      }
      renderPanelContent(container);
    });

    container.querySelectorAll("[data-aor-preset]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const preset = AOR_PRESETS[Number(btn.getAttribute("data-aor-preset"))];
        if (!preset) return;
        const nameEl = container.querySelector("#aorNameInput");
        const cEl = container.querySelector("#aorCountriesInput");
        const kEl = container.querySelector("#aorKeywordsInput");
        if (nameEl) nameEl.value = preset.name;
        if (cEl) cEl.value = preset.countries.join(", ");
        if (kEl) kEl.value = preset.keywords.join(", ");
        if (nameEl) nameEl.dataset.presetBbox = JSON.stringify(preset.bbox || null);
      });
    });

    container.querySelector("#cairnCancelEditAorBtn")?.addEventListener("click", () => {
      editingAorId = null;
      statusNotice = "";
      renderPanelContent(container);
    });

    const aorForm = container.querySelector("#cairnAorForm");
    if (aorForm) {
      aorForm.addEventListener("submit", async (e) => {
        e.preventDefault();
        const splitCsv = (val) => String(val || "").split(",").map((x) => x.trim().toLowerCase()).filter(Boolean);
        const nameEl = container.querySelector("#aorNameInput");
        const existing = editingAorId ? listAors().find((a) => String(a.id) === String(editingAorId)) : null;
        const bbox = nameEl?.dataset?.presetBbox ? safeJsonParse(nameEl.dataset.presetBbox, null) : (existing?.bbox || null);
        try {
          const saved = await saveAorRecord({
            id: editingAorId || undefined,
            name: nameEl?.value || "",
            countries: splitCsv(container.querySelector("#aorCountriesInput")?.value),
            keywords: splitCsv(container.querySelector("#aorKeywordsInput")?.value),
            source_modes: splitCsv(container.querySelector("#aorModesInput")?.value),
            min_severity: container.querySelector("#aorMinSevInput")?.value || "all",
            alert_threshold: Number(container.querySelector("#aorThreshInput")?.value || 1.5),
            bbox,
          });
          editingAorId = null;
          statusNotice = `Saved & applied "${saved?.name}" across the dashboard${loadSession() ? " (synced to Supabase)" : " (saved locally — sign in to sync across devices)"}.`;
        } catch (err) {
          statusNotice = `Could not save AOR: ${err.message}`;
        }
        renderPanelContent(container);
      });
    }

    container.querySelectorAll("[data-activate-aor]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const id = btn.getAttribute("data-activate-aor");
        const next = String(getActiveAorId() || "") === String(id) ? null : id;
        await setActiveAor(next);
        statusNotice = next ? "Active AOR applied across Atlas & Hypotheses." : "Cleared active AOR filter (showing global view).";
        renderPanelContent(container);
      });
    });

    container.querySelectorAll("[data-edit-aor]").forEach((btn) => {
      btn.addEventListener("click", () => {
        editingAorId = btn.getAttribute("data-edit-aor");
        statusNotice = "";
        renderPanelContent(container);
      });
    });

    container.querySelectorAll("[data-delete-aor]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const id = btn.getAttribute("data-delete-aor");
        try {
          await deleteAorRecord(id);
          if (editingAorId === id) editingAorId = null;
          statusNotice = "Deleted AOR.";
        } catch (err) {
          statusNotice = `Delete failed: ${err.message}`;
        }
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
        void pushProfileToCloud();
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
        void pushProfileToCloud();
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
      void pushProfileToCloud();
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
        await pushProfileToCloud();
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
          statusNotice = `Saved subscription profile for ${email}${loadSession() ? " and synced to Supabase" : " locally. Sign in on Account & Custom AORs to sync across devices"}.`;
        }
        renderPanelContent(container);
      });
    }

    container.querySelector("#cairnSaveProfileBtn")?.addEventListener("click", async () => {
      const prof = loadProfile();
      saveProfile(prof);
      await pushProfileToCloud();
      statusNotice = `Profile saved (${prof.regions.length} region(s), ${prof.topics.length} topic(s), threshold ≥ ${Number(prof.threshold).toFixed(2)}).`;
      renderPanelContent(container);
    });

    container.querySelector("#cairnMarkBaselineBtn")?.addEventListener("click", () => {
      if (cachedRollup?.hypothesis_movers) saveSeenScores(cachedRollup.hypothesis_movers);
      statusNotice = "Current hypothesis scores saved as your browser baseline for shift comparisons.";
      renderPanelContent(container);
    });

    container.querySelector("#cairnCopyProfileBtn")?.addEventListener("click", async () => {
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
      '<div><h2 id="cairnModalTitle">CAIRN Briefings, Account &amp; Custom AORs</h2>' +
      '<p class="muted" style="margin:4px 0 0">Cookieless analytics · Cross-device AOR sync via Supabase</p></div>' +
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

  async function boot() {
    bindGlobalTriggers();
    mountSiteFooter();
    updateAccountBanner();
    await initStandaloneRollupPage();
    await ensureDataLoaded();
    await absorbAuthCallbackFromHash();
    if (loadSession() && sbConfig()) {
      await syncProfileFromCloud();
    } else {
      updateAccountBanner();
    }
    sessionReady = true;
  }

  window.CAIRN_PROFILE = {
    getUser: () => loadSession()?.user || null,
    isReady: () => sessionReady,
    listAors,
    getActiveAor,
    setActiveAor,
    matchesAor,
    syncAchWeights,
    listUserHypotheses,
    saveUserHypothesis,
    deleteUserHypothesis,
    openModal,
  };

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", boot);
  } else {
    void boot();
  }
})();
