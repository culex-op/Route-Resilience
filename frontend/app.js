const state = {
  graph: null,
  pipeline: null,
  stress: null,
  simulation: null,
  disabled: new Set(),
  source: null,
  target: null,
  selectedNode: null,
  riskThreshold: 0.15,
  layers: {
    satellite: true,
    roads: true,
    route: true,
  },
  images: {},
  canvasMetrics: null,
};

const els = {};

document.addEventListener("DOMContentLoaded", init);
window.addEventListener("resize", () => drawNetwork());

async function init() {
  cacheElements();
  bindEvents();
  await loadAll();
}

function cacheElements() {
  [
    "apiStatus",
    "refreshGraph",
    "scenarioSelect",
    "applyScenario",
    "resetDisabled",
    "sourceSelect",
    "targetSelect",
    "speedInput",
    "riskThreshold",
    "clickDisable",
    "disabledList",
    "networkCanvas",
    "nodeTooltip",
    "mapReadout",
    "scenarioState",
    "resilienceValue",
    "efficiencyValue",
    "componentValue",
    "travelDeltaValue",
    "routeSummary",
    "topBottlenecks",
    "runStress",
    "stressCanvas",
    "phaseList",
    "metricList",
    "deployGraphStat",
    "satelliteLayer",
    "maskLayer",
    "occludedLayer",
    "healedLayer",
    "maskOpacity",
    "occlusionOpacity",
    "healedOpacity",
    "toggleSatellite",
    "toggleRoads",
    "toggleRoute",
  ].forEach((id) => {
    els[id] = document.getElementById(id);
  });
}

function bindEvents() {
  document.querySelectorAll(".tab").forEach((tab) => {
    tab.addEventListener("click", () => switchView(tab.dataset.view));
  });

  els.refreshGraph.addEventListener("click", loadAll);
  els.applyScenario.addEventListener("click", applyScenario);
  els.resetDisabled.addEventListener("click", () => {
    state.disabled.clear();
    state.selectedNode = null;
    runSimulation();
  });

  els.sourceSelect.addEventListener("change", () => {
    state.source = els.sourceSelect.value;
    runSimulation();
  });
  els.targetSelect.addEventListener("change", () => {
    state.target = els.targetSelect.value;
    runSimulation();
  });
  els.speedInput.addEventListener("change", runSimulation);
  els.riskThreshold.addEventListener("input", () => {
    state.riskThreshold = Number(els.riskThreshold.value);
    drawNetwork();
  });

  ["toggleSatellite", "toggleRoads", "toggleRoute"].forEach((id) => {
    els[id].addEventListener("click", () => {
      const key = id.replace("toggle", "").toLowerCase();
      state.layers[key] = !state.layers[key];
      els[id].classList.toggle("active", state.layers[key]);
      els[id].setAttribute("aria-pressed", String(state.layers[key]));
      drawNetwork();
    });
  });

  els.runStress.addEventListener("click", async () => {
    state.stress = await getJson("/api/stress-test?steps=14");
    drawStressChart();
    toast("Stress curve recalculated");
  });

  els.networkCanvas.addEventListener("mousemove", onCanvasMove);
  els.networkCanvas.addEventListener("mouseleave", () => {
    els.nodeTooltip.hidden = true;
  });
  els.networkCanvas.addEventListener("click", onCanvasClick);

  [
    ["maskOpacity", "maskLayer"],
    ["occlusionOpacity", "occludedLayer"],
    ["healedOpacity", "healedLayer"],
  ].forEach(([control, layer]) => {
    els[control].addEventListener("input", () => {
      els[layer].style.opacity = els[control].value;
    });
  });
}

async function loadAll() {
  try {
    setStatus("Connecting", "pending");
    const [graph, pipeline] = await Promise.all([
      getJson("/api/graph"),
      getJson("/api/pipeline"),
    ]);

    state.graph = graph;
    state.pipeline = pipeline;
    state.stress = null;
    state.disabled.clear();
    selectDefaultRoute();
    populateNodeSelects();
    renderBottlenecks();
    renderPipeline();
    renderModel();
    await preloadImages();
    await runSimulation(false);
    setStatus("API online", "online");
    loadStressCurve();
  } catch (error) {
    setStatus("API offline", "offline");
    toast(error.message || "Unable to load application data");
  }
}

async function loadStressCurve() {
  try {
    state.stress = await getJson("/api/stress-test?steps=12");
    drawStressChart();
  } catch (error) {
    toast("Stress curve is temporarily unavailable");
  }
}

