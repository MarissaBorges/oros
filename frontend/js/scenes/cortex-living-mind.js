/** Cortex — Living Mind V1.1 (faithful to OROS_Cortex_Living_Mind_V11.html, strictly read-only). */

import { apiGet } from "../api-client.js";

export const CORTEX_REGIONS = Object.freeze([
  ["cognitive", "Cognitive", -0.75, 0.25, 0.35],
  ["executive", "Executive", 0.25, 0.42, 0.55],
  ["autonomous", "Autonomous", 0.75, 0.05, 0.35],
  ["memory", "Memory", -0.3, 0.4, -0.55],
  ["exploratory", "Exploratory", -0.75, -0.15, -0.35],
  ["project", "Project", 0.45, 0.05, -0.55],
  ["guardian", "Guardian", 0, -0.4, 0.1],
  ["sensory", "Sensory", -0.2, -0.15, 0.6],
  ["neural_stem", "Neural Stem", 0.15, -0.65, 0],
]);

const CORTEX_MODES = Object.freeze(["whole", "split", "slice", "bands", "focus", "neurons"]);
const clamp = (v, a = 0, b = 1) => Math.max(a, Math.min(b, v));
const hash = (i) => { const v = Math.sin(i * 127.1 + 31.7) * 43758.5453; return v - Math.floor(v); };
const hex = (v) => Math.round(clamp(v) * 255).toString(16).padStart(2, "0");

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text != null) node.textContent = String(text);
  return node;
}

export function mapCortexPayload(dataOrScene) {
  const data = dataOrScene?.data || dataOrScene || {};
  const ops = (Array.isArray(data.operations) ? data.operations : [])
    .filter((o) => o && typeof o === "object" && o.id)
    .map((o) => ({
      id: String(o.id),
      region: String(o.region || "unknown"),
      title: String(o.title || "Operação"),
      state: String(o.state || "unknown"),
      kind: String(o.kind || "operation"),
      provenance: String(o.provenance || "oros"),
      timestamp: String(o.timestamp || ""),
    }));
  const components = (Array.isArray(data.components) ? data.components : [])
    .filter((c) => c && typeof c === "object" && c.id)
    .map((c) => ({
      id: String(c.id),
      region: String(c.region || "unknown"),
      kind: String(c.kind || "subsystem"),
      label: String(c.label || c.id),
      domain: String(c.domain || ""),
      permission: String(c.permission || ""),
      state: String(c.state || "available"),
    }));
  const componentIds = new Set(components.map((c) => c.id));
  const relations = (Array.isArray(data.structural_relations) ? data.structural_relations : [])
    .filter((r) => r && componentIds.has(String(r.from)) && componentIds.has(String(r.to)))
    .map((r) => ({ from: String(r.from), to: String(r.to), kind: String(r.kind || "link") }));
  return {
    availability: data.availability || (ops.length || components.length ? "available" : "empty"),
    revision: Number(data.revision || 0),
    components,
    relations,
    operations: ops,
  };
}

function buildRealGraph(components, relations) {
  const byRegion = new Map();
  components.forEach((c) => {
    if (!byRegion.has(c.region)) byRegion.set(c.region, []);
    byRegion.get(c.region).push(c);
  });
  const nodes = [];
  const nodeIndex = new Map();
  byRegion.forEach((list, regId) => {
    const areaIdx = Math.max(0, CORTEX_REGIONS.findIndex((a) => a[0] === regId));
    const area = CORTEX_REGIONS[areaIdx] || CORTEX_REGIONS[0];
    const n = list.length;
    list.forEach((c, idx) => {
      const phi = Math.acos(1 - (2 * (idx + 0.5)) / Math.max(1, n));
      const theta = Math.PI * (1 + Math.sqrt(5)) * idx;
      const spread = c.kind === "capability" ? 0.34 : 0.22;
      const r = n === 1 ? 0 : spread * (0.45 + 0.55 * Math.cbrt((idx + 1) / n));
      const node = {
        ...c,
        area: areaIdx,
        x: area[2] + Math.sin(phi) * Math.cos(theta) * r,
        y: area[3] + Math.cos(phi) * r * 0.85,
        z: area[4] + Math.sin(phi) * Math.sin(theta) * r,
      };
      nodeIndex.set(c.id, nodes.length);
      nodes.push(node);
    });
  });
  const edges = [];
  relations.forEach((rel) => {
    const i = nodeIndex.get(rel.from);
    const j = nodeIndex.get(rel.to);
    if (i !== undefined && j !== undefined) edges.push([i, j, rel.kind]);
  });
  return { nodes, edges };
}

