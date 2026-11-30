"use strict";
const $ = (id) => document.getElementById(id);
const state = {
  run: null,
  snapshot: null,
  offset: 0,
  total: 0,
  timer: null,
  busy: false,
  userAction: false,
  navigation: 0,
  refreshToken: 0,
  postsToken: 0,
  briefToken: 0,
  reviewDrafts: new Map(),
  inspectionCutoff: null,
  search: "",
  jobsSeen: new Map(),
  jobsBusy: false,
  aiSettings: null,
  aiDefaultModels: {openai: "gpt-5-mini", gemini: "gemini-3-flash-preview"},
  view: "overview",
  viewEpoch: 0,
  runIndex: [],
  briefIndex: [],
  activeBriefId: null,
  briefDrafts: new Map(),
  currentJobs: [],
  jobsRenderSignature: null,
  wizardStep: 1,
  dialogOpener: null,
};
const viewInfo = {
  overview: ["Overview", "Your investigation at a glance, with a clear next step."],
  evidence: ["Evidence", "Inspect the accounts, posts, and timing behind each candidate."],
  reports: ["Reports", "Read cited findings, request AI analysis, and record your judgment."],
  data: ["Data", "Collect or import posts, inspect a time window, and search observations."],
  settings: ["Settings", "Configure AI, language, local models, and workspace recovery."],
};
const reviewLabels = {new: "Not reviewed", under_review: "In review", resolved: "Reviewed", dismissed: "Dismissed"};
const aiProviders = {
  openai: {name: "OpenAI", environment: "OPENAI_API_KEY"},
  gemini: {name: "Google Gemini", environment: "GEMINI_API_KEY"},
};
function isAIBrief(brief) {
  return ["openai_evidence_analysis", "gemini_evidence_analysis"].includes(brief.workflow_mode);
}
function briefProviderName(brief) {
  return aiProviders[brief.ai_analysis?.provider]?.name || (brief.workflow_mode === "gemini_evidence_analysis" ? "Google Gemini" : "OpenAI");
}
function el(tag, value, className) {
  const node = document.createElement(tag);
  if (value !== undefined) node.textContent = value;
  if (className) node.className = className;
  return node;
}
function message(value, error = false) {
  $("message").textContent = value;
  $("message").className = error ? "error" : "";
}
async function api(path, options = {}) {
  const response = await fetch(path, options);
  if (!response.ok) {
    let body;
    try {
      body = await response.json();
    } catch {}
    throw new Error(
      typeof body?.detail === "string"
        ? body.detail
        : `Request failed (${response.status})`,
    );
  }
  return response.json();
}
function jsonPost(value) {
  return {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(value),
  };
}
function safeLink(value) {
  try {
    const u = new URL(value);
    return ["http:", "https:"].includes(u.protocol) ? u.href : null;
  } catch {
    return null;
  }
}
function date(value) {
  return value ? new Date(value).toLocaleString() : "No observation yet";
}
function stop() {
  if (state.timer) clearInterval(state.timer);
  state.timer = null;
}
function updateRoute(mode = "push") {
  if (mode === "none") return;
  const url = new URL(location.href);
  if (state.run) url.searchParams.set("run", state.run.id);
  else url.searchParams.delete("run");
  url.searchParams.set("view", state.view);
  if (state.view === "reports" && state.activeBriefId) url.searchParams.set("brief", state.activeBriefId);
  else url.searchParams.delete("brief");
  if (state.inspectionCutoff) url.searchParams.set("cutoff", state.inspectionCutoff);
  else url.searchParams.delete("cutoff");
  url.hash = "";
  if (url.href !== location.href) history[mode === "replace" ? "replaceState" : "pushState"](null, "", url);
}
function activateView(view, {historyMode = "push", focus = true} = {}) {
  if (!viewInfo[view]) view = "overview";
  if (!state.run && view !== "settings") view = "overview";
  state.view = view;
  state.viewEpoch++;
  $("workspace").hidden = !state.run || view === "settings";
  $("emptyWorkspace").hidden = Boolean(state.run) || view === "settings";
  for (const panel of document.querySelectorAll("[data-view-panel]")) {
    panel.hidden = panel.dataset.viewPanel !== view || (!state.run && view !== "settings");
  }
  for (const button of $("workspaceNavigation").querySelectorAll("[data-view]")) {
    button.disabled = !state.run;
    button.classList.toggle("active", button.dataset.view === view);
    if (button.dataset.view === view && state.run) button.setAttribute("aria-current", "page");
    else button.removeAttribute("aria-current");
  }
  $("settingsLink").classList.toggle("active", view === "settings");
  if (view === "settings") $("settingsLink").setAttribute("aria-current", "page");
  else $("settingsLink").removeAttribute("aria-current");
  $("viewTitle").textContent = !state.run && view !== "settings" ? "Start with a question." : viewInfo[view][0];
  $("viewDescription").textContent = viewInfo[view][1];
  if (view === "settings" && $("settingsSection") instanceof HTMLDetailsElement) $("settingsSection").open = true;
  updateRoute(historyMode);
  if (focus) {
    window.scrollTo({top: 0, behavior: "instant"});
    $("mainContent").focus({preventScroll: true});
  }
}
async function navigateView(view, options) {
  state.userAction = true;
  activateView(view, options);
  if (view === "reports" && !state.activeBriefId && state.briefIndex.length) {
    await showBrief(state.briefIndex[0].id, {historyMode: "replace", focus: false});
  }
}
function renderOverview() {
  if (!state.run || !state.snapshot) return;
  const run = state.run, snap = state.snapshot;
  $("overviewSource").textContent = run.mode === "live"
    ? `Mastodon #${run.source_state.hashtag} · ${run.monitor.enabled ? "Monitoring active" : "Monitoring paused"}`
    : run.mode === "demo" ? "Guided example · synthetic observations" : "Imported observations";
  $("overviewWindow").textContent = `${state.inspectionCutoff ? "Historical inspection" : "Current analysis"} · ${date(snap.cutoff)} · ${snap.visible_posts} posts in ${snap.window_seconds / 60} minutes`;
  if ($("overviewReports")) $("overviewReports").textContent = state.briefIndex.length;
  $("overviewActivity").textContent = state.currentJobs.some(j => ["queued", "running"].includes(j.status))
    ? "Work is running in Background activity. You can keep inspecting evidence."
    : state.currentJobs.some(j => j.status === "failed") ? "A recent job needs attention. Open Background activity for details." : "Your saved evidence and reports are up to date.";
  let title, description, label, action;
  if (!run.post_count) {
    title = "Add your first observations";
    description = run.mode === "live" ? "Fetch public posts once, or start monitoring your hashtag." : "Import a JSONL, JSON, or CSV file to start an investigation.";
    label = run.mode === "live" ? "Collect posts" : "Import posts";
    action = () => navigateView("data");
  } else if (state.briefIndex.length) {
    title = "Your reports are ready";
    description = "Open the latest report, inspect its citations, and record your review.";
    label = "Open latest report";
    action = () => showBrief(state.briefIndex[0].id);
  } else if (snap.campaigns.length) {
    title = `${snap.campaigns.length} coordination candidate${snap.campaigns.length === 1 ? "" : "s"} to inspect`;
    description = "Review the captured relationships before creating an evidence report. Coordination alone does not establish intent.";
    label = "Review evidence";
    action = () => navigateView("evidence");
  } else {
    title = "Explore the captured posts";
    description = "No group meets the coordination rules in this window. Inspect the data or choose another analytical cutoff.";
    label = "Explore data";
    action = () => navigateView("data");
  }
  $("nextActionTitle").textContent = title;
  $("nextActionDescription").textContent = description;
  $("nextActionBtn").textContent = label;
  $("nextActionBtn").onclick = () => action().catch(error => message(error.message, true));
  $("overviewBriefs").replaceChildren();
  for (const brief of state.briefIndex.slice(0, 2)) {
    const button = el("button", `${isAIBrief(brief) ? briefProviderName(brief) + " AI analysis" : "Evidence report"} · ${reviewLabels[brief.status] || brief.status}`, "recent-report");
    button.onclick = () => showBrief(brief.id).catch(error => message(error.message, true));
    $("overviewBriefs").append(button);
  }
  if (!state.briefIndex.length) $("overviewBriefs").append(el("p", "Create your first report from a candidate in Evidence.", "small muted"));
}
function renderRunList() {
  const query = $("runSearch").value.trim().toLocaleLowerCase();
  const matching = state.runIndex.filter(run => run.name.toLocaleLowerCase().includes(query));
  const focused = document.activeElement?.dataset.runId;
  $("runList").replaceChildren();
  $("demoRunList").replaceChildren();
  for (const run of matching) {
    const button = el("button", undefined, `run-button${run.id === state.run?.id ? " selected" : ""}`);
    button.dataset.runId = run.id;
    button.setAttribute("aria-pressed", String(run.id === state.run?.id));
    button.append(el("span", run.name, "run-name"));
    button.append(el("span", `${run.mode === "live" ? "Live" : run.mode === "demo" ? "Example" : "Imported"} · ${run.post_count} posts`, "run-meta"));
    button.onclick = () => openRun(run.id).catch(error => message(error.message, true));
    (run.mode === "demo" ? $("demoRunList") : $("runList")).append(button);
  }
  if (!matching.some(run => run.mode !== "demo")) $("runList").append(el("p", query ? "No matching investigations." : "No live or imported investigations yet.", "small muted"));
  const demos = matching.filter(run => run.mode === "demo");
  $("demoRunGroup").hidden = !demos.length;
  if ($("demoRunCount")) $("demoRunCount").textContent = demos.length;
  if (query && demos.length) $("demoRunGroup").open = true;
  if (focused) document.querySelector(`[data-run-id="${focused}"]`)?.focus({preventScroll: true});
}
async function runs() {
  const list = await api(`/api/runs?archived=${$("showArchived").checked}`);
  state.runIndex = list;
  renderRunList();
  return list;
}
async function openRun(id, userInitiated = true, {view = "overview", historyMode = userInitiated ? "push" : "replace", cutoff = null} = {}) {
  if (userInitiated) state.userAction = true;
  const navigation = ++state.navigation;
  const requestedEpoch = state.viewEpoch;
  state.refreshToken++;
  state.briefToken++;
  state.postsToken++;
  state.total = 0;
  $("prevBtn").disabled = true;
  $("nextBtn").disabled = true;
  $("briefDetail").hidden = true;
  $("briefDetail").replaceChildren();
  $("briefDetail").removeAttribute("aria-busy");
  $("briefEmpty").hidden = false;
  state.activeBriefId = null;
  state.briefIndex = [];
  state.currentJobs = [];
  state.jobsRenderSignature = null;
  $("jobsSection").open = false;
  $("jobsSection").hidden = true;
  stop();
  state.offset = 0;
  state.inspectionCutoff = null;
  state.search = "";
  $("postSearch").value = "";
  const run = await api(`/api/runs/${id}`);
  if (navigation !== state.navigation) return;
  if (state.viewEpoch !== requestedEpoch) view = state.view;
  state.run = run;
  state.offset = 0;
  $("cutoff").value = "";
  message("");
  activateView(view, {historyMode: "none", focus: userInitiated});
  if (compactNavigation.matches) $("investigationsDisclosure").open = false;
  $("runTitle").textContent = state.run.name;
  $("editRunName").value = state.run.name;
  $("archiveBtn").textContent = state.run.archived ? "Restore investigation" : "Archive investigation";
  $("runModeBadge").textContent =
    state.run.mode === "demo"
      ? "SYNTHETIC EXAMPLE"
      : state.run.mode === "live" ? "LIVE MASTODON" : "IMPORTED POSTS";
  if (run.archived) $("runModeBadge").textContent += " · ARCHIVED";
  $("runModeBadge").className =
    `badge ${state.run.mode === "demo" ? "demo" : ""}`;
  $("exportLink").href = `/api/runs/${id}/export`;
  $("liveControls").hidden = state.run.mode !== "live";
  $("importControls").hidden = state.run.mode === "live";
  await refresh(cutoff, false);
  if (navigation !== state.navigation) return;
  if (cutoff) {
    const instant = new Date(cutoff);
    $("cutoff").value = new Date(instant.getTime() - instant.getTimezoneOffset() * 60000).toISOString().slice(0, 19);
  }
  updateRoute(historyMode);
  await runs();
  await loadJobs();
}
async function refresh(cutoff = state.inspectionCutoff, syncRoute = false) {
  if (!state.run) return;
  const id = state.run.id;
  const token = ++state.refreshToken;
  const suffix = cutoff ? `?cutoff=${encodeURIComponent(cutoff)}` : "";
  const snap = await api(`/api/runs/${id}/snapshot${suffix}`);
  if (state.run?.id !== id || state.refreshToken !== token) return;
  state.snapshot = snap;
  state.run = snap.run;
  state.inspectionCutoff = cutoff || null;
  $("cutoff").value = cutoff
    ? new Date(new Date(cutoff).getTime() - new Date(cutoff).getTimezoneOffset() * 60000).toISOString().slice(0, 19)
    : "";
  if (cutoff) state.offset = 0;
  renderSnapshot();
  await Promise.all([posts(), reviews(), briefs()]);
  if (syncRoute && state.run?.id === id && state.refreshToken === token) updateRoute();
}
function networkView(candidate) {
  const limit = 24;
  const accounts = candidate.accounts.slice(0, limit);
  const positions = new Map(accounts.map((account, i) => {
    const angle = 2 * Math.PI * i / accounts.length - Math.PI / 2;
    return [account, {x: 200 + 140 * Math.cos(angle), y: 180 + 140 * Math.sin(angle), number: i + 1}];
  }));
  const pairs = new Map();
  for (const edge of candidate.evidence) {
    if (!positions.has(edge.source_account) || !positions.has(edge.target_account)) continue;
    const key = JSON.stringify([edge.source_account, edge.target_account].sort());
    const pair = pairs.get(key) || {source: edge.source_account, target: edge.target_account, count: 0};
    pair.count++;
    pairs.set(key, pair);
  }
  const section = el("div", undefined, "network-panel");
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("viewBox", "0 0 400 360");
  svg.setAttribute("role", "img");
  svg.setAttribute("aria-label", `Relationship map: ${accounts.length} accounts and ${pairs.size} account pairs from retained evidence. See the list below for account names.`);
  const make = (name, attributes) => {
    const item = document.createElementNS("http://www.w3.org/2000/svg", name);
    for (const [key, value] of Object.entries(attributes)) item.setAttribute(key, value);
    return item;
  };
  for (const pair of pairs.values()) {
    const a = positions.get(pair.source), b = positions.get(pair.target);
    const line = make("line", {x1:a.x, y1:a.y, x2:b.x, y2:b.y, class:"network-edge"});
    const title = make("title", {});
    title.textContent = `${pair.count} retained post relationship${pair.count === 1 ? "" : "s"}: ${pair.source} and ${pair.target}`;
    line.append(title);
    svg.append(line);
  }
  for (const [account, point] of positions) {
    const group = make("g", {}), title = make("title", {});
    title.textContent = account;
    const circle = make("circle", {cx:point.x, cy:point.y, r:15, class:"network-node"});
    const label = make("text", {x:point.x, y:point.y, class:"network-node-label", "text-anchor":"middle", dy:".35em"});
    label.textContent = point.number;
    group.append(title, circle, label);
    svg.append(group);
  }
  const legend = el("div", undefined, "network-legend");
  legend.append(el("h4", "Account key"));
  const list = el("ol");
  for (const account of accounts) list.append(el("li", account));
  legend.append(list);
  section.append(svg, legend);
  const wrapper = el("div");
  wrapper.append(section);
  const connections = el("details");
  connections.append(el("summary", "Read account connections"));
  const connectionList = el("ul", undefined, "evidence");
  for (const pair of pairs.values()) connectionList.append(el("li", `${pair.source} and ${pair.target}: ${pair.count} retained post relationship${pair.count === 1 ? "" : "s"}.`));
  connections.append(connectionList);
  wrapper.append(connections);
  const bounded = candidate.evidence_count > candidate.evidence.length || candidate.accounts.length > limit;
  wrapper.append(el("p", `Each line represents at least one retained post relationship. ${pairs.size} account pairs shown.${bounded ? ` View is limited to the first ${limit} accounts and ${candidate.evidence.length} retained relationships; it may be incomplete.` : ""} Account placement is illustrative.`, "small muted"));
  return wrapper;
}
function renderSnapshot() {
  const snap = state.snapshot,
    run = state.run,
    source = run.source_state;
  $("monitorBtn").disabled = run.archived || run.monitor.enabled;
  $("stopBtn").disabled = !run.monitor.enabled;
  $("pollBtn").disabled = run.archived || state.busy;
  const interval = String(run.monitor.interval_seconds);
  if (![...$("monitorInterval").options].some((option) => option.value === interval)) {
    const option = el("option", `${interval} seconds`);
    option.value = interval;
    $("monitorInterval").append(option);
  }
  $("monitorInterval").value = interval;
  $("monitorStatus").hidden = run.mode !== "live";
  $("monitorStatus").textContent = run.monitor.enabled
    ? `Monitoring is active on the server every ${run.monitor.interval_seconds} seconds. It continues when this tab closes, while the server is running.${state.inspectionCutoff ? " This view remains at the selected inspection time." : ""}`
    : run.archived ? "Archived. Restore this investigation to resume monitoring." : "Monitoring is paused. Fetch once or start automatic monitoring.";
  $("postCount").textContent = run.post_count;
  $("accountCount").textContent = snap.visible_accounts ?? "—";
  $("candidateCount").textContent = snap.campaigns.length;
  const age = source.last_success_at
    ? (Date.now() - new Date(source.last_success_at).getTime()) / 1000
    : null;
  $("sourceBadge").textContent =
    run.mode === "live"
      ? age > 90 && source.status.startsWith("connected")
        ? "STALE CONTACT"
        : source.status.replaceAll("_", " ").toUpperCase()
      : "STORED OBSERVATIONS";
  $("sourceDetail").textContent =
    run.mode === "live"
      ? `${source.coverage} Last successful contact: ${date(source.last_success_at)}. Latest matching post: ${date(source.last_matching_post_at)}.${source.error ? ` ${source.error}` : ""}${source.backlog_pending ? " Catching up on a paginated backlog." : ""}`
      : "Replay uses observation time where available. Otherwise creation time is an explicit availability assumption. Account snapshots are not reconstructed historically.";
  $("windowDetail").textContent =
    `${snap.visible_posts} observations in the ${snap.window_seconds / 60}-minute window ending ${date(snap.cutoff)}.${snap.truncated ? " Analysis limited to the latest 400 observations; coverage is incomplete." : ""}`;
  renderOverview();
  $("campaigns").replaceChildren();
  if (!snap.campaigns.length)
    $("campaigns").append(
      el(
        "p",
        "No multi-account candidate in this window. This does not establish that activity is safe or uncoordinated.",
        "empty",
      ),
    );
  for (const c of snap.campaigns) {
    const box = el("article", undefined, "candidate");
    box.append(
      el("h3", `${c.account_count} accounts · ${c.post_count} observations`),
    );
    box.append(
      el(
        "p",
        `Coordination evidence index: ${(c.coordination_score * 100).toFixed(1)} / 100 · ${c.evidence_count} observed relationships`,
      ),
    );
    box.append(el("p", c.interpretation, "muted"));
    box.append(
      el(
        "p",
        `Composite: ${c.assessment.status.replaceAll("_", " ")} · Missing: ${c.assessment.missing.join(", ") || "none"}`,
        "small",
      ),
    );
    box.append(networkView(c));
    const details = el("details");
    details.append(el("summary", "Inspect account and timing evidence"));
    const ul = el("ul", undefined, "evidence");
    for (const e of c.evidence.slice(0, 20)) {
      ul.append(
        el(
          "li",
          `${e.kind.replaceAll("_", " ")} · ${e.delta_seconds}s apart · ${e.source_account} ↔ ${e.target_account}${e.shared_urls.length ? ` · ${e.shared_urls.join(", ")}` : ` · text similarity ${(e.text_similarity * 100).toFixed(0)}%`}`,
        ),
      );
    }
    details.append(ul);
    if (c.evidence_count > Math.min(c.evidence.length, 20)) details.append(el("p", `Showing ${Math.min(c.evidence.length, 20)} of ${c.evidence_count} relationships. The brief retains up to ${c.evidence.length}.`, "small muted"));
    box.append(details);
    const investigate = el("button", "Create evidence report", "primary");
    const runId = run.id, cutoff = snap.cutoff;
    investigate.onclick = async () => {
      const viewEpoch = state.viewEpoch;
      investigate.disabled = true;
      try {
        const result = await api(
          `/api/runs/${runId}/campaigns/${c.id}/briefs`,
          jsonPost({ cutoff }),
        );
        if (state.run?.id !== runId) return;
        message("Immutable evidence brief saved. Analyst review is pending.");
        await briefs();
        if (state.run?.id === runId && state.viewEpoch === viewEpoch) await showBrief(result.brief.id);
      } catch (error) {
        message(error.message, true);
      } finally {
        investigate.disabled = false;
      }
    };
    box.append(investigate);
    $("campaigns").append(box);
  }
}

