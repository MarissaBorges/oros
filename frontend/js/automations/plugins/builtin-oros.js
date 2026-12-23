/* O.R.O.S. Built-in Native Automation Plugins (Wake Daemon, Sentinel, Vault Gardener, Guardian, Background Runtime) */

import {
  escHtml,
  formatRelativeBr,
  renderKpiStrip,
  renderSectionHeader,
  renderStatusPill,
} from "../contract.js";
import { openEventBuilder, isOwnedByExternalAutomation } from "../../event-builder.js";
import { CINEMATIC_MODULE_IDS } from "../../event-scene-manager.js";

async function safeJson(url, options = {}) {
  const headers = { "Content-Type": "application/json", ...(options.headers || {}) };
  const csrfMatch = document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/);
  if (csrfMatch && !headers["X-CSRFToken"]) headers["X-CSRFToken"] = decodeURIComponent(csrfMatch[1]);
  const res = await fetch(url, { ...options, headers });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data?.error || `HTTP ${res.status}`);
  return data;
}

export function createBuiltinOrosPlugins({ store, lifeState, shell } = {}) {
  // 1. Wake Word PipeWire
  let wakeState = { active: false, running: false, detail: "Aguardando consulta", updatedAt: null };
  const wakePlugin = {
    id: "wake-daemon",
    name: "Wake Word PipeWire",
    category: "Voz Contínua",
    icon: "hearing",
    description: "Escuta contínua de palavra de ativação (\"Oros\") via PipeWire sem bloqueio de UI.",
    capabilities: ["customPanel", "manualRun", "telemetry"],
    getStatus() {
      const on = Boolean(wakeState.active || wakeState.running);
      return {
        status: on ? "active" : "paused",
        label: on ? "ATIVO" : "PAUSADO",
        tone: on ? "active" : "muted",
        trigger: "PIPEWIRE DAEMON",
        lastRun: formatRelativeBr(wakeState.updatedAt),
        kind: "O.R.O.S. · Áudio",
        summary: on ? "Escutando palavra de ativação" : "Daemon em espera",
      };
    },
    renderPanel(container, ctx) {
      let errMsg = "";
      async function load() {
        try {
          const data = await safeJson("/api/voice/wake/status");
          wakeState = { ...wakeState, ...data, active: Boolean(data.running ?? data.active), updatedAt: new Date().toISOString() };
        } catch (err) {
          errMsg = err.message;
        }
        ctx?.onStatusUpdated?.();
        draw();
      }
      function draw() {
        const on = Boolean(wakeState.active || wakeState.running);
        container.innerHTML = `
          <div class="oros-auto-workspace">
            <header class="oros-auto-header">
              <div>
                <span class="kicker">DAEMON LOCAL · PIPEWIRE</span>
                <div style="display:flex;align-items:center;gap:8px;margin-top:4px;">
                  <h2 class="panel-title" style="margin:0;">Wake Word PipeWire</h2>
                  ${renderStatusPill({ label: on ? "ATIVO" : "PAUSADO", tone: on ? "active" : "muted" })}
                </div>
              </div>
              <div class="oros-auto-header-actions">
                <button type="button" id="wake-refresh-btn" class="btn btn-sm">Atualizar</button>
                <button type="button" id="wake-toggle-btn" class="btn btn-sm ${on ? "" : "btn-primary"}">${on ? "Desativar Wake" : "Ativar Wake"}</button>
              </div>
            </header>
            ${errMsg ? `<div class="oros-auto-alert is-warning">${escHtml(errMsg)}</div>` : ""}
            ${renderKpiStrip([
              { label: "Estado", value: on ? "Escutando" : "Desligado" },
              { label: "Última Verificação", value: formatRelativeBr(wakeState.updatedAt) },
              { label: "Serviço", value: wakeState.service || "oros-wake.service" },
            ])}
            <section class="oros-auto-section">
              ${renderSectionHeader({ kicker: "TELEMETRIA", title: "Estado do Daemon de Wake" })}
              <div class="code-box">${escHtml(JSON.stringify(wakeState, null, 2))}</div>
            </section>
          </div>`;
        container.querySelector("#wake-refresh-btn")?.addEventListener("click", load);
        container.querySelector("#wake-toggle-btn")?.addEventListener("click", async () => {
          try {
            const res = await safeJson("/api/voice/wake/toggle", {
              method: "POST",
              body: JSON.stringify({ enabled: !on }),
            });
            wakeState = { ...wakeState, ...res, active: Boolean(res.running ?? res.enabled ?? !on), updatedAt: new Date().toISOString() };
            shell?.notifyUser?.({ title: "Wake Daemon atualizado", detail: wakeState.active ? "Escuta contínua ativada." : "Escuta pausada.", module: "Automations", statusLabel: "OK", level: "info" });
          } catch (err) {
            errMsg = err.message;
          }
          ctx?.onStatusUpdated?.();
          draw();
        });
      }
      draw();
      load();
      return { cleanup() {} };
    },
  };

  // 2. Arch Sentinel
  let sentinelData = { ok: false, updatedAt: null };
  const sentinelPlugin = {
    id: "arch-sentinel",
    name: "Arch Sentinel",
    category: "Sistema & Hardware",
    icon: "shield_with_heart",
    description: "Monitora saúde do sistema, memória, disco, GPU e serviços locais disponíveis.",
    capabilities: ["customPanel", "manualRun", "telemetry"],
    getStatus() {
      return {
        status: "active",
        label: sentinelData.ok ? "SAUDÁVEL" : "ATIVO",
        tone: "active",
        trigger: "SENTINEL PROBE",
        lastRun: formatRelativeBr(sentinelData.updatedAt),
        kind: "O.R.O.S. · Sistema",
        summary: sentinelData.summary || "Telemetria de host e VRAM",
      };
    },
    renderPanel(container, ctx) {
      let errMsg = "";
      async function probe(refresh = false) {
        try {
          const data = await safeJson(`/api/sentinel/status${refresh ? "?refresh=1" : ""}`);
          sentinelData = { ...data, ok: true, updatedAt: new Date().toISOString() };
          lifeState?.set?.("idle", { silentEvent: true });
        } catch (err) {
          errMsg = err.message;
        }
        ctx?.onStatusUpdated?.();
        draw();
      }
      function draw() {
        container.innerHTML = `
          <div class="oros-auto-workspace">
            <header class="oros-auto-header">
              <div>
                <span class="kicker">DIAGNÓSTICO DO HOST</span>
                <div style="display:flex;align-items:center;gap:8px;margin-top:4px;">
                  <h2 class="panel-title" style="margin:0;">Arch Sentinel</h2>
                  ${renderStatusPill({ label: sentinelData.ok ? "ONLINE" : "AGUARDANDO", tone: sentinelData.ok ? "active" : "warning" })}
                </div>
              </div>
              <button type="button" id="sentinel-probe-btn" class="btn btn-sm btn-primary">Coletar Snapshot Agora</button>
            </header>
            ${errMsg ? `<div class="oros-auto-alert is-warning">${escHtml(errMsg)}</div>` : ""}
            <section class="oros-auto-section">
              ${renderSectionHeader({ kicker: "RESULTADO", title: "Telemetria Atual do Sistema" })}
              <div class="code-box">${escHtml(JSON.stringify(sentinelData, null, 2))}</div>
            </section>
          </div>`;
        container.querySelector("#sentinel-probe-btn")?.addEventListener("click", () => probe(true));
      }
      draw();
      probe(false);
      return { cleanup() {} };
    },
  };

  // 3. Vault Gardener & Git Sync
  let gardenData = { updatedAt: null, git: null, garden: null };
  const vaultPlugin = {
    id: "vault-gardener",
    name: "Vault Gardener & Git",
    category: "Conhecimento",
    icon: "psychiatry",
    description: "Organização automática do Obsidian Vault (/home/borges/minha-mente) e snapshots Git.",
    capabilities: ["customPanel", "manualRun", "telemetry"],
    getStatus() {
      return {
        status: "active",
        label: "ATIVO",
        tone: "active",
        trigger: "VAULT + GIT",
        lastRun: formatRelativeBr(gardenData.updatedAt),
        kind: "O.R.O.S. · Vault",
        summary: gardenData.git?.isRepo ? `Branch ${gardenData.git.branch || "main"}` : "Curadoria e backup do Vault",
      };
    },
    renderPanel(container, ctx) {
      let errMsg = "";
      let outputMsg = "";
      async function load() {
        try {
          const git = await safeJson("/api/vault/git/status");
          gardenData = { ...gardenData, git, updatedAt: new Date().toISOString() };
        } catch (err) {
          errMsg = err.message;
        }
        ctx?.onStatusUpdated?.();
        draw();
      }
      function draw() {
        const g = gardenData.git || {};
        container.innerHTML = `
          <div class="oros-auto-workspace">
            <header class="oros-auto-header">
              <div>
                <span class="kicker">OBSIDIAN VAULT · AUTOMATION</span>
                <div style="display:flex;align-items:center;gap:8px;margin-top:4px;">
                  <h2 class="panel-title" style="margin:0;">Vault Gardener &amp; Git Sync</h2>
                  ${renderStatusPill({ label: g.isRepo ? (g.clean ? "LIMPO" : "PENDÊNCIAS") : "SEM GIT", tone: g.clean ? "active" : "warning" })}
                </div>
              </div>
              <div class="oros-auto-header-actions">
                <button type="button" id="vg-run-garden" class="btn btn-sm">Executar Daily Garden</button>
                <button type="button" id="vg-git-commit" class="btn btn-sm btn-primary">Commit Snapshot</button>
              </div>
            </header>
            ${errMsg ? `<div class="oros-auto-alert is-warning">${escHtml(errMsg)}</div>` : ""}
            ${outputMsg ? `<div class="oros-auto-alert is-success">${escHtml(outputMsg)}</div>` : ""}
            ${renderKpiStrip([
              { label: "Repositório Git", value: g.isRepo ? g.branch || "main" : "Não inicializado" },
              { label: "Arquivos Alterados", value: String(g.files?.length ?? 0) },
              { label: "Última Checagem", value: formatRelativeBr(gardenData.updatedAt) },
            ])}
          </div>`;
        container.querySelector("#vg-run-garden")?.addEventListener("click", async () => {
          try {
            const res = await safeJson("/api/vault/garden", { method: "POST", body: "{}" });
            gardenData.garden = res;
            gardenData.updatedAt = new Date().toISOString();
            outputMsg = "Daily Garden executado com sucesso.";
          } catch (err) {
            errMsg = err.message;
          }
          ctx?.onStatusUpdated?.();
          draw();
        });
        container.querySelector("#vg-git-commit")?.addEventListener("click", async () => {
          try {
            const res = await safeJson("/api/vault/git/commit", { method: "POST", body: JSON.stringify({ push: false }) });
            outputMsg = res.nothingToCommit ? "Nenhuma alteração pendente para commit." : `Snapshot salvo (${res.shortHash || "OK"}).`;
            await load();
          } catch (err) {
            errMsg = err.message;
            draw();
          }
        });
      }
      draw();
      load();
      return { cleanup() {} };
    },
  };

  // 4. Guardian Gate (P0–P4)
  let guardianState = { pending: [], audit: [], updatedAt: null };
  const guardianPlugin = {
    id: "guardian-gate",
    name: "Guardian P0–P4",
    category: "Governança & Segurança",
    icon: "verified_user",
    description: "Fila de aprovações de ações críticas (shell, exclusão no vault, browser) e trilha de auditoria.",
    capabilities: ["customPanel", "telemetry"],
    getStatus() {
      const n = guardianState.pending.length;
      return {
        status: "active",
        label: n > 0 ? `${n} PENDENTE(S)` : "MONITORANDO",
        tone: n > 0 ? "warning" : "active",
        trigger: "POLICY GATE",
        lastRun: formatRelativeBr(guardianState.updatedAt),
        kind: "O.R.O.S. · Segurança",
        summary: `${n} aprovações pendentes · ${guardianState.audit.length} registros`,
      };
    },
    renderPanel(container, ctx) {
      let errMsg = "";
      async function load() {
        try {
          const res = await safeJson("/api/guardian");
          guardianState = { pending: res.pending || [], audit: res.audit || [], updatedAt: new Date().toISOString() };
        } catch (err) {
          errMsg = err.message;
        }
        ctx?.onStatusUpdated?.();
        draw();
      }
      function draw() {
        container.innerHTML = `
          <div class="oros-auto-workspace">
            <header class="oros-auto-header">
              <div>
                <span class="kicker">PERMISSÕES &amp; AUDITORIA</span>
                <div style="display:flex;align-items:center;gap:8px;margin-top:4px;">
                  <h2 class="panel-title" style="margin:0;">Guardian P0–P4</h2>
                  ${renderStatusPill({ label: guardianState.pending.length ? `${guardianState.pending.length} PENDENTES` : "NOMINAL", tone: guardianState.pending.length ? "warning" : "active" })}
                </div>
              </div>
              <button type="button" id="guard-refresh-btn" class="btn btn-sm">Atualizar Fila</button>
            </header>
            ${errMsg ? `<div class="oros-auto-alert is-warning">${escHtml(errMsg)}</div>` : ""}
            <section class="oros-auto-section">
              ${renderSectionHeader({ kicker: "APROVAÇÕES", title: `Solicitações Pendentes (${guardianState.pending.length})` })}
              <div class="oros-auto-list">
                ${
                  guardianState.pending.length
                    ? guardianState.pending
                        .map(
                          (item) => `
                        <div class="oros-auto-lead-row">
                          <div>
                            <strong>${escHtml(item.action || item.id)}</strong>
                            <span class="mono" style="display:block;font-size:10px;color:var(--text-muted);">${escHtml(item.resource || "")}</span>
                          </div>
                          <button type="button" class="btn btn-sm btn-primary" data-guard-approve="${escHtml(item.id)}">Aprovar</button>
                        </div>`
                        )
                        .join("")
                    : `<div class="oros-auto-alert">Nenhuma ação aguardando aprovação no momento.</div>`
                }
              </div>
            </section>
          </div>`;
        container.querySelector("#guard-refresh-btn")?.addEventListener("click", load);
        container.querySelectorAll("[data-guard-approve]").forEach((btn) => {
          btn.addEventListener("click", async () => {
            const id = btn.getAttribute("data-guard-approve");
            try {
              await safeJson(`/api/guardian/${encodeURIComponent(id)}/approve`, { method: "POST", body: "{}" });
              await load();
            } catch (err) {
              errMsg = err.message;
              draw();
            }
          });
        });
      }
      draw();
      load();
      return { cleanup() {} };
    },
  };

  // 5. Background Runtime
  let bgTasks = [];
  let bgUpdatedAt = null;
  const runtimePlugin = {
    id: "background-runtime",
    name: "Background Runtime",
    category: "Orquestração",
    icon: "memory",
    description: "Execução assíncrona não-bloqueante de tarefas em segundo plano (Research, Terminal, Antigravity).",
    capabilities: ["customPanel", "telemetry"],
    getStatus() {
      const running = bgTasks.filter((t) => t.state === "running" || t.state === "queued").length;
      return {
        status: "active",
        label: running ? `${running} EM EXECUÇÃO` : "NOMINAL",
        tone: running ? "warning" : "active",
        trigger: "TASK SUPERVISOR",
        lastRun: formatRelativeBr(bgUpdatedAt),
        kind: "O.R.O.S. · Runtime",
        summary: `${bgTasks.length} tarefas registradas`,
      };
    },
    renderPanel(container, ctx) {
      let errMsg = "";
      async function load() {
        try {
          const res = await safeJson("/api/runtime/tasks");
          bgTasks = Array.isArray(res.tasks) ? res.tasks : [];
          bgUpdatedAt = new Date().toISOString();
        } catch (err) {
          errMsg = err.message;
        }
        ctx?.onStatusUpdated?.();
        draw();
      }
      function draw() {
        container.innerHTML = `
          <div class="oros-auto-workspace">
            <header class="oros-auto-header">
              <div>
                <span class="kicker">BACKGROUND EXECUTION RUNTIME</span>
                <div style="display:flex;align-items:center;gap:8px;margin-top:4px;">
                  <h2 class="panel-title" style="margin:0;">Background Runtime</h2>
                  ${renderStatusPill({ label: "OPERACIONAL", tone: "active" })}
                </div>
              </div>
              <button type="button" id="bgrt-refresh-btn" class="btn btn-sm">Atualizar Tarefas</button>
            </header>
            ${errMsg ? `<div class="oros-auto-alert is-warning">${escHtml(errMsg)}</div>` : ""}
            <section class="oros-auto-section">
              ${renderSectionHeader({ kicker: "FILA PERSISTIDA", title: `Tarefas Recentes (${bgTasks.length})` })}
              <div class="oros-auto-list">
                ${
                  bgTasks.length
                    ? bgTasks
                        .slice(0, 12)
                        .map(
                          (t) => `
                        <div class="oros-auto-lead-row">
                          <div>
                            <strong>${escHtml(t.title || t.task_type || t.id)}</strong>
                            <span class="mono" style="display:block;font-size:10px;color:var(--text-muted);">${escHtml(t.id)} · ${escHtml(t.state || "")}</span>
                          </div>
                          <span class="badge">${escHtml(t.state || "unknown")}</span>
                        </div>`
                        )
                        .join("")
                    : `<div class="oros-auto-alert">Nenhuma tarefa de fundo registrada até o momento.</div>`
                }
              </div>
            </section>
          </div>`;
        container.querySelector("#bgrt-refresh-btn")?.addEventListener("click", load);
      }
      draw();
      load();
      return { cleanup() {} };
    },
  };

  // 0. Eventos (sem botão flutuante)
  let eventsState = { events: [], triggers: [], modules: [], updatedAt: null };
  const eventsPlugin = {
    id: "oros-events",
    name: "Eventos",
    category: "Apresentações & Voz",
    icon: "auto_awesome",
    description: "Crie eventos personalizados, defina gatilhos (voz, texto, agenda, manual) e ordene as 13 cenas cinematográficas.",
    capabilities: ["customPanel", "manualRun"],
    getStatus() {
      const evCount = eventsState.events.length;
      return {
        status: "active",
        label: evCount ? `${evCount} EVENTO(S)` : "ATIVO",
        tone: "active",
        trigger: "VOZ · AGENDA · MANUAL",
        lastRun: formatRelativeBr(eventsState.updatedAt),
        kind: "O.R.O.S. · Eventos",
        summary: `${evCount} eventos · ${eventsState.triggers.length} gatilhos · ${CINEMATIC_MODULE_IDS.length} cenas`,
      };
    },
    renderPanel(container, ctx) {
      let errMsg = "";
      async function load() {
        try {
          const [evRes, trgRes, modRes] = await Promise.all([
            safeJson("/api/events/definitions"),
            safeJson("/api/events/triggers").catch(() => ({ triggers: [] })),
            safeJson("/api/events/modules").catch(() => ({ modules: [] })),
          ]);
          const ownedEvents = (Array.isArray(evRes.events) ? evRes.events : []).filter((ev) => !isOwnedByExternalAutomation(ev));
          const ownedIds = new Set(ownedEvents.map((ev) => ev.id));
          eventsState = {
            events: ownedEvents,
            triggers: (Array.isArray(trgRes.triggers) ? trgRes.triggers : []).filter((t) => ownedIds.has(t.event_id)),
            modules: Array.isArray(modRes.modules)
              ? modRes.modules.map((m) => ({ id: m.id, desc: m.description || m.desc || m.id }))
              : CINEMATIC_MODULE_IDS.map((id) => ({ id, desc: id })),
            updatedAt: new Date().toISOString(),
          };
        } catch (err) {
          errMsg = err.message;
        }
        ctx?.onStatusUpdated?.();
        draw();
      }
      function draw() {
        const ep = window.orosApp?.eventPresentation;
        container.innerHTML = `
          <div class="oros-auto-workspace">
            <header class="oros-auto-header">
              <div>
                <span class="kicker">APRESENTAÇÕES &amp; GATILHOS</span>
                <div style="display:flex;align-items:center;gap:8px;margin-top:4px;">
                  <h2 class="panel-title" style="margin:0;">Eventos</h2>
                  ${renderStatusPill({ label: `${CINEMATIC_MODULE_IDS.length} CENAS`, tone: "active" })}
                </div>
              </div>
              <div class="oros-auto-header-actions">
                <button type="button" id="ev-refresh-btn" class="btn btn-sm">Atualizar</button>
                <button type="button" id="ev-builder-btn" class="btn btn-sm btn-primary">+ Criar / gerenciar eventos</button>
              </div>
            </header>
            ${errMsg ? `<div class="oros-auto-alert is-warning">${escHtml(errMsg)}</div>` : ""}
            ${renderKpiStrip([
              { label: "Eventos Salvos", value: String(eventsState.events.length) },
              { label: "Gatilhos Ativos", value: String(eventsState.triggers.length) },
              { label: "Cenas Disponíveis", value: String(CINEMATIC_MODULE_IDS.length) },
            ])}
            <section class="oros-auto-section">
              ${renderSectionHeader({ kicker: "EVENTOS", title: "Executar Sequência Completa" })}
              <div style="display:flex;gap:8px;flex-wrap:wrap;">
                <button type="button" class="btn btn-sm" data-run-event="cheguei">Executar Cheguei</button>
                <button type="button" class="btn btn-sm" data-run-event="bom_dia">Executar Bom dia</button>
                ${eventsState.events
                  .filter((e) => e.id !== "cheguei" && e.id !== "bom_dia")
                  .map((e) => `<button type="button" class="btn btn-sm" data-run-event="${escHtml(e.id)}">${escHtml(e.name)}</button>`)
                  .join("")}
              </div>
            </section>
            <section class="oros-auto-section">
              ${renderSectionHeader({ kicker: "PRÉVIA INDIVIDUAL", title: "Testar Cena (sem desativar 2º monitor)" })}
              <div class="evt-module-grid">
                ${CINEMATIC_MODULE_IDS.map((id) => `<button type="button" class="btn btn-sm" data-run-module="${escHtml(id)}">${escHtml(id)}</button>`).join("")}
              </div>
            </section>
          </div>`;
        container.querySelector("#ev-refresh-btn")?.addEventListener("click", load);
        container.querySelector("#ev-builder-btn")?.addEventListener("click", () => {
          openEventBuilder({
            modules: eventsState.modules,
            onRunEvent: (eventId) => ep?.run?.(eventId),
            onClose: load,
          });
        });
        container.querySelectorAll("[data-run-event]").forEach((btn) => {
          btn.addEventListener("click", () => ep?.run?.(btn.getAttribute("data-run-event")));
        });
        container.querySelectorAll("[data-run-module]").forEach((btn) => {
          btn.addEventListener("click", () => ep?.runModule?.(btn.getAttribute("data-run-module")));
        });
      }
      draw();
      load();
      return { cleanup() {} };
    },
    renderConfigPanel(container, ctx) {
      let monitors = [];
      async function loadMonitors() {
        try {
          const res = await safeJson("/api/events/presentation/monitors");
          monitors = Array.isArray(res.monitors) ? res.monitors : [];
        } catch {
          monitors = [];
        }
        draw();
      }
      function draw() {
        const prefs = store?.state?.prefs || {};
        const selectedMonitor = prefs.eventDisplayMonitor || "auto";
        const suspendSecondary = Boolean(prefs.eventSuspendSecondary);
        const fullscreen = prefs.eventFullscreen !== false;
        container.innerHTML = `
          <div class="oros-auto-drawer-body" style="display:flex;flex-direction:column;gap:14px;">
            <label style="display:flex;flex-direction:column;gap:6px;font-size:12px;color:var(--text-soft);">
              <span>Monitor principal</span>
              <select id="ev-cfg-primary-monitor" class="input">
                <option value="auto"${selectedMonitor === "auto" ? " selected" : ""}>Automático</option>
                ${monitors
                  .map((m) => `<option value="${escHtml(m.name)}"${selectedMonitor === m.name ? " selected" : ""}>${escHtml(m.name)}</option>`)
                  .join("")}
              </select>
            </label>
            <label class="chip" style="cursor:pointer;">
              <input type="checkbox" id="ev-cfg-fullscreen"${fullscreen ? " checked" : ""}>
              <span>Janela dedicada em tela cheia</span>
            </label>
            <label class="chip" style="cursor:pointer;">
              <input type="checkbox" id="ev-cfg-suspend-secondary"${suspendSecondary ? " checked" : ""}>
              <span>Blackout no monitor secundário</span>
            </label>
            <button type="button" id="ev-cfg-open-ws" class="btn btn-sm btn-primary">Abrir Painel Completo</button>
          </div>`;
        container.querySelector("#ev-cfg-primary-monitor")?.addEventListener("change", (ev) => {
          store?.updatePrefs?.({ eventDisplayMonitor: ev.target.value });
          shell?.notifyUser?.({ title: "Monitor atualizado", detail: `Monitor principal: ${ev.target.value}`, module: "eventos", level: "info" });
        });
        container.querySelector("#ev-cfg-fullscreen")?.addEventListener("change", (ev) => {
          store?.updatePrefs?.({ eventFullscreen: ev.target.checked });
          shell?.notifyUser?.({ title: "Tela cheia atualizada", detail: ev.target.checked ? "Janela dedicada em tela cheia ativada." : "Janela dedicada desativada.", module: "eventos", level: "info" });
        });
        container.querySelector("#ev-cfg-suspend-secondary")?.addEventListener("change", (ev) => {
          store?.updatePrefs?.({ eventSuspendSecondary: ev.target.checked });
          shell?.notifyUser?.({ title: "Blackout atualizado", detail: ev.target.checked ? "Monitor secundário será escurecido nas apresentações." : "Monitor secundário mantido ativo.", module: "eventos", level: "info" });
        });
        container.querySelector("#ev-cfg-open-ws")?.addEventListener("click", () => ctx?.openWorkspace?.());
      }
      draw();
      loadMonitors();
      return { cleanup() {} };
    },
  };

  return [eventsPlugin, wakePlugin, sentinelPlugin, vaultPlugin, guardianPlugin, runtimePlugin];
}
