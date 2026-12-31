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

function modelNames(models) {
  if (models === null) return "Model inventory unavailable";
  if (!models.length) return "No models reported";
  return models.map(({ name, loaded }) => loaded ? `${name} (loaded)` : name).join(", ");
}

function engineStatus(engine) {
  if (engine.healthy && engine.running) return status("Healthy", "good");
  if (engine.running) return status("Unhealthy", "warn");
  if (engine.installed) return status("Stopped", "");
  if (engine.installed === false) return status("Not installed", "");
  return status("Status unavailable", "");
}

function render({ name, nodes, engines, jobs, activeJobs, updatedAt }) {
  byId("host").textContent = name;
  byId("online-count").textContent = `${nodes.filter((node) => node.online).length} / ${nodes.length}`;
  byId("proxy-count").textContent = `${engines.filter((engine) => engine.proxyPort).length} / ${engines.length}`;
  byId("job-count").textContent = activeJobs;
  byId("node-list").replaceChildren(...nodes.map((node) => {
    const membership = { member: "Paired", "pending-inbound": "Pairing pending", "pending-outbound": "Pairing pending" };
    const title = node.local ? `${node.name} (local)` : node.name;
    const item = row(title, status(node.online ? "Online" : "Offline", node.online ? "good" : ""));
    item.append(element("p", membership[node.membership] || "Unpaired"));
    for (const engine of node.inventory) {
      const detail = element("p", `${engine.name} · `);
      detail.append(engineStatus(engine), document.createTextNode(` · ${modelNames(engine.models)}`));
      item.append(detail);
    }
    return item;
  }));
  byId("engine-list").replaceChildren(...engines.map((engine) => {
    const item = row(engine.name, engineStatus(engine));
    const proxy = engine.proxyPort ? `Proxy ${engine.proxyPort}` : "Proxy unavailable";
    const backend = engine.backendPort ? ` · Backend ${engine.backendPort}` : "";
    item.append(element("p", proxy + backend), element("p", modelNames(engine.models)));
    return item;
  }));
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
