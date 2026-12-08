/* Module 01: Dashboard & Shell (Núcleo oficial + Card de Boas-Vindas Customizável + Layouts & Ordem) */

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
  let replyTimer = null;
  let clockTimer = null;
  let fxCleanups = [];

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
    const operatorName = dc.operatorName || "Senhor";
    const greeting = greetingForNow(dc);
    const subtitle =
      dc.subtitle ||
      `${runningTasks.length} tarefa em execução, ${pendingApprovals.length} aprovações Guardian aguardando sua decisão e ${s.projects.length} workspaces monitorados.`;

    const widgetOrder = Array.isArray(dc.widgetOrder)
      ? dc.widgetOrder
      : ["welcome", "overview", "focus", "projects", "health", "pulse", "suggestion", "notifications"];

    const widgetRenderers = {
      welcome: () => {
        if (w.welcome === false) return "";
        const spanCls = layout === "balanced" ? "col-span-6" : layout === "core-hero" ? "col-span-12" : "col-span-7";
        const variantCls = `welcome-card-${welcomeStyle}`;
        return `
          <article class="panel corner-tick ${spanCls} dash-welcome-panel presence-card ${variantCls} no-tilt">
            ${
              dc.showCoreInWelcome !== false
                ? `<div class="mini-core-frame" title="Arraste para girar 3D · Clique para Ping Sináptico">
                     <svg id="dash-mini-core" style="width:100%;height:100%;" role="img" aria-label="Núcleo sináptico-orbital do O.R.O.S."></svg>
                     <span id="dash-core-tag" class="core-tag-pill" style="${colorStyle}">${esc(lifeMeta.label.toUpperCase())}</span>
                   </div>`
                : ""
            }
            <div style="flex:1;min-width:0;display:flex;flex-direction:column;gap:11px;">
              <div style="display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:8px;">
                <span id="dash-hud-state" class="mono" style="font-size:var(--text-2xs);${colorStyle}">${esc(lifeMeta.hud)}</span>
                <div class="chip-row">
                  ${dc.showClock !== false ? `<span id="dash-live-clock" class="dash-clock-pill flip-clock tabular">${formatClock()}</span>` : ""}
                  <span id="dash-tele-line" class="mono" style="font-size:var(--text-2xs);color:var(--text-muted);">SINAPSES 14/48 · 14.8 Hz</span>
                </div>
              </div>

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
            </div>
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
    };

    container.innerHTML = `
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
                ["focus", "Focus & Compromissos"],
                ["projects", "Observatório dev/"],
                ["health", "Saúde do Sistema"],
                ["pulse", "Pulse · Atividade"],
                ["suggestion", "Sugestão do O.R.O.S."],
                ["notifications", "Notificações"],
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

      <section class="dash-grid dash-layout-${esc(layout)}" aria-label="Painel Operacional O.R.O.S.">
        ${widgetOrder.map((key) => widgetRenderers[key]?.() || "").join("")}
      </section>
    `;

    // Mount official core when visible in welcome card
    coreCtrl?.destroy();
    coreCtrl = null;
    const coreSvg = container.querySelector("#dash-mini-core");
    if (coreSvg) {
      coreCtrl = mountOrosCore(coreSvg, {
        initialState: curLife,
        preset: s.prefs.corePreset,
        onTelemetry: ({ synapses, freq }) => {
          const tl = container.querySelector("#dash-tele-line");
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
      const initClockEl = container.querySelector("#dash-live-clock");
      if (initClockEl) updateFlipClock(initClockEl, formatClock(), store);
      clockTimer = setInterval(() => {
        const el = container.querySelector("#dash-live-clock");
        if (el) updateFlipClock(el, formatClock(), store);
      }, 1000);
    }

    const triggerDashboardTextFx = () => {
      clearTextFx();
      const titleEl = container.querySelector("#dash-welcome-title");
      const subEl = container.querySelector("#dash-welcome-sub");
      const hudEl = container.querySelector("#dash-hud-state");
      if (hudEl) fxCleanups.push(scrambleReveal(hudEl, hudEl.textContent, { store, durationMs: 260 }));
      if (titleEl) fxCleanups.push(typewriteOnce(titleEl, `${greeting}, ${operatorName}.`, { store, speedMs: 32, delayMs: 80 }));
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
      container.querySelectorAll("[data-kpi-count]").forEach((el) => {
        fxCleanups.push(countUpNumber(el, Number(el.getAttribute("data-kpi-count")), { store, durationMs: 420 }));
      });
    };
    triggerDashboardTextFx();

    container.querySelector("#dash-open-welcome")?.addEventListener("click", () => shell.openWelcome());
    container.querySelector("#dash-replay-anim")?.addEventListener("click", () => {
      animateViewEntrance(container, 280, 1.1, store);
      triggerDashboardTextFx();
    });
    container.querySelector("#dash-customize-studio")?.addEventListener("click", () => {
      shell.openConfigSection("dashboard");
    });

    container.querySelector("#dash-widgets-btn")?.addEventListener("click", (e) => {
      e.stopPropagation();
      widgetMenuOpen = !widgetMenuOpen;
      container.querySelector("#dash-widgets-popover")?.classList.toggle("hidden", !widgetMenuOpen);
    });
    container.querySelectorAll("[data-widget-toggle]").forEach((cb) => {
      cb.addEventListener("change", () => {
        const key = cb.getAttribute("data-widget-toggle");
        store.state.dashboardWidgets[key] = cb.checked;
        store.notify("widgets");
      });
    });

    container.querySelector("#dash-go-immersion")?.addEventListener("click", () => shell.navigate("immersion"));
    container.querySelector("#dash-go-focus")?.addEventListener("click", () => shell.navigate("focus"));
    container.querySelector("#dash-go-daily")?.addEventListener("click", () => shell.openVaultDock("daily-2026-12-07"));

    container.querySelector("#dash-sync-telemetry")?.addEventListener("click", () => {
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

    const cmdInput = container.querySelector("#dash-cmd-input");
    cmdInput?.addEventListener("focus", () => lifeState.pulseAttention("Foco no comando rápido"));

    container.querySelector("#dash-quick-cmd")?.addEventListener("submit", (e) => {
      e.preventDefault();
      const val = (cmdInput.value || "").trim();
      if (!val) return;
      cmdInput.value = "";
      const low = val.toLowerCase();
      lifeState.set("thinking", { source: "ORCHESTRATOR", reason: `Interpretando "${val}"` });
      clearTimeout(replyTimer);
      replyTimer = setTimeout(() => {
        let reply = `Comando "${val}" registrado no barramento, ${operatorName}. Deseja executá-lo em Command ou delegar ao agy?`;
        if (low.includes("vault")) {
          reply = `Abrindo o Vault Dock com Etapa-1-Arquitetura.md para revisão, ${operatorName}.`;
          shell.openVaultDock("etapa-1-arquitetura");
        } else if (low.includes("status") || low.includes("saude")) {
          reply = `Sistemas nominais, ${operatorName}: qwen2.5:3b ativo em ${s.hardware.vramUsedGb} GB VRAM, ${pendingApprovals.length} aprovações pendentes.`;
        } else if (low.includes("pytest") || low.includes("teste")) {
          reply = `Suíte offline F00 a F29 disponível em Command ou Projects, ${operatorName}.`;
        }
        store.emitEvent("ORCHESTRATOR", "quick.command", { text: val }, 14.2);
        const tray = container.querySelector("#dash-cmd-reply");
        if (tray) {
          tray.textContent = reply;
          tray.classList.remove("hidden");
        }
        lifeState.set("communicating", { source: "ORCHESTRATOR", reason: "Resposta rápida", durationMs: 1100 });
      }, 420);
    });
  }

  draw();

  unsubLife = lifeState.subscribe((nextState, meta) => {
    coreCtrl?.setState(nextState);
    const pill = container.querySelector("#dash-core-tag");
    const hud = container.querySelector("#dash-hud-state");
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
      return;
    }
    if (["widgets", "tasks", "notifications", "dashboard", "reset"].includes(topic)) {
      draw();
    }
  });

  return () => {
    clearTimeout(replyTimer);
    clearInterval(clockTimer);
    clearTextFx();
    coreCtrl?.destroy();
    unsubLife?.();
    unsubStore?.();
  };
}
