/* Module 01: Dashboard & Shell (Núcleo oficial + Card de Boas-Vindas Customizável + Layouts & Ordem) */

import { apiGet, apiPost } from "../api-client.js";
import { mountOrosCore } from "../core-engine.js";
import { LIFE_STATES } from "../life-state.js";
import { animateViewEntrance, updateFlipClock } from "../motion.js";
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

export function render(container, { store, lifeState, shell, esc }) {
  let coreCtrl = null;
  let unsubStore = null;
  let unsubLife = null;
  let widgetMenuOpen = false;
  let visualModalOpen = false;
  let replyTimer = null;
  let clockTimer = null;
  let fxCleanups = [];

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
    const pendingApprovals = s.tasks.filter((t) => t.state === "awaiting_approval");
    const runningTasks = s.tasks.filter((t) => t.state === "running");
    const activeAutos = s.automations.filter((a) => a.status === "active").length;
    const w = s.dashboardWidgets;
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
          : `${runningTasks.length} tarefa em execução, ${pendingApprovals.length} aprovações Guardian aguardando sua decisão e ${s.projects.length} workspaces monitorados.`;

    const widgetOrder = Array.isArray(dc.widgetOrder)
      ? dc.widgetOrder
      : [
          "welcome",
          "overview",
          "telemetry_rings",
          "weekly_goal",
          "quick_actions",
          "knowledge_vault",
          "focus",
          "projects",
          "health",
          "pulse",
          "suggestion",
          "notifications",
          "quick_terminal",
          "recent_chats",
        ];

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

    const sparkPts = [34, 42, 30, 48, 38, 52, 44, 56, 39, 49, 45, 54]
      .map((y, idx) => `${idx * 24},${64 - y}`)
      .join(" ");

    const objectives = Array.isArray(s.focus?.objectives) ? s.focus.objectives : [];
    const doneObjectives = objectives.filter((o) => o.done).length;
    const goalPct = objectives.length ? Math.round((doneObjectives / objectives.length) * 100) : 0;
    const nextObjective = objectives.find((o) => !o.done) || objectives[0];
    const totalVaultLinks = s.notes.reduce((acc, n) => acc + (Array.isArray(n.links) ? n.links.length : 0), 0);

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
            ? `<div class="mini-core-frame" title="Arraste para girar 3D · Clique para Ping Sináptico">
                 <svg id="dash-mini-core" style="width:100%;height:100%;" role="img" aria-label="Núcleo sináptico-orbital do O.R.O.S."></svg>
                 <span id="dash-core-tag" class="core-tag-pill" style="${colorStyle}">${esc(lifeMeta.label.toUpperCase())}</span>
               </div>`
            : "";

        const rightBodyHtml = `
          <div style="flex:1;min-width:0;display:flex;flex-direction:column;gap:11px;">
            ${
              welcomeStyle === "terminal-shell"
                ? `<div class="term-prompt-line">${esc(operatorName.toLowerCase().replace(/\s+/g, "") || "senhor")}@oros:~$ <span id="dash-tele-line" style="color:var(--text-muted);margin-left:8px;">SINAPSES 14/48 · 14.8 Hz</span></div>`
                : `<div style="display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:8px;">
                     <span id="dash-hud-state" class="mono" style="font-size:var(--text-2xs);${colorStyle}">${esc(lifeMeta.hud)}</span>
                     <div class="chip-row">
                       ${dc.showClock !== false ? `<span id="dash-live-clock" class="dash-clock-pill flip-clock tabular">${formatClock()}</span>` : ""}
                       <span id="dash-tele-line" class="mono" style="font-size:var(--text-2xs);color:var(--text-muted);">SINAPSES 14/48 · 14.8 Hz</span>
                     </div>
                   </div>`
            }

            <div>
              <h2 id="dash-welcome-title" class="panel-title" style="font-size:var(--text-xl);">${esc(greeting)}, ${esc(operatorName)}.</h2>
              <p id="dash-welcome-sub" class="panel-sub prose-block fx-typing-line" style="margin-top:4px;">${esc(subtitle)}</p>
            </div>

            ${
              dc.showBriefingStats !== false
                ? `<div class="chip-row">
                     <span class="badge badge-accent">${runningTasks.length} em execução</span>
                     <span class="badge ${pendingApprovals.length ? "badge-warning" : "badge-success"}">${pendingApprovals.length} aprovações</span>
                     <span class="badge badge-secondary">${s.notes.length} notas Vault</span>
                     <span class="badge">${s.hardware.vramUsedGb}/${s.hardware.vramTotalGb} GB VRAM</span>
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
                  <span class="kpi-value tabular" data-kpi-count="${runningTasks.length}">${runningTasks.length}</span>
                  <span class="mono" style="font-size:10px;color:var(--accent);">RUNNING</span>
                </div>
              </div>
              <div class="kpi-tile">
                <span class="kicker">Aprovações P2/P3</span>
                <div style="display:flex;align-items:baseline;justify-content:space-between;">
                  <span class="kpi-value tabular" data-kpi-count="${pendingApprovals.length}">${pendingApprovals.length}</span>
                  <span class="mono" style="font-size:10px;color:var(--state-warning);">${pendingApprovals.length ? "PENDENTE" : "LIMPO"}</span>
                </div>
              </div>
              <div class="kpi-tile">
                <span class="kicker">Workspaces /dev</span>
                <div style="display:flex;align-items:baseline;justify-content:space-between;">
                  <span class="kpi-value tabular" data-kpi-count="${s.projects.length}">${s.projects.length}</span>
                  <span class="mono" style="font-size:10px;color:var(--secondary);">ATIVOS</span>
                </div>
              </div>
              <div class="kpi-tile">
                <span class="kicker">Automações</span>
                <div style="display:flex;align-items:baseline;justify-content:space-between;">
                  <span class="kpi-value tabular" data-kpi-count="${activeAutos}">${activeAutos}</span>
                  <span class="mono" style="font-size:10px;color:var(--state-success);">ATIVAS</span>
                </div>
              </div>
            </div>
          </article>`;
      },

      focus: () => {
        if (!w.focus) return "";
        const spanCls = layout === "core-hero" ? "col-span-6" : "col-span-4";
        return `
          <article class="panel ${spanCls} dash-widget-md">
            <header class="panel-head">
              <div>
                <h2 class="panel-title">Focus &amp; Tarefas</h2>
                <p class="panel-sub">Bloco atual: ${s.focus.durationMin} min</p>
              </div>
              <a href="#tasks" class="mono" style="font-size:var(--text-2xs);color:var(--accent);">VER TASKS</a>
            </header>
            <div style="display:flex;flex-direction:column;gap:8px;">
              ${s.tasks
                .slice(0, 2)
                .map(
                  (t) => `
                <div class="panel-quiet" style="display:flex;align-items:center;justify-content:space-between;gap:8px;">
                  <div style="min-width:0;">
                    <p style="margin:0;font-size:var(--text-xs);font-weight:600;">${esc(t.title)}</p>
                    <span class="mono" style="font-size:10px;color:${t.state === "awaiting_approval" ? "var(--state-warning)" : "var(--accent)"};">${esc(t.state.toUpperCase())} · ${esc(t.permission)}</span>
                  </div>
                  <a href="#tasks" class="btn btn-sm">Abrir</a>
                </div>`
                )
                .join("")}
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
              <a href="#projects" class="mono" style="font-size:var(--text-2xs);color:var(--accent);">${s.projects.length} PROJETOS</a>
            </header>
            <div style="display:flex;flex-direction:column;gap:8px;">
              ${s.projects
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
                <p class="panel-sub">Telemetria local GTX 1650</p>
              </div>
              <span class="badge badge-success">${s.hardware.tempC}°C · NOMINAL</span>
            </header>
            <div style="display:flex;flex-direction:column;gap:10px;">
              <div>
                <div style="display:flex;justify-content:space-between;font-size:11px;margin-bottom:4px;" class="mono">
                  <span style="color:var(--text-soft);">${esc(s.hardware.cpuName)}</span>
                  <span>${s.hardware.cpuPct}%</span>
                </div>
                <div class="meter-track"><div class="meter-fill" style="width:${s.hardware.cpuPct}%;"></div></div>
              </div>
              <div>
                <div style="display:flex;justify-content:space-between;font-size:11px;margin-bottom:4px;" class="mono">
                  <span style="color:var(--text-soft);">${esc(s.hardware.gpuName)}</span>
                  <span>${s.hardware.vramUsedGb} / ${s.hardware.vramTotalGb} GB</span>
                </div>
                <div class="meter-track"><div class="meter-fill meter-fill-secondary" style="width:${Math.round((s.hardware.vramUsedGb / s.hardware.vramTotalGb) * 100)}%;"></div></div>
              </div>
              <div>
                <div style="display:flex;justify-content:space-between;font-size:11px;margin-bottom:4px;" class="mono">
                  <span style="color:var(--text-soft);">Memória RAM</span>
                  <span>${s.hardware.ramUsedGb} / ${s.hardware.ramTotalGb} GB</span>
                </div>
                <div class="meter-track"><div class="meter-fill" style="width:${Math.round((s.hardware.ramUsedGb / s.hardware.ramTotalGb) * 100)}%;background:var(--state-success);"></div></div>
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
              ${s.pulseEvents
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

      notifications: () => {
        if (!w.notifications) return "";
        const spanCls = layout === "core-hero" ? "col-span-6" : "col-span-3";
        return `
          <article class="panel ${spanCls}">
            <header class="panel-head">
              <div>
                <h2 class="panel-title">Notificações</h2>
              </div>
              <span class="mono" style="font-size:10px;color:var(--text-muted);">${s.notifications.length} ATIVAS</span>
            </header>
            <div style="display:flex;flex-direction:column;gap:8px;">
              ${s.notifications
                .slice(0, 2)
                .map(
                  (n) => `
                <a href="#${esc(n.route || "dashboard")}" class="panel-quiet" style="display:block;">
                  <strong style="font-size:var(--text-xs);display:block;">${esc(n.title)}</strong>
                  <span class="mono" style="font-size:10px;color:${n.level === "warning" ? "var(--state-warning)" : "var(--text-muted)"};">${esc(n.time)}</span>
                </a>`
                )
                .join("")}
            </div>
          </article>`;
      },

      telemetry_rings: () => {
        if (!w.telemetry_rings) return "";
        const spanCls = layout === "core-hero" ? "col-span-6" : "col-span-4";
        const ramPct = Math.round((s.hardware.ramUsedGb / s.hardware.ramTotalGb) * 100);
        const gpuPct = Math.round((s.hardware.vramUsedGb / s.hardware.vramTotalGb) * 100);
        const tempPct = Math.min(100, Math.round((s.hardware.tempC / 90) * 100));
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
              ${ringSvg(s.hardware.cpuPct, "CPU", `${s.hardware.cpuPct}%`, "var(--accent)")}
              ${ringSvg(ramPct, "RAM", `${ramPct}%`, "var(--state-success)")}
              ${ringSvg(gpuPct, "VRAM", `${gpuPct}%`, "var(--secondary)")}
              ${ringSvg(tempPct, "TEMP", `${s.hardware.tempC}°C`, "var(--state-warning)")}
            </div>
            <svg viewBox="0 0 264 42" style="width:100%;height:34px;overflow:visible;" aria-hidden="true">
              <polyline fill="none" stroke="var(--accent)" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" points="${sparkPts}" opacity="0.85"></polyline>
            </svg>
            <div class="dash-cognitive-bars">
              <div class="dash-cog-row">
                <span class="kicker">Foco</span>
                <div class="meter-track"><div class="meter-fill" style="width:${Math.max(40, goalPct || 83)}%;"></div></div>
                <span class="mono" style="text-align:right;font-size:10px;">${Math.max(40, goalPct || 83)}%</span>
              </div>
              <div class="dash-cog-row">
                <span class="kicker">Alinhamento</span>
                <div class="meter-track"><div class="meter-fill meter-fill-secondary" style="width:91%;"></div></div>
                <span class="mono" style="text-align:right;font-size:10px;">91%</span>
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
                <h2 class="panel-title">Objetivo da Semana</h2>
                <p class="panel-sub">${doneObjectives}/${objectives.length} etapas concluídas</p>
              </div>
              <a href="#focus" class="badge badge-accent">FOCUS</a>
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
                <p class="panel-sub">${s.notes.length} notas indexadas · ${totalVaultLinks} conexões</p>
              </div>
              <a href="#knowledge" class="mono" style="font-size:var(--text-2xs);color:var(--accent);">EXPLORAR →</a>
            </header>
            <div style="display:flex;flex-direction:column;gap:7px;">
              ${s.notes
                .slice(0, 3)
                .map(
                  (n) => `
                <button type="button" class="panel-quiet" data-dash-open-note="${esc(n.id)}" style="display:flex;justify-content:space-between;align-items:center;gap:8px;text-align:left;width:100%;">
                  <div style="min-width:0;">
                    <strong style="font-size:var(--text-xs);display:block;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">${esc(n.title)}</strong>
                    <span class="mono" style="font-size:10px;color:var(--text-muted);">${esc(n.folder)}/ · ${esc(n.updated)}</span>
                  </div>
                  <span class="badge">${esc(n.status)}</span>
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
              <div style="color:var(--text-soft);">OS: ${esc(s.hardware.os)} · GPU: ${esc(s.hardware.gpuName)} (${s.hardware.vramUsedGb}/${s.hardware.vramTotalGb} GB)</div>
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
                ["weekly_goal", "Objetivo da Semana"],
                ["quick_actions", "Ações Rápidas (6 Atalhos)"],
                ["knowledge_vault", "Conhecimento · Vault"],
                ["focus", "Focus & Compromissos"],
                ["projects", "Observatório dev/"],
                ["health", "Saúde do Sistema"],
                ["pulse", "Pulse · Atividade"],
                ["suggestion", "Sugestão do O.R.O.S."],
                ["notifications", "Notificações"],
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

      <section class="dash-grid dash-layout-${esc(layout)} dash-block-${esc(blockStyle)}" aria-label="Painel Operacional O.R.O.S.">
        ${widgetOrder.map((key) => widgetRenderers[key]?.() || "").join("")}
      </section>
    `;

    // Mount official core when visible in welcome card
    coreCtrl?.destroy();
    coreCtrl = null;
    const coreSvg = stageEl.querySelector("#dash-mini-core");
    if (coreSvg) {
      coreCtrl = mountOrosCore(coreSvg, {
        initialState: curLife,
        preset: s.prefs.corePreset,
        onTelemetry: ({ synapses, freq }) => {
          const tl = stageEl.querySelector("#dash-tele-line");
          if (tl) tl.textContent = `SINAPSES ${String(synapses).padStart(2, "0")}/48 · ${freq} Hz`;
        },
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
              `${runningTasks.length} tarefa ativa e ${pendingApprovals.length} aprovações Guardian aguardando decisão.`,
              `${s.projects.length} repositórios em /dev monitorados com ${s.notes.length} notas indexadas no Vault.`,
              `GTX 1650 · ${s.hardware.vramUsedGb}/${s.hardware.vramTotalGb} GB VRAM · ${s.hardware.activeModel}.`,
            ],
            { store, typeMs: 32, deleteMs: 18, pauseMs: 2500, startDelayMs: 380 }
          )
        );
      }
      stageEl.querySelectorAll("[data-kpi-count]").forEach((el) => {
        fxCleanups.push(countUpNumber(el, Number(el.getAttribute("data-kpi-count")), { store, durationMs: 420 }));
      });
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
      store.state.hardware.cpuPct = 18 + Math.floor(Math.random() * 14);
      store.emitEvent("SYSTEM", "telemetry.synced", { vram_gb: store.state.hardware.vramUsedGb }, 3.4);
      shell.notifyUser({
        title: "Telemetria sincronizada",
        detail: "Leituras de CPU, VRAM GTX 1650 e serviços atualizadas.",
        module: "System",
        statusLabel: "Concluído",
        level: "success",
      });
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

    modalSlot.querySelectorAll("[data-vm-cover]").forEach((b) => b.classList.toggle("active", b.getAttribute("data-vm-cover") === curCover));
    modalSlot.querySelectorAll("[data-vm-block]").forEach((b) => b.classList.toggle("active", b.getAttribute("data-vm-block") === curBlock));
    modalSlot.querySelectorAll("[data-vm-ent]").forEach((b) => b.classList.toggle("active", b.getAttribute("data-vm-ent") === curEnt));
    modalSlot.querySelectorAll("[data-vm-hover]").forEach((b) => b.classList.toggle("active", b.getAttribute("data-vm-hover") === curHover));
    modalSlot.querySelectorAll("[data-vm-cols]").forEach((b) => b.classList.toggle("active", b.getAttribute("data-vm-cols") === curCols));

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

            <div class="visual-row">
              <span class="visual-row-label">Digitação</span>
              <label style="display:inline-flex;align-items:center;gap:8px;padding-top:4px;cursor:pointer;">
                <input id="vm-text-fx" type="checkbox" ${p.textEffects !== false ? "checked" : ""}>
                <span style="font-size:var(--text-xs);color:var(--text-soft);">Efeito de digitação e cursor piscante</span>
              </label>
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
                ${[
                  ["orbital-wave", "Onda Orbital"],
                  ["rise", "Subir"],
                  ["zoom", "Zoom"],
                  ["flip-3d", "Virar 3D"],
                  ["slide-alt", "Deslizar"],
                  ["blur-focus", "Desfocar"],
                  ["none", "Nenhuma"],
                ]
                  .map(([id, lbl]) => `<button type="button" class="chip" data-vm-ent="${id}">${lbl}</button>`)
                  .join("")}
              </div>
            </div>

            <div class="visual-row">
              <span class="visual-row-label">Ao passar o mouse</span>
              <div class="chip-row">
                ${[
                  ["tilt-3d", "Inclinar 3D"],
                  ["lift", "Levantar"],
                  ["glow", "Brilhar"],
                  ["holo-glare", "Holográfico"],
                  ["aurora-border", "Aurora"],
                  ["none", "Nada"],
                ]
                  .map(([id, lbl]) => `<button type="button" class="chip" data-vm-hover="${id}">${lbl}</button>`)
                  .join("")}
              </div>
            </div>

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

    modalSlot.querySelector("#vm-text-fx")?.addEventListener("change", (e) => {
      store.updatePrefs({ textEffects: e.target.checked });
      draw();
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
  async function syncDashboardFromBackend() {
    try {
      const [summaryRes, spectorRes] = await Promise.allSettled([
        apiGet("/api/dashboard/summary"),
        apiGet("/api/spector/overview"),
      ]);
      if (unmountedDash) return;
      let changed = false;
      if (summaryRes.status === "fulfilled" && summaryRes.value?.ok) {
        const sum = summaryRes.value;
        if (sum.ollama?.active_model) {
          store.state.hardware.activeModel = sum.ollama.active_model;
          changed = true;
        }
        if (sum.sentinel?.disk?.percent_used !== undefined) {
          store.state.hardware.diskPct = Math.round(sum.sentinel.disk.percent_used);
          changed = true;
        }
      }
      if (spectorRes.status === "fulfilled" && spectorRes.value?.module === "spector") {
        store.state.spectorOverview = spectorRes.value;
        changed = true;
      }
      if (changed) draw();
    } catch {
      // keep local seed when offline
    }
  }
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
  };
}
