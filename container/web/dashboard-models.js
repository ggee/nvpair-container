let modelNodes = null;
let selectedModel = null;
let modelPage = 1;

function nodeModels(node, engine) {
  return node.inventory.find((entry) => entry.name === engine)?.models;
}

function modelState(node, engine, name) {
  if (!node.online) return ["Offline", ""];
  const inventory = nodeModels(node, engine);
  if (!inventory) return ["Not reported", ""];
  const model = inventory.find((entry) => entry.name === name);
  if (model?.routable) return [model.loaded ? "Loaded" : "Available", "good"];
  if (model?.loaded) return ["Loaded · routing unavailable", "warn"];
  if (model?.cached) return ["Cached", "warn"];
  if (model?.available) return ["Advertised · routing unavailable", "warn"];
  return ["Not listed", ""];
}

function modelOptions() {
  const models = new Map();
  for (const node of modelNodes) {
    for (const engine of node.inventory) {
      for (const model of engine.models || []) {
        const key = JSON.stringify([engine.name, model.name]);
        if (!models.has(key)) models.set(key, { key, name: model.name, engine: engine.name, nodes: 0 });
        if (node.online && model.routable) models.get(key).nodes++;
      }
    }
  }
  return [...models.values()].sort((a, b) => a.name.localeCompare(b.name) || a.engine.localeCompare(b.engine));
}

function modelOption(model) {
  const button = element("button", "", "model-option");
  button.type = "button";
  button.dataset.model = model.key;
  const title = document.createElement("span");
  title.append(element("strong", model.name), element("small", model.engine));
  button.append(title, status(`${model.nodes} eligible`, model.nodes ? "good" : ""));
  button.addEventListener("click", () => {
    selectedModel = model.key;
    renderModels();
    if (matchMedia("(max-width: 700px)").matches) {
      byId("model-detail-id").focus({ preventScroll: true });
      byId("model-detail").scrollIntoView();
    }
  });
  return button;
}

function modelNodeRow(node, model) {
  const item = element("li", "", "model-node");
  const identity = document.createElement("div");
  identity.append(element("strong", node.name));
  for (const gpu of node.hardware?.gpus || []) {
    identity.append(element("p", [gpu.name, gpu.total && `${formatBytes(gpu.total)} VRAM`].filter(Boolean).join(" · ")));
  }
  item.append(identity, status(...modelState(node, model.engine, model.name)));
  return item;
}

function renderModels() {
  if (!modelNodes) return;
  const models = modelOptions();
  const engine = byId("model-engine");
  const value = engine.value;
  const choices = [...new Set([...models.map((item) => item.engine), ...(value ? [value] : [])])].sort();
  const signature = JSON.stringify(choices);
  if (engine.dataset.choices !== signature) {
    engine.replaceChildren(new Option("All engines", ""), ...choices.map((name) => new Option(name)));
    engine.value = value;
    engine.dataset.choices = signature;
  }
  const query = byId("model-search").value.trim().toLowerCase();
  const filtered = models.filter((model) =>
    (!engine.value || engine.value === model.engine) && model.name.toLowerCase().includes(query)
  );
  const pageSize = Number(byId("model-page-size").value);
  const pages = Math.max(1, Math.ceil(filtered.length / pageSize));
  modelPage = Math.min(modelPage, pages);
  const start = (modelPage - 1) * pageSize;
  const visible = filtered.slice(start, start + pageSize);
  const range = byId("model-page-range");
  const rangeText = `${start + 1}–${start + visible.length} of ${filtered.length} models`;
  if (range.textContent !== rangeText) range.textContent = rangeText;
  byId("model-pages").hidden = filtered.length === 0;
  byId("previous-models").disabled = modelPage <= 1;
  byId("next-models").disabled = modelPage >= pages;

  const model = visible.find((item) => item.key === selectedModel) || visible[0];
  if (model?.key !== selectedModel) byId("copy-status").textContent = "";
  selectedModel = model?.key;
  const focused = document.activeElement?.dataset.model;
  renderInventoryPanel("model-results", visible, modelOption,
    models.length ? "No models match these filters." : "No model inventory reported.");
  for (const button of byId("model-results").querySelectorAll("button")) {
    button.setAttribute("aria-pressed", String(button.dataset.model === selectedModel));
    if (button.dataset.model === focused && button !== document.activeElement) button.focus({ preventScroll: true });
  }

  byId("model-detail").hidden = !model;
  if (!model) return;
  byId("model-detail-engine").textContent = model.engine;
  byId("model-detail-id").textContent = model.name;
  const loaded = modelNodes.filter((node) => node.online && nodeModels(node, model.engine)
    ?.some((entry) => entry.name === model.name && entry.loaded)).length;
  byId("model-detail-count").textContent = `${model.nodes} eligible · ${loaded} reported loaded`;
  byId("model-nodes").replaceChildren(...modelNodes.map((node) => modelNodeRow(node, model)));
}

function initModelControls() {
  const search = byId("model-search");
  const engine = byId("model-engine");
  const size = byId("model-page-size");
  const saved = readDashboardSettings("models");
  search.value = typeof saved.search === "string" ? saved.search : "";
  if (typeof saved.engine === "string" && saved.engine) {
    engine.add(new Option(saved.engine, saved.engine, false, true));
  }
  if ([...size.options].some((option) => option.value === saved.size)) size.value = saved.size;
  modelPage = savedPage(saved.page);

  function updatePage(page) {
    modelPage = page;
    renderModels();
    saveDashboardSettings("models", { search: search.value, engine: engine.value, size: size.value, page: modelPage });
  }

  search.addEventListener("input", () => updatePage(1));
  engine.addEventListener("change", () => updatePage(1));
  size.addEventListener("change", () => updatePage(1));
  byId("previous-models").addEventListener("click", () => updatePage(modelPage - 1));
  byId("next-models").addEventListener("click", () => updatePage(modelPage + 1));
  byId("copy-model").addEventListener("click", copyModel);
}

async function copyModel() {
  const title = byId("model-detail-id");
  try {
    await navigator.clipboard.writeText(title.textContent);
    byId("copy-status").textContent = "Model ID copied.";
  } catch {
    const range = document.createRange();
    range.selectNodeContents(title);
    const selection = window.getSelection();
    selection.removeAllRanges();
    selection.addRange(range);
    byId("copy-status").textContent = "Model ID selected. Use your browser's copy command.";
  }
}
