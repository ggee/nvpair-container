const byId = (id) => document.getElementById(id);
const time = new Intl.DateTimeFormat(undefined, { hour: "numeric", minute: "2-digit", second: "2-digit" });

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
  top.append(element("h3", title), label);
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

function nodeCard(node) {
  const membership = { member: "Paired", "pending-inbound": "Pairing pending", "pending-outbound": "Pairing pending" };
  const card = element("article", "", "node-card");
  const header = element("div", "", "node-header");
  const identity = document.createElement("div");
  const title = element("div", "", "node-title");
  title.append(element("h3", node.name));
  if (node.local) title.append(element("span", "Local", "local-tag"));
  identity.append(title, element("p", membership[node.membership] || "Unpaired", "membership"));

  const connection = status(node.online ? "Online" : "Offline", node.online ? "good" : "");
  connection.classList.add("node-connection");
  header.append(identity, connection);
  card.append(header);

  for (const engine of node.inventory) {
    const section = element("div", "", "node-engine");
    const heading = element("div", "", "node-engine-heading");
    heading.append(element("h4", engine.name), engineStatus(engine));
    section.append(heading, modelInventory(engine.models, JSON.stringify([node.name, engine.name])));
    card.append(section);
  }
  if (!node.local && node.online && !node.inventory.length) {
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

function renderInventoryPanel(id, entries, renderEntry) {
  const snapshot = JSON.stringify(entries);
  if (panelSnapshots.get(id) === snapshot) return;
  panelSnapshots.set(id, snapshot);

  const panel = byId(id);
  const open = new Set([...panel.querySelectorAll("details[open]")].map((item) => item.dataset.inventory));
  const active = document.activeElement;
  const focused = panel.contains(active) && active.closest("details")?.dataset.inventory;
  panel.replaceChildren(...entries.map(renderEntry));
  for (const item of panel.querySelectorAll("details")) {
    item.open = open.has(item.dataset.inventory);
    if (item.dataset.inventory === focused) item.querySelector("summary").focus({ preventScroll: true });
  }
}

function render({ name, nodes, engines, jobs, activeJobs, updatedAt }) {
  byId("host").textContent = name;
  byId("online-count").textContent = `${nodes.filter((node) => node.online).length} / ${nodes.length}`;
  byId("proxy-count").textContent = `${engines.filter((engine) => engine.proxyPort).length} / ${engines.length}`;
  byId("job-count").textContent = activeJobs;
  const orderedNodes = [...nodes].sort((a, b) =>
    Number(b.local) - Number(a.local) || Number(b.online) - Number(a.online) || a.name.localeCompare(b.name)
  );
  renderInventoryPanel("node-list", orderedNodes, nodeCard);
  renderInventoryPanel("engine-list", engines, localEngine);
  byId("job-list").replaceChildren(...jobs.map((job) => {
    const item = document.createElement("tr");
    const jobTime = job.time ? time.format(new Date(job.time)) : "—";
    for (const value of [job.model, job.engine, job.state, job.from, job.ranOn, jobTime]) {
      item.append(element("td", value || "—"));
    }
    return item;
  }));
  byId("job-table").hidden = jobs.length === 0;
  byId("no-jobs").hidden = jobs.length > 0;
  byId("no-jobs").textContent = "No inference jobs reported.";
  byId("connection").textContent = `Updated at ${time.format(new Date(updatedAt))}`;
  delete byId("connection").dataset.state;
}

let refreshing = false;
let updated = false;
async function refresh() {
  if (refreshing) return;
  refreshing = true;
  try {
    const response = await fetch("/api/status", { signal: AbortSignal.timeout(4000) });
    if (!response.ok) throw new Error("PAIR status unavailable");
    render(await response.json());
    updated = true;
  } catch {
    byId("connection").textContent = updated ? "PAIR unavailable · showing last update" : "Waiting for PAIR status…";
    byId("connection").dataset.state = "error";
  } finally {
    refreshing = false;
  }
}

byId("refresh").addEventListener("click", refresh);
refresh();
setInterval(refresh, 5000);
