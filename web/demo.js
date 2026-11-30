"use strict";
// Historical scenario simulator. Real observations use the research API instead.
const WEIGHTS = { alpha: 0.3, beta: 0.3, gamma: 0.25, delta: 0.15 };
const LEVELS = ["LOW", "MEDIUM", "HIGH", "CRITICAL"];
const ESC = (value) =>
  String(value ?? "").replace(
    /[&<>"']/g,
    (c) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[
        c
      ],
  );
let records = [
  {
    post_id: "PST_0001",
    scenario_id: "SCN_01_CRITICAL",
    scenario_name: "Coordinated Geopolitical Disinformation Surge",
    campaign_cluster: "CLST_01_1",
    text: "BREAKING: Unverified troop movement reported along eastern sector — immediate evacuation claims spreading rapidly.",
    fake: 93.48,
    bot: 88.34,
    coord: 95.17,
    emotion: 85.92,
  },
  {
    post_id: "PST_0061",
    scenario_id: "SCN_02_HIGH",
    scenario_name: "Early-Stage Rumor & Suspicious Amplifier Wave",
    campaign_cluster: "CLST_02_1",
    text: "Unconfirmed reports of sudden fuel rationing at regional depots circulated by newly created accounts.",
    fake: 62.41,
    bot: 67.24,
    coord: 69.59,
    emotion: 55.3,
  },
  {
    post_id: "PST_0126",
    scenario_id: "SCN_03_MEDIUM",
    scenario_name: "High-Emotion Public Debate on Real Crisis Event",
    campaign_cluster: "CLST_03_2",
    text: "Heated public discussion over emergency relief distribution delays following verified infrastructure disruption.",
    fake: 40.47,
    bot: 7.92,
    coord: 44.89,
    emotion: 73.01,
  },
  {
    post_id: "PST_0181",
    scenario_id: "SCN_04_LOW",
    scenario_name: "Routine Verified Coverage & Normal Civic Activity",
    campaign_cluster: "CLST_04_1",
    text: "Municipal transport authority published scheduled weekend maintenance notice with full service continuity.",
    fake: 18.85,
    bot: 7.25,
    coord: 26.92,
    emotion: 21.27,
  },
];
let state = {},
  postPage = 0;
function clamp100(value) {
  const n = Number(value);
  return Number.isFinite(n) ? Math.max(0, Math.min(100, n)) : 0;
}
function computeThreat(f, b, c, s) {
  return Number(
    (
      WEIGHTS.alpha * f +
      WEIGHTS.beta * b +
      WEIGHTS.gamma * c +
      WEIGHTS.delta * s
    ).toFixed(2),
  );
}
function classify4Levels(score) {
  return score >= 75
    ? "CRITICAL"
    : score >= 55
      ? "HIGH"
      : score >= 35
        ? "MEDIUM"
        : "LOW";
}
function badgeHtml(level) {
  return `<span class="tag ${level.toLowerCase()}">${ESC(level)}</span>`;
}
function reviewKey(r) {
  return JSON.stringify([
    r.post_id,
    r.scenario_id,
    r.fake,
    r.bot,
    r.coord,
    r.emotion,
  ]);
}
function restoreStatus(r) {
  try {
    return (
      localStorage.getItem("disinforadar-simulator:" + reviewKey(r)) || "Open"
    );
  } catch {
    return "Open";
  }
}
function prepare(rows) {
  return rows.map((r) => {
    r.score = computeThreat(r.fake, r.bot, r.coord, r.emotion);
    r.level = classify4Levels(r.score);
    r.status = restoreStatus(r);
    return r;
  });
}
records = prepare(records);
function setState(next) {
  state = {
    ...next,
    fake: clamp100(next.fake),
    bot: clamp100(next.bot),
    coord: clamp100(next.coord),
    emotion: clamp100(next.emotion),
  };
  state.score = computeThreat(
    state.fake,
    state.bot,
    state.coord,
    state.emotion,
  );
  state.level = classify4Levels(state.score);
  state.scenarioId = next.scenarioId || next.scenario_id || "MANUAL_SCENARIO";
  syncControls();
  renderOverview();
}
function syncControls() {
  for (const [suffix, key] of [
    ["Fake", "fake"],
    ["Bot", "bot"],
    ["Emo", "emotion"],
    ["Coord", "coord"],
  ])
    for (const prefix of ["sl", "in"])
      document.getElementById(prefix + suffix).value = state[key];
}
function renderOverview() {
  const colors = {
    LOW: "#188c70",
    MEDIUM: "#b87a21",
    HIGH: "#d9576b",
    CRITICAL: "#9b1c31",
  };
  document.getElementById("kpiScore").textContent =
    `${state.score.toFixed(2)} /100`;
  document.getElementById("kpiLevelText").textContent =
    `Scenario level: ${state.level}`;
  for (const [id, key] of [
    ["kpiCoord", "coord"],
    ["kpiBot", "bot"],
    ["kpiFake", "fake"],
  ])
    document.getElementById(id).textContent = `${state[key].toFixed(2)}%`;
  document.getElementById("activeScenarioBadge").textContent = state.scenarioId;
  document.getElementById("gaugeScore").textContent = state.score.toFixed(1);
  const progress = document.getElementById("gaugeProgress");
  progress.style.strokeDashoffset = (
    2 *
    Math.PI *
    52 *
    (1 - state.score / 100)
  ).toFixed(2);
  progress.style.stroke = colors[state.level];
  const badge = document.getElementById("riskBadge");
  badge.className = `tag ${state.level.toLowerCase()}`;
  badge.textContent = state.level;
  const head = document.getElementById("riskHeadline");
  head.style.color = colors[state.level];
  head.textContent = `${state.level.charAt(0) + state.level.slice(1).toLowerCase()} Scenario Index`;
  document.getElementById("riskDesc").textContent =
    "Provisional scenario calculation from supplied signals. This is not a measured probability of malicious activity.";
  for (const level of LEVELS)
    document
      .getElementById("pill" + level)
      .classList.toggle("active-pill", level === state.level);
}
function renderScenarios() {
  const groups = new Map();
  for (const r of records) {
    if (!groups.has(r.scenario_id))
      groups.set(r.scenario_id, {
        scenario_id: r.scenario_id,
        scenario_name: r.scenario_name,
        rows: [],
        sample: r,
      });
    groups.get(r.scenario_id).rows.push(r);
  }
  window.__scenarioGroups = [...groups.values()];
  document.getElementById("scenarioTableBody").innerHTML =
    window.__scenarioGroups
      .map(
        (g, i) =>
          `<tr><td>${ESC(g.scenario_id)}</td><td>${ESC(g.scenario_name)}</td><td>${g.rows.length}</td>${["fake", "bot", "coord", "emotion", "score"].map((k) => `<td>${(g.rows.reduce((s, r) => s + r[k], 0) / g.rows.length).toFixed(2)}</td>`).join("")}<td><button class="link-btn" data-scenario="${i}">Inspect scenario ↗</button></td></tr>`,
      )
      .join("");
}
function loadScenarioSample(i) {
  const g = window.__scenarioGroups[i];
  if (g) {
    setState(g.sample);
    showPage("overview");
  }
}
function selectLevelSample(level) {
  const r = records.find((r) => r.level === level);
  if (r) setState(r);
  else alert(`No ${level} record is present in this dataset.`);
}
function renderPosts() {
  const level = document.getElementById("levelFilter").value,
    q = document.getElementById("searchBox").value.toLowerCase();
  const filtered = records
    .map((r, i) => ({ r, i }))
    .filter(
      ({ r }) =>
        (level === "ALL" || r.level === level) &&
        (!q ||
          [r.text, r.scenario_id, r.campaign_cluster, r.post_id].some((v) =>
            String(v).toLowerCase().includes(q),
          )),
    );
  postPage = Math.min(
    postPage,
    Math.max(0, Math.ceil(filtered.length / 60) - 1),
  );
  const start = postPage * 60,
    shown = filtered.slice(start, start + 60);
  document.getElementById("recordsSubtitle").textContent = filtered.length
    ? `Showing ${start + 1}–${start + shown.length} of ${filtered.length} matching records (${records.length} loaded)`
    : `No matching records (${records.length} loaded)`;
  document.getElementById("postsTableBody").innerHTML = shown
    .map(
      ({ r, i }) =>
        `<tr><td>${ESC(r.post_id)}</td><td>${ESC(r.scenario_id)}</td><td>${ESC(r.text)}</td>${["fake", "bot", "coord", "emotion", "score"].map((k) => `<td>${r[k].toFixed(2)}</td>`).join("")}<td>${badgeHtml(r.level)}</td><td><button class="link-btn" data-record="${i}">Load</button></td></tr>`,
    )
    .join("");
  let controls = document.getElementById("demoPagination");
  if (!controls) {
    controls = document.createElement("div");
    controls.id = "demoPagination";
    controls.style =
      "display:flex;gap:12px;justify-content:flex-end;padding:12px";
    document.getElementById("postsTableBody").closest(".card").append(controls);
  }
  controls.innerHTML = `<button class="export-btn" id="demoPrev" ${postPage === 0 ? "disabled" : ""}>Previous</button><span>Page ${postPage + 1}</span><button class="export-btn" id="demoNext" ${start + 60 >= filtered.length ? "disabled" : ""}>Next</button>`;
  document.getElementById("demoPrev").onclick = () => {
    postPage--;
    renderPosts();
  };
  document.getElementById("demoNext").onclick = () => {
    postPage++;
    renderPosts();
  };
}
function loadRecordById(id) {
  const r = records.find((r) => r.post_id === id);
  if (r) {
    setState(r);
    showPage("overview");
  }
}
function renderAlerts() {
  const flagged = records
    .map((r, i) => ({ r, i }))
    .filter(({ r }) => ["HIGH", "CRITICAL"].includes(r.level))
    .sort((a, b) => b.r.score - a.r.score);
  document.getElementById("alertsTableBody").innerHTML = flagged
    .map(
      ({ r, i }) =>
        `<tr><td>${ESC(r.post_id)}</td><td>${ESC(r.scenario_name)}</td><td>${ESC(r.text)}</td><td>${r.score.toFixed(2)}</td><td>${badgeHtml(r.level)}</td><td>${ESC(r.status)}</td><td><button class="link-btn" data-ack="${i}">Acknowledge</button></td></tr>`,
    )
    .join("");
}
function ackOne(id) {
  const r = records.find((r) => r.post_id === id);
  if (r) {
    r.status = "Acknowledged";
    try {
      localStorage.setItem("disinforadar-simulator:" + reviewKey(r), r.status);
    } catch {}
    renderAlerts();
  }
}
document.getElementById("ackAllBtn").onclick = () => {
  for (const r of records.filter((r) => ["HIGH", "CRITICAL"].includes(r.level)))
    ackOne(r.post_id);
};
for (const [suffix, key] of [
  ["Fake", "fake"],
  ["Bot", "bot"],
  ["Emo", "emotion"],
  ["Coord", "coord"],
])
  for (const prefix of ["sl", "in"])
    document
      .getElementById(prefix + suffix)
      .addEventListener("input", (e) =>
        setState({
          ...state,
          [key]: clamp100(e.target.value),
          post_id: "MANUAL",
          text: "Manual signal simulation",
        }),
      );
const recompute = document.getElementById("recalcBtn");
recompute.disabled = true;
recompute.textContent = "Scenario input";
recompute.title =
  "Independent coordination requires raw posts; use the research workspace";
for (const level of LEVELS)
  document.getElementById("btn" + level).onclick = () =>
    selectLevelSample(level);
function csvRows(text) {
  const rows = [];
  let row = [],
    field = "",
    quoted = false;
  const input = text.replace(/^\uFEFF/, "");
  for (let i = 0; i < input.length; i++) {
    const c = input[i];
    if (c === '"') {
      if (quoted && input[i + 1] === '"') {
        field += '"';
        i++;
      } else quoted = !quoted;
    } else if (c === "," && !quoted) {
      row.push(field);
      field = "";
    } else if ((c === "\n" || c === "\r") && !quoted) {
      if (c === "\r" && input[i + 1] === "\n") i++;
      row.push(field);
      if (row.some((v) => v.trim())) rows.push(row);
      row = [];
      field = "";
    } else field += c;
  }
  if (quoted) throw new Error("Unclosed quoted CSV field");
  row.push(field);
  if (row.some((v) => v.trim())) rows.push(row);
  return rows;
}
function parseCsvText(text) {
  const rows = csvRows(text);
  if (rows.length < 2) return [];
  const headers = rows.shift().map((h) => h.trim());
  const required = [
    "fake_news_score",
    "bot_score",
    "coordination_score",
    "emotion_risk_score",
  ];
  for (const key of required)
    if (!headers.includes(key))
      throw new Error(
        `Missing ${key}. The simulator requires normalized precomputed signals; raw posts belong in the research workspace.`,
      );
  const parsed = rows.map((row, i) => {
    const value = (key) => row[headers.indexOf(key)] ?? "";
    const score = (key) => {
      const raw = value(key).trim(),
        n = Number(raw);
      if (!raw || !Number.isFinite(n) || n < 0 || n > 1)
        throw new Error(
          `Row ${i + 2}: ${key} must be a supplied value between zero and one`,
        );
      return n * 100;
    };
    return {
      post_id: value("post_id") || `ROW_${i + 1}`,
      scenario_id: value("scenario_id") || "CSV_SCENARIO",
      scenario_name: value("scenario_name") || "Uploaded scenario",
      campaign_cluster: value("campaign_cluster"),
      text: value("text"),
      fake: score("fake_news_score"),
      bot: score("bot_score"),
      coord: score("coordination_score"),
      emotion: score("emotion_risk_score"),
    };
  });
  return prepare(parsed);
}
document.getElementById("uploadCsvBtn").onclick = () =>
  document.getElementById("csvFileInput").click();
document
  .getElementById("csvFileInput")
  .addEventListener("change", async (e) => {
    const file = e.target.files[0];
    if (!file) return;
    try {
      if (file.size > 2000000) throw new Error("CSV limit is two megabytes");
      const loaded = parseCsvText(await file.text());
      if (!loaded.length) throw new Error("No rows found");
      records = loaded;
      postPage = 0;
      document.getElementById("datasetStatus").textContent =
        `${file.name} (${records.length} rows)`;
      renderScenarios();
      renderPosts();
      renderAlerts();
      setState(records[0]);
    } catch (error) {
      alert(error.message);
    }
    e.target.value = "";
  });
function exportCsv(rows) {
  const headers = [
    "post_id",
    "scenario_id",
    "scenario_name",
    "campaign_cluster",
    "text",
    "fake_news_score",
    "bot_score",
    "coordination_score",
    "emotion_risk_score",
    "threat_score",
    "threat_level",
    "configuration",
  ];
  const all = [
    headers,
    ...rows.map((r) => [
      r.post_id || "MANUAL",
      r.scenario_id || r.scenarioId,
      r.scenario_name || "Manual scenario",
      r.campaign_cluster || "",
      r.text || "",
      r.fake / 100,
      r.bot / 100,
      r.coord / 100,
      r.emotion / 100,
      computeThreat(r.fake, r.bot, r.coord, r.emotion) / 100,
      classify4Levels(computeThreat(r.fake, r.bot, r.coord, r.emotion)),
      "paper-baseline-v1",
    ]),
  ];
  const text = all
    .map((row) =>
      row.map((v) => `"${String(v ?? "").replaceAll('"', '""')}"`).join(","),
    )
    .join("\r\n");
  const url = URL.createObjectURL(
    new Blob([text], { type: "text/csv;charset=utf-8" }),
  );
  const a = document.createElement("a");
  a.href = url;
  a.download = "disinforadar-scenarios.csv";
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
document.getElementById("exportBtn").textContent = "Export loaded CSV ↓";
document.getElementById("exportBtn").onclick = () => exportCsv(records);
const current = document.createElement("button");
current.className = "export-btn";
current.textContent = "Export current view ↓";
current.onclick = () => exportCsv([state]);
document.getElementById("exportBtn").after(current);
for (const id of ["levelFilter", "searchBox"])
  document
    .getElementById(id)
    .addEventListener(id === "searchBox" ? "input" : "change", () => {
      postPage = 0;
      renderPosts();
    });
const pageTitles = {
  overview: "Scenario Simulator",
  content: "Scenario Records",
  alerts: "Scenario Review Queue",
};
function showPage(page) {
  if (!pageTitles[page]) return;
  document
    .querySelectorAll(".page")
    .forEach((p) => p.classList.toggle("active", p.id === page));
  document
    .querySelectorAll("[data-page]")
    .forEach((b) => b.classList.toggle("active", b.dataset.page === page));
  document.getElementById("pageTitle").textContent = pageTitles[page];
}
document
  .querySelectorAll("[data-page]")
  .forEach((b) => b.addEventListener("click", () => showPage(b.dataset.page)));
document.addEventListener("click", (e) => {
  const b = e.target.closest("button");
  if (!b) return;
  if (b.dataset.scenario !== undefined)
    loadScenarioSample(Number(b.dataset.scenario));
  if (b.dataset.record !== undefined) {
    setState(records[Number(b.dataset.record)]);
    showPage("overview");
  }
  if (b.dataset.ack !== undefined)
    ackOne(records[Number(b.dataset.ack)].post_id);
});
renderScenarios();
renderPosts();
renderAlerts();
setState(records[0]);