async function briefs() {
  const runId = state.run.id, token = state.refreshToken;
  const items = await api(`/api/runs/${runId}/briefs`);
  if (state.run?.id !== runId || state.refreshToken !== token) return;
  state.briefIndex = items;
  if ($("reportsCount")) $("reportsCount").textContent = `${items.length} saved`;
  renderOverview();
  const focused = document.activeElement?.dataset.briefId;
  $("briefs").replaceChildren();
  if (!items.length) $("briefs").append(el("p", "No reports yet. Inspect a candidate in Evidence to create one.", "empty"));
  for (const item of items) {
    const kind = isAIBrief(item) ? `${briefProviderName(item)} AI · ${item.language === "ar" ? "العربية" : "English"}` : "Evidence report";
    const button = el("button", kind, `brief-button${item.id === state.activeBriefId ? " selected" : ""}`);
    button.dataset.briefId = item.id;
    button.setAttribute("aria-pressed", String(item.id === state.activeBriefId));
    const saved = el("span", `${reviewLabels[item.status] || item.status} · ${date(item.generated_at)}`, "small muted");
    saved.style.display = "block";
    button.append(saved);
    button.onclick = () => showBrief(item.id).catch(error => message(error.message, true));
    $("briefs").append(button);
  }
  if (focused) document.querySelector(`[data-brief-id="${focused}"]`)?.focus({preventScroll: true});
}