function buildBrainGeometry() {
  const pts = [];
  const edges = [];
  const nearest = (x, y, z) => {
    let best = Infinity; let id = 0;
    CORTEX_REGIONS.forEach((a, i) => {
      const d = (x - a[2]) ** 2 + (y - a[3]) ** 2 + (z - a[4]) ** 2;
      if (d < best) { best = d; id = i; }
    });
    return id;
  };
  const add = (x, y, z, i) => pts.push({ x, y, z, area: nearest(x, y, z), seed: hash(i + 9000) });
  // Compact density preserves exact 3D silhouette with crisp frame times.
  for (let i = 0; i < 1400; i++) {
    const th = hash(i * 3) * Math.PI * 2;
    const ph = Math.acos(2 * hash(i * 3 + 1) - 1);
    const r = 0.76 + 0.24 * hash(i * 3 + 2);
    const fold = 1 + 0.065 * Math.sin(th * 15 + ph * 9) + 0.035 * Math.cos(ph * 23 - th * 7);
    const x = Math.sin(ph) * Math.cos(th) * 1.24 * r * fold;
    let y = Math.cos(ph) * 0.76 * r * fold;
    let z = Math.sin(ph) * Math.sin(th) * 0.83 * r * fold;
    y += 0.12 * Math.cos(x * 1.8);
    z = Math.sign(z || 1) * (0.055 + Math.abs(z) * 0.94);
    add(x, y, z, i);
  }
  for (let i = 0; i < 200; i++) {
    const th = hash(i + 5000) * Math.PI * 2;
    const ph = Math.acos(2 * hash(i + 6000) - 1);
    const r = Math.cbrt(hash(i + 7000));
    add(0.65 + Math.sin(ph) * Math.cos(th) * 0.43 * r, -0.53 + Math.cos(ph) * 0.3 * r, Math.sin(ph) * Math.sin(th) * 0.49 * r, i + 1400);
  }
  for (let i = 0; i < 80; i++) {
    const th = hash(i + 8000) * Math.PI * 2;
    add(0.23 + Math.cos(th) * 0.1, -0.55 - hash(i + 8100) * 0.45, Math.sin(th) * 0.12, i + 1600);
  }
  for (let i = 0; i < pts.length; i++) {
    const p = pts[i]; const near = [];
    for (let j = i + 1; j < pts.length; j += 2) {
      const q = pts[j];
      const d = (p.x - q.x) ** 2 + (p.y - q.y) ** 2 + (p.z - q.z) ** 2;
      if (d < 0.032) near.push([j, d]);
    }
    near.sort((a, b) => a[1] - b[1]);
    near.slice(0, 2).forEach((n) => edges.push([i, n[0]]));
  }
  return { pts, edges };
}

