const byId = (id) => document.getElementById(id);
const time = new Intl.DateTimeFormat(undefined, { hour: "numeric", minute: "2-digit", second: "2-digit" });
const dateTime = new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" });
const staleAfter = 20000;
const jobFilters = [...byId("job-filter-options").querySelectorAll("input")];
let jobPage = 1;
let shownPage = 1;

function readDashboardSettings(section) {
  try {
    return JSON.parse(localStorage.getItem(`nvpair-dashboard-${section}`)) || {};
  } catch {
    return {};
  }
}

function saveDashboardSettings(section, settings) {
  try {
    localStorage.setItem(`nvpair-dashboard-${section}`, JSON.stringify(settings));
  } catch {
    // Browser storage may be disabled.
  }
}

function savedPage(value) {
  return Number.isSafeInteger(value) && value > 0 ? value : 1;
}

function element(tag, text, className) {
  const node = document.createElement(tag);
  node.textContent = text;
  if (className) node.className = className;
  return node;
}

function status(text, tone) {
  const label = element("span", text, "state");
  label.dataset.tone = tone;
  return label;
}

function row(title, label) {
  const item = element("article", "", "row");
  const top = element("div", "", "row-top");
  top.append(element("h4", title), label);
  item.append(top);
  return item;
}

function modelInventory(models, key) {
  if (models === null) return element("p", "Model inventory unavailable");
  if (!models.length) return element("p", "No models reported");

  const inventory = element("details", "", "model-inventory");
  inventory.dataset.inventory = key;
  const loadedCount = models.filter((model) => model.loaded).length;
  const count = `${models.length} ${models.length === 1 ? "model" : "models"}`;
  const summary = loadedCount ? `${count} · ${loadedCount} loaded` : count;
  const list = element("ul", "", "model-list");
  for (const model of models) {
    const row = element("li", "", "model-row");
    row.append(element("span", model.name, "model-name"));
    if (model.loaded) row.append(status("Loaded", "good"));
    list.append(row);
  }
  inventory.append(element("summary", summary), list);
  return inventory;
}

function engineStatus(engine) {
  if (engine.healthy && engine.running) return status("Healthy", "good");
  if (engine.running) return status("Unhealthy", "warn");
  if (engine.installed) return status("Stopped", "");
  if (engine.installed === false) return status("Not installed", "");
  return status("Status unavailable", "");
}

function nodeHeader(node) {
  const membership = { member: "Paired", "pending-inbound": "Pairing pending", "pending-outbound": "Pairing pending" };
  const header = element("div", "", "node-header");
  const identity = document.createElement("div");
  identity.append(element("h3", node.name), element("p", membership[node.membership] || "Unpaired", "membership"));

  const connection = status(node.online ? "Online" : "Offline", node.online ? "good" : "");
  connection.classList.add("node-connection");
  header.append(identity, connection);
  if (node.hardware) header.append(hardwareDetails(node));
  return header;
}

function formatBytes(bytes) {
  return `${new Intl.NumberFormat(undefined, { maximumFractionDigits: 1 }).format(bytes / (1024 ** 3))} GiB`;
}

function hardwareDetails(node) {
  const { cpu, memory, gpus, observedAt, gpuSampleAt } = node.hardware;
  const details = element("details", "", "hardware-details");
  details.dataset.inventory = `hardware:${node.name}`;
  const gpuLabel = gpus.length === 1 ? gpus[0].name : gpus.length ? `${gpus.length} GPUs` : "";
  details.append(element("summary", gpuLabel ? `Hardware · ${gpuLabel}` : "Hardware"));
  const specs = element("dl", "", "hardware-specs");
  const metric = (name, value) => specs.append(element("dt", name), element("dd", value));
  if (cpu.name || cpu.cores || cpu.usage != null) {
    metric("CPU", [cpu.name, cpu.cores && `${cpu.cores} cores`, cpu.usage != null ? `${cpu.usage}% used` : null]
      .filter(Boolean).join(" · "));
  }
  if (memory.total) {
    metric("RAM", memory.used != null ? `${formatBytes(memory.used)} / ${formatBytes(memory.total)}` : formatBytes(memory.total));
  }
  for (const gpu of gpus) {
    const vram = gpu.total ? `${gpu.used != null ? formatBytes(gpu.used) + " / " : ""}${formatBytes(gpu.total)} VRAM` : "";
    const utilization = gpu.usage != null ? `${gpu.usage}% GPU utilization` : "GPU utilization unavailable";
    metric(gpu.name || "GPU", [vram, utilization].filter(Boolean).join(" · "));
  }
  if (specs.children.length) {
    details.append(specs);
  } else {
    details.append(element("p", "No hardware details reported."));
  }
  if (observedAt) {
    const sample = element("p", "Hardware reported ");
    sample.append(jobTime(observedAt));
    details.append(sample);
  }
  if (gpuSampleAt && gpus.some((gpu) => gpu.used != null || gpu.usage != null)) {
    const sample = element("p", "GPU sampled ");
    sample.append(jobTime(gpuSampleAt));
    details.append(sample);
  }
  return details;
}