async function showBrief(id, {historyMode = "push", focus = true} = {}) {
  if (!state.run) return;
  activateView("reports", {historyMode: "none", focus});
  const runId = state.run.id, token = ++state.briefToken, viewEpoch = state.viewEpoch;
  const box = $("briefDetail");
  box.setAttribute("aria-busy", "true");
  let result;
  try { result = await api(`/api/briefs/${id}`); }
  catch (error) {
    if (state.briefToken === token) box.removeAttribute("aria-busy");
    throw error;
  }
  if (state.run?.id !== runId || state.briefToken !== token || state.viewEpoch !== viewEpoch) {
    if (state.briefToken === token) box.removeAttribute("aria-busy");
    return;
  }
  const brief = result.brief;
  if (brief.run_id !== runId) { box.removeAttribute("aria-busy"); return; }
  box.replaceChildren();
  box.removeAttribute("aria-busy");
  box.hidden = false;
  $("briefEmpty").hidden = true;
  state.activeBriefId = id;
  updateRoute(historyMode);
  for (const button of $("briefs").querySelectorAll("[data-brief-id]")) {
    button.classList.toggle("selected", button.dataset.briefId === id);
    button.setAttribute("aria-pressed", String(button.dataset.briefId === id));
  }
  const isAI = isAIBrief(brief);
  box.dir = "auto";
  box.append(el("h3", isAI ? `${briefProviderName(brief)} analysis` : "Evidence report"));
  box.append(el("p", `${brief.synthetic ? "SYNTHETIC EXAMPLE · " : ""}${isAI ? "AI-assisted analysis" : "Captured evidence"} · ${reviewLabels[result.review_status] || result.review_status}`, "small muted"));

  const actions = el("div", undefined, "report-actions");
  actions.setAttribute("aria-label", "Report actions");
  if (!isAI) {
    const analyze = el("button", state.aiSettings?.configured ? "Analyze evidence with AI" : "Set up AI analysis", "primary");
    analyze.onclick = async () => {
      if (!state.aiSettings?.configured) { await navigateView("settings"); return; }
      analyze.disabled = true;
      try {
        await api(`/api/briefs/${id}/analyze`, {method: "POST"});
        if (state.run?.id !== runId) return;
        message("AI analysis started. Your original evidence report stays unchanged.");
        await loadJobs();
        if (state.run?.id !== runId) return;
        $("jobsSection").open = true;
        if (state.view !== "settings") $("jobsSection").scrollIntoView({behavior: "instant", block: "start"});
      } catch (error) { message(error.message, true); }
      finally { analyze.disabled = false; }
    };
    actions.append(analyze);
  }
  const reviewJump = el("button", "Review this report", isAI ? "primary" : "");
  reviewJump.type = "button";
  reviewJump.onclick = () => {
    const target = $(`review-${id}`);
    target.scrollIntoView({block: "center", behavior: "instant"});
    target.querySelector("textarea").focus({preventScroll: true});
  };
  const print = el("a", "Open printable report", "button");
  print.href = `/api/briefs/${id}/report`;
  print.target = "_blank";
  print.rel = "noopener";
  const download = el("a", "Download report JSON", "button");
  download.href = `/api/briefs/${id}/export`;
  actions.append(reviewJump, print, download);
  box.append(actions);
  box.append(el("p", `Evidence as of ${date(brief.cutoff)} · Saved ${date(brief.generated_at)}`, "small muted"));
  const conclusion = el("p", brief.conclusion, "report-conclusion");
  conclusion.dir = "auto";
  box.append(conclusion);

  const citations = el("details", undefined, "report-citations");
  citations.append(el("summary", `Inspect ${brief.evidence.length} cited posts and ${brief.relationships.length} retained relationships`));
  const jump = ref => {
    const link = el("a", `[${ref}]`, "citation-link");
    link.href = `#brief-${id}-${ref}`;
    link.onclick = () => { citations.open = true; };
    return link;
  };
  box.append(el("h4", "Findings"));
  for (const finding of brief.findings) {
    const paragraph = el("p", finding.text);
    paragraph.dir = "auto";
    const refs = el("span", undefined, "citation-list");
    for (const ref of finding.citations) refs.append(jump(ref));
    paragraph.append(refs);
    box.append(paragraph);
    if (finding.uncertainty) {
      const uncertainty = el("p", finding.uncertainty, "small muted");
      uncertainty.dir = "auto";
      box.append(uncertainty);
    }
  }
  if (isAI) {
    const ai = brief.ai_analysis;
    const uncertainty = el("p", ai.uncertainty, "notice");
    uncertainty.dir = "auto";
    box.append(uncertainty);
    box.append(el("h4", "Recommended checks"));
    for (const check of ai.recommended_checks) {
      const paragraph = el("p", check.action);
      paragraph.dir = "auto";
      for (const ref of check.citations) paragraph.append(jump(ref));
      box.append(paragraph);
    }
    const baseline = el("details");
    baseline.append(el("summary", "Compare with the frozen evidence report"));
    for (const finding of brief.deterministic_findings || []) {
      const paragraph = el("p", finding.text);
      for (const ref of finding.citations) paragraph.append(jump(ref));
      baseline.append(paragraph);
    }
    box.append(baseline);
  }
  box.append(el("h4", "Alternative explanations"));
  const alternatives = el("ul");
  for (const alternative of brief.alternatives) {
    const item = el("li", `${alternative.explanation} ${alternative.check}`);
    item.dir = "auto";
    for (const ref of alternative.citations || []) item.append(jump(ref));
    alternatives.append(item);
  }
  box.append(alternatives);

  const reviewTitle = el("h4", "Your review");
  const form = el("form", undefined, "review-form report-review");
  form.id = `review-${id}`;
  const select = el("select"), note = el("textarea"), save = el("button", "Save review");
  select.setAttribute("aria-label", "Brief review status");
  note.setAttribute("aria-label", "Brief review rationale");
  note.placeholder = "What does the cited evidence support? Record your reasoning.";
  note.maxLength = 4000;
  save.type = "submit";
  for (const value of ["new", "under_review", "resolved", "dismissed"]) {
    const option = el("option", reviewLabels[value]);
    option.value = value;
    option.selected = value === result.review_status;
    select.append(option);
  }
  const draftKey = `${runId}:${id}`, draft = state.briefDrafts.get(draftKey);
  if (draft) { select.value = draft.status; note.value = draft.note; }
  const keepDraft = () => state.briefDrafts.set(draftKey, {status: select.value, note: note.value});
  select.onchange = keepDraft;
  note.oninput = keepDraft;
  form.append(select, note, save);
  form.onsubmit = async event => {
    event.preventDefault();
    save.disabled = true;
    const savedDraft = {status: select.value, note: note.value};
    try {
      await api(`/api/briefs/${id}/review`, jsonPost(savedDraft));
      const current = state.briefDrafts.get(draftKey);
      if (current?.status === savedDraft.status && current?.note === savedDraft.note) state.briefDrafts.delete(draftKey);
      if (state.run?.id !== runId) return;
      message("Review saved separately from the frozen evidence.");
      await briefs();
      if (state.briefToken === token && state.view === "reports") await showBrief(id, {historyMode: "replace", focus: false});
    } catch (error) { if (state.run?.id === runId) message(error.message, true); }
    finally { save.disabled = false; }
  };
  box.append(reviewTitle, el("p", "Your review does not change the captured evidence or establish ground truth.", "small muted"), form);
  for (const review of result.reviews) box.append(el("p", `${date(review.at)} · ${reviewLabels[review.status] || review.status}: ${review.note}`, "small"));

  for (const post of brief.evidence) {
    const entry = el("article", undefined, "evidence-entry");
    entry.id = `brief-${id}-${post.id}`;
    entry.append(el("strong", `${post.id} · ${post.account_id}`));
    entry.append(el("p", `${post.post_id} · Published ${date(post.created_at)} · ${post.observed_at ? "Observed " + date(post.observed_at) : "Publication-time availability assumed"}`, "small"));
    entry.append(el("blockquote", post.text_excerpt + (post.excerpt_truncated ? "… [excerpt]" : "")));
    entry.append(el("p", `SHA-256: ${post.input_hash}`, "small muted"));
    const href = safeLink(post.source_url);
    if (href) {
      const link = el("a", "Open captured source", "source-link");
      link.href = href;
      link.target = "_blank";
      link.rel = "noopener noreferrer";
      entry.append(link);
    }
    citations.append(entry);
  }
  for (const relationship of brief.relationships) {
    const entry = el("p", `${relationship.id} · ${relationship.kind.replaceAll("_", " ")} · ${relationship.delta_seconds}s apart · character similarity ${relationship.text_similarity.toFixed(3)}${relationship.shared_urls.length ? " · " + relationship.shared_urls.join(", ") : ""}`, "small evidence-entry");
    entry.id = `brief-${id}-${relationship.id}`;
    for (const ref of relationship.citations) entry.append(jump(ref));
    citations.append(entry);
  }
  const technical = el("details", undefined, "report-technical");
  technical.append(el("summary", "Technical details and provenance"));
  technical.append(el("p", `${brief.title} · ${brief.workflow_version}`, "small"));
  if (isAI) {
    const ai = brief.ai_analysis;
    technical.append(el("p", `${ai.model} · ${ai.language === "ar" ? "العربية" : "English"} · ${ai.context.included_posts}/${ai.context.total_brief_posts} posts and ${ai.context.included_relationships}/${ai.context.total_brief_relationships} relationships supplied. Citations validated; claim support requires human review.`, "small"));
  }
  technical.append(el("h4", "Signal availability"));
  for (const [name, coverage] of Object.entries(brief.signal_coverage)) {
    technical.append(el("p", `${name}: ${coverage.campaign_score === null ? "unavailable" : coverage.campaign_score.toFixed(3) + " (unvalidated model score)"} · ${coverage.available_posts}/${coverage.total_posts} posts scored${coverage.reasons.length ? " · " + coverage.reasons.join("; ") : ""}`, "small"));
  }
  for (const step of brief.trace) technical.append(el("p", `${step.step.replaceAll("_", " ")}: ${step.result.replaceAll("_", " ")}`, "small"));
  technical.append(el("p", `Snapshot SHA-256: ${brief.provenance.snapshot_hash}`, "small"));
  technical.append(el("p", `Cutoff audit: ${brief.provenance.cutoff_audit.replaceAll("_", " ")}. Relationships truncated: ${brief.provenance.relationship_evidence_truncated}. Snapshot truncated: ${brief.provenance.snapshot_truncated}.`, "small"));
  for (const limit of brief.limits) technical.append(el("p", limit, "small muted"));
  box.append(citations, technical);
}
async function posts() {
  const id = state.run.id,
    token = state.refreshToken,
    postsToken = ++state.postsToken,
    offset = state.offset;
  $("posts").replaceChildren();
  $("posts").setAttribute("aria-busy", "true");
  $("pageDetail").textContent = "Loading observations…";
  $("prevBtn").disabled = true;
  $("nextBtn").disabled = true;
  let data;
  try {
    data = await api(
      `/api/runs/${id}/observations?offset=${offset}&limit=50&cutoff=${encodeURIComponent(state.snapshot.cutoff)}&search=${encodeURIComponent(state.search)}`,
      // Search and cutoff are both enforced by the server.
    );
  } catch (error) {
    if (state.run?.id === id && state.refreshToken === token && state.postsToken === postsToken) {
      $("pageDetail").textContent = "Observations could not be loaded. Refresh the window to retry.";
      $("posts").setAttribute("aria-busy", "false");
    }
    throw error;
  }
  if (state.run?.id !== id || state.refreshToken !== token || state.postsToken !== postsToken) return;
  state.total = data.total;
  $("posts").setAttribute("aria-busy", "false");
  $("posts").replaceChildren();
  for (const item of data.items) {
    const p = item.post;
    const row = el("tr");
    row.append(el("td", date(p.created_at)));
    row.append(el("td", p.account_id));
    const cell = el("td");
    cell.append(el("p", p.text));
    const href = safeLink(p.url);
    if (href) {
      const a = el("a", "Open public source ↗");
      a.href = href;
      a.target = "_blank";
      a.rel = "noopener noreferrer";
      cell.append(a);
    }
    row.append(cell);
    row.append(
      el(
        "td",
        ["fake", "emotion"]
          .map(
            (k) =>
              `${k}: ${item.signals[k].status}${item.signals[k].score !== null ? ` ${(item.signals[k].score * 100).toFixed(1)}%` : ""}`,
          )
          .join(" · "),
      ),
    );
    $("posts").append(row);
  }
  if (!data.items.length) {
    const row = el("tr"), cell = el("td", state.search ? "No posts match this search at the selected cutoff." : "No observations at this cutoff.", "empty");
    cell.colSpan = 4;
    row.append(cell);
    $("posts").append(row);
  }
  $("pageDetail").textContent = data.total
    ? `${state.offset + 1}–${Math.min(state.offset + 50, data.total)} of ${data.total} · oldest first`
    : state.search ? "No matches" : "No posts stored";
  $("prevBtn").disabled = state.offset === 0;
  $("nextBtn").disabled = state.offset + 50 >= data.total;
}
async function reviews(force = false) {
  const id = state.run.id,
    token = state.refreshToken;
  const items = await api(`/api/runs/${id}/alerts`);
  if (state.run?.id !== id || state.refreshToken !== token) return;
  if (!force && $("alerts").contains(document.activeElement) && document.activeElement.closest(".review-form")) return;
  $("alerts").replaceChildren();
  if (!items.length)
    $("alerts").append(el("p", "No saved review candidates.", "empty"));
  for (const item of items) {
    const card = el("article", undefined, "candidate");
    card.append(
      el(
        "h3",
        `${item.body.account_count} accounts · ${reviewLabels[item.status] || item.status}`,
      ),
    );
    card.append(
      el(
        "p",
        `Assessed through ${date(item.body.cutoff)} · ${item.reviews.length} saved review actions`,
        "small muted",
      ),
    );
    const form = el("form", undefined, "review-form"),
      select = el("select"),
      note = el("textarea"),
      save = el("button", "Save review");
    select.setAttribute("aria-label", "Review status");
    note.setAttribute("aria-label", "Review rationale");
    note.placeholder = "Evidence and review rationale";
    note.maxLength = 4000;
    for (const value of ["new", "under_review", "resolved", "dismissed"]) {
      const option = el("option", reviewLabels[value]);
      option.value = value;
      option.selected = value === item.status;
      select.append(option);
    }
    save.type = "submit";
    const draft = state.reviewDrafts.get(item.id);
    if (draft) {
      select.value = draft.status;
      note.value = draft.note;
    }
    const keepDraft = () => state.reviewDrafts.set(item.id, {status: select.value, note: note.value});
    select.onchange = keepDraft;
    note.oninput = keepDraft;
    form.append(select, note, save);
    form.onsubmit = async (e) => {
      e.preventDefault();
      save.disabled = true;
      const savedDraft = {status: select.value, note: note.value};
      try {
        await api(
          `/api/alerts/${encodeURIComponent(item.id)}/review`,
          jsonPost(savedDraft),
        );
        const currentDraft = state.reviewDrafts.get(item.id);
        if (currentDraft?.status === savedDraft.status && currentDraft?.note === savedDraft.note) state.reviewDrafts.delete(item.id);
        if (state.run?.id !== id) return;
        message("Review saved.");
        await reviews(true);
      } catch (error) {
        if (state.run?.id === id) message(error.message, true);
      } finally {
        save.disabled = false;
      }
    };
    card.append(form);
    for (const r of item.reviews.slice(-3))
      card.append(
        el("p", `${date(r.at)} · ${reviewLabels[r.status] || r.status}: ${r.note}`, "small muted"),
      );
    $("alerts").append(card);
  }
}
async function poll() {
  if (state.busy || !state.run) return;
  state.busy = true;
  const runId = state.run.id, token = state.refreshToken;
  $("pollBtn").disabled = true;
  try {
    const result = await api(`/api/runs/${runId}/poll`, {
      method: "POST",
    });
    if (state.run?.id !== runId || state.refreshToken !== token) return;
    message(
      `${result.inserted} new public observations stored. No model scores are invented.`,
    );
    await refresh();
    await runs();
  } catch (error) {
    if (state.run?.id !== runId || state.refreshToken !== token) return;
    message(error.message, true);
    await refresh();
  } finally {
    state.busy = false;
    $("pollBtn").disabled = Boolean(state.run?.archived);
  }
}
$("runMode").onchange = () => {
  $("tagField").hidden = $("runMode").value !== "live";
  $("hashtag").required = $("runMode").value === "live";
  $("createSourceHint").textContent = $("runMode").value === "live"
    ? "Follow one public hashtag from mastodon.social. You choose when to fetch or start monitoring."
    : "Import your own JSONL, JSON, or CSV file after creating the investigation.";
};
function creationError(value = "") {
  let status = $("creationError");
  if (!status) {
    status = el("p", undefined, "error");
    status.id = "creationError";
    status.setAttribute("role", "alert");
    $("createForm").prepend(status);
  }
  status.textContent = value;
  status.hidden = !value;
}
function setWizardStep(step) {
  state.wizardStep = step;
  $("createStep1").hidden = step !== 1;
  $("createStep2").hidden = step !== 2;
  $("createStepLabel").textContent = `Step ${step} of 2 · ${step === 1 ? "Choose a source" : "Name your investigation"}`;
  $("createDialogTitle").textContent = step === 1 ? "Start with a data source" : "Give your investigation a name";
  $("runMode").onchange();
  (step === 1 ? $("runMode") : $("runName")).focus();
}
function openNewInvestigation(source, opener = document.activeElement) {
  state.userAction = true;
  state.dialogOpener = opener;
  if (["live", "replay"].includes(source)) $("runMode").value = source;
  creationError();
  $("newInvestigationDialog").showModal();
  setWizardStep(1);
}
$("newInvestigationBtn").onclick = () => openNewInvestigation(undefined, $("newInvestigationBtn"));
$("closeInvestigationDialog").onclick = () => $("newInvestigationDialog").close();
$("newInvestigationDialog").addEventListener("close", () => {
  if (state.dialogOpener?.isConnected) state.dialogOpener.focus({preventScroll: true});
});
$("newInvestigationDialog").addEventListener("click", event => {
  const rect = event.currentTarget.getBoundingClientRect();
  if (event.target === event.currentTarget && (event.clientX < rect.left || event.clientX > rect.right || event.clientY < rect.top || event.clientY > rect.bottom)) event.currentTarget.close();
});
$("createNextBtn").onclick = () => setWizardStep(2);
$("createBackBtn").onclick = () => setWizardStep(1);
$("createForm").noValidate = true;
$("runName").oninput = () => $("runName").setCustomValidity("");
for (const button of document.querySelectorAll("[data-action]")) {
  button.onclick = () => button.dataset.action === "guided-example"
    ? $("sampleBtn").click()
    : openNewInvestigation(button.dataset.source, button);
}
for (const button of document.querySelectorAll("[data-view], [data-go-view]")) {
  button.onclick = event => {
    event.preventDefault();
    navigateView(button.dataset.view || button.dataset.goView).catch(error => message(error.message, true));
  };
}
$("runSearch").oninput = renderRunList;
$("createForm").onsubmit = async (e) => {
  e.preventDefault();
  if (state.wizardStep === 1) { setWizardStep(2); return; }
  $("runName").setCustomValidity($("runName").value.trim() ? "" : "Enter an investigation name.");
  for (const input of $("createStep2").querySelectorAll("input")) {
    if (input.required && !input.reportValidity()) return;
  }
  creationError();
  state.userAction = true;
  const submit = $("createForm").querySelector('[type="submit"]');
  submit.disabled = true;
  try {
    const run = await api(
      "/api/runs",
      jsonPost({
        name: $("runName").value.trim(),
        mode: $("runMode").value,
        hashtag: $("hashtag").value.trim().replace(/^#/, ""),
      }),
    );
    $("newInvestigationDialog").close();
    $("runName").value = "";
    $("showArchived").checked = false;
    await openRun(run.id, true, {view: "data"});
    message(run.mode === "live" ? "Investigation created. Fetch your first posts or start monitoring below." : "Investigation created. Import your posts below.");
  } catch (error) {
    creationError(error.message);
  } finally { submit.disabled = false; }
};
$("sampleBtn").onclick = async () => {
  state.userAction = true;
  $("sampleBtn").disabled = true;
  try {
    $("showArchived").checked = false;
    const list = await runs();
    const existing = list.find(run => run.mode === "demo");
    const run = existing || (await api("/api/demo", {method: "POST"})).run;
    await openRun(run.id);
    message(
      "Guided example opened. These synthetic posts illustrate a legitimate preparedness exercise.",
    );
  } catch (error) {
    message(error.message, true);
  } finally { $("sampleBtn").disabled = false; }
};
$("rawFile").onchange = async (e) => {
  const file = e.target.files[0];
  if (!file || !state.run) return;
  const runId = state.run.id, token = state.refreshToken;
  e.target.disabled = true;
  message(`Importing ${file.name}…`);
  try {
    if (file.size > 2000000) throw new Error("File limit is two megabytes");
    await api(`/api/runs/${runId}/import?background=true`, {
      method: "POST",
      headers: { "Content-Type": "text/plain;charset=utf-8" },
      body: await file.text(),
    });
    if (state.run?.id !== runId || state.refreshToken !== token) return;
    message("Import queued. Track progress in Background activity; you can continue inspecting saved evidence.");
    await loadJobs();
    if (state.run?.id === runId) $("jobsSection").open = true;
  } catch (error) {
    if (state.run?.id === runId && state.refreshToken === token) message(error.message, true);
  }
  finally { e.target.value = ""; e.target.disabled = false; }
};
$("pollBtn").onclick = poll;
async function setMonitoring(enabled) {
  const id = state.run.id;
  $("monitorBtn").disabled = true;
  $("stopBtn").disabled = true;
  try {
    await api(`/api/runs/${id}/monitor`, jsonPost({enabled, interval_seconds: Number($("monitorInterval").value)}));
    if (state.run?.id !== id) return;
    message(enabled ? "Server monitoring started. You can close this tab and reopen it later." : "Monitoring paused. Stored evidence is preserved.");
    await refresh();
    await loadJobs();
  } catch (error) { message(error.message, true); if (state.run?.id === id) renderSnapshot(); }
}
$("monitorBtn").onclick = () => setMonitoring(true);
$("stopBtn").onclick = () => setMonitoring(false);
$("cutoffBtn").onclick = async () => {
  try {
    if (!$("cutoff").value) throw new Error("Choose an inspection time first");
    await refresh(new Date($("cutoff").value).toISOString(), true);
  } catch (error) {
    message(error.message, true);
  }
};
$("latestBtn").onclick = () => {
  state.offset = 0;
  $("cutoff").value = "";
  refresh(null, true).catch((e) => message(e.message, true));
};
$("prevBtn").onclick = () => {
  state.offset = Math.max(0, state.offset - 50);
  posts().catch((e) => message(e.message, true));
};
$("nextBtn").onclick = () => {
  state.offset = Math.min(state.offset + 50, Math.max(0, Math.floor((state.total - 1) / 50) * 50));
  posts().catch((e) => message(e.message, true));
};
$("postSearchForm").onsubmit = (event) => {
  event.preventDefault();
  state.search = $("postSearch").value.trim();
  state.offset = 0;
  posts().catch((error) => message(error.message, true));
};
$("clearSearchBtn").onclick = () => {
  $("postSearch").value = "";
  state.search = "";
  state.offset = 0;
  posts().catch((error) => message(error.message, true));
};
$("showArchived").onchange = () => runs().catch((error) => message(error.message, true));
$("settingsLink").onclick = event => {
  event.preventDefault();
  navigateView("settings").catch(error => message(error.message, true));
};
async function saveRun(archived) {
  const id = state.run.id;
  const options = jsonPost({name: $("editRunName").value.trim(), archived});
  options.method = "PATCH";
  const updated = await api(`/api/runs/${id}`, options);
  if (state.run?.id !== id) return;
  state.run = updated;
  $("runTitle").textContent = updated.name;
  $("archiveBtn").textContent = archived ? "Restore investigation" : "Archive investigation";
  $("runModeBadge").textContent = `${updated.mode === "demo" ? "SYNTHETIC EXAMPLE" : updated.mode === "live" ? "LIVE MASTODON" : "IMPORTED POSTS"}${updated.archived ? " · ARCHIVED" : ""}`;
  renderSnapshot();
  await runs();
  message(archived ? "Investigation archived. All evidence and reviews are preserved." : "Investigation saved.");
}
$("runEditForm").onsubmit = (event) => {
  event.preventDefault();
  saveRun(state.run.archived).catch((error) => message(error.message, true));
};
$("archiveBtn").onclick = () => saveRun(!state.run.archived).catch((error) => message(error.message, true));
function renderProviderSettings() {
  const selected = $("aiProvider").value;
  const provider = aiProviders[selected];
  const environment = selected === "gemini" ? "GEMINI_API_KEY or GOOGLE_API_KEY" : provider.environment;
  $("apiKeyLabel").textContent = `${provider.name} API key`;
  $("apiKey").placeholder = `Session only, or set ${provider.environment} in .env`;
  const saved = state.aiSettings;
  const active = aiProviders[saved?.provider]?.name || "your selected provider";
  $("aiProviderHelp").textContent = `Coordination detection and cited evidence briefs work without a key. AI analysis sends a bounded evidence excerpt to ${active} when you request it.${saved && selected !== saved.provider ? ` Save settings to switch to ${provider.name}.` : ""}`;
  $("settingsStatus").textContent = !saved || selected !== saved.provider
    ? `${provider.name} selected. Save settings to use this provider. Its session key or ${environment} in .env is required for AI analysis.`
    : saved.configured
      ? `${provider.name} API key configured from ${saved.credential_source}. Model: ${saved.model}. A request runs only when you click “Analyze evidence with AI”.`
      : `No ${provider.name} API key configured. Enter a session key above or set ${environment} in .env and restart the server.`;
}
function renderSettings(settings) {
  state.aiSettings = {...settings.ai, provider: settings.ai.provider || "openai"};
  state.aiDefaultModels = {...state.aiDefaultModels, ...settings.ai.default_models};
  $("aiProvider").value = state.aiSettings.provider;
  $("aiModel").value = settings.ai.model;
  $("aiLanguage").value = settings.ai.language;
  $("textModelsEnabled").checked = settings.text_models.enabled;
  renderProviderSettings();
  $("modelStatus").replaceChildren();
  for (const [name, model] of Object.entries(settings.text_models.models)) {
    $("modelStatus").append(el("p", `${name}: ${model.status.replaceAll("_", " ")} · ${model.model_id}${model.failure ? " · " + model.failure : ""}`));
  }
}
async function loadSettings() { renderSettings(await api("/api/settings")); }
async function saveSettings(clear = false) {
  const controls = $("settingsForm").querySelectorAll("input, select, button");
  for (const control of controls) control.disabled = true;
  try {
    const value = {text_models_enabled: $("textModelsEnabled").checked, ai_provider: $("aiProvider").value, ai_model: $("aiModel").value.trim(), ai_language: $("aiLanguage").value, clear_api_key: clear};
    if ($("apiKey").value && !clear) value.api_key = $("apiKey").value;
    const result = await api("/api/settings", jsonPost(value));
    $("apiKey").value = "";
    renderSettings(result);
    message(`Settings saved for ${aiProviders[result.ai.provider || "openai"].name}. Keys entered here stay in server memory and are excluded from evidence exports.${clear ? " The selected provider’s session key was cleared; a configured environment key still applies." : ""}`);
  } catch (error) { message(error.message, true); }
  finally { for (const control of controls) control.disabled = false; }
}
$("aiProvider").onchange = () => {
  $("aiModel").value = state.aiDefaultModels[$("aiProvider").value];
  $("apiKey").value = "";
  renderProviderSettings();
};
$("settingsForm").onsubmit = (event) => { event.preventDefault(); saveSettings(); };
$("clearKeyBtn").onclick = () => saveSettings(true);
$("retryModelsBtn").onclick = async () => {
  try {
    await api("/api/models/retry", {method: "POST"});
    await loadSettings();
    message("Model failures reset. Use “Score stored posts” to retry inference.");
  } catch (error) { message(error.message, true); }
};
$("rescoreBtn").onclick = async () => {
  const id = state.run.id;
  try {
    await api(`/api/runs/${id}/rescore`, {method: "POST"});
    if (state.run?.id !== id) return;
    message("Text scoring queued. Track progress in Background activity.");
    await loadJobs();
  } catch (error) { message(error.message, true); }
};
async function loadJobs() {
  if (!state.run || state.jobsBusy) return;
  state.jobsBusy = true;
  const id = state.run.id;
  try {
    const jobs = await api(`/api/jobs?run_id=${encodeURIComponent(id)}`);
    if (state.run?.id !== id) return;
    state.currentJobs = jobs;
    const running = jobs.filter(job => ["queued", "running"].includes(job.status));
    if ($("jobsSummary")) $("jobsSummary").textContent = running.length ? `${running.length} in progress` : `${jobs.length} recent jobs`;
    if (running.some(job => !state.jobsSeen.has(job.id))) $("jobsSection").open = true;
    renderOverview();
    $("jobsSection").hidden = !jobs.length;
    const signature = JSON.stringify(jobs.slice(0, 8));
    if (signature === state.jobsRenderSignature) return;
    state.jobsRenderSignature = signature;
    const focused = document.activeElement?.dataset.jobId;
    $("jobs").replaceChildren();
    let changed = false;
    for (const job of jobs.slice(0, 8)) {
      const previous = state.jobsSeen.get(job.id);
      state.jobsSeen.set(job.id, job.status);
    if (job.status === "succeeded" && previous !== job.status) changed = true;
      const item = el("article", undefined, `job job-${job.status}`);
      const title = job.kind.startsWith("investigate:") ? "AI evidence investigation" : job.kind.startsWith("import:") ? "Observation import" : job.kind === "rescore" ? "Local text scoring" : "Public source capture";
      item.append(el("strong", `${title} · ${job.status}`));
      if (job.progress.total !== null) {
        const progress = el("progress");
        progress.max = Math.max(1, job.progress.total);
        progress.value = job.progress.completed;
        progress.setAttribute("aria-label", `${title}: ${job.progress.completed} of ${job.progress.total}`);
        item.append(progress);
        item.append(el("span", `${job.progress.completed}/${job.progress.total} · ${job.progress.message}`, "small"));
      } else item.append(el("p", job.error || `${job.progress.message} · ${date(job.created_at)}`, "small"));
      if (job.error && job.progress.total !== null) item.append(el("p", job.error, "small"));
      if (job.result?.scored !== undefined) item.append(el("p", `${job.result.scored} observations processed; ${job.result.available} have at least one available text signal.`, "small"));
      if (job.result?.inserted !== undefined) item.append(el("p", `${job.result.inserted} new observations stored.`, "small"));
      if (job.result?.brief_id) {
        const button = el("button", "Open AI report");
        button.dataset.jobId = job.id;
        button.onclick = () => showBrief(job.result.brief_id).catch((error) => message(error.message, true));
        item.append(button);
      }
      $("jobs").append(item);
    }
    if (focused) document.querySelector(`[data-job-id="${focused}"]`)?.focus({preventScroll: true});
    if (changed && state.run?.id === id) { await refresh(); await runs(); }
  } finally { state.jobsBusy = false; }
}
function routeCutoff(url) {
  const value = url.searchParams.get("cutoff");
  return value && Number.isFinite(new Date(value).getTime()) ? new Date(value).toISOString() : null;
}
async function restoreLocation() {
  const url = new URL(location.href), href = url.href;
  const view = url.searchParams.get("view") || (url.searchParams.has("brief") ? "reports" : "overview");
  const run = url.searchParams.get("run"), cutoff = routeCutoff(url);
  if (run && run !== state.run?.id) await openRun(run, false, {view, cutoff, historyMode: "none"});
  else {
    if (state.run && cutoff !== state.inspectionCutoff) await refresh(cutoff);
    if (location.href !== href) return;
    activateView(view, {historyMode: "none", focus: false});
  }
  if (location.href !== href) return;
  const brief = url.searchParams.get("brief");
  if (view === "reports" && brief && state.activeBriefId !== brief) await showBrief(brief, {historyMode: "none", focus: false});
}
window.addEventListener("popstate", () => restoreLocation().catch(error => message(error.message, true)));
const compactNavigation = window.matchMedia("(max-width: 700px)");
function adaptNavigation() {
  $("investigationsDisclosure").open = !compactNavigation.matches;
}
compactNavigation.addEventListener("change", adaptNavigation);
adaptNavigation();
activateView("overview", {historyMode: "none", focus: false});
(async () => {
  try {
    const requested = new URL(location.href);
    const health = await api("/api/health");
    $("health").textContent = "Connected";
    $("health").title = `Local server ${health.version}`;
    await loadSettings();
    const list = await runs();
    const requestedRun = requested.searchParams.get("run");
    const requestedView = requested.searchParams.get("view") || (requested.searchParams.has("brief") ? "reports" : "overview");
    if (!state.userAction && requestedRun) {
      try { await openRun(requestedRun, false, {view: requestedView, cutoff: routeCutoff(requested)}); }
      catch {
        if (!state.userAction) {
          if (list.length) await openRun(list[0].id, false, {view: requestedView});
          message("That investigation is unavailable in this local database. Select one from the sidebar.", true);
        }
      }
    } else if (list.length && !state.userAction) await openRun(list[0].id, false, {view: requestedView});
    else if (!state.userAction) activateView(requestedView, {historyMode: "replace", focus: false});
    if (!state.userAction && requestedView === "reports" && state.run) {
      const brief = requested.searchParams.get("brief") || state.briefIndex[0]?.id;
      if (brief) await showBrief(brief, {historyMode: "replace", focus: false});
    }
    setInterval(() => loadJobs().catch(() => {}), 2000);
  } catch (error) {
    $("health").textContent = "API unavailable";
    message(
      "Start the local Python server to use this workspace. " + error.message,
      true,
    );
  }
})();