export function createCortexLivingMindScene() {
  let root = null;
  let canvas = null;
  let g = null;
  let tagEl = null;
  let titleEl = null;
  let summaryEl = null;
  let detailEl = null;
  let scope = null;

  let geom = null;
  let graph = { nodes: [], edges: [] };
  let model = mapCortexPayload({});
  let seenIds = new Set();
  let mode = "whole";
  let region = "all";
  let paused = false;
  let t = 0;
  let last = 0;
  let raf = 0;
  let W = 1;
  let H = 1;
  let angle = 0.4;
  let pitch = 0.12;
  let scale = 1;
  let zoomPct = 100;
  let split = 0;
  let cut = 0;
  let tx = 0;
  let ty = 0;
  let tz = 0;
  let drag = null;
  let A = "#38bdf8";
  let B = "#a855f7";

  const reduced = () => typeof matchMedia === "function" && matchMedia("(prefers-reduced-motion: reduce)").matches;
  const stateColor = (s) => ({ processing: A, delegating: B, awaiting_intervention: "#fbbf24", completed: "#34d399", failed: "#ef4444", cancelled: "#64748b", stale: "#94a3b8", available: "#8195ab", unknown: "#64748b" })[s] || "#64748b";

  function refreshTheme(css) {
    const s = css || (typeof getComputedStyle === "function" && typeof document !== "undefined" ? getComputedStyle(document.documentElement) : null);
    if (!s) return;
    A = s.getPropertyValue?.("--accent-hex")?.trim() || "#38bdf8";
    B = s.getPropertyValue?.("--secondary-hex")?.trim() || "#a855f7";
  }

  function resize() {
    if (!canvas || !g) return;
    const cw = canvas.clientWidth;
    const ch = canvas.clientHeight;
    if (!cw || !ch) return;
    W = cw; H = ch;
    const d = Math.min(typeof devicePixelRatio === "number" ? devicePixelRatio : 1, 1.5);
    canvas.width = W * d; canvas.height = H * d;
    g.setTransform(d, 0, 0, d, 0, 0);
  }

  function updateUI() {
    const found = CORTEX_REGIONS.find((a) => a[0] === region);
    const list = model.operations.filter((o) => region === "all" || o.region === region);
    const comps = model.components.filter((c) => region === "all" || c.region === region);
    const caps = comps.filter((c) => c.kind === "capability");
    const subs = comps.filter((c) => c.kind !== "capability");
    if (titleEl) titleEl.textContent = found ? found[1] : "Arquitetura real do O.R.O.S.";
    if (summaryEl) {
      const active = list.filter((o) => o.state === "processing" || o.state === "delegating").length;
      const waiting = list.filter((o) => o.state === "awaiting_intervention").length;
      summaryEl.textContent = model.availability === "unavailable"
        ? "Telemetria indisponível (nenhuma operação simulada)."
        : `${subs.length} subsistema(s) · ${caps.length} capacidade(s) · ${model.relations.length} ligação(ões) reais · ${active} em execução · ${waiting} aguardando`;
    }
    if (tagEl) {
      tagEl.textContent = ({ whole: "NEURAL OVERVIEW", split: "HEMISPHERIC EXPANSION", slice: "NEURAL TOMOGRAPHY", bands: "TOMOGRAPHIC REVEAL", focus: "COGNITIVE DIVE", neurons: "REAL TOPOLOGY" })[mode] || "NEURAL OVERVIEW";
    }
    if (detailEl) {
      detailEl.replaceChildren();
      detailEl.hidden = !found;
      if (found) {
        detailEl.appendChild(el("h2", "", found[1]));
        if (subs.length) {
          detailEl.appendChild(el("small", "", `SUBSISTEMAS (${subs.length})`));
          subs.slice(0, 10).forEach((c) => {
            const p = el("p", "", c.label);
            p.style.color = "#dce9f5";
            detailEl.appendChild(p);
          });
        }
        if (caps.length) {
          detailEl.appendChild(el("small", "", `CAPACIDADES (${caps.length})`));
          caps.slice(0, 14).forEach((c) => {
            const badge = c.permission ? ` [${c.permission}]` : "";
            const p = el("p", "", `${c.label}${badge}`);
            p.style.color = A;
            detailEl.appendChild(p);
          });
        }
        detailEl.appendChild(el("small", "", `ATIVIDADE OBSERVADA (${list.length})`));
        if (!list.length) {
          detailEl.appendChild(el("p", "", "Nenhuma operação observada nesta região."));
        } else {
          list.slice(0, 8).forEach((o) => {
            const p = el("p", "", `${o.title} · ${o.state}`);
            p.style.color = stateColor(o.state);
            detailEl.appendChild(p);
          });
        }
      }
    }
  }

  async function resyncSnapshot() {
    try {
      const res = await apiGet("/api/events/cortex/snapshot");
      if (res?.cortex) {
        model = mapCortexPayload(res.cortex);
        graph = buildRealGraph(model.components, model.relations);
        seenIds = new Set(model.operations.map((o) => o.id));
        updateUI();
      }
    } catch { /* Preserve last verified snapshot. */ }
  }

  function frame(now) {
    raf = 0;
    const dt = last ? Math.min(0.05, (now - last) / 1000) : 0;
    last = now;
    if (!paused) t += dt;
    const isReduced = reduced();
    const T = isReduced ? 10 : t;
    const k = isReduced ? 1 : 1 - Math.exp(-dt * 3);
    const f = CORTEX_REGIONS.find((a) => a[0] === region);
    const focused = Boolean(f && (mode === "focus" || mode === "neurons"));
    const targetScale = mode === "neurons" ? 2.2 : mode === "focus" ? 1.6 : 1;
    scale += ((targetScale * zoomPct) / 100 - scale) * k;
    split += ((mode === "split" ? 0.65 : 0) - split) * k;
    cut += ((mode === "slice" ? 1 : 0) - cut) * k;
    tx += ((focused ? f[2] : 0) - tx) * k;
    ty += ((focused ? f[3] : 0) - ty) * k;
    tz += ((focused ? f[4] : 0) - tz) * k;
    if (!paused && !isReduced && !drag) angle += dt * 0.055;

    if (g && geom && W && H) {
      const intro = clamp(T / 2.4);
      const cx = W * (focused ? 0.36 : 0.5);
      const cy = H * 0.44;
      const sz = Math.min(W * 0.25, H * 0.36) * scale;
      const cs = Math.cos(angle); const sn = Math.sin(angle);
      const project = (p) => {
        let x = p.x - tx; let y = p.y - ty; let z = p.z - tz;
        z += Math.sign(p.z) * split;
        if (mode === "bands") z += Math.round(p.z / 0.23) * 0.13;
        const X = x * cs + z * sn; const Z = -x * sn + z * cs;
        const Y = y * Math.cos(pitch) - Z * Math.sin(pitch);
        const D = 3.8 / (3.8 - Z * 0.45);
        return [cx + X * sz * D, cy - Y * sz * D, Z];
      };
      const pointOp = (p) => {
        const v = region === "all" || CORTEX_REGIONS[p.area]?.[0] === region ? 1 : focused ? 0.06 : 0.2;
        return v * (1 - cut * (1 - Math.exp(-((p.z) ** 2) * 85))) * intro;
      };

      g.fillStyle = "#02040a"; g.fillRect(0, 0, W, H);
      const pr = geom.pts.map(project);
      g.globalCompositeOperation = "lighter";
      // Subtle ambient brain silhouette (context only, never fake architecture).
      g.lineWidth = 0.5;
      for (const [i, j] of geom.edges) {
        const op = Math.min(pointOp(geom.pts[i]), pointOp(geom.pts[j]));
        if (op < 0.02) continue;
        g.strokeStyle = `${geom.pts[i].area % 3 ? A : B}${hex(op * 0.045)}`;
        g.beginPath(); g.moveTo(pr[i][0], pr[i][1]); g.lineTo(pr[j][0], pr[j][1]); g.stroke();
      }
      for (let i = 0; i < geom.pts.length; i++) {
        const op = pointOp(geom.pts[i]);
        if (op < 0.02) continue;
        const q = pr[i];
        g.fillStyle = `${geom.pts[i].area % 3 ? A : B}${hex(op * (0.09 + 0.18 * clamp((q[2] + 1) / 2)))}`;
        g.beginPath(); g.arc(q[0], q[1], 0.55 + clamp((q[2] + 1) / 2) * 0.55, 0, Math.PI * 2); g.fill();
      }

      // Real OROS architecture: actual subsystems, registered capabilities, and verified relations.
      const gpr = graph.nodes.map(project);
      const nodeVisible = (n) => region === "all" || n.region === region;
      g.lineWidth = 1.0;
      for (let eIdx = 0; eIdx < graph.edges.length; eIdx++) {
        const [i, j, kind] = graph.edges[eIdx];
        const na = graph.nodes[i];
        const nb = graph.nodes[j];
        const match = nodeVisible(na) || nodeVisible(nb);
        const edgeCol = kind === "guards" ? "#fbbf24" : kind === "executes" ? B : A;
        const alpha = (match ? 0.42 : 0.06) * intro;
        g.strokeStyle = `${edgeCol}${hex(alpha)}`;
        g.beginPath(); g.moveTo(gpr[i][0], gpr[i][1]); g.lineTo(gpr[j][0], gpr[j][1]); g.stroke();
        if (match && !isReduced) {
          const u = (T * 0.35 + eIdx * 0.19) % 1;
          const px = gpr[i][0] + (gpr[j][0] - gpr[i][0]) * u;
          const py = gpr[i][1] + (gpr[j][1] - gpr[i][1]) * u;
          g.fillStyle = `${edgeCol}${hex(0.75 * intro)}`;
          g.beginPath(); g.arc(px, py, 1.5, 0, Math.PI * 2); g.fill();
        }
      }

      g.font = "10px monospace";
      for (let i = 0; i < graph.nodes.length; i++) {
        const n = graph.nodes[i];
        const q = gpr[i];
        const match = nodeVisible(n);
        const op = (match ? 0.92 : 0.14) * intro;
        const isCap = n.kind === "capability";
        const col = isCap ? (n.permission === "P3" || n.permission === "P2" ? "#fbbf24" : B) : A;
        const r = (isCap ? 2.6 : 4.0) * (mode === "neurons" ? 1.4 : 1);
        g.fillStyle = `${col}${hex(op)}`;
        g.beginPath(); g.arc(q[0], q[1], r, 0, Math.PI * 2); g.fill();
        const showLabel = (region !== "all" && match) || mode === "neurons" || (mode === "focus" && match) || (region === "all" && ["orchestrator", "event_bus", "execution_gateway", "knowledge_retriever", "event_runner", "approval_manager", "voice_runtime", "spector_agents", "research_mode"].includes(n.id));
        if (showLabel) {
          g.fillStyle = `#e6f1fc${hex(op)}`;
          g.fillText(n.label, q[0] + r + 5, q[1] + 3);
        }
      }

      // Render strictly real observed operations.
      const visible = model.operations.filter((o) => region === "all" || o.region === region);
      visible.forEach((o, i) => {
        const area = CORTEX_REGIONS.find((a) => a[0] === o.region);
        if (!area) return;
        const p = project({ x: area[2] + (hash(i + 99) - 0.5) * 0.25, y: area[3] + (hash(i + 199) - 0.5) * 0.25, z: area[4] + (hash(i + 299) - 0.5) * 0.25 });
        const col = stateColor(o.state);
        const pulse = !isReduced && (o.state === "processing" || o.state === "delegating") ? 1 + 0.35 * Math.sin(T * 5 + i) : 1;
        g.fillStyle = col; g.beginPath(); g.arc(p[0], p[1], 3.2 * pulse, 0, Math.PI * 2); g.fill();
      });
      g.globalCompositeOperation = "source-over";
    }

    if (root && typeof document !== "undefined" && !document.hidden) {
      raf = requestAnimationFrame(frame);
      scope?.trackRaf(raf);
    }
  }

  function start() {
    if (!raf && typeof requestAnimationFrame === "function" && (typeof document === "undefined" || !document.hidden)) {
      last = 0;
      raf = requestAnimationFrame(frame);
      scope?.trackRaf(raf);
    }
  }

  return {
    mount(container, ctx = {}) {
      scope = ctx.scope || null;
      paused = false; t = 0; mode = "whole"; region = "all";
      geom = geom || buildBrainGeometry();
      model = mapCortexPayload(ctx.scene);
      graph = buildRealGraph(model.components, model.relations);
      seenIds = new Set(model.operations.map((o) => o.id));
      refreshTheme(ctx.theme);

      root = el("section", "evt-cortex");
      canvas = el("canvas", "evt-cortex-canvas");
      g = canvas.getContext?.("2d") || null;
      scope?.trackCanvas(canvas);

      const header = el("header", "evt-cortex-head");
      header.appendChild(document.createTextNode("O.R.O.S. / CORTEX "));
      header.appendChild(el("span", "", "COGNITIVE OBSERVATORY · READ-ONLY"));

      const main = el("div", "evt-cortex-main");
      tagEl = el("small", "", "NEURAL OVERVIEW");
      titleEl = el("h1", "", "Inteligência em atividade");
      summaryEl = el("p", "", "");
      main.append(tagEl, titleEl, summaryEl);

      detailEl = el("aside", "evt-cortex-detail");
      detailEl.hidden = true;

      const nav = el("nav", "evt-cortex-nav");
      const modeSel = document.createElement("select");
      modeSel.setAttribute("aria-label", "Visualização");
      [["whole", "Cérebro completo"], ["split", "Hemisférios"], ["slice", "Banda neural"], ["bands", "Bandas separadas"], ["focus", "Foco regional"], ["neurons", "Neurônios"]].forEach(([v, lbl]) => {
        const opt = el("option", "", lbl); opt.value = v; modeSel.appendChild(opt);
      });
      modeSel.onchange = (e) => {
        if (!CORTEX_MODES.includes(e.target.value)) return;
        mode = e.target.value;
        if ((mode === "focus" || mode === "neurons") && region === "all") region = "executive";
        updateUI();
      };
      const regionSel = document.createElement("select");
      regionSel.setAttribute("aria-label", "Região");
      [["all", "Todas as regiões"], ...CORTEX_REGIONS.map(([id, lbl]) => [id, lbl])].forEach(([v, lbl]) => {
        const opt = el("option", "", lbl); opt.value = v; regionSel.appendChild(opt);
      });
      regionSel.onchange = (e) => { region = e.target.value; mode = region === "all" ? "whole" : "focus"; modeSel.value = mode; updateUI(); };
      const resetBtn = el("button", "", "Visão geral"); resetBtn.type = "button";
      resetBtn.onclick = () => { region = "all"; mode = "whole"; regionSel.value = "all"; modeSel.value = "whole"; updateUI(); };
      nav.append(modeSel, regionSel, resetBtn);

      root.append(canvas, header, main, detailEl, nav);
      container.replaceChildren(root);

      scope?.trackListener(canvas, "pointerdown", (e) => { drag = { x: e.clientX, y: e.clientY }; });
      scope?.trackListener(canvas, "pointermove", (e) => {
        if (!drag) return;
        angle += (e.clientX - drag.x) * 0.008;
        pitch = clamp(pitch + (e.clientY - drag.y) * 0.005, -1.4, 1.4);
        drag = { x: e.clientX, y: e.clientY };
      });
      scope?.trackListener(canvas, "pointerup", () => { drag = null; });
      scope?.trackListener(canvas, "wheel", (e) => { e.preventDefault(); zoomPct = clamp(zoomPct - Math.sign(e.deltaY) * 10, 60, 220); }, { passive: false });
      if (typeof ResizeObserver === "function") {
        const ro = new ResizeObserver(resize);
        ro.observe(root);
        scope?.trackObserver(ro);
      }
      if (typeof EventSource === "function") {
        const es = new EventSource("/api/observability/events/stream");
        es.onmessage = (ev) => {
          let msg;
          try { msg = JSON.parse(ev.data); } catch { return; }
          if (msg.type === "connected" && msg.resync_required) { resyncSnapshot(); return; }
          if (msg.id && seenIds.has(msg.id)) return;
          if (msg.id) {
            seenIds.add(msg.id);
            if (seenIds.size > 500) seenIds.clear();
            model.operations.unshift({
              id: String(msg.id),
              region: String(msg.source || "neural_stem").toLowerCase(),
              title: String(msg.event_type || "event"),
              state: String(msg.payload?.status || "processing"),
              kind: "event",
              provenance: "event_bus",
              timestamp: String(msg.timestamp || ""),
            });
            if (model.operations.length > 80) model.operations.length = 80;
            model.availability = "available";
            updateUI();
          }
        };
        scope?.trackSubscription(es);
      }
      resize();
      updateUI();
      start();
    },
    enter() {},
    update(scene, ctx = {}) {
      model = mapCortexPayload(scene);
      graph = buildRealGraph(model.components, model.relations);
      seenIds = new Set(model.operations.map((o) => o.id));
      if (ctx.theme) refreshTheme(ctx.theme);
      updateUI();
    },
    refreshTheme,
    updateTheme: refreshTheme,
    pause() { paused = true; },
    resume() { paused = false; start(); },
    exit() { if (raf && typeof cancelAnimationFrame === "function") cancelAnimationFrame(raf); raf = 0; },
    destroy() { if (raf && typeof cancelAnimationFrame === "function") cancelAnimationFrame(raf); raf = 0; paused = false; root = null; canvas = null; g = null; scope = null; },
  };
}
