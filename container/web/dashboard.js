const byId = (id) => document.getElementById(id);
const time = new Intl.DateTimeFormat(undefined, { hour: "numeric", minute: "2-digit", second: "2-digit" });
const dateTime = new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" });
const staleAfter = 20000;
const jobFilters = [...byId("job-filter-options").querySelectorAll("input")];
let latestJobs = null;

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
  return header;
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
  card.append(header, route, meta);
  return card;
}

function renderJobs() {
  if (!latestJobs) return;
  const chosen = new Set(jobFilters.filter((input) => input.checked).map((input) => input.value));
  const all = chosen.size === jobFilters.length;
  const { jobs, jobHistory, jobCounts, jobLimit, jobTotal } = latestJobs;
  const visible = all ? jobs : jobHistory.filter((job) => chosen.has(job.group)).slice(0, jobLimit);
  const matching = all ? jobTotal : [...chosen].reduce((total, group) => total + jobCounts[group], 0);
  for (const count of byId("job-filter-options").querySelectorAll("[data-job-count]")) {
    count.textContent = jobCounts[count.dataset.jobCount];
  }
  byId("jobs-count").hidden = matching <= visible.length;
  byId("jobs-count").textContent = `Showing ${visible.length} of ${matching}`;

  byId("job-list").replaceChildren(...visible.map((job) => {
    const item = document.createElement("tr");
    for (const value of [job.model, job.engine, job.state, job.from, job.ranOn]) {
      item.append(element("td", value || "—"));
    }
    const timestamp = document.createElement("td");
    timestamp.append(jobTime(job.time));
    item.append(timestamp);
    return item;
  }));
  byId("job-cards").replaceChildren(...visible.map(jobCard));
  byId("job-table").hidden = visible.length === 0;
  byId("job-cards").hidden = visible.length === 0;
  byId("no-jobs").hidden = visible.length > 0;
  byId("no-jobs").textContent = all ? "No inference jobs reported." : "No jobs match the selected statuses.";
}

function render(snapshot) {
  const { nodes, engines, activeJobs, updatedAt } = snapshot;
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
  latestJobs = snapshot;
  renderJobs();
  byId("last-update").textContent = "Updated ";
  byId("last-update").append(jobTime(updatedAt));
}

function connectionState(text, state) {
  const label = byId("connection");
  if (label.textContent !== text) label.textContent = text;
  label.dataset.state = state;
}

let refreshing = false;
let latestTimestamp = null;
let lastChange = 0;
async function refresh() {
  if (refreshing) return;
  refreshing = true;
  try {
    const response = await fetch("/api/status", { signal: AbortSignal.timeout(4000) });
    if (!response.ok) throw new Error("PAIR status unavailable");
    const snapshot = await response.json();
    const now = performance.now();
    if (snapshot.updatedAt !== latestTimestamp) {
      render(snapshot);
      latestTimestamp = snapshot.updatedAt;
      lastChange = now;
    }
    if (now - lastChange > staleAfter) {
      connectionState("PAIR updates delayed · showing last update", "error");
    } else {
      connectionState("Connected", "good");
    }
  } catch {
    connectionState(latestTimestamp ? "PAIR unavailable · showing last update" : "PAIR status unavailable", "error");
  } finally {
    refreshing = false;
  }
}

byId("refresh").addEventListener("click", refresh);
byId("job-filter-options").addEventListener("change", renderJobs);
refresh();
setInterval(refresh, 5000);
