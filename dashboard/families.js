/* CAIRN Indicator Families — standalone workspace migrated from Atlas modal. */
(() => {
"use strict";

const $ = id => document.getElementById(id);
const safe = value => String(value ?? "").replace(/[&<>"']/g, s => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[s]));
const safeUrl = value => (typeof value === "string" && /^https:\/\//.test(value) ? value : null);
const sortTimestamp = v => { const n = Date.parse(String(v || "")); return Number.isFinite(n) ? n : null; };

const state = {
  atlas: null,
  selected: null,
  limit: 100,
  sort: "priority",
};

const ALTERNATIVE_FAMILIES = new Set([
  "maritime_restriction", "airspace_restriction", "internet_reachability",
  "aviation_operations", "market_expectation", "waterway_restriction", "port_conditions",
  "port_throughput", "grid_load", "internet_routing", "border_transport_delay", "public_procurement",
  "gnss_interference", "information_controls", "censorship_index_ooni_derived", "currency_stress",
]);

function familyEvidenceRole(f) {
  const kinds = f.source_families || [];
  if (kinds.length && kinds.every(k => k === "environmental_context"))
    return "Environmental context / competing explanation";
  return kinds.some(k => ALTERNATIVE_FAMILIES.has(k))
    ? "Alternative-source evidence"
    : kinds.some(k => k === "commercial_media" || k === "protective_notice")
      ? "Reporting and institutional context"
      : "Source role not classified";
}

function familyPriority(f) {
  const m = f.anomaly_metric || {};
  if (m.status === "calibrated_metric" && Number.isFinite(m.z_score) && Math.abs(m.z_score) >= 2) return 0;
  if (familyEvidenceRole(f) === "Alternative-source evidence") return 1;
  return 2;
}

function orderedIndicatorFamilies(rows) {
  return rows.map((f, i) => ({ f, i })).sort((a, b) => {
    const rank = familyPriority(a.f) - familyPriority(b.f);
    if (rank) return rank;
    const aEx = a.f.anomaly_metric?.status === "calibrated_metric" ? Math.abs(a.f.anomaly_metric.z_score || 0) : 0;
    const bEx = b.f.anomaly_metric?.status === "calibrated_metric" ? Math.abs(b.f.anomaly_metric.z_score || 0) : 0;
    if (familyPriority(a.f) === 0 && aEx !== bEx) return bEx - aEx;
    return a.i - b.i;
  }).map(x => x.f);
}

function activeAor() {
  return window.CAIRN_PROFILE?.getActiveAor?.() || null;
}

function aorMatchesFamily(aor, f) {
  if (!aor || typeof window.CAIRN_PROFILE?.matchesAor !== "function") return true;
  const text = [f.title, f.country, ...(f.case_hints || []), ...(f.providers || []), ...(f.source_families || [])].join(" ");
  return window.CAIRN_PROFILE.matchesAor(aor, { text, severity: "watch", mode: (f.providers || [])[0] || "" });
}

function workspaceFamilies() {
  const d = state.atlas?.dynamic_bins;
  const series = Array.isArray(d?.descriptive_series?.series)
    ? d.descriptive_series.series.filter(f => f.kind === "descriptive_measurement_series" && f.warning_approved === false && f.map_eligible === false)
    : [];
  const missing = Array.isArray(d?.aggregate_series_availability?.series)
    ? d.aggregate_series_availability.series.filter(f => f.kind === "descriptive_measurement_series" && f.state === "unavailable" && f.warning_approved === false && f.map_eligible === false)
    : [];
  const liveIds = new Set(series.map(f => f.id));
  const combined = [...series, ...missing.filter(f => !liveIds.has(f.id)), ...orderedIndicatorFamilies(Array.isArray(d?.families) ? d.families : [])];
  const aor = activeAor();
  return aor ? combined.filter(f => aorMatchesFamily(aor, f)) : combined;
}

function familyGaugeHtml(metric, showUncalibrated = false) {
  const m = metric && typeof metric === "object" ? metric : {};
  const z = Number(m.z_score);
  const calibrated = m.status === "calibrated_metric" && m.z_score !== null && m.z_score !== undefined && Number.isFinite(z);
  if (!calibrated && !showUncalibrated) return "";
  const score = calibrated ? Math.round(z * 100) / 100 : null;
  const pos = calibrated ? Math.max(0, Math.min(100, 50 + 10 * z)) : null;
  const label = calibrated
    ? safe(m.metric || "Named source metric") + " · " + score + "σ (" + safe(m.observed) + " " + safe(m.unit || "") + ")"
    : "Not calibrated · No comparable numeric baseline";
  return '<div class="family-gauge" role="img" aria-label="' + safe("Deviation from baseline: " + label) + '">' +
    '<div class="family-gauge-head"><span>Deviation from baseline</span><strong>' + label + '</strong></div>' +
    '<div class="family-gauge-track"><span class="family-gauge-zero"></span>' +
    (calibrated ? '<span class="family-gauge-marker" style="left:' + pos + '%"></span>' : "") + '</div>' +
    '<div class="family-gauge-axis"><span>−5σ</span><span>0</span><span>+5σ</span></div></div>';
}

function descriptiveFamilyGaugeHtml(m) {
  if (!m || m.status !== "descriptive_matched_cohort" || typeof m.robust_deviation_score !== "number" || !Number.isFinite(m.robust_deviation_score)) return "";
  const z = m.robust_deviation_score;
  const pos = Math.max(0, Math.min(100, 50 + 10 * z));
  const label = (z > 0 ? "+" : "") + z.toFixed(2) + " robust units";
  return '<div class="family-gauge" role="img" aria-label="' + safe("Historical descriptive comparison: " + label) + '">' +
    '<div class="family-gauge-head"><span>Historical descriptive comparison</span><strong>' + safe(label) + '</strong></div>' +
    '<div class="family-gauge-track"><span class="family-gauge-zero"></span>' +
    '<span class="family-gauge-marker" style="left:' + pos + '%"></span></div>' +
    '<div class="family-gauge-axis"><span>−5</span><span>0</span><span>+5</span></div>' +
    '<small>' + safe(m.current_period) + ' · ' + safe(m.comparable_periods) + ' comparable periods · ' + safe(m.source_health) +
    ' · Median/MAD units, not σ or security evidence</small></div>';
}

function descriptiveChangeHtml(c, detail = false) {
  if (!c || typeof c.status !== "string") return "";
  const labels = {
    no_prior_comparison: "No earlier retained comparison",
    prior_unavailable: "Previous comparison unavailable",
    history_integrity_gap: "Historical integrity gap · comparison withheld",
    period_regression_or_invalid: "Source period regressed or is invalid",
    previously_retained_period: "Previously retained source period",
    unavailable: "Comparison unavailable",
    unchanged_comparison: "Same source period and comparison",
    same_period_baseline_recomputed: "Same period · baseline recomputed",
    same_period_value_revision: "Same period · source value revised",
    new_measurement_period: "New source period",
  };
  const label = labels[c.status] || "Comparison status unknown";
  const delta = c.status === "new_measurement_period" && typeof c.score_delta === "number" && Number.isFinite(c.score_delta)
    ? " · " + (c.score_delta > 0 ? "+" : "") + c.score_delta.toFixed(2) + " robust units vs prior receipt"
    : "";
  let out = '<small class="descriptive-change">' + safe(label + delta) + "</small>";
  if (detail && Array.isArray(c.points) && c.points.length) {
    out += '<h4>Retained comparisons (computation times)</h4><ul class="family-sources">';
    for (const p of c.points.slice(-13).reverse()) {
      const measured = p.status === "descriptive" && typeof p.score === "number" && Number.isFinite(p.score);
      out += '<li><small>' + safe(p.computed_at || "Unknown time") + " · " + safe(p.period || "Unknown period") +
        " · " + safe(measured ? (p.score > 0 ? "+" : "") + p.score.toFixed(2) + " robust units" : "Unavailable") + "</small></li>";
    }
    out += "</ul><small>Different periods may have different matched historical cohorts. These comparisons are not a security assessment.</small>";
  }
  return out;
}

function familyAttributionHtml(f) {
  const am = f && f.anomaly_metric && typeof f.anomaly_metric === "object" ? f.anomaly_metric : null;
  const dm = f && f.descriptive_metric && typeof f.descriptive_metric === "object" ? f.descriptive_metric : null;
  const facets = Array.isArray(f?.evidence_facets?.values) ? f.evidence_facets.values : [];
  const providers = Array.isArray(f?.providers) ? f.providers : [];
  const roots = Number(f?.information_root_count) || providers.length || 1;
  const items = [];
  if (am && am.status === "calibrated_metric" && am.z_score !== null && am.z_score !== undefined) {
    items.push("<strong>Calibrated deviation:</strong> " + safe(am.metric || "Metric") + " at " + safe(Math.round(Number(am.z_score) * 100) / 100) + "σ (observed " + safe(am.observed) + " " + safe(am.unit || "") + ")");
  }
  if (dm && dm.status === "descriptive_matched_cohort" && typeof dm.robust_deviation_score === "number") {
    const s = dm.robust_deviation_score;
    items.push("<strong>Historical cohort weight:</strong> " + (s > 0 ? "+" : "") + s.toFixed(2) + " robust units vs " + safe(dm.comparable_periods || 0) + " matched periods (" + safe(dm.source_health || "unknown") + ")");
  }
  if (facets.length) {
    const active = facets.filter(v => v.status === "supported" || v.status === "contradicted" || v.status === "partial");
    const summary = (active.length ? active : facets.slice(0, 4)).map(v => safe((v.label || v.key || "source") + ": " + String(v.status || "not_measured").replace(/_/g, " "))).join(" · ");
    items.push("<strong>Indicator facets (" + facets.length + "):</strong> " + summary);
  }
  items.push("<strong>Signal class &amp; roots:</strong> " + safe(f?.kind || "behavioral_family").replace(/_/g, " ") + " · " + safe(roots) + " information root(s) · " + safe(providers.slice(0, 4).join(", ") || "provider unspecified"));
  return '<details class="attr-drill"><summary>Signal attribution &amp; weighting · Why this gauge moved</summary>' +
    '<div class="attr-drill-body">' + items.map(line => "<p>" + line + "</p>").join("") + "</div></details>";
}

function familyTrendSvgHtml(f) {
  const rawPts = Array.isArray(f?.descriptive_change?.points) ? f.descriptive_change.points : [];
  const pts = rawPts.filter(p => p && p.status === "descriptive" && typeof p.score === "number" && Number.isFinite(p.score));
  if (pts.length < 2) return "";
  const slice = pts.slice(-30);
  const vals = slice.map(p => p.score);
  let minV = Math.min(...vals, 0), maxV = Math.max(...vals, 0);
  if (minV === maxV) { minV -= 1; maxV += 1; }
  const W = 320, H = 76, padX = 8, padY = 10, plotW = W - 2 * padX, plotH = H - 2 * padY;
  const coords = slice.map((p, i) => {
    const x = padX + (slice.length === 1 ? plotW / 2 : (i / (slice.length - 1)) * plotW);
    const y = padY + plotH - ((p.score - minV) / (maxV - minV)) * plotH;
    return { x: Math.round(x * 10) / 10, y: Math.round(y * 10) / 10, p };
  });
  const zeroY = Math.round((padY + plotH - ((0 - minV) / (maxV - minV)) * plotH) * 10) / 10;
  const linePts = coords.map(c => c.x + "," + c.y).join(" ");
  const circles = coords.map(c => '<circle cx="' + c.x + '" cy="' + c.y + '" r="2.5" fill="#38bdf8"><title>' + safe(c.p.period || c.p.computed_at || "") + ": " + (c.p.score > 0 ? "+" : "") + c.p.score.toFixed(2) + " robust units</title></circle>").join("");
  return '<div class="atlas-trend-wrap"><div class="atlas-trend-head"><span>Retained trend (' + slice.length + ' receipts)</span>' +
    '<strong>' + safe(slice[0].period || "") + " → " + safe(slice[slice.length - 1].period || "") + '</strong></div>' +
    '<svg class="atlas-trend-svg" viewBox="0 0 ' + W + " " + H + '" role="img" aria-label="Retained descriptive metric trend">' +
    '<line x1="' + padX + '" y1="' + zeroY + '" x2="' + (W - padX) + '" y2="' + zeroY + '" stroke="#334155" stroke-dasharray="3,3" stroke-width="1"/>' +
    '<polyline fill="none" stroke="#38bdf8" stroke-width="2" points="' + linePts + '"/>' + circles +
    "</svg></div>";
}

function familyFacetHtml(data) {
  const vals = Array.isArray(data?.values) ? data.values : [];
  const keys = { supported: "✓", partial: "~", not_measured: "?", not_observed: "○", contradicted: "!" };
  const allowed = new Set(Object.keys(keys));
  return '<div class="family-facets" role="group" aria-label="Evidence facets, not event verification">' +
    vals.map(v => {
      const status = allowed.has(v.status) ? v.status : "not_measured";
      const label = safe((v.label || v.key || "source") + " — " + status.replace(/_/g, " ") + ". " + (v.reason || "Review source coverage."));
      return '<span class="family-facet facet-' + status + '" role="img" tabindex="0" aria-label="' + label + '" title="' + label + '">' + keys[status] + "</span>";
    }).join("") + "</div>";
}

function familyEvidenceCountLabel(f) {
  if (f.kind === "analytical_topic_family") {
    return (Number(f.notice_count) || 0) +
      (f.activity === "automatically_discovered_shared_subject" ? " distinct source documents" : " distinct notices") +
      (f.automatic_grouping?.older_members_not_loaded ? " visible of " + f.automatic_grouping.historical_assigned_documents + " assigned historically" : "") +
      " · " + (Number(f.source_record_count) || 0) + " source fragments · " + (f.providers?.length || 0) + " issuing provider(s)";
  }
  const roots = Number(f.information_root_count) || 1;
  return roots + " source information root" + (roots === 1 ? "" : "s") + " · independent corroboration not established";
}

function appendTopicNoticeGroups(f, item) {
  if (f.kind !== "analytical_topic_family" || !Array.isArray(f.notice_groups)) return false;
  const summary = document.createElement("section");
  summary.className = "topic-family-summary";
  const heading = document.createElement("h4");
  heading.textContent = "Analytical grouping · NOT one verified event";
  const line = document.createElement("p");
  line.textContent = familyEvidenceCountLabel(f) +
    ". Grouped documents may cover different actual events, places, or dates. Publisher counts are not established independent corroboration.";
  summary.append(heading, line);
  item.appendChild(summary);
  const title = document.createElement("h4");
  title.textContent = (f.activity === "automatically_discovered_shared_subject" ? "Similar source documents (" : "Distinct official notices (") + f.notice_count + ")";
  item.appendChild(title);
  const list = document.createElement("div"); list.className = "topic-notice-list";
  for (const notice of f.notice_groups) {
    const block = document.createElement("details"); block.className = "topic-notice";
    const sum = document.createElement("summary");
    const name = document.createElement("strong");
    name.textContent = notice.title || "Untitled source document";
    const meta = document.createElement("span"); meta.className = "topic-notice-meta";
    meta.textContent = (notice.area_label || "Area unknown") + " · " + (notice.source_record_count || 0) + " source fragment(s) · " + (notice.validity_windows?.length || 0) + " published validity interval(s)";
    sum.append(name, meta); block.appendChild(sum);
    const body = document.createElement("div"); body.className = "topic-notice-body";
    const origin = document.createElement("a");
    origin.textContent = f.activity === "automatically_discovered_shared_subject" ? "Open original source document" : "Open original source notice";
    if (safeUrl(notice.source_url)) {
      origin.href = notice.source_url; origin.target = "_blank"; origin.rel = "noopener noreferrer";
    }
    body.appendChild(origin);
    if (f.automatic_grouping && notice.grouping_explanation) {
      const match = notice.grouping_explanation;
      const evidence = document.createElement("p");
      evidence.className = "topic-match-explanation";
      const score = Number(match.score);
      const info = match.method === "new_analytical_theme" ? "Original theme seed" : Number.isFinite(score) ? "Text/topic similarity " + score.toFixed(2) : "Persisted historical membership";
      const overlap = Array.isArray(match.shared_subject_terms) ? match.shared_subject_terms.join(", ") : "not available";
      evidence.textContent = "Automatic assignment: " + info + " · matched terms: " + (overlap || "not published") + " · This score is NOT the likelihood of a common event or independent corroboration.";
      body.appendChild(evidence);
    }
    const times = document.createElement("div"); times.className = "topic-validity-windows";
    for (const w of notice.validity_windows || []) {
      const row = document.createElement("p");
      row.textContent = "Published validity: " + (w.from || "start unavailable") + " → " + (w.until || "end unavailable");
      times.appendChild(row);
    }
    if (notice.validity_windows_truncated) {
      const p = document.createElement("p"); p.textContent = "Additional published validity intervals retained in source archive."; times.appendChild(p);
    }
    if (!times.children.length) {
      const p = document.createElement("p"); p.textContent = "No source-validity interval was provided."; times.appendChild(p);
    }
    body.appendChild(times);
    const sourcesHeading = document.createElement("h5");
    sourcesHeading.textContent = "Original source fragments (" + (notice.source_record_count || 0) + ")";
    body.appendChild(sourcesHeading);
    const ul = document.createElement("ul"); ul.className = "topic-source-fragments";
    for (const src of notice.records || []) {
      const li = document.createElement("li");
      const sid = document.createElement("code"); sid.textContent = src.id || "Unknown source ID";
      const details = document.createElement("span");
      details.textContent = "First captured: " + (src.first_observed_at || "unknown") + " · Publisher: " + (src.provider || "unknown") + " · Source geometry: " + (src.geography_precision || "not supplied");
      const valid = document.createElement("small");
      valid.textContent = "Valid: " + (src.scheduled_valid_from || "not provided") + " → " + (src.scheduled_valid_until || "not provided");
      li.append(sid, details, valid); ul.appendChild(li);
    }
    body.appendChild(ul);
    if (notice.records_truncated) {
      const p = document.createElement("p"); p.textContent = "This notice has additional source fragments in the durable archive."; body.appendChild(p);
    }
    block.appendChild(body); list.appendChild(block);
  }
  item.appendChild(list);
  if (f.notice_groups_truncated || f.sources_truncated) {
    const note = document.createElement("p"); note.className = "topic-notice-caveat";
    note.textContent = "The public dashboard is bounded; some archived notices or fragments are not in this preview.";
    item.appendChild(note);
  }
  return true;
}

function selectFamily(f) {
  state.selected = f.id;
  const panel = $("familyWorkspaceDetail");
  const item = document.createElement("div");
  item.className = "family-detail";
  item.innerHTML = '<div class="detail-top"><div><h3>' + safe(f.title || "Investigatory evidence family") + '</h3>' +
    '<span class="behavior-status">' + safe(f.state || "unreviewed") + '</span></div></div>' +
    '<p>' + safe(f.reason || "Source provenance review required.") + '</p>' +
    '<p><b>Normality:</b> ' + safe(f.kind === "descriptive_measurement_series"
      ? (f.state === "unavailable" ? "Comparison unavailable." : "Matched historical cohort; robust median/MAD units.")
      : f.anomaly_metric?.status === "calibrated_metric" ? "Qualified source measurement." : "Not calibrated.") +
    ' · <b>Corroboration:</b> ' + safe(f.kind === "analytical_topic_family"
      ? "Shared reporting topic. " + familyEvidenceCountLabel(f)
      : "Unreviewed; " + familyEvidenceCountLabel(f)) + "</p>";
  item.insertAdjacentHTML("beforeend", (f.kind === "descriptive_measurement_series" ? "" : familyGaugeHtml(f.anomaly_metric, true)) +
    descriptiveFamilyGaugeHtml(f.descriptive_metric) + familyTrendSvgHtml(f) + familyAttributionHtml(f) + descriptiveChangeHtml(f.descriptive_change, true) + familyFacetHtml(f.evidence_facets));
  if (!appendTopicNoticeGroups(f, item)) {
    const heading = document.createElement("h4"); heading.textContent = "Underlying sources"; item.appendChild(heading);
    const ul = document.createElement("ul"); ul.className = "family-sources";
    for (const src of f.sources || []) {
      const li = document.createElement("li");
      const link = document.createElement("a");
      link.textContent = src.title || src.source_family || "Original source";
      if (safeUrl(src.source_url)) {
        link.href = src.source_url; link.target = "_blank"; link.rel = "noopener noreferrer";
      }
      const meta = document.createElement("small");
      meta.textContent = [src.provider || "Source unknown", src.source_family || "unknown family"].join(" · ");
      const drill = document.createElement("details"); drill.className = "meta-drill";
      const sum = document.createElement("summary"); sum.textContent = "Timestamps & metadata";
      drill.appendChild(sum);
      const ts = document.createElement("small");
      ts.textContent = "First captured " + (src.first_observed_at || "unknown") + " · Published " + (src.published_at || "undated");
      drill.appendChild(ts);
      const raw = src.source_measurement;
      if (raw && typeof raw === "object" && Number.isFinite(Number(raw.value))) {
        const measure = document.createElement("small");
        measure.textContent = "Observed " + (raw.name || "reading") + ": " + Number(raw.value) + " " + (raw.unit || "units");
        drill.appendChild(measure);
      }
      if (src.source_dependency_class) {
        const dep = document.createElement("small");
        dep.textContent = "Measurement mechanism: " + src.source_dependency_class;
        drill.appendChild(dep);
      }
      li.append(link, meta, drill);
      ul.appendChild(li);
    }
    item.appendChild(ul);
    if (f.sources_truncated) {
      const note = document.createElement("p"); note.textContent = "Some repeated fragments omitted."; item.appendChild(note);
    }
  }
  const famMeta = document.createElement("details"); famMeta.className = "meta-drill";
  famMeta.innerHTML = "<summary>Family timestamps &amp; geography metadata</summary>" +
    "<p><b>First observed:</b> " + safe(f.first_observed_at || "unknown") +
    " · <b>Latest:</b> " + safe(f.last_observed_at || "unknown") +
    " · <b>Geography:</b> " + safe(f.geography_precision || "unverified") + "</p>";
  item.appendChild(famMeta);
  panel.replaceChildren(item);
  renderList();
}

function renderList() {
  const rows = workspaceFamilies();
  const query = ($("familyWorkspaceSearch")?.value || "").toLowerCase().trim();
  const statusVal = $("familyWorkspaceState")?.value || "all";
  const sourceVal = $("familyWorkspaceSource")?.value || "all";
  let filtered = rows.filter(f =>
    (statusVal === "all" || f.state === statusVal) &&
    (sourceVal === "all" || (f.source_families || []).includes(sourceVal)) &&
    (!query || [f.title, f.country, ...(f.source_families || []), ...(f.providers || []), ...(f.case_hints || []), ...(f.sources || []).map(x => x.title)].join(" ").toLowerCase().includes(query))
  );
  if (state.sort === "newest" || state.sort === "oldest") {
    filtered = filtered.slice().sort((a, b) => {
      const ta = sortTimestamp(a.last_observed_at || a.first_observed_at);
      const tb = sortTimestamp(b.last_observed_at || b.first_observed_at);
      if (ta === null && tb === null) return 0;
      if (ta === null) return 1; if (tb === null) return -1;
      return state.sort === "newest" ? tb - ta : ta - tb;
    });
  }
  const seriesCount = rows.filter(f => f.kind === "descriptive_measurement_series").length;
  $("familyWorkspaceCount").textContent = filtered.length + " of " + rows.length +
    " entries · " + seriesCount + " measured series · " + (rows.length - seriesCount) + " signal groups" +
    (state.atlas?.dynamic_bins?.truncated ? " · display capped" : "");
  const target = $("familyWorkspaceList");
  target.replaceChildren();
  for (const f of filtered.slice(0, state.limit)) {
    const entry = document.createElement("button");
    entry.type = "button";
    entry.className = "family-workspace-row family-" + safe(f.state);
    entry.setAttribute("aria-current", String(state.selected === f.id));
    entry.innerHTML = "<strong>" + safe(f.title || "Unnamed source") + "</strong>" +
      "<small>" + safe(f.kind === "descriptive_measurement_series"
        ? (f.state === "unavailable" ? "Aggregate series · comparison unavailable" : "Aggregate series · descriptive only")
        : (f.state || "pending") + " · " + familyEvidenceRole(f) + " · " + familyEvidenceCountLabel(f)) + "</small>" +
      (f.kind === "descriptive_measurement_series" ? "" : familyGaugeHtml(f.anomaly_metric)) +
      descriptiveFamilyGaugeHtml(f.descriptive_metric) + descriptiveChangeHtml(f.descriptive_change) + familyFacetHtml(f.evidence_facets);
    entry.addEventListener("click", () => selectFamily(f));
    target.appendChild(entry);
  }
  if (filtered.length > state.limit) {
    const more = document.createElement("button");
    more.type = "button"; more.className = "family-more";
    more.textContent = "Load next " + Math.min(100, filtered.length - state.limit) + " families";
    more.addEventListener("click", () => { state.limit += 100; renderList(); });
    target.appendChild(more);
  }
  if (!filtered.length) {
    const message = document.createElement("p"); message.className = "behavior-caution";
    message.textContent = "No matching indicator families in this published snapshot.";
    target.appendChild(message);
  }
  return filtered;
}

function renderAggregateCoverage(data) {
  const host = $("aggregateCoverageReceipt");
  if (!host) return;
  const label = host.querySelector("span"), summary = $("aggregateChangeSummary");
  const receipt = data?.dynamic_bins?.aggregate_comparison_summary;
  if (summary) {
    summary.textContent = receipt?.schema === "cairn.aggregate-comparison-summary.v1" && receipt.warnings_approved === 0 && typeof receipt.summary === "string"
      ? receipt.summary
      : "Comparison history: unknown";
  }
  const d = data?.dynamic_bins, current = d?.descriptive_series, missing = d?.aggregate_series_availability;
  const count = n => Number.isSafeInteger(n) && n >= 0;
  if (!current || !missing || !count(current.count_total) || !count(missing.unavailable_count) || missing.warnings_approved !== 0) {
    label.textContent = "Aggregate comparison availability: unknown";
    return;
  }
  const available = current.count_total, unavailable = missing.unavailable_count;
  label.textContent = (available + unavailable === 0)
    ? "No known aggregate series in this publication; coverage unknown"
    : "Baselines: " + available + " active · " + unavailable + " pending" + ((current.truncated || missing.truncated) ? " · display limited" : "");
}

function populateSourceFilter(rows) {
  const source = $("familyWorkspaceSource");
  source.replaceChildren();
  const all = document.createElement("option"); all.value = "all"; all.textContent = "All sources";
  source.appendChild(all);
  for (const c of [...new Set(rows.flatMap(f => f.source_families || []))].sort()) {
    const opt = document.createElement("option");
    opt.value = c; opt.textContent = c.replace(/_/g, " ");
    source.appendChild(opt);
  }
}

async function init() {
  for (const id of ["familyWorkspaceSearch", "familyWorkspaceState", "familyWorkspaceSource", "familyWorkspaceSort"]) {
    $(id)?.addEventListener(id === "familyWorkspaceSearch" ? "input" : "change", () => {
      if (id === "familyWorkspaceSort") state.sort = $(id).value || "priority";
      state.limit = 100;
      const shown = renderList();
      if (shown.length && !shown.some(x => x.id === state.selected)) selectFamily(shown[0]);
    });
  }
  window.addEventListener("cairn:aor-change", () => {
    state.limit = 100;
    const shown = renderList();
    if (shown.length && !shown.some(x => x.id === state.selected)) selectFamily(shown[0]);
  });
  try {
    const data = await fetch("atlas.json", { cache: "no-cache" }).then(r => { if (!r.ok) throw Error("atlas.json " + r.status); return r.json(); });
    state.atlas = data;
    renderAggregateCoverage(data);
    const rows = workspaceFamilies();
    populateSourceFilter(rows);
    const q = new URLSearchParams(location.search).get("q");
    if (q && $("familyWorkspaceSearch")) $("familyWorkspaceSearch").value = q;
    const shown = renderList();
    const first = shown[0] || rows[0];
    if (first) selectFamily(first);
    else $("familyWorkspaceDetail").textContent = "No indicator families in the current published snapshot.";
  } catch (err) {
    $("familyWorkspaceCount").textContent = "Indicator families unavailable";
    $("familyWorkspaceList").innerHTML = '<p class="behavior-caution">Could not load indicator families (' + safe(err.message || err) + ").</p>";
  }
}

if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
else init();
})();
