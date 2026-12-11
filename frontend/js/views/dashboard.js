/* Module 01: Dashboard & Shell (Núcleo oficial + Card de Boas-Vindas Customizável + Layouts & Ordem) */

import { apiGet, apiPost } from "../api-client.js";
import { createVaultClient } from "../vault-client.js";
import { mountLuminousOrb as mountOrosCore } from "../luminous-orb.js";
import { LIFE_STATES } from "../life-state.js";
import { animateViewEntrance, updateFlipClock, VIEW_ENTRANCE_STYLES, CARD_HOVER_MODES } from "../motion.js";
import { typewriteOnce, typeCycle, scrambleReveal, countUpNumber } from "../text-fx.js";

function greetingForNow(dc) {
  if (dc?.greetingMode === "custom" && dc.customGreeting?.trim()) {
    return dc.customGreeting.trim();
  }
  const h = new Date().getHours();
  if (h < 12) return "Bom dia";
  if (h < 18) return "Boa tarde";
  return "Boa noite";
}

function formatClock() {
  const now = new Date();
  const pad = (n) => String(n).padStart(2, "0");
  return `${pad(now.getHours())}:${pad(now.getMinutes())}:${pad(now.getSeconds())}`;
}

function attachDashboardLayoutEditor(grid, store, availableWidgets, shell) {
  const COLS = 12;
  const setCursor = (value) => { if (document.body) document.body.style.cursor = value; };
  const getGridRoot = () => document.body?.querySelector("[data-dashboard-grid]") || grid;
  const clone = (value) => JSON.parse(JSON.stringify(value ?? {}));
  const cleanKey = (key) => typeof key === "string" && availableWidgets.includes(key);
  const normalizeRect = (rect, fallback, key = "") => {
    const x = Math.max(0, Math.min(COLS - 1, Math.round(Number(rect?.x ?? fallback?.x ?? 0))));
    const y = Math.max(0, Math.round(Number(rect?.y ?? fallback?.y ?? 0)));
    const w = Math.max(1, Math.min(COLS - x, Math.round(Number(rect?.w ?? fallback?.w ?? 4))));
    const h = Math.max(1, Math.round(Number(rect?.h ?? fallback?.h ?? 2)));
    return { x, y, w, h };
  };
  const defaultRects = () => {
    const rects = {};
    let x = 0, y = 0;
    availableWidgets.forEach((key, index) => {
      let w = 12, h = 2;
      if (index === 0) { w = 12; h = 2; }
      else if (index === 1) { w = 8; h = 2; }
      else if (index === 2) { w = 4; h = 2; }
      else if (index === 3) { w = 6; h = 2; }
      else if (index === 4) { w = 6; h = 2; }
      else { w = 4; h = 2; }
      if (x + w > COLS) { x = 0; y += 2; }
      rects[key] = { x, y, w, h };
      x += w;
      if (x >= COLS) { x = 0; y += 2; }
    });
    return rects;
  };
  const readRects = () => {
    const saved = store.state.dashboardConfig?.layoutRects;
    const defaults = defaultRects();
    const rects = {};
    availableWidgets.forEach((key) => { rects[key] = normalizeRect(saved?.[key], defaults[key]); });
    return rects;
  };
  const persistRects = (rects) => store.updateDashboardConfig({ layout: "canvas", layoutPreset: "canvas", layoutRows: [], layoutRects: rects });
  const rectsFromRows = (rows) => {
    const rects = {};
    (Array.isArray(rows) ? rows : []).forEach((row, y) => {
      let x = 0;
      (Array.isArray(row?.widgets) ? row.widgets : []).filter(cleanKey).forEach((key) => {
        const w = Math.max(1, Math.round(Number(row?.weights?.[key]) || (row.widgets.length === 2 && row.widgets.indexOf(key) === 0 ? 100 - (row.split ?? 50) : row.widgets.length === 2 ? row.split ?? 50 : 100 / Math.max(1, row.widgets.length))));
        rects[key] = { x, y: y * 2, w: Math.max(1, Math.min(COLS - x, Math.round(w / 100 * COLS))), h: 2 };
        x += rects[key].w;
      });
    });
    return rects;
  };
  const ensureRects = () => {
    const saved = store.state.dashboardConfig?.layoutRects;
    if (saved && Object.keys(saved).length) return readRects();
    const fromRows = rectsFromRows(store.state.dashboardConfig?.layoutRows);
    if (Object.keys(fromRows).length) {
      const defaults = defaultRects();
      availableWidgets.forEach((key) => { if (!fromRows[key]) fromRows[key] = defaults[key]; });
      return fromRows;
    }
    return defaultRects();
  };
  const overlaps = (a, b) => a.x < b.x + b.w && a.x + a.w > b.x && a.y < b.y + b.h && a.y + a.h > b.y;
  const resolveCollisions = (rects, movingKey) => {
    const next = clone(rects);
    const placed = [];
    const keys = Object.keys(next).sort((a, b) => {
      if (a === movingKey) return -1;
      if (b === movingKey) return 1;
      return next[a].y - next[b].y || next[a].x - next[b].x;
    });
    keys.forEach((key) => {
      const rect = normalizeRect(next[key], null, key);
      let guard = 0;
      while (placed.some((other) => overlaps(rect, other.rect)) && guard++ < 500) rect.y += 1;
      next[key] = rect;
      placed.push({ key, rect });
    });
    return next;
  };
  const applyRects = (rects, root = getGridRoot()) => {
    root.querySelectorAll("[data-dashboard-card]").forEach((card) => {
      const key = card.dataset.dashboardCard;
      const rect = normalizeRect(rects[key], null, key);
      card.style.setProperty("--canvas-x", String(rect.x));
      card.style.setProperty("--canvas-y", String(rect.y));
      card.style.setProperty("--canvas-w", String(rect.w));
      card.style.setProperty("--canvas-h", String(rect.h));
      card.style.gridColumnStart = String(rect.x + 1);
      card.style.gridColumnEnd = String(rect.x + rect.w + 1);
      card.style.gridRowStart = String(rect.y + 1);
      card.style.gridRowEnd = String(rect.y + rect.h + 1);
      card.style.gridColumn = `${rect.x + 1} / ${rect.x + rect.w + 1}`;
      card.style.gridRow = `${rect.y + 1} / ${rect.y + rect.h + 1}`;
      card.dataset.cardX = String(rect.x); card.dataset.cardY = String(rect.y); card.dataset.cardW = String(rect.w); card.dataset.cardH = String(rect.h);
    });
  };
  let previewEl = null;
  const canvasMetrics = (root) => {
    const rootRect = root.getBoundingClientRect();
    const style = getComputedStyle(root);
    const gapX = parseFloat(style.columnGap) || 16;
    const gapY = parseFloat(style.rowGap) || 16;
    const cellW = Math.max(1, (root.clientWidth - gapX * (COLS - 1)) / COLS);
    const autoRow = parseFloat(style.gridAutoRows) || 92;
    const cellH = Math.max(1, autoRow);
    return { rootRect, gapX, gapY, cellW, cellH };
  };
  const showPreview = (root, rect, anchorCard = null) => {
    if (!previewEl) { previewEl = document.createElement("div"); previewEl.className = "dash-canvas-preview"; previewEl.setAttribute("aria-hidden", "true"); }
    (document.body || root).append(previewEl);
    let left, top, width, height;
    if (anchorCard) {
      const box = anchorCard.getBoundingClientRect();
      left = box.left;
      top = box.top;
      width = box.width;
      height = box.height;
    } else {
      const { rootRect, gapX, gapY, cellW, cellH } = canvasMetrics(root);
      const originX = rootRect.left + root.clientLeft;
      const originY = rootRect.top + root.clientTop;
      left = originX + rect.x * (cellW + gapX);
      top = originY + rect.y * (cellH + gapY);
      width = rect.w * cellW + (rect.w - 1) * gapX;
      height = rect.h * cellH + (rect.h - 1) * gapY;
    }
    previewEl.style.left = `${left}px`;
    previewEl.style.top = `${top}px`;
    previewEl.style.width = `${width}px`;
    previewEl.style.height = `${height}px`;
    previewEl.classList.add("is-visible");
  };
  const hidePreview = () => previewEl?.classList.remove("is-visible");
  const pointToCell = (root, clientX, clientY) => {
    const { rootRect, gapX, gapY, cellW, cellH } = canvasMetrics(root);
    const originX = rootRect.left + root.clientLeft;
    const originY = rootRect.top + root.clientTop;
    return {
      x: Math.max(0, Math.min(COLS - 1, Math.floor((clientX - originX) / (cellW + gapX)))),
      y: Math.max(0, Math.floor((clientY - originY) / (cellH + gapY))),
    };
  };
  const cleanupListeners = [];
  const listen = (target, name, fn, options) => { target.addEventListener(name, fn, options); cleanupListeners.push(() => target.removeEventListener(name, fn, options)); };
  let raf = null;

  const startResize = (handle, pointer) => {
    const card = handle.closest("[data-dashboard-card]");
    if (!card) return;
    const key = card.dataset.dashboardCard;
    const dir = handle.dataset.canvasResize || "e";
    const root = getGridRoot();
    const startRects = ensureRects();
    const startRect = normalizeRect(startRects[key]);
    const start = { x: pointer.clientX, y: pointer.clientY };
    let latest = clone(startRects);
    const move = (event) => {
        const cell = pointToCell(root, event.clientX, event.clientY);
        const startCell = pointToCell(root, start.x, start.y);
        const dx = cell.x - startCell.x;
        const dy = cell.y - startCell.y;
        let rect = { ...startRect };
        if (dir.includes("e")) rect.w = Math.max(1, Math.min(COLS - rect.x, startRect.w + dx));
        if (dir.includes("s")) rect.h = Math.max(1, startRect.h + dy);
        if (dir.includes("w")) { const nx = Math.max(0, Math.min(startRect.x + startRect.w - 1, startRect.x + dx)); rect.w = startRect.x + startRect.w - nx; rect.x = nx; }
        if (dir.includes("n")) { const ny = Math.max(0, Math.min(startRect.y + startRect.h - 1, startRect.y + dy)); rect.h = startRect.y + startRect.h - ny; rect.y = ny; }
        rect = normalizeRect(rect, null, key);
        latest = resolveCollisions({ ...startRects, [key]: rect }, key);
        applyRects(latest, root);
        showPreview(root, latest[key], card);
    };
    const finish = () => {
      if (raf) cancelAnimationFrame(raf);
      hidePreview();
      persistRects(latest);
      document.removeEventListener("pointermove", move);
      document.removeEventListener("pointerup", finish);
      document.removeEventListener("pointercancel", cleanup);
      setCursor("");
    };
    const cleanup = () => {
      if (raf) cancelAnimationFrame(raf);
      hidePreview();
      document.removeEventListener("pointermove", move);
      document.removeEventListener("pointerup", finish);
      document.removeEventListener("pointercancel", cleanup);
      setCursor("");
    };
    setCursor(dir.includes("n") || dir.includes("s") ? "ns-resize" : "ew-resize");
    try { handle.setPointerCapture(pointer.pointerId); } catch {}
    document.addEventListener("pointermove", move);
    document.addEventListener("pointerup", finish);
    document.addEventListener("pointercancel", cleanup);
  };

  const startDrag = (grip, pointer) => {
    const card = grip.closest("[data-dashboard-card]");
    if (!card) return;
    const key = card.dataset.dashboardCard;
    const root = getGridRoot();
    const startRects = ensureRects();
    const startRect = normalizeRect(startRects[key]);
    const startCell = pointToCell(root, pointer.clientX, pointer.clientY);
    const grabOffset = { x: startCell.x - startRect.x, y: startCell.y - startRect.y };
    let latest = clone(startRects);
    let dragging = false;
    const move = (event) => {
      if (!dragging && Math.hypot(event.clientX - pointer.clientX, event.clientY - pointer.clientY) < 6) return;
      dragging = true;
      const cell = pointToCell(root, event.clientX, event.clientY);
      const desired = normalizeRect({ ...startRect, x: Math.max(0, Math.min(COLS - startRect.w, cell.x - grabOffset.x)), y: Math.max(0, cell.y - grabOffset.y) });
      latest = resolveCollisions({ ...startRects, [key]: desired }, key);
      card.style.visibility = "hidden";
      applyRects(latest, root);
      showPreview(root, latest[key], card);
      setCursor("grabbing");
    };
    const finish = () => {
      if (raf) cancelAnimationFrame(raf);
      hidePreview();
      card.style.visibility = "";
      if (dragging) persistRects(latest);
      document.removeEventListener("pointermove", move);
      document.removeEventListener("pointerup", finish);
      document.removeEventListener("pointercancel", cleanup);
      setCursor("");
    };
    const cleanup = () => {
      if (raf) cancelAnimationFrame(raf);
      hidePreview();
      card.style.visibility = "";
      document.removeEventListener("pointermove", move);
      document.removeEventListener("pointerup", finish);
      document.removeEventListener("pointercancel", cleanup);
      setCursor("");
    };
    try { grip.setPointerCapture(pointer.pointerId); } catch {}
    document.addEventListener("pointermove", move);
    document.addEventListener("pointerup", finish);
    document.addEventListener("pointercancel", cleanup);
  };

  applyRects(ensureRects());
  const onPointerDown = (event) => {
    if (!grid.contains(event.target)) return;
    const resize = event.target.closest("[data-canvas-resize]");
    if (resize) { event.preventDefault(); event.stopPropagation(); startResize(resize, event); return; }
    const grip = event.target.closest("[data-card-drag]") || event.target.closest("[data-dashboard-card]");
    if (!grip) return;
    event.preventDefault(); event.stopPropagation();
    startDrag(grip, event);
  };
  listen(document, "pointerdown", onPointerDown, true);
  return () => {
    cleanupListeners.forEach((fn) => fn());
    if (raf) cancelAnimationFrame(raf);
    previewEl?.remove(); previewEl = null;
    document.querySelectorAll(".dash-layout-drag-ghost, .dash-layout-placeholder, .dash-layout-preset-marker").forEach((el) => el.remove());
  };
}

