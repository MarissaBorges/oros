/* O.R.O.S. Built-in Native Automation Plugins (Wake Daemon, Sentinel, Vault Gardener, Guardian, Background Runtime) */

import {
  escHtml,
  formatRelativeBr,
  renderKpiStrip,
  renderSectionHeader,
  renderStatusPill,
} from "../contract.js";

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

  return [wakePlugin, sentinelPlugin, vaultPlugin, guardianPlugin, runtimePlugin];
}