function nodeCard(node) {
  const card = element("article", "", "node-card");
  card.append(nodeHeader(node));

  for (const engine of node.inventory) {
    const section = element("div", "", "node-engine");
    const heading = element("div", "", "node-engine-heading");
    heading.append(element("h4", engine.name), engineStatus(engine));
    section.append(heading, modelInventory(engine.models, JSON.stringify([node.name, engine.name])));
    card.append(section);
  }
  if (node.online && !node.inventory.length) {
    card.append(element("p", "No engines reported", "node-empty"));
  }
  return card;
}

function localEngine(engine) {
  const item = row(engine.name, engineStatus(engine));
  const proxy = engine.proxyPort ? `Proxy ${engine.proxyPort}` : "Proxy unavailable";
  const backend = engine.backendPort ? ` · Backend ${engine.backendPort}` : "";
  item.append(element("p", proxy + backend), modelInventory(engine.models, engine.name));
  return item;
}

const panelSnapshots = new Map();

function renderInventoryPanel(id, entries, renderEntry, emptyText) {
  const snapshot = JSON.stringify(entries);
  if (panelSnapshots.get(id) === snapshot) return;
  panelSnapshots.set(id, snapshot);

  const panel = byId(id);
  const open = new Set([...panel.querySelectorAll("details[open]")].map((item) => item.dataset.inventory));
  const active = document.activeElement;
  const focused = panel.contains(active) && active.closest("details")?.dataset.inventory;
  if (entries.length) {
    panel.replaceChildren(...entries.map(renderEntry));
  } else {
    panel.textContent = emptyText;
  }
  for (const item of panel.querySelectorAll("details")) {
    item.open = open.has(item.dataset.inventory);
    if (item.dataset.inventory === focused) item.querySelector("summary").focus({ preventScroll: true });
  }
}

function jobTime(timestamp) {
  if (!timestamp) return document.createTextNode("—");
  const date = new Date(timestamp);
  const today = date.toDateString() === new Date().toDateString();
  const label = element("time", (today ? time : dateTime).format(date));
  label.dateTime = date.toISOString();
  return label;
}

function duration(ms) {
  if (ms == null) return "—";
  if (ms < 1000) return `${ms} ms`;
  if (ms < 60000) return `${(ms / 1000).toFixed(1)} s`;
  return `${Math.floor(ms / 60000)}m ${Math.floor(ms / 1000) % 60}s`;
}

function alertRow(alert) {
  const details = element("details", "", "alert-row");
  details.dataset.inventory = JSON.stringify([alert.node, alert.engine, alert.operation, alert.time, alert.message]);
  const summary = document.createElement("summary");
  const context = [alert.node, alert.engine, alert.operation].filter(Boolean).join(" · ");
  summary.append(status(alert.severity || "Alert", "warn"), element("strong", context || "PAIR service"));
  const message = element("p", alert.message);
  const timestamp = element("p", "");
  if (alert.time) timestamp.append(jobTime(alert.time));
  details.append(summary, message, timestamp);
  return details;
}

function renderAlerts(alerts) {
  byId("alerts").hidden = alerts?.length === 0;
  byId("alert-count").textContent = alerts?.length || "";
  renderInventoryPanel("alert-list", alerts || [], alertRow, "Service alerts unavailable.");
}

function jobCard(job) {
  const card = element("li", "", "job-card");
  const header = element("div", "", "job-header");
  header.append(element("h3", job.model || "Unknown model"), status(job.state || "Unknown", ""));
  const route = element("dl", "", "job-route");
  for (const [label, value] of [["Requested from", job.from], ["Ran on", job.ranOn]]) {
    const pair = document.createElement("div");
    pair.append(element("dt", label), element("dd", value || "—"));
    route.append(pair);
  }
  const meta = element("p", "", "job-meta");
  meta.append(element("span", job.engine || "—"), jobTime(job.time));
  if (job.queueMs != null) meta.append(element("span", `Queue ${duration(job.queueMs)}`));
  if (job.runMs != null) meta.append(element("span", `Run ${duration(job.runMs)}`));
  card.append(header, route, meta);
  return card;
}

function renderJobs({ jobs, jobCounts, jobLimit, jobMatching, jobPage: page, jobPages, jobTotal }) {
  for (const count of byId("job-filter-options").querySelectorAll("[data-job-count]")) {
    count.textContent = jobCounts[count.dataset.jobCount];
  }
  jobPage = page;
  shownPage = page;
  const start = (page - 1) * jobLimit;
  byId("jobs-count").hidden = jobMatching === 0;
  byId("jobs-count").textContent = `Showing ${start + 1}–${start + jobs.length} of ${jobMatching}`;
  byId("job-pages").hidden = jobPages <= 1;
  byId("job-page-number").textContent = `Page ${page} of ${jobPages}`;
  byId("newer-jobs").disabled = page <= 1;
  byId("older-jobs").disabled = page >= jobPages;

  byId("job-list").replaceChildren(...jobs.map((job) => {
    const item = document.createElement("tr");
    for (const value of [job.model, job.engine, job.state, job.from, job.ranOn]) {
      item.append(element("td", value || "—"));
    }
    item.append(element("td", duration(job.queueMs)), element("td", duration(job.runMs)));
    const timestamp = document.createElement("td");
    timestamp.append(jobTime(job.time));
    item.append(timestamp);
    return item;
  }));
  byId("job-cards").replaceChildren(...jobs.map(jobCard));
  byId("job-table").hidden = jobs.length === 0;
  byId("job-cards").hidden = jobs.length === 0;
  byId("no-jobs").hidden = jobs.length > 0;
  byId("no-jobs").textContent = jobTotal ? "No jobs match these filters." : "No inference jobs reported.";
}