export function render(container, { store, lifeState, shell, esc }) {
  let coreCtrl = null;
  let unsubStore = null;
  let unsubLife = null;
  let widgetMenuOpen = false;
  let visualModalOpen = false;
  let layoutEditMode = false;
  let layoutEditCleaning = null;
  let connectionResizeObserver = null;
  let replyTimer = null;
  let clockTimer = null;
  let fxCleanups = [];
  const vaultClient = createVaultClient();
  let dashboardData = {
    tasks: [], projects: [], notes: [], vaultLinks: null,
    taskCount: null, pendingApprovals: null, runningTasks: null,
    projectCount: null, automationCount: null, vaultCount: null,
    vaultConnected: false, loading: true,
  };

  container.innerHTML = "";
  const stageEl = document.createElement("div");
  stageEl.style.display = "flex";
  stageEl.style.flexDirection = "column";
  stageEl.style.gap = "var(--space-5)";
  const modalSlot = document.createElement("div");
  container.appendChild(stageEl);
  container.appendChild(modalSlot);

  function clearTextFx() {
    fxCleanups.forEach((fn) => fn?.());
    fxCleanups = [];
  }

  function draw() {
    clearInterval(clockTimer);
    clearTextFx();
    const s = store.state;
    const dc = s.dashboardConfig || {};
    const curLife = lifeState.getState();
    const lifeMeta = LIFE_STATES[curLife] || LIFE_STATES.idle;
    const tasks = dashboardData.tasks;
    const projects = dashboardData.projects;
    const notes = dashboardData.notes;
    const pulseEvents = [];
    const pendingApprovals = tasks.filter((t) => t.state === "awaiting_approval");
    const runningTasks = tasks.filter((t) => t.state === "running");
    const pendingLabel = dashboardData.loading ? "…" : dashboardData.pendingApprovals ?? "—";
    const runningLabel = dashboardData.loading ? "…" : dashboardData.runningTasks ?? "—";
    const projectCountLabel = dashboardData.loading ? "…" : dashboardData.projectCount ?? "—";
    const vaultCountLabel = dashboardData.loading ? "…" : dashboardData.vaultCount ?? "—";
    const w = s.dashboardWidgets;
    const hw = s.hardware;
    const pct = (value, total) => Number.isFinite(value) && Number.isFinite(total) && total > 0 ? Math.round(value * 100 / total) : null;
    const shown = (value, suffix = "") => Number.isFinite(value) ? `${value}${suffix}` : "—";
    const colorStyle = lifeMeta.color ? `color:${lifeMeta.color}` : "color:var(--accent)";

    const layout = dc.layout || "cockpit";
    const welcomeStyle = dc.welcomeStyle || "jarvis-cockpit";
    const blockStyle = dc.blockStyle || "default";
    const operatorName = dc.operatorName || "Senhor";
    const greeting = greetingForNow(dc);
    const todayPretty = new Date().toLocaleDateString("pt-BR", { weekday: "long", day: "numeric", month: "long" });
    const subtitle =
      dc.subtitle?.trim()
        ? dc.subtitle.trim()
        : welcomeStyle === "terminal-shell"
          ? todayPretty
          : dashboardData.loading
            ? "Sincronizando dados reais do sistema…"
            : `${runningLabel} tarefas em execução, ${pendingLabel} aprovações Guardian aguardando sua decisão e ${projectCountLabel} workspaces monitorados.`;

    const widgetOrder = Array.isArray(dc.widgetOrder)
      ? dc.widgetOrder.filter((key) => key !== "focus" && key !== "notifications")
      : [
          "welcome",
          "overview",
          "telemetry_rings",
          "weekly_goal",
          "quick_actions",
          "knowledge_vault",
          "projects",
          "health",
          "pulse",
          "suggestion",
          "quick_terminal",
          "recent_chats",
        ];
    const dashboardWidgetKeys = widgetOrder.filter((key) => w[key] !== false);
    const cleanRows = (source) =>
      (Array.isArray(source) ? source : [])
        .map((row) => {
          const widgets = [...new Set((Array.isArray(row?.widgets) ? row.widgets : []).filter((key) => dashboardWidgetKeys.includes(key)))]
            .map((key) => ({ key, weight: Math.max(10, Math.min(300, Number(row.weights?.[key]) || 100)) }));
          const split = [30, 40, 50, 60, 70].includes(Number(row?.split)) ? Number(row.split) : 50;
          const weights = Object.fromEntries(widgets.map((item, index) => [item.key, Number(row.weights?.[item.key]) || (index === 0 ? 100 - split : index === 1 ? split : 100)]));
          return { widgets: widgets.map((item) => item.key), weights, split };
        })
        .filter((row) => row.widgets.length);
    const customRows = cleanRows(dc.layoutRows);
    const activeLayoutRows = customRows.length
      ? (() => {
          const rows = customRows;
          const assigned = new Set(rows.flatMap((row) => row.widgets));
          const remaining = dashboardWidgetKeys.filter((key) => !assigned.has(key));
          while (remaining.length) rows.push({ widgets: remaining.splice(0, 2), weights: {}, split: 50 });
          return rows;
        })()
      : null;

    const ringSvg = (pct, label, displayVal, strokeColor) => {
      const clamped = Math.max(0, Math.min(100, Number(pct) || 0));
      const r = 24;
      const circ = 2 * Math.PI * r;
      const offset = circ * (1 - clamped / 100);
      return `
        <div class="dash-ring-item">
          <svg class="dash-ring-svg" viewBox="0 0 64 64" aria-label="${esc(label)}: ${esc(displayVal)}">
            <circle class="dash-ring-track" cx="32" cy="32" r="${r}"></circle>
            <circle class="dash-ring-fill" cx="32" cy="32" r="${r}" stroke="${strokeColor}" stroke-dasharray="${circ.toFixed(1)}" stroke-dashoffset="${offset.toFixed(1)}"></circle>
            <text class="dash-ring-val" x="32" y="36" text-anchor="middle">${esc(displayVal)}</text>
          </svg>
          <span class="kicker" style="font-size:10px;">${esc(label)}</span>
        </div>`;
    };

    const objectives = Array.isArray(s.focus?.objectives) ? s.focus.objectives : [];
    const doneObjectives = objectives.filter((o) => o.done).length;
    const goalPct = objectives.length ? Math.round((doneObjectives / objectives.length) * 100) : 0;
    const nextObjective = objectives.find((o) => !o.done) || objectives[0];
    const totalVaultLinks = notes.reduce((acc, n) => acc + (Array.isArray(n.links) ? n.links.length : 0), 0);

    const widgetRenderers = {
      welcome: () => {
        if (w.welcome === false) return "";
        const isColsLayout = layout === "cols-1" || layout === "cols-2" || layout === "cols-3";
        const spanCls = isColsLayout || layout === "core-hero" ? "col-span-12" : layout === "balanced" ? "col-span-6" : "col-span-7";
        const variantCls = `welcome-card-${welcomeStyle}`;
        const coverH = Number(dc.coverHeight || 190);
        const inlineStyleParts = [];
        if (welcomeStyle === "image-cover") {
          if (dc.coverImage) inlineStyleParts.push(`--cover-img:url('${esc(dc.coverImage)}')`);
          inlineStyleParts.push(`min-height:${coverH}px`);
        } else if (welcomeStyle === "aurora-cover" && dc.coverHeight) {
          inlineStyleParts.push(`min-height:${coverH}px`);
        }
        const cardStyleAttr = inlineStyleParts.length ? ` style="${inlineStyleParts.join(";")}"` : "";

        const coreSlotHtml =
          dc.showCoreInWelcome !== false
            ? `<div class="mini-core-frame" title="Clique para enviar um pulso ao orbe">
                 <svg id="dash-mini-core" style="width:100%;height:100%;" role="img" aria-label="Orbe luminoso do O.R.O.S."></svg>
               </div>`
            : "";

        const rightBodyHtml = `
          <div style="flex:1;min-width:0;display:flex;flex-direction:column;gap:11px;">
            ${
              welcomeStyle === "terminal-shell"
                ? `<div class="term-prompt-line">${esc(operatorName.toLowerCase().replace(/\s+/g, "") || "senhor")}@oros:~$ <span id="dash-tele-line" style="color:var(--text-muted);margin-left:8px;">ORBE · 16 FILAMENTOS</span></div>`
                : `<div style="display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:8px;">
                     <span id="dash-hud-state" class="mono" style="font-size:var(--text-2xs);${colorStyle}">${esc(lifeMeta.hud)}</span>
                     <div class="chip-row">
                       ${dc.showClock !== false ? `<span id="dash-live-clock" class="dash-clock-pill flip-clock tabular">${formatClock()}</span>` : ""}
                       <span id="dash-tele-line" class="mono" style="font-size:var(--text-2xs);color:var(--text-muted);">ORBE · 16 FILAMENTOS</span>
                     </div>
                   </div>`
            }

            <div>
              <h2 id="dash-welcome-title" class="panel-title" style="font-size:var(--text-xl);">${esc(greeting)}, ${esc(operatorName)}.</h2>
              <p id="dash-welcome-sub" class="panel-sub prose-block fx-typing-line dashboard-welcome-subtitle" style="margin-top:4px;">${esc(subtitle)}</p>
            </div>

            ${
              dc.showBriefingStats !== false
                ? `<div class="chip-row">
                     <span class="badge badge-accent">${runningLabel} em execução</span>
                     <span class="badge ${pendingApprovals.length ? "badge-warning" : "badge-success"}">${pendingLabel} aprovações</span>
                     <span class="badge badge-secondary">${vaultCountLabel} notas Vault</span>
                     <span class="badge">${shown(hw.vramUsedGb)} / ${shown(hw.vramTotalGb)} GB VRAM</span>
                   </div>`
                : ""
            }

            ${
              dc.showQuickCommand !== false
                ? `<form id="dash-quick-cmd" style="display:flex;gap:8px;">
                     <input id="dash-cmd-input" class="field" placeholder="Ordem rápida ao O.R.O.S. (ex: status, pytest, abrir vault)..." autocomplete="off">
                     <button type="submit" class="btn btn-primary btn-sm">Enviar</button>
                   </form>
                   <div id="dash-cmd-reply" class="panel-quiet hidden" style="font-size:var(--text-xs);"></div>`
                : ""
            }

            ${
              dc.showQuickActions !== false
                ? `<div class="chip-row">
                     <button type="button" id="dash-go-immersion" class="btn btn-primary btn-sm">
                       <span class="material-symbols-outlined" aria-hidden="true">orbit</span>
                       <span>Iniciar Imersão</span>
                     </button>
                     <button type="button" id="dash-go-focus" class="btn btn-sm">
                       <span class="material-symbols-outlined" aria-hidden="true">center_focus_strong</span>
                       <span>Abrir Focus</span>
                     </button>
                     <button type="button" id="dash-go-daily" class="btn btn-sm btn-ghost">
                       <span class="material-symbols-outlined" aria-hidden="true">description</span>
                       <span>Nota de hoje</span>
                     </button>
                   </div>`
                : ""
            }
          </div>`;

        if (welcomeStyle === "terminal-shell") {
          return `
            <article class="panel ${spanCls} dash-welcome-panel ${variantCls} no-tilt"${cardStyleAttr}>
              <div class="term-cover-bar">
                <div class="chip-row" style="gap:10px;">
                  <span class="term-dots" aria-hidden="true">
                    <i class="term-dot-r"></i>
                    <i class="term-dot-y"></i>
                    <i class="term-dot-g"></i>
                  </span>
                  <span class="mono" style="font-size:11px;color:var(--text-soft);">oros — zsh</span>
                </div>
                <div class="chip-row">
                  <span id="dash-hud-state" class="mono" style="font-size:var(--text-2xs);${colorStyle}">${esc(lifeMeta.hud)}</span>
                  ${dc.showClock !== false ? `<span id="dash-live-clock" class="dash-clock-pill flip-clock tabular">${formatClock()}</span>` : ""}
                </div>
              </div>
              <div class="term-cover-body" ${dc.coverHeight ? `style="min-height:${Math.max(150, coverH - 36)}px;"` : ""}>
                ${coreSlotHtml}
                ${rightBodyHtml}
              </div>
            </article>`;
        }

        return `
          <article class="panel corner-tick ${spanCls} dash-welcome-panel presence-card ${variantCls} no-tilt"${cardStyleAttr}>
            ${coreSlotHtml}
            ${rightBodyHtml}
          </article>`;
      },

      overview: () => {
        if (!w.overview) return "";
        const spanCls = layout === "balanced" || layout === "core-hero" ? "col-span-6" : "col-span-5";
        return `
          <article class="panel ${spanCls} dash-overview-panel">
            <header class="panel-head">
              <div>
                <h2 class="panel-title">Resumo Operacional</h2>
                <p class="panel-sub">Contratos ativos e estado do runtime</p>
              </div>
              <span class="badge ${curLife === "offline" ? "badge-warning" : "badge-success"}">${curLife === "offline" ? "OFFLINE" : "SYNC OK"}</span>
            </header>
            <div class="kpi-2x2">
              <div class="kpi-tile">
                <span class="kicker">Em execução</span>
                <div style="display:flex;align-items:baseline;justify-content:space-between;">
                  <span class="kpi-value tabular">${runningLabel}</span>
                  <span class="mono" style="font-size:10px;color:var(--accent);">RUNNING</span>
                </div>
              </div>
              <div class="kpi-tile">
                <span class="kicker">Aprovações pendentes</span>
                <div style="display:flex;align-items:baseline;justify-content:space-between;">
                  <span class="kpi-value tabular">${pendingLabel}</span>
                  <span class="mono" style="font-size:10px;color:var(--state-warning);">${dashboardData.loading ? "…" : pendingApprovals.length ? "PENDENTE" : "LIMPO"}</span>
                </div>
              </div>
              <div class="kpi-tile">
                <span class="kicker">Workspaces /dev</span>
                <div style="display:flex;align-items:baseline;justify-content:space-between;">
                  <span class="kpi-value tabular">${projectCountLabel}</span>
                  <span class="mono" style="font-size:10px;color:var(--secondary);">MONITORADOS</span>
                </div>
              </div>

            </div>
          </article>`;
      },

      projects: () => {
        if (!w.projects) return "";
        const spanCls = layout === "core-hero" ? "col-span-6" : "col-span-4";
        return `
          <article class="panel ${spanCls} dash-widget-md">
            <header class="panel-head">
              <div>
                <h2 class="panel-title">Observatório /dev</h2>
                <p class="panel-sub">Repositórios e sessões agy</p>
              </div>
              <a href="#projects" class="mono" style="font-size:var(--text-2xs);color:var(--accent);">${projectCountLabel} PROJETOS</a>
            </header>
            <div style="display:flex;flex-direction:column;gap:8px;">
              ${projects
                .slice(0, 2)
                .map(
                  (p) => `
                <a href="#projects" class="panel-quiet" style="display:flex;align-items:center;justify-content:space-between;gap:8px;">
                  <div style="min-width:0;">
                    <strong style="font-size:var(--text-xs);display:block;">${esc(p.name)}</strong>
                    <span class="mono" style="font-size:10px;color:var(--text-muted);">${esc(p.branch)} · ${esc(p.updated)}</span>
                  </div>
                  <span class="badge ${p.status === "review" ? "badge-warning" : "badge-success"}">${esc(p.statusLabel)}</span>
                </a>`
                )
                .join("")}
            </div>
          </article>`;
      },

      health: () => {
        if (!w.health) return "";
        const spanCls = layout === "core-hero" ? "col-span-6" : "col-span-4";
        return `
          <article class="panel ${spanCls} dash-widget-md">
            <header class="panel-head">
              <div>
                <h2 class="panel-title">Saúde do Sistema</h2>
                <p class="panel-sub">Leituras do computador local</p>
              </div>
              <span class="badge">${shown(hw.tempC, "°C")}</span>
            </header>
            <div style="display:flex;flex-direction:column;gap:10px;">
              <div>
                <div style="display:flex;justify-content:space-between;font-size:11px;margin-bottom:4px;" class="mono">
                  <span style="color:var(--text-soft);">${esc(hw.cpuName || "CPU indisponível")}</span>
                  <span>${shown(hw.cpuPct, "%")}</span>
                </div>
                <div class="meter-track"><div class="meter-fill" style="width:${hw.cpuPct ?? 0}%;"></div></div>
              </div>
              <div>
                <div style="display:flex;justify-content:space-between;font-size:11px;margin-bottom:4px;" class="mono">
                  <span style="color:var(--text-soft);">${esc(hw.gpuName || "GPU indisponível")}</span>
                  <span>${shown(hw.vramUsedGb)} / ${shown(hw.vramTotalGb)} GB</span>
                </div>
                <div class="meter-track"><div class="meter-fill meter-fill-secondary" style="width:${pct(hw.vramUsedGb, hw.vramTotalGb) ?? 0}%;"></div></div>
              </div>
              <div>
                <div style="display:flex;justify-content:space-between;font-size:11px;margin-bottom:4px;" class="mono">
                  <span style="color:var(--text-soft);">Memória RAM</span>
                  <span>${shown(hw.ramUsedGb)} / ${shown(hw.ramTotalGb)} GB</span>
                </div>
                <div class="meter-track"><div class="meter-fill" style="width:${pct(hw.ramUsedGb, hw.ramTotalGb) ?? 0}%;background:var(--state-success);"></div></div>
              </div>
            </div>
          </article>`;
      },

      pulse: () => {
        if (!w.pulse) return "";
        const spanCls = layout === "core-hero" ? "col-span-6" : "col-span-5";
        return `
          <article class="panel ${spanCls}">
            <header class="panel-head">
              <div>
                <h2 class="panel-title">Pulse · Atividade</h2>
                <p class="panel-sub">Eventos recentes com correlação</p>
              </div>
              <a href="#pulse" class="mono" style="font-size:var(--text-2xs);color:var(--accent);">TIMELINE</a>
            </header>
            <div style="display:flex;flex-direction:column;gap:8px;">
              ${pulseEvents
                .slice(0, 3)
                .map(
                  (ev) => `
                <div style="display:flex;gap:10px;font-size:var(--text-xs);align-items:baseline;">
                  <span class="mono" style="font-size:10px;color:var(--text-muted);flex-shrink:0;">${esc(ev.time)}</span>
                  <span class="badge">${esc(ev.source)}</span>
                  <span style="color:var(--text-soft);overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">${esc(ev.name)} (${esc(ev.corr)})</span>
                </div>`
                )
                .join("")}
            </div>
          </article>`;
      },

      suggestion: () => {
        if (!w.suggestion) return "";
        const spanCls = layout === "core-hero" ? "col-span-6" : "col-span-4";
        return `
          <article class="panel ${spanCls}">
            <header class="panel-head">
              <div>
                <h2 class="panel-title">Sugestão do O.R.O.S.</h2>
                <p class="panel-sub">Continuidade operacional</p>
              </div>
              <span class="material-symbols-outlined" style="color:var(--accent);" aria-hidden="true">auto_awesome</span>
            </header>
            <p style="margin:0;font-size:var(--text-sm);color:var(--text-soft);flex:1;">
              ${
                pendingApprovals.length
                  ? `${esc(operatorName)}, há ${pendingApprovals.length} ações aguardando autorização Guardian (P2/P3). Revisá-las agora libera o ciclo de Focus sem bloqueios.`
                  : `Todas as aprovações estão resolvidas, ${esc(operatorName)}. Recomendo iniciar um bloco de Focus de ${s.focus.durationMin} min.`
              }
            </p>
            <div style="display:flex;justify-content:flex-end;gap:8px;padding-top:8px;border-top:1px solid var(--border);">
              <button type="button" id="dash-sync-telemetry" class="btn btn-sm">Sincronizar</button>
              <a href="#tasks" class="btn btn-sm btn-primary">Revisar Fila</a>
            </div>
          </article>`;
      },

      telemetry_rings: () => {
        if (!w.telemetry_rings) return "";
        const spanCls = layout === "core-hero" ? "col-span-6" : "col-span-4";
        const ramPct = pct(hw.ramUsedGb, hw.ramTotalGb);
        const gpuPct = pct(hw.vramUsedGb, hw.vramTotalGb);
        const tempPct = Number.isFinite(hw.tempC) ? Math.min(100, Math.round((hw.tempC / 90) * 100)) : null;
        return `
          <article class="panel ${spanCls} dash-widget-md">
            <header class="panel-head">
              <div>
                <h2 class="panel-title">Telemetria Circular</h2>
                <p class="panel-sub">CPU, RAM, GPU e Estado Cognitivo</p>
              </div>
              <a href="#system" class="mono" style="font-size:var(--text-2xs);color:var(--accent);">DETALHES →</a>
            </header>
            <div class="dash-rings-grid">
              ${ringSvg(hw.cpuPct, "CPU", shown(hw.cpuPct, "%"), "var(--accent)")}
              ${ringSvg(ramPct, "RAM", ramPct === null ? "—" : `${ramPct}%`, "var(--state-success)")}
              ${ringSvg(gpuPct, "VRAM", gpuPct === null ? "—" : `${gpuPct}%`, "var(--secondary)")}
              ${ringSvg(tempPct, "TEMP", shown(hw.tempC, "°C"), "var(--state-warning)")}
            </div>
            <div class="dash-cognitive-bars">
              <div class="dash-cog-row">
                <span class="kicker">Foco</span>
                <div class="meter-track"><div class="meter-fill" style="width:${Math.max(0, Math.min(100, goalPct ?? 0))}%;"></div></div>
                <span class="mono" style="text-align:right;font-size:10px;">${goalPct ?? "—"}</span>
              </div>
            </div>
          </article>`;
      },

      weekly_goal: () => {
        if (!w.weekly_goal) return "";
        const spanCls = layout === "core-hero" ? "col-span-6" : "col-span-4";
        const r = 34;
        const circ = 2 * Math.PI * r;
        const offset = circ * (1 - goalPct / 100);
        return `
          <article class="panel ${spanCls} dash-widget-md">
            <header class="panel-head">
              <div>
                <h2 class="panel-title">Objetivos &amp; Tarefas</h2>
                <p class="panel-sub">${doneObjectives}/${objectives.length} etapas concluídas · bloco Focus ${s.focus.durationMin} min</p>
              </div>
              <a href="#tasks" class="badge badge-accent">VER TAREFAS</a>
            </header>
            <div class="dash-goal-wrap">
              <svg class="dash-goal-ring" viewBox="0 0 84 84" aria-label="Progresso semanal: ${goalPct}%">
                <circle class="dash-ring-track" cx="42" cy="42" r="${r}"></circle>
                <circle class="dash-ring-fill" cx="42" cy="42" r="${r}" stroke="var(--accent)" stroke-dasharray="${circ.toFixed(1)}" stroke-dashoffset="${offset.toFixed(1)}" style="transform-origin:42px 42px;"></circle>
                <text class="dash-ring-val" x="42" y="47" text-anchor="middle" style="font-size:14px;">${goalPct}%</text>
              </svg>
              <div style="flex:1;min-width:0;display:flex;flex-direction:column;gap:6px;">
                ${objectives
                  .slice(0, 3)
                  .map(
                    (obj) => `
                  <label style="display:flex;align-items:center;gap:8px;font-size:var(--text-xs);cursor:pointer;">
                    <input type="checkbox" data-dash-obj-toggle="${esc(obj.id)}" ${obj.done ? "checked" : ""}>
                    <span style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap;${obj.done ? "text-decoration:line-through;color:var(--text-muted);" : ""}">${esc(obj.title)}</span>
                  </label>`
                  )
                  .join("")}
              </div>
            </div>
            <section class="dash-goal-task-list" aria-label="Resumo de tarefas">
              <header style="display:flex;justify-content:space-between;align-items:center;gap:8px;">
                <span class="kicker">FILA DE TAREFAS</span>
                <span class="mono" style="font-size:10px;color:var(--text-muted);">${runningLabel} ativas · ${pendingLabel} aguardando aprovação</span>
              </header>
              <div style="flex:1;display:flex;flex-direction:column;gap:6px;">
                ${tasks
                  .slice(0, 2)
                  .map((t) => `
                    <div class="panel-quiet" style="display:flex;align-items:center;justify-content:space-between;gap:8px;">
                      <div style="min-width:0;">
                        <p style="margin:0;font-size:var(--text-xs);font-weight:600;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">${esc(t.title)}</p>
                        <span class="mono" style="font-size:10px;color:${t.state === "awaiting_approval" ? "var(--state-warning)" : t.state === "running" ? "var(--state-success)" : "var(--text-muted)"};">${esc(t.state.toUpperCase())} · ${esc(t.permission)}</span>
                      </div>
                      <a href="#tasks" class="btn btn-sm">Abrir</a>
                    </div>`)
                  .join("") || (dashboardData.loading ? `<p class="panel-sub" style="margin:0;">Carregando tarefas…</p>` : `<p class="panel-sub" style="margin:0;">Nenhuma tarefa na fila.</p>`)}
              </div>
            </section>
            ${
              nextObjective
                ? `<a href="#focus" class="panel-quiet" style="display:flex;justify-content:space-between;align-items:center;gap:8px;">
                     <div style="min-width:0;">
                       <span class="kicker" style="display:block;font-size:9px;">PRÓXIMA AÇÃO</span>
                       <strong style="font-size:var(--text-xs);">${esc(nextObjective.title)}</strong>
                     </div>
                     <span class="badge">${esc(nextObjective.minutes || 25)}m</span>
                   </a>`
                : ""
            }
          </article>`;
      },

      quick_actions: () => {
        if (!w.quick_actions) return "";
        const spanCls = layout === "core-hero" ? "col-span-6" : "col-span-4";
        return `
          <article class="panel ${spanCls} dash-widget-md">
            <header class="panel-head">
              <div>
                <h2 class="panel-title">Ações Rápidas</h2>
                <p class="panel-sub">Atalhos diretos de operação</p>
              </div>
              <span class="kicker">6 ATALHOS</span>
            </header>
            <div class="dash-quick-actions-grid">
              <button type="button" class="dash-quick-tile" data-dash-qa="new-note">
                <span class="material-symbols-outlined" aria-hidden="true">edit_note</span>
                <span>Abrir Nota</span>
              </button>
              <button type="button" class="dash-quick-tile" data-dash-qa="tasks">
                <span class="material-symbols-outlined" aria-hidden="true">add_task</span>
                <span>Ver Tarefas</span>
              </button>
              <button type="button" class="dash-quick-tile" data-dash-qa="command">
                <span class="material-symbols-outlined" aria-hidden="true">terminal</span>
                <span>Terminal</span>
              </button>
              <button type="button" class="dash-quick-tile" data-dash-qa="search">
                <span class="material-symbols-outlined" aria-hidden="true">search</span>
                <span>Ctrl + K</span>
              </button>
              <button type="button" class="dash-quick-tile" data-dash-qa="knowledge">
                <span class="material-symbols-outlined" aria-hidden="true">menu_book</span>
                <span>Explorar Vault</span>
              </button>
              <button type="button" class="dash-quick-tile" data-dash-qa="focus">
                <span class="material-symbols-outlined" aria-hidden="true">center_focus_strong</span>
                <span>Iniciar Focus</span>
              </button>
            </div>
          </article>`;
      },

      knowledge_vault: () => {
        if (!w.knowledge_vault) return "";
        const spanCls = layout === "core-hero" ? "col-span-6" : "col-span-4";
        return `
          <article class="panel ${spanCls} dash-widget-md">
            <header class="panel-head">
              <div>
                <h2 class="panel-title">Conhecimento · Vault</h2>
                <p class="panel-sub">${vaultCountLabel} notas indexadas · ${totalVaultLinks} conexões</p>
              </div>
              <a href="#knowledge" class="mono" style="font-size:var(--text-2xs);color:var(--accent);">EXPLORAR →</a>
            </header>
            <div style="display:flex;flex-direction:column;gap:7px;">
              ${notes
                .slice(0, 3)
                .map(
                  (n) => `
                <button type="button" class="panel-quiet" data-dash-open-note="${esc(n.path)}" style="display:flex;justify-content:space-between;align-items:center;gap:8px;text-align:left;width:100%;">
                  <div style="min-width:0;">
                    <strong style="font-size:var(--text-xs);display:block;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">${esc(n.title || n.name)}</strong>
                    <span class="mono" style="font-size:10px;color:var(--text-muted);">${esc(n.folder || "Vault")}/ · ${esc(n.updated || "")}</span>
                  </div>
                  <span class="badge">${esc(n.status || "NOTA")}</span>
                </button>`
                )
                .join("")}
            </div>
          </article>`;
      },

      quick_terminal: () => {
        if (!w.quick_terminal) return "";
        const spanCls = layout === "core-hero" ? "col-span-6" : "col-span-6";
        return `
          <article class="panel ${spanCls} dash-widget-md">
            <header class="panel-head">
              <div>
                <h2 class="panel-title">Terminal Rápido</h2>
                <p class="panel-sub">Sandbox Execution Gateway</p>
              </div>
              <a href="#command" class="mono" style="font-size:var(--text-2xs);color:var(--accent);">CONSOLE →</a>
            </header>
            <div class="dash-mini-term">
              <div style="display:flex;justify-content:space-between;color:var(--accent);">
                <span>oros@arch:~$ neofetch --short</span>
                <span>v2.0</span>
              </div>
              <div style="color:var(--text-soft);">OS: ${esc(hw.os)} · GPU: ${esc(hw.gpuName || "indisponível")} (${shown(hw.vramUsedGb)}/${shown(hw.vramTotalGb)} GB)</div>
              ${s.commandHistory
                .slice(-2)
                .map(
                  (h) => `
                <div style="border-top:1px dashed var(--border);padding-top:5px;">
                  <div style="color:var(--secondary);">$ ${esc(h.cmd)}</div>
                  <div style="color:var(--text-soft);">${esc(h.out)}</div>
                </div>`
                )
                .join("")}
            </div>
          </article>`;
      },

      recent_chats: () => {
        if (!w.recent_chats) return "";
        const spanCls = layout === "core-hero" ? "col-span-6" : "col-span-6";
        return `
          <article class="panel ${spanCls} dash-widget-md">
            <header class="panel-head">
              <div>
                <h2 class="panel-title">Conversas Recentes</h2>
                <p class="panel-sub">Histórico contextual do O.R.O.S.</p>
              </div>
              <a href="#chat" class="mono" style="font-size:var(--text-2xs);color:var(--accent);">VER TODAS →</a>
            </header>
            <div style="display:flex;flex-direction:column;gap:8px;">
              ${s.threads
                .slice(0, 3)
                .map((th) => {
                  const lastMsg = th.messages?.[th.messages.length - 1];
                  return `
                  <a href="#chat" class="panel-quiet" style="display:flex;justify-content:space-between;align-items:center;gap:10px;">
                    <div style="min-width:0;">
                      <strong style="font-size:var(--text-xs);display:block;">${esc(th.title)}</strong>
                      <span style="font-size:11px;color:var(--text-soft);display:block;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">${esc(lastMsg?.text || "")}</span>
                    </div>
                    <span class="mono" style="font-size:10px;color:var(--text-muted);flex-shrink:0;">${esc(th.updated)}</span>
                  </a>`;
                })
                .join("")}
            </div>
          </article>`;
      },
    };

    const decorateCanvasCard = (key, html, rect) => {
      if (!html) return "";
      if (!layoutEditMode && !rect) return html;
      const label = key.replaceAll("_", " ");
      const style = rect ? `--canvas-x:${rect.x};--canvas-y:${rect.y};--canvas-w:${rect.w};--canvas-h:${rect.h};grid-column:${rect.x + 1} / ${rect.x + rect.w + 1};grid-row:${rect.y + 1} / ${rect.y + rect.h + 1};` : "";
      const attrs = ` data-dashboard-card="${key}" data-card-label="${esc(label)}" data-canvas-x="${rect?.x ?? 0}" data-canvas-y="${rect?.y ?? 0}" data-canvas-w="${rect?.w ?? 12}" data-canvas-h="${rect?.h ?? 2}"`;
      return html.replace(/<(article|section)\b[^>]*>/, (outer) => {
        const styleMatch = outer.match(/style="([^"]*)"/);
        const existing = styleMatch ? styleMatch[1] : "";
        const withoutStyle = styleMatch ? outer.replace(styleMatch[0], "") : outer;
        const mergedStyle = style || existing ? ` style="${style}${existing ? `${existing}${existing.endsWith(';') ? '' : ';'}` : ''}"` : "";
        return withoutStyle.replace(/>$/, `${attrs}${mergedStyle}>`);
      });
    };
    const canvasRects = (() => {
      const saved = dc.layoutRects && typeof dc.layoutRects === "object" ? dc.layoutRects : null;
      const fromRows = (() => {
        const rects = {};
        (Array.isArray(customRows) ? customRows : []).forEach((row, rowIndex) => {
          let cursor = 0;
          row.widgets.forEach((key) => {
            const weight = Number(row.weights?.[key]) || 100;
            const w = Math.max(1, Math.min(12 - cursor, Math.round(weight / 100 * 12) || 4));
            rects[key] = { x: cursor, y: rowIndex * 2, w, h: 2 };
            cursor += w;
          });
        });
        return rects;
      })();
      const defaults = {};
      let cursor = 0, line = 0;
      const widths = [12, 8, 4, 6, 6, 4, 4, 4, 4, 4, 6, 6];
      dashboardWidgetKeys.forEach((key, index) => {
        const w = widths[index] || 4;
        if (cursor + w > 12) { cursor = 0; line += 2; }
        defaults[key] = { x: cursor, y: line, w, h: 2 };
        cursor += w;
        if (cursor >= 12) { cursor = 0; line += 2; }
      });
      const rects = {};
      dashboardWidgetKeys.forEach((key) => {
        const r = saved?.[key] || fromRows[key] || defaults[key];
        let x = Math.max(0, Math.min(11, Math.round(Number(r?.x) || 0)));
        const y = Math.max(0, Math.round(Number(r?.y) || 0));
        let w = Math.max(1, Math.min(12 - x, Math.round(Number(r?.w) || 4)));
        const h = Math.max(1, Math.round(Number(r?.h) || 2));
        rects[key] = { x, y, w, h };
      });
      return rects;
    })();
    const hasSavedCanvasOrEdit = layoutEditMode || (dc.layoutRects && typeof dc.layoutRects === "object" && Object.keys(dc.layoutRects).length);
    const renderedWidgets = widgetOrder.map((key) => {
      const html = widgetRenderers[key]?.() || "";
      if (!html) return "";
      return hasSavedCanvasOrEdit ? decorateCanvasCard(key, html, canvasRects[key]) : html;
    });
    const hasCanvasLayout = Boolean(dc.layoutRects && typeof dc.layoutRects === "object" && Object.keys(dc.layoutRects).length);
    const gridMarkup = renderedWidgets.join("");
    const activeCanvasClass = layoutEditMode || hasCanvasLayout ? "has-canvas-layout" : "";

    stageEl.innerHTML = `
      <div class="module-toolbar">
        <div class="chip-row">
          ${
            dc.showSystemBadges !== false
              ? `<span class="badge badge-accent">ARCH LINUX · HYPRLAND</span>
                 <span class="badge">${esc(s.hardware.activeModel)}</span>
                 <span class="badge badge-secondary">LAYOUT: ${esc(layout.toUpperCase())}</span>`
              : `<span class="badge badge-accent">DASHBOARD PERSONALIZADO</span>`
          }
        </div>
        <div class="chip-row">
          <button type="button" id="dash-open-welcome" class="btn btn-sm">
            <span class="material-symbols-outlined" aria-hidden="true">auto_awesome</span>
            <span>Boas-Vindas</span>
          </button>
          <button type="button" id="dash-replay-anim" class="btn btn-sm btn-ghost">
            <span class="material-symbols-outlined" aria-hidden="true">animation</span>
            <span>Animar Entrada</span>
          </button>
          <button type="button" id="dash-layout-edit-btn" class="btn btn-sm ${layoutEditMode ? "btn-primary" : ""}" aria-pressed="false">
            <span class="material-symbols-outlined" aria-hidden="true">drag_indicator</span>
            <span>Organizar</span>
          </button>
          <button type="button" id="dash-visual-btn" class="btn btn-sm ${visualModalOpen ? "btn-primary" : ""}">
            <span class="material-symbols-outlined" aria-hidden="true">palette</span>
            <span>Visual</span>
          </button>
          <div class="popover-wrap">
            <button type="button" id="dash-widgets-btn" class="btn btn-sm">
              <span class="material-symbols-outlined" aria-hidden="true">checklist</span>
              <span>Widgets</span>
            </button>
            <div id="dash-widgets-popover" class="popover-menu ${widgetMenuOpen ? "" : "hidden"}">
              <span class="kicker">WIDGETS VISÍVEIS NO PAINEL</span>
              ${[
                ["welcome", "Card de Boas-Vindas & Núcleo"],
                ["overview", "Resumo Operacional"],
                ["telemetry_rings", "Telemetria Circular (Anéis)"],
                ["weekly_goal", "Objetivos & Tarefas"],
                ["quick_actions", "Ações Rápidas (6 Atalhos)"],
                ["knowledge_vault", "Conhecimento · Vault"],
                ["projects", "Observatório dev/"],
                ["health", "Saúde do Sistema"],
                ["pulse", "Pulse · Atividade"],
                ["suggestion", "Sugestão do O.R.O.S."],
                ["quick_terminal", "Terminal Rápido"],
                ["recent_chats", "Conversas Recentes"],
              ]
                .map(
                  ([key, label]) => `
                <label style="display:flex;align-items:center;justify-content:space-between;font-size:var(--text-xs);cursor:pointer;">
                  <span>${esc(label)}</span>
                  <input type="checkbox" data-widget-toggle="${key}" ${w[key] !== false ? "checked" : ""}>
                </label>`
                )
                .join("")}
            </div>
          </div>
          <button type="button" id="dash-customize-studio" class="btn btn-sm btn-secondary">
            <span class="material-symbols-outlined" aria-hidden="true">dashboard_customize</span>
            <span>Personalizar Dashboard</span>
          </button>
        </div>
      </div>

      <section class="dash-grid dash-layout-${esc(layout)} ${activeCanvasClass} ${activeLayoutRows && !layoutEditMode && !hasCanvasLayout ? "has-custom-rows" : ""} ${layoutEditMode ? "layout-editing" : ""} dash-block-${esc(blockStyle)}" aria-label="Painel Operacional O.R.O.S." data-dashboard-grid>
        ${gridMarkup}
      </section>
    `;

    if (layoutEditMode) {
      const grid = stageEl.querySelector("[data-dashboard-grid]");
      if (grid) {
        grid.querySelectorAll("[data-dashboard-card]").forEach((card) => {
          card.classList.add("dash-layout-editing-card");
          const grip = document.createElement("button");
          grip.type = "button";
          grip.className = "dash-card-grip";
          grip.textContent = card.dataset.cardLabel || "Card";
          grip.setAttribute("aria-label", `Arrastar ${grip.textContent}`);
          grip.dataset.cardDrag = "";
          card.append(grip);
          ["e", "s", "w", "n", "se", "ne", "sw", "nw"].forEach((dir) => {
            const handle = document.createElement("button");
            handle.type = "button";
            handle.className = `dash-card-resize-handle is-${dir}`;
            handle.dataset.canvasResize = dir;
            handle.setAttribute("aria-label", `Redimensionar ${grip.textContent} (${dir})`);
            card.append(handle);
          });
        });
        layoutEditCleaning?.();
        layoutEditCleaning = attachDashboardLayoutEditor(grid, store, dashboardWidgetKeys, shell);
        connectionResizeObserver?.disconnect();
        if (typeof ResizeObserver === "function") {
          connectionResizeObserver = new ResizeObserver((entries) => {
            entries.forEach(({ target }) => {
              const isWide = target.clientWidth >= 640;
              const innerGrid = target.querySelector(".kpi-2x2, .dash-ring-grid, .dash-quick-actions-grid");
              innerGrid?.classList.toggle("is-wide-card", isWide);
            });
          });
          grid.querySelectorAll("[data-dashboard-card]").forEach((card) => connectionResizeObserver.observe(card));
        }
      }
    }

    // Mount official core when visible in welcome card
    coreCtrl?.destroy();
    coreCtrl = null;
    const coreSvg = stageEl.querySelector("#dash-mini-core");
    if (coreSvg) {
      coreCtrl = mountOrosCore(coreSvg, {
        initialState: curLife,
        preset: s.prefs.corePreset,
        onClick: () => {
          lifeState.pulseAttention("Ping sináptico no Dashboard");
          store.emitEvent("CORE", "core.ping", { surface: "dashboard" }, 1.1);
          shell.notifyUser({
            title: "Pulso sináptico emitido",
            detail: `Núcleo respondendo em sincronia com o barramento, ${operatorName}.`,
            module: "Dashboard",
            statusLabel: "Ativo",
            level: "info",
          });
        },
      });
    }

    if (dc.showClock !== false) {
      const initClockEl = stageEl.querySelector("#dash-live-clock");
      if (initClockEl) updateFlipClock(initClockEl, formatClock(), store);
      clockTimer = setInterval(() => {
        const el = stageEl.querySelector("#dash-live-clock");
        if (el) updateFlipClock(el, formatClock(), store);
      }, 1000);
    }

    const triggerDashboardTextFx = () => {
      clearTextFx();
      const titleEl = stageEl.querySelector("#dash-welcome-title");
      const subEl = stageEl.querySelector("#dash-welcome-sub");
      const hudEl = stageEl.querySelector("#dash-hud-state");
      if (hudEl) fxCleanups.push(scrambleReveal(hudEl, hudEl.textContent, { store, durationMs: 260 }));
      if (titleEl) {
        fxCleanups.push(
          typewriteOnce(titleEl, `${greeting}, ${operatorName}.`, {
            store,
            speedMs: 32,
            delayMs: 80,
            keepCursor: welcomeStyle === "terminal-shell",
          })
        );
      }
      if (subEl) {
        fxCleanups.push(
          typeCycle(
            subEl,
            [
              subtitle,
              `${runningLabel} tarefas ativas e ${pendingLabel} aprovações Guardian aguardando decisão.`,
              `${projectCountLabel} repositórios em /dev monitorados com ${vaultCountLabel} notas indexadas no Vault.`,
              `${hw.gpuName || "GPU indisponível"} · ${shown(hw.vramUsedGb)}/${shown(hw.vramTotalGb)} GB VRAM · ${hw.activeModel || "nenhum modelo informado"}.`,
            ],
            { store, typeMs: 32, deleteMs: 18, pauseMs: 2500, startDelayMs: 380 }
          )
        );
      }

    };
    triggerDashboardTextFx();

    stageEl.querySelector("#dash-open-welcome")?.addEventListener("click", () => shell.openWelcome());
    stageEl.querySelector("#dash-replay-anim")?.addEventListener("click", () => {
      animateViewEntrance(stageEl, 280, 1.1, store);
      triggerDashboardTextFx();
    });
    stageEl.querySelector("#dash-visual-btn")?.addEventListener("click", () => {
      openVisualModal();
    });
    stageEl.querySelector("#dash-layout-edit-btn")?.addEventListener("click", () => {
      layoutEditMode = !layoutEditMode;
      draw();
      if (visualModalOpen) openVisualModal();
    });
    stageEl.querySelector("#dash-customize-studio")?.addEventListener("click", () => {
      shell.openConfigSection("dashboard");
    });

    stageEl.querySelector("#dash-widgets-btn")?.addEventListener("click", (e) => {
      e.stopPropagation();
      widgetMenuOpen = !widgetMenuOpen;
      stageEl.querySelector("#dash-widgets-popover")?.classList.toggle("hidden", !widgetMenuOpen);
    });
    stageEl.querySelectorAll("[data-widget-toggle]").forEach((cb) => {
      cb.addEventListener("change", () => {
        const key = cb.getAttribute("data-widget-toggle");
        store.state.dashboardWidgets[key] = cb.checked;
        store.notify("widgets");
      });
    });

    stageEl.querySelectorAll("[data-dash-obj-toggle]").forEach((cb) => {
      cb.addEventListener("change", () => {
        const oid = cb.getAttribute("data-dash-obj-toggle");
        const obj = store.state.focus.objectives.find((o) => o.id === oid);
        if (!obj) return;
        obj.done = cb.checked;
        store.save();
        store.emitEvent("FOCUS", "objective.toggled", { id: oid, done: obj.done }, 1.2);
        draw();
      });
    });

    stageEl.querySelectorAll("[data-dash-qa]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const act = btn.getAttribute("data-dash-qa");
        if (act === "new-note") shell.openVaultDock();
        else if (act === "search") shell.openCommandPalette();
        else shell.navigate(act);
      });
    });

    stageEl.querySelectorAll("[data-dash-open-note]").forEach((btn) => {
      btn.addEventListener("click", () => {
        shell.openVaultDock(btn.getAttribute("data-dash-open-note"));
      });
    });

    stageEl.querySelector("#dash-go-immersion")?.addEventListener("click", () => shell.navigate("immersion"));
    stageEl.querySelector("#dash-go-focus")?.addEventListener("click", () => shell.navigate("focus"));
    stageEl.querySelector("#dash-go-daily")?.addEventListener("click", () => shell.openVaultDock("daily-2026-12-07"));

    stageEl.querySelector("#dash-sync-telemetry")?.addEventListener("click", () => {
      lifeState.set("executing", { source: "SYSTEM", reason: "Sincronizando telemetria", durationMs: 950 });
      syncHardwareTelemetry();
    });

    const cmdInput = stageEl.querySelector("#dash-cmd-input");
    cmdInput?.addEventListener("focus", () => lifeState.pulseAttention("Foco no comando rápido"));

    stageEl.querySelector("#dash-quick-cmd")?.addEventListener("submit", async (e) => {
      e.preventDefault();
      const val = (cmdInput.value || "").trim();
      if (!val) return;
      cmdInput.value = "";
      const low = val.toLowerCase();
      lifeState.set("thinking", { source: "ORCHESTRATOR", reason: `Interpretando "${val}"` });
      if (low.includes("abrir vault")) {
        shell.openVaultDock("etapa-1-arquitetura");
      }
      let reply = "";
      try {
        const res = await apiPost("/api/chat", { message: val });
        reply = res?.answer || `Comando "${val}" processado, ${operatorName}.`;
      } catch {
        reply = `Comando "${val}" registrado localmente, ${operatorName} (backend offline).`;
      }
      store.emitEvent("ORCHESTRATOR", "quick.command", { text: val }, 14.2);
      const tray = stageEl.querySelector("#dash-cmd-reply");
      if (tray) {
        tray.textContent = reply;
        tray.classList.remove("hidden");
      }
      lifeState.set("communicating", { source: "ORCHESTRATOR", reason: "Resposta rápida", durationMs: 1100 });
    });
  }

  function syncVisualModalState() {
    if (!visualModalOpen) return;
    const dc = store.state.dashboardConfig || {};
    const p = store.state.prefs || {};
    const curCover = dc.welcomeStyle || "jarvis-cockpit";
    const curBlock = dc.blockStyle || "default";
    const curEnt = p.viewEntrance || "orbital-wave";
    const curHover = p.cardHoverFx || "tilt-3d";
    const curCols = dc.layout || "cockpit";
    const selectedPreset = dc.layoutPreset || "balanced";
    const editToggle = modalSlot.querySelector("#vm-layout-edit-toggle");
    if (editToggle) {
      editToggle.textContent = layoutEditMode ? "Concluir organização" : "Organizar cards visualmente";
      editToggle.setAttribute("aria-pressed", String(layoutEditMode));
    }

    modalSlot.querySelectorAll("[data-vm-cover]").forEach((b) => b.classList.toggle("active", b.getAttribute("data-vm-cover") === curCover));
    modalSlot.querySelectorAll("[data-vm-block]").forEach((b) => b.classList.toggle("active", b.getAttribute("data-vm-block") === curBlock));
    modalSlot.querySelectorAll("[data-vm-ent]").forEach((b) => b.classList.toggle("active", b.getAttribute("data-vm-ent") === curEnt));
    modalSlot.querySelectorAll("[data-vm-hover]").forEach((b) => b.classList.toggle("active", b.getAttribute("data-vm-hover") === curHover));
    modalSlot.querySelectorAll("[data-vm-cols]").forEach((b) => b.classList.toggle("active", b.getAttribute("data-vm-cols") === curCols));
    modalSlot.querySelectorAll("[data-vm-preset]").forEach((b) => b.classList.toggle("active", b.getAttribute("data-vm-preset") === selectedPreset));

    const imgRow = modalSlot.querySelector("#vm-image-row");
    if (imgRow) imgRow.classList.toggle("hidden", curCover !== "image-cover");
  }

  function closeVisualModal() {
    visualModalOpen = false;
    modalSlot.innerHTML = "";
    stageEl.querySelector("#dash-visual-btn")?.classList.remove("btn-primary");
  }

  function openVisualModal() {
    visualModalOpen = true;
    stageEl.querySelector("#dash-visual-btn")?.classList.add("btn-primary");
    const dc = store.state.dashboardConfig || {};
    const p = store.state.prefs || {};

    modalSlot.innerHTML = `
      <div class="dash-visual-modal-backdrop" id="vm-backdrop" role="dialog" aria-modal="true" aria-labelledby="vm-title">
        <div class="dash-visual-modal" id="vm-dialog">
          <div class="dash-visual-modal-head">
            <div>
              <h3 id="vm-title" class="panel-title" style="font-size:var(--text-md);">Visual do Início</h3>
              <p class="panel-sub">As mudanças aparecem na hora, atrás desta janela.</p>
            </div>
            <button type="button" id="vm-close-x" class="icon-btn" title="Fechar">
              <span class="material-symbols-outlined" style="font-size:18px;">close</span>
            </button>
          </div>

          <div class="dash-visual-modal-body">
            <div class="visual-row">
              <span class="visual-row-label">Capa</span>
              <div class="chip-row">
                ${[
                  ["jarvis-cockpit", "Cockpit"],
                  ["terminal-shell", "Terminal"],
                  ["hero-banner", "Gradiente vivo"],
                  ["aurora-cover", "Aurora"],
                  ["compact-strip", "Compacto"],
                  ["minimal-editorial", "Minimal"],
                  ["image-cover", "Imagem"],
                ]
                  .map(([id, lbl]) => `<button type="button" class="chip" data-vm-cover="${id}">${lbl}</button>`)
                  .join("")}
              </div>
            </div>

            <div class="visual-row ${dc.welcomeStyle === "image-cover" ? "" : "hidden"}" id="vm-image-row">
              <span class="visual-row-label">Imagem</span>
              <div class="chip-row">
                <label class="btn btn-sm" style="cursor:pointer;">
                  <span class="material-symbols-outlined" style="font-size:16px;" aria-hidden="true">image</span>
                  <span>Enviar imagem da capa</span>
                  <input id="vm-cover-file" type="file" accept="image/*" class="sr-only">
                </label>
                ${dc.coverImage ? `<button type="button" id="vm-clear-img" class="btn btn-sm btn-ghost">Remover</button>` : ""}
              </div>
            </div>

            <div class="visual-row">
              <span class="visual-row-label">Altura</span>
              <div style="display:flex;align-items:center;gap:10px;">
                <input id="vm-cover-height" type="range" min="140" max="300" step="8" value="${Number(dc.coverHeight || 190)}" style="flex:1;">
                <span id="vm-cover-height-val" class="mono" style="font-size:11px;color:var(--text-soft);min-width:42px;text-align:right;">${Number(dc.coverHeight || 190)}px</span>
              </div>
            </div>

            <div class="visual-row">
              <span class="visual-row-label">Título</span>
              <input id="vm-title-input" type="text" class="field" value="${esc(dc.greetingMode === "custom" ? dc.customGreeting || "" : "")}" placeholder="Ex.: Bora codar, ${esc(dc.operatorName || "Senhor")} (vazio = saudação auto)">
            </div>

            <div class="visual-row">
              <span class="visual-row-label">Subtítulo</span>
              <input id="vm-sub-input" type="text" class="field" value="${esc(dc.subtitle || "")}" placeholder="Subtítulo (vazio = data / briefing)">
            </div>

            <div style="border-top:1px solid var(--border);padding-top:10px;">
              <h4 class="dash-visual-section-title">Blocos</h4>
            </div>

            <div class="visual-row">
              <span class="visual-row-label">Estilo</span>
              <div class="chip-row">
                ${[
                  ["default", "Padrão"],
                  ["terminal", "Terminal (~/)"],
                  ["solid", "Sólido"],
                  ["glass", "Vidro"],
                  ["neon", "Neon"],
                  ["outline", "Contorno"],
                  ["minimal", "Minimal"],
                ]
                  .map(([id, lbl]) => `<button type="button" class="chip" data-vm-block="${id}">${lbl}</button>`)
                  .join("")}
              </div>
            </div>

            <div class="visual-row">
              <span class="visual-row-label">Entrada</span>
              <div class="chip-row">
                ${VIEW_ENTRANCE_STYLES.map((v) => `<button type="button" class="chip" data-vm-ent="${esc(v.id)}" title="${esc(v.desc)}">${esc(v.name)}</button>`).join("")}
              </div>
            </div>

            <div class="visual-row">
              <span class="visual-row-label">Ao passar o mouse</span>
              <div class="chip-row">
                ${CARD_HOVER_MODES.map((h) => `<button type="button" class="chip" data-vm-hover="${esc(h.id)}" title="${esc(h.desc)}">${esc(h.name)}</button>`).join("")}
              </div>
            </div>

            <div class="visual-row">
              <span class="visual-row-label">Grade</span>
              <div class="chip-row">
                ${[
                  ["balanced", "Equilibrado"],
                  ["wide-left", "Foco à esquerda"],
                  ["wide-right", "Foco à direita"],
                  ["equal-pairs", "Duplas iguais"],
                  ["single-focus", "Cards em coluna"],
                ].map(([id, label]) => `<button type="button" class="chip" data-vm-preset="${id}">${label}</button>`).join("")}
              </div>
            </div>
            <div class="visual-row">
              <span class="visual-row-label">Arrastar</span>
              <button type="button" id="vm-layout-edit-toggle" class="btn btn-sm ${layoutEditMode ? "btn-primary" : ""}" aria-pressed="${layoutEditMode}">${layoutEditMode ? "Concluir organização" : "Organizar cards visualmente"}</button>
            </div>
            <p class="panel-sub">No modo organizar, arraste pelo puxador, ajuste a largura pela borda direita e mova sobre outra linha para criar novas colunas. O layout salva automaticamente.</p>
            <div class="visual-row">
              <span class="visual-row-label">Colunas</span>
              <div class="chip-row">
                ${[
                  ["cockpit", "Cockpit"],
                  ["cols-1", "1"],
                  ["cols-2", "2"],
                  ["cols-3", "3"],
                ]
                  .map(([id, lbl]) => `<button type="button" class="chip" data-vm-cols="${id}">${lbl}</button>`)
                  .join("")}
              </div>
            </div>
          </div>

          <div class="dash-visual-modal-foot">
            <button type="button" id="vm-replay-btn" class="btn btn-sm">
              <span class="material-symbols-outlined" style="font-size:16px;" aria-hidden="true">play_arrow</span>
              <span>Ver animação de entrada</span>
            </button>
            <button type="button" id="vm-done-btn" class="btn btn-sm btn-primary">Pronto</button>
          </div>
        </div>
      </div>
    `;

    syncVisualModalState();
    modalSlot.querySelector("#vm-layout-edit-toggle")?.addEventListener("click", () => {
      layoutEditMode = !layoutEditMode;
      draw();
      openVisualModal();
    });
    modalSlot.querySelector("#vm-backdrop")?.addEventListener("click", (e) => {
      if (e.target.id === "vm-backdrop") closeVisualModal();
    });
    modalSlot.querySelector("#vm-close-x")?.addEventListener("click", closeVisualModal);
    modalSlot.querySelector("#vm-done-btn")?.addEventListener("click", closeVisualModal);

    modalSlot.querySelectorAll("[data-vm-cover]").forEach((btn) => {
      btn.addEventListener("click", () => {
        store.updateDashboardConfig({ welcomeStyle: btn.getAttribute("data-vm-cover") });
        syncVisualModalState();
      });
    });

    modalSlot.querySelector("#vm-cover-file")?.addEventListener("change", (e) => {
      const file = e.target.files?.[0];
      if (!file) return;
      if (file.size > 1.5 * 1024 * 1024) {
        shell.notifyUser({
          title: "Imagem muito grande",
          detail: "Escolha uma imagem de até 1.5 MB para salvar localmente.",
          module: "Dashboard",
          statusLabel: "Aviso",
          level: "warning",
          forcePreview: true,
        });
        return;
      }
      const reader = new FileReader();
      reader.onload = () => {
        store.updateDashboardConfig({ welcomeStyle: "image-cover", coverImage: String(reader.result || "") });
        openVisualModal();
      };
      reader.readAsDataURL(file);
    });

    modalSlot.querySelector("#vm-clear-img")?.addEventListener("click", () => {
      store.updateDashboardConfig({ coverImage: "" });
      openVisualModal();
    });

    modalSlot.querySelector("#vm-cover-height")?.addEventListener("input", (e) => {
      const v = Number(e.target.value);
      const lbl = modalSlot.querySelector("#vm-cover-height-val");
      if (lbl) lbl.textContent = `${v}px`;
      store.updateDashboardConfig({ coverHeight: v });
    });

    modalSlot.querySelector("#vm-title-input")?.addEventListener("input", (e) => {
      const val = e.target.value;
      if (val.trim()) {
        store.updateDashboardConfig({ greetingMode: "custom", customGreeting: val });
      } else {
        store.updateDashboardConfig({ greetingMode: "auto", customGreeting: "" });
      }
    });

    modalSlot.querySelector("#vm-sub-input")?.addEventListener("input", (e) => {
      store.updateDashboardConfig({ subtitle: e.target.value });
    });

    modalSlot.querySelectorAll("[data-vm-block]").forEach((btn) => {
      btn.addEventListener("click", () => {
        store.updateDashboardConfig({ blockStyle: btn.getAttribute("data-vm-block") });
        syncVisualModalState();
      });
    });

    modalSlot.querySelectorAll("[data-vm-ent]").forEach((btn) => {
      btn.addEventListener("click", () => {
        store.updatePrefs({ viewEntrance: btn.getAttribute("data-vm-ent") });
        syncVisualModalState();
        animateViewEntrance(stageEl, 280, 1.0, store);
      });
    });

    modalSlot.querySelectorAll("[data-vm-hover]").forEach((btn) => {
      btn.addEventListener("click", () => {
        store.updatePrefs({ cardHoverFx: btn.getAttribute("data-vm-hover") });
        syncVisualModalState();
      });
    });

    modalSlot.querySelectorAll("[data-vm-cols]").forEach((btn) => {
      btn.addEventListener("click", () => {
        store.updateDashboardConfig({ layout: btn.getAttribute("data-vm-cols") });
        syncVisualModalState();
      });
    });

    modalSlot.querySelector("#vm-replay-btn")?.addEventListener("click", () => {
      animateViewEntrance(stageEl, 280, 1.1, store);
      stageEl.querySelector("#dash-replay-anim")?.click();
    });
  }

  const onKeyDown = (e) => {
    if (e.key === "Escape" && visualModalOpen) closeVisualModal();
  };
  document.addEventListener("keydown", onKeyDown);

  draw();

  unsubLife = lifeState.subscribe((nextState, meta) => {
    coreCtrl?.setState(nextState);
    const pill = stageEl.querySelector("#dash-core-tag");
    const hud = stageEl.querySelector("#dash-hud-state");
    if (pill) {
      pill.textContent = meta.label.toUpperCase();
      pill.style.color = meta.color || "var(--accent)";
    }
    if (hud) {
      hud.style.color = meta.color || "var(--accent)";
      fxCleanups.push(scrambleReveal(hud, meta.hud, { store, durationMs: 220 }));
    }
  });

  unsubStore = store.subscribe((state, topic) => {
    if (topic === "prefs") {
      coreCtrl?.setPreset(state.prefs.corePreset);
      coreCtrl?.refreshColors();
      coreCtrl?.syncMotion?.();
      syncVisualModalState();
      return;
    }
    if (["widgets", "tasks", "notifications", "dashboard", "reset"].includes(topic)) {
      draw();
      syncVisualModalState();
    }
  });

  let unmountedDash = false;
  async function syncHardwareTelemetry() {
    try {
      const telemetry = await apiGet("/api/system/telemetry");
      if (unmountedDash || !telemetry?.ok) return;
      const hw = store.state.hardware;
      hw.os = telemetry.os || "Sistema operacional indisponível";
      hw.cpuName = telemetry.cpu?.name;
      hw.cpuPct = telemetry.cpu?.percent_used;
      hw.tempC = telemetry.cpu?.temperature_c;
      hw.ramUsedGb = telemetry.memory?.used_gb;
      hw.ramTotalGb = telemetry.memory?.total_gb;
      hw.diskPct = telemetry.disk?.percent_used;
      hw.gpuName = telemetry.gpu?.name;
      hw.vramUsedGb = telemetry.gpu?.vram_used_gb;
      hw.vramTotalGb = telemetry.gpu?.vram_total_gb;
      draw();
      store.emitEvent("SYSTEM", "telemetry.synced", { cpu_percent: hw.cpuPct, vram_gb: hw.vramUsedGb }, 3.4);
    } catch {
      // Mantém os valores indisponíveis até o serviço responder.
    }
  }
  function relativeTime(timestamp) {
    const seconds = Math.max(0, Math.floor(Date.now() / 1000 - Number(timestamp || 0)));
    if (seconds < 60) return "agora";
    if (seconds < 3600) return `há ${Math.floor(seconds / 60)} min`;
    if (seconds < 86400) return `há ${Math.floor(seconds / 3600)} h`;
    return `há ${Math.floor(seconds / 86400)} d`;
  }

  async function syncDashboardFromBackend() {
    const [summaryRes, spectorRes, projectsRes, runtimeTasksRes, guardianRes, vaultRes] = await Promise.allSettled([
      apiGet("/api/dashboard/summary"),
      apiGet("/api/spector/overview"),
      apiGet("/api/projects"),
      apiGet("/api/runtime/tasks"),
      apiGet("/api/guardian"),
      vaultClient.getTree(true),
    ]);
    if (unmountedDash) return;
    let changed = false;
    const summary = summaryRes.status === "fulfilled" && summaryRes.value?.ok ? summaryRes.value : null;

    if (summary) {
      const hw = store.state.hardware;
      if (summary.ollama) hw.activeModel = summary.ollama.active_model || null;
      dashboardData.automationCount = null;
      changed = true;
    }

    if (projectsRes.status === "fulfilled" && projectsRes.value?.ok && Array.isArray(projectsRes.value.projects)) {
      dashboardData.projects = projectsRes.value.projects.map((project, index) => ({
        id: project.id || project.path || project.name || `project-${index}`,
        name: project.name || "Workspace",
        branch: project.branch || (project.git ? "Git" : "Local"),
        updated: project.last_commit || (project.git ? "Git" : "Local"),
        status: project.dirty ? "review" : "active",
        statusLabel: project.dirty ? "ALTERAÇÕES" : project.git ? "GIT LIMPO" : "SEM GIT",
        progress: typeof project.progress === "number" ? project.progress : null,
      }));
      dashboardData.projectCount = dashboardData.projects.length;
      changed = true;
    }

    const runtimeTasks = runtimeTasksRes.status === "fulfilled" && Array.isArray(runtimeTasksRes.value?.tasks)
      ? runtimeTasksRes.value.tasks.map((task) => ({
          id: task.id,
          title: task.metadata?.title || task.title || task.description || task.id,
          state: task.state || "queued",
          permission: task.permission_level || "P1",
        }))
      : [];
    const guardianPending = guardianRes.status === "fulfilled" && Array.isArray(guardianRes.value?.pending)
      ? guardianRes.value.pending.map((approval) => ({
          id: approval.id,
          title: approval.action || "Aprovação Guardian",
          state: "awaiting_approval",
          permission: `P${approval.risk_level ?? "?"}`,
        }))
      : [];
    if (runtimeTasksRes.status === "fulfilled" || guardianRes.status === "fulfilled") {
      dashboardData.tasks = [...guardianPending, ...runtimeTasks];
      dashboardData.taskCount = dashboardData.tasks.length;
      dashboardData.pendingApprovals = guardianPending.length;
      dashboardData.runningTasks = dashboardData.tasks.filter((task) => task.state === "running").length;
      store.state.tasks = dashboardData.tasks;
      changed = true;
    }

    if (vaultRes.status === "fulfilled" && vaultRes.value?.counts) {
      const index = vaultRes.value;
      dashboardData.vaultConnected = true;
      dashboardData.vaultCount = Number(index.counts.md) || 0;
      dashboardData.notes = (Array.isArray(index.files) ? index.files : [])
        .filter((file) => file.ext === ".md")
        .sort((a, b) => Number(b.mtime || 0) - Number(a.mtime || 0))
        .slice(0, 3)
        .map((file) => ({
          id: file.path,
          path: file.path,
          title: file.title || file.stem || file.name,
          folder: file.folder === "." ? "Vault" : file.folder,
          updated: relativeTime(file.mtime),
          status: file.status || "NOTA",
          links: Array.isArray(file.links) ? file.links : [],
        }));
      dashboardData.vaultLinks = dashboardData.notes.reduce((total, note) => total + note.links.length, 0);
      changed = true;
    } else if (vaultRes.status === "fulfilled") {
      dashboardData.vaultConnected = false;
      dashboardData.vaultCount = 0;
      dashboardData.notes = [];
      changed = true;
    }

    if (spectorRes.status === "fulfilled" && spectorRes.value?.module === "spector") {
      store.state.spectorOverview = spectorRes.value;
      changed = true;
    }

    // Real telemetry is available from existing state; never display seeded activity as live data.
    dashboardData.loading = false;
    if (changed) draw();
  }
  syncHardwareTelemetry();
  syncDashboardFromBackend();

  return () => {
    unmountedDash = true;
    document.removeEventListener("keydown", onKeyDown);
    clearTimeout(replyTimer);
    clearInterval(clockTimer);
    clearTextFx();
    coreCtrl?.destroy();
    unsubLife?.();
    unsubStore?.();
    layoutEditCleaning?.();
    connectionResizeObserver?.disconnect();
    connectionResizeObserver = null;
    document.querySelectorAll(".dash-layout-drag-ghost, .dash-layout-placeholder").forEach((el) => el.remove());
  };
}