async function getJson(url, options = {}) {
  const response = await fetch(url, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  if (!response.ok) {
    const text = await response.text();
    throw new Error(text || `Request failed: ${response.status}`);
  }
  return response.json();
}

function setStatus(text, mode) {
  els.apiStatus.classList.toggle("online", mode === "online");
  els.apiStatus.classList.toggle("offline", mode === "offline");
  els.apiStatus.querySelector("span:last-child").textContent = text;
}

function switchView(viewId) {
  document.querySelectorAll(".tab").forEach((tab) => {
    tab.classList.toggle("active", tab.dataset.view === viewId);
  });
  document.querySelectorAll(".view").forEach((view) => {
    view.classList.toggle("active", view.id === viewId);
  });
  if (viewId === "dashboard") {
    drawNetwork();
  }
}

function selectDefaultRoute() {
  const top = state.graph.stats.topBottlenecks;
  state.source = top[0]?.id || state.graph.nodes[0]?.id;
  state.target = top[7]?.id || top[top.length - 1]?.id || state.graph.nodes.at(-1)?.id;
}

function populateNodeSelects() {
  const ranked = [...state.graph.nodes].sort((a, b) => b.centrality - a.centrality);
  const options = ranked
    .map(
      (node) =>
        `<option value="${node.id}">${node.id} - ${Math.round(node.criticality * 100)}%</option>`,
    )
    .join("");
  els.sourceSelect.innerHTML = options;
  els.targetSelect.innerHTML = options;
  els.sourceSelect.value = state.source;
  els.targetSelect.value = state.target;
}

function renderBottlenecks() {
  els.topBottlenecks.innerHTML = "";
  state.graph.stats.topBottlenecks.forEach((node) => {
    const li = document.createElement("li");
    const button = document.createElement("button");
    button.type = "button";
    button.dataset.node = node.id;
    button.innerHTML = `<span>${node.id}</span><strong>${Math.round(node.criticality * 100)}%</strong>`;
    button.addEventListener("click", () => {
      toggleNode(node.id);
      runSimulation();
    });
    li.appendChild(button);
    els.topBottlenecks.appendChild(li);
  });
}

function renderDisabledList() {
  els.disabledList.innerHTML = "";
  if (!state.disabled.size) {
    const empty = document.createElement("span");
    empty.className = "muted";
    empty.textContent = "None";
    els.disabledList.appendChild(empty);
    return;
  }

  [...state.disabled].sort().forEach((nodeId) => {
    const button = document.createElement("button");
    button.type = "button";
    button.textContent = `${nodeId} x`;
    button.addEventListener("click", () => {
      state.disabled.delete(nodeId);
      runSimulation();
    });
    els.disabledList.appendChild(button);
  });
}

async function runSimulation(showToast = true) {
  if (!state.graph) return;
  state.source = els.sourceSelect.value || state.source;
  state.target = els.targetSelect.value || state.target;

  const payload = {
    disabledNodes: [...state.disabled],
    source: state.source,
    target: state.target,
    speedKmph: Number(els.speedInput.value || 30),
  };

  state.simulation = await getJson("/api/simulate", {
    method: "POST",
    body: JSON.stringify(payload),
  });

  updateImpact();
  renderDisabledList();
  drawNetwork();
  if (showToast) toast("Simulation updated");
}

function updateImpact() {
  const sim = state.simulation;
  if (!sim) return;

  els.resilienceValue.textContent = sim.resilienceIndex.toFixed(2);
  els.efficiencyValue.textContent = sim.currentEfficiency.toFixed(4);
  els.componentValue.textContent = `${Math.round(sim.components.largestComponentRatio * 100)}%`;
  els.travelDeltaValue.textContent =
    sim.travelTimeDeltaMinutes == null ? "-" : `${signed(sim.travelTimeDeltaMinutes)} min`;

  els.scenarioState.textContent = titleCase(sim.status);
  els.scenarioState.style.color =
    sim.status === "critical" ? "var(--red)" : sim.status === "strained" ? "var(--yellow)" : "var(--green)";

  const current = sim.currentRoute;
  const baseline = sim.baselineRoute;
  if (current.found) {
    els.routeSummary.innerHTML = `
      <strong>${state.source} to ${state.target}</strong><br />
      ${formatMeters(current.distanceMeters)} / ${current.travelTimeMinutes.toFixed(1)} min
      <br /><span>Baseline: ${formatMeters(baseline.distanceMeters)} / ${baseline.travelTimeMinutes.toFixed(1)} min</span>
    `;
  } else {
    els.routeSummary.innerHTML = `<strong>Route unavailable</strong><br /><span>${current.message}</span>`;
  }

  els.mapReadout.textContent = `${state.graph.stats.nodes} nodes, ${state.graph.stats.edges} road segments, ${state.disabled.size} closures`;
  els.deployGraphStat.textContent = `${state.graph.stats.nodes} nodes`;
}

function applyScenario() {
  const scenario = els.scenarioSelect.value;
  const top = state.graph.stats.topBottlenecks;
  state.disabled.clear();

  if (scenario === "accident") {
    top.slice(0, 1).forEach((node) => state.disabled.add(node.id));
  } else if (scenario === "flood") {
    top
      .filter((node) => node.y > 250)
      .slice(0, 5)
      .forEach((node) => state.disabled.add(node.id));
    if (!state.disabled.size) top.slice(0, 5).forEach((node) => state.disabled.add(node.id));
  } else if (scenario === "construction") {
    top.slice(1, 4).forEach((node) => state.disabled.add(node.id));
  }

  runSimulation();
}

function toggleNode(nodeId) {
  if (state.disabled.has(nodeId)) {
    state.disabled.delete(nodeId);
  } else {
    state.disabled.add(nodeId);
  }
}

async function preloadImages() {
  const satellite = new Image();
  satellite.src = state.pipeline.assets.satellite;
  state.images.satellite = satellite;
  await new Promise((resolve) => {
    satellite.onload = resolve;
    satellite.onerror = resolve;
  });
}

function drawNetwork() {
  if (!state.graph || !els.networkCanvas) return;

  const canvas = els.networkCanvas;
  const rect = canvas.getBoundingClientRect();
  const dpr = window.devicePixelRatio || 1;
  canvas.width = Math.max(1, Math.floor(rect.width * dpr));
  canvas.height = Math.max(1, Math.floor(rect.height * dpr));

  const ctx = canvas.getContext("2d");
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.clearRect(0, 0, rect.width, rect.height);

  const pad = 18;
  const drawWidth = rect.width - pad * 2;
  const drawHeight = rect.height - pad * 2;
  const bounds = state.graph.bounds;
  const scaleX = drawWidth / Math.max(1, bounds.maxX - bounds.minX);
  const scaleY = drawHeight / Math.max(1, bounds.maxY - bounds.minY);
  const scale = Math.min(scaleX, scaleY);
  const width = (bounds.maxX - bounds.minX) * scale;
  const height = (bounds.maxY - bounds.minY) * scale;
  const offsetX = (rect.width - width) / 2;
  const offsetY = (rect.height - height) / 2;

  state.canvasMetrics = { bounds, scale, offsetX, offsetY, width, height, rect };

  ctx.fillStyle = "#05080c";
  ctx.fillRect(0, 0, rect.width, rect.height);

  if (state.layers.satellite && state.images.satellite?.complete) {
    ctx.globalAlpha = 0.88;
    ctx.drawImage(state.images.satellite, offsetX, offsetY, width, height);
    ctx.globalAlpha = 1;
  }

  if (state.layers.roads) drawEdges(ctx);
  if (state.layers.route) drawRoute(ctx);
  drawNodes(ctx);
}

function drawEdges(ctx) {
  ctx.lineCap = "round";
  ctx.lineJoin = "round";

  state.graph.edges.forEach((edge) => {
    const disabled = state.disabled.has(edge.from) || state.disabled.has(edge.to);
    const visibleRisk = edge.criticality >= state.riskThreshold;
    ctx.strokeStyle = disabled ? "rgba(148, 163, 184, 0.18)" : colorForRisk(edge.criticality, visibleRisk ? 0.92 : 0.34);
    ctx.lineWidth = disabled ? 0.8 : 0.7 + edge.criticality * 2.6;
    if (!visibleRisk && !disabled) ctx.lineWidth = 0.55;
    drawPolyline(ctx, edge.path);
  });
}

function drawRoute(ctx) {
  const route = state.simulation?.currentRoute;
  if (!route?.found || !route.path.length) return;

  ctx.lineCap = "round";
  ctx.lineJoin = "round";
  ctx.strokeStyle = "rgba(255, 255, 255, 0.96)";
  ctx.lineWidth = 5.5;
  drawPolyline(ctx, route.path);
  ctx.strokeStyle = "rgba(56, 189, 248, 0.98)";
  ctx.lineWidth = 2.6;
  drawPolyline(ctx, route.path);
}

function drawNodes(ctx) {
  const routeNodes = new Set(state.simulation?.currentRoute?.nodes || []);
  state.graph.nodes.forEach((node) => {
    const point = toScreen(node.x, node.y);
    const disabled = state.disabled.has(node.id);
    const isTerminal = node.id === state.source || node.id === state.target;
    const selected = state.selectedNode === node.id;
    const routeNode = routeNodes.has(node.id);

    if (node.criticality < state.riskThreshold && !disabled && !isTerminal && !routeNode) return;

    const radius = isTerminal ? 7 : 2.8 + node.criticality * 5.4;
    ctx.beginPath();
    ctx.arc(point.x, point.y, radius, 0, Math.PI * 2);
    ctx.fillStyle = disabled
      ? "rgba(248, 113, 113, 0.92)"
      : isTerminal
        ? node.id === state.source
          ? "rgba(52, 211, 153, 0.96)"
          : "rgba(167, 139, 250, 0.96)"
        : colorForRisk(node.criticality, 0.96);
    ctx.fill();
    ctx.lineWidth = selected ? 3 : 1.2;
    ctx.strokeStyle = selected ? "#ffffff" : "rgba(7, 10, 14, 0.9)";
    ctx.stroke();

    if (disabled) {
      ctx.strokeStyle = "#260b0b";
      ctx.lineWidth = 1.6;
      ctx.beginPath();
      ctx.moveTo(point.x - radius * 0.55, point.y - radius * 0.55);
      ctx.lineTo(point.x + radius * 0.55, point.y + radius * 0.55);
      ctx.moveTo(point.x + radius * 0.55, point.y - radius * 0.55);
      ctx.lineTo(point.x - radius * 0.55, point.y + radius * 0.55);
      ctx.stroke();
    }
  });
}

function drawPolyline(ctx, path) {
  if (!path || path.length < 2) return;
  ctx.beginPath();
  path.forEach(([x, y], index) => {
    const point = toScreen(x, y);
    if (index === 0) ctx.moveTo(point.x, point.y);
    else ctx.lineTo(point.x, point.y);
  });
  ctx.stroke();
}

function toScreen(x, y) {
  const m = state.canvasMetrics;
  return {
    x: m.offsetX + (x - m.bounds.minX) * m.scale,
    y: m.offsetY + (y - m.bounds.minY) * m.scale,
  };
}

function fromScreen(x, y) {
  const m = state.canvasMetrics;
  return {
    x: (x - m.offsetX) / m.scale + m.bounds.minX,
    y: (y - m.offsetY) / m.scale + m.bounds.minY,
  };
}

function onCanvasMove(event) {
  if (!state.graph || !state.canvasMetrics) return;
  const rect = els.networkCanvas.getBoundingClientRect();
  const screen = { x: event.clientX - rect.left, y: event.clientY - rect.top };
  const node = findNearestNode(screen.x, screen.y, 12);
  if (!node) {
    els.nodeTooltip.hidden = true;
    return;
  }

  els.nodeTooltip.hidden = false;
  els.nodeTooltip.style.left = `${Math.min(screen.x + 12, rect.width - 170)}px`;
  els.nodeTooltip.style.top = `${Math.max(10, screen.y - 10)}px`;
  els.nodeTooltip.innerHTML = `
    <strong>${node.id}</strong><br />
    Criticality: ${Math.round(node.criticality * 100)}%<br />
    Degree: ${node.degree}<br />
    ${state.disabled.has(node.id) ? "Status: offline" : "Status: active"}
  `;
}

function onCanvasClick(event) {
  const rect = els.networkCanvas.getBoundingClientRect();
  const node = findNearestNode(event.clientX - rect.left, event.clientY - rect.top, 14);
  if (!node) return;

  state.selectedNode = node.id;
  if (els.clickDisable.checked) {
    toggleNode(node.id);
    runSimulation();
  } else {
    drawNetwork();
  }
}

function findNearestNode(screenX, screenY, maxDistance) {
  let best = null;
  let bestDistance = maxDistance;
  for (const node of state.graph.nodes) {
    const point = toScreen(node.x, node.y);
    const distance = Math.hypot(point.x - screenX, point.y - screenY);
    if (distance < bestDistance) {
      best = node;
      bestDistance = distance;
    }
  }
  return best;
}

function colorForRisk(value, alpha = 1) {
  const clamped = Math.max(0, Math.min(1, value));
  if (clamped < 0.35) return `rgba(52, 211, 153, ${alpha})`;
  if (clamped < 0.68) return `rgba(250, 204, 21, ${alpha})`;
  if (clamped < 0.86) return `rgba(251, 146, 60, ${alpha})`;
  return `rgba(248, 113, 113, ${alpha})`;
}

function drawStressChart() {
  if (!state.stress) return;
  const canvas = els.stressCanvas;
  const rect = canvas.getBoundingClientRect();
  const dpr = window.devicePixelRatio || 1;
  canvas.width = Math.max(1, Math.floor(rect.width * dpr));
  canvas.height = Math.max(1, Math.floor(rect.height * dpr));

  const ctx = canvas.getContext("2d");
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.clearRect(0, 0, rect.width, rect.height);
  ctx.fillStyle = "#0d1219";
  ctx.fillRect(0, 0, rect.width, rect.height);

  const pad = 24;
  const width = rect.width - pad * 2;
  const height = rect.height - pad * 2;
  const history = state.stress.history;

  ctx.strokeStyle = "rgba(255,255,255,0.12)";
  ctx.lineWidth = 1;
  [0.25, 0.5, 0.75, 1].forEach((line) => {
    const y = pad + height * (1 - line);
    ctx.beginPath();
    ctx.moveTo(pad, y);
    ctx.lineTo(pad + width, y);
    ctx.stroke();
  });

  ctx.beginPath();
  history.forEach((item, index) => {
    const x = pad + (width * index) / Math.max(1, history.length - 1);
    const y = pad + height * (1 - Math.max(0, Math.min(1, item.resilienceIndex)));
    if (index === 0) ctx.moveTo(x, y);
    else ctx.lineTo(x, y);
  });
  ctx.strokeStyle = "#f87171";
  ctx.lineWidth = 2.4;
  ctx.stroke();

  history.forEach((item, index) => {
    const x = pad + (width * index) / Math.max(1, history.length - 1);
    const y = pad + height * (1 - Math.max(0, Math.min(1, item.resilienceIndex)));
    ctx.beginPath();
    ctx.arc(x, y, 3.4, 0, Math.PI * 2);
    ctx.fillStyle = index === 0 ? "#34d399" : "#f87171";
    ctx.fill();
  });

  ctx.fillStyle = "rgba(237, 243, 248, 0.74)";
  ctx.font = "12px Inter, sans-serif";
  ctx.fillText("1.0", 4, pad + 4);
  ctx.fillText("0.5", 4, pad + height * 0.5 + 4);
}

function renderPipeline() {
  const { assets, phases } = state.pipeline;
  els.satelliteLayer.src = assets.satellite;
  els.maskLayer.src = assets.mask;
  els.occludedLayer.src = assets.occluded;
  els.healedLayer.src = assets.healed;
  els.maskLayer.style.opacity = els.maskOpacity.value;
  els.occludedLayer.style.opacity = els.occlusionOpacity.value;
  els.healedLayer.style.opacity = els.healedOpacity.value;

  els.phaseList.innerHTML = phases
    .map(
      (phase) => `
        <article class="phase-card">
          <strong>${phase.title}</strong>
          <h3>${phase.name}</h3>
          <p>${phase.goal}</p>
          <ul>${phase.methods.map((item) => `<li>${item}</li>`).join("")}</ul>
        </article>
      `,
    )
    .join("");
}

function renderModel() {
  els.metricList.innerHTML = state.pipeline.metrics
    .map(
      (metric) => `
      <article>
        <h3>${metric.name}</h3>
        <p>${metric.description}</p>
      </article>
    `,
    )
    .join("");
}

function formatMeters(meters) {
  if (meters >= 1000) return `${(meters / 1000).toFixed(2)} km`;
  return `${Math.round(meters)} m`;
}

function signed(value) {
  const rounded = value.toFixed(1);
  return value >= 0 ? `+${rounded}` : rounded;
}

function titleCase(value) {
  return value.charAt(0).toUpperCase() + value.slice(1);
}

function toast(message) {
  els.toast = els.toast || document.getElementById("toast");
  els.toast.textContent = message;
  els.toast.hidden = false;
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => {
    els.toast.hidden = true;
  }, 2200);
}