function render(snapshot) {
  const { nodes, engines, alerts, activeJobs, updatedAt } = snapshot;
  const online = nodes.filter((node) => node.online).length;
  byId("node-count").textContent = `${nodes.length} ${nodes.length === 1 ? "node" : "nodes"}`;
  byId("online-count").textContent = `${online} online · ${nodes.length - online} offline`;
  byId("proxy-count").textContent = `${engines.filter((engine) => engine.proxyPort).length} / ${engines.length}`;
  byId("job-count").textContent = activeJobs;
  const peers = nodes.filter((node) => !node.local).sort((a, b) =>
    Number(b.online) - Number(a.online) || a.name.localeCompare(b.name)
  );
  const local = nodes.find((node) => node.local);
  byId("remote-count").textContent = peers.length;
  byId("remote-count").hidden = false;
  renderInventoryPanel("node-list", peers, nodeCard, "No remote nodes paired.");
  renderInventoryPanel("local-node", local ? [local] : [], nodeHeader, "Local node details unavailable.");
  renderInventoryPanel("engine-list", engines, localEngine, "No local engines reported.");
  renderAlerts(alerts);
  modelNodes = [...(local ? [{ ...local, inventory: engines }] : []), ...peers];
  renderModels();
  byId("last-update").textContent = "Updated ";
  byId("last-update").append(jobTime(updatedAt));
}

function connectionState(text, state) {
  const label = byId("connection");
  if (label.textContent !== text) label.textContent = text;
  label.dataset.state = state;
}

let refreshing = false;
let queuedRefresh = false;
let latestTimestamp = null;
let lastChange = 0;
let latestQuery = null;
let searchDelay;

function selectedJobGroups() {
  return jobFilters.filter((input) => input.checked).map((input) => input.value);
}

function updateJobPage(page) {
  jobPage = page;
  saveDashboardSettings("jobs", { groups: selectedJobGroups(), search: byId("job-search").value, page });
}

function jobQuery() {
  const params = new URLSearchParams();
  const groups = selectedJobGroups();
  const search = byId("job-search").value.trim();
  if (groups.length !== jobFilters.length) params.set("groups", groups.join(","));
  if (search) params.set("q", search);
  if (jobPage > 1) params.set("page", jobPage);
  return params.toString();
}

async function refresh() {
  if (refreshing) {
    queuedRefresh = true;
    return;
  }
  refreshing = true;
  const query = jobQuery();
  try {
    const response = await fetch(query ? `/api/status?${query}` : "/api/status", { signal: AbortSignal.timeout(4000) });
    if (!response.ok) throw new Error("PAIR status unavailable");
    const snapshot = await response.json();
    if (query !== jobQuery()) return;
    const now = performance.now();
    if (snapshot.updatedAt !== latestTimestamp) {
      render(snapshot);
      latestTimestamp = snapshot.updatedAt;
      lastChange = now;
      renderJobs(snapshot);
    } else if (query !== latestQuery) {
      renderJobs(snapshot);
    }
    latestQuery = jobQuery();
    if (now - lastChange > staleAfter) {
      connectionState("PAIR updates delayed · showing last update", "error");
    } else {
      connectionState("Connected", "good");
    }
  } catch {
    connectionState(latestTimestamp ? "PAIR unavailable · showing last update" : "PAIR status unavailable", "error");
  } finally {
    refreshing = false;
    if (queuedRefresh) {
      queuedRefresh = false;
      refresh();
    }
  }
}

const savedJobs = readDashboardSettings("jobs");
if (Array.isArray(savedJobs.groups)) {
  for (const filter of jobFilters) filter.checked = savedJobs.groups.includes(filter.value);
}
if (typeof savedJobs.search === "string") byId("job-search").value = savedJobs.search.slice(0, 120);
jobPage = savedPage(savedJobs.page);
initModelControls();

byId("refresh").addEventListener("click", refresh);
byId("job-filter-options").addEventListener("change", () => { updateJobPage(1); refresh(); });
byId("job-search").addEventListener("input", () => {
  updateJobPage(1);
  clearTimeout(searchDelay);
  searchDelay = setTimeout(refresh, 250);
});
byId("newer-jobs").addEventListener("click", () => { updateJobPage(shownPage - 1); refresh(); });
byId("older-jobs").addEventListener("click", () => { updateJobPage(shownPage + 1); refresh(); });
refresh();
setInterval(refresh, 5000);
