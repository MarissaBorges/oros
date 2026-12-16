/* Module 07: Tasks & Execution (Real /api/runtime/tasks + /api/guardian + Evidence Enforcement) */

import { apiDelete, apiGet, apiPost } from "../api-client.js";
import { animateInlineReveal, animateStagger } from "../motion.js";

const STATE_LABELS = {
  running: "EM EXECUÇÃO",
  awaiting_approval: "AGUARDANDO APROVAÇÃO",
  approved: "APROVADA",
  queued: "NA FILA",
  completed: "CONCLUÍDA",
  paused: "PAUSADA",
  cancelled: "CANCELADA",
  failed: "FALHOU",
  expired: "EXPIRADA",
  revoked: "REVOGADA",
  blocked: "BLOQUEADA",
};

const guardianPermission = (riskLevel) => ["P0", "P2", "P3"][Number(riskLevel)] || "P3";

const formatExpiresAt = (ts) => {
  if (!ts) return "";
  const diffSec = Math.round(Number(ts) - Date.now() / 1000);
  if (Number.isNaN(diffSec)) return "";
  if (diffSec <= 0) return "Expirada";
  const mins = Math.floor(diffSec / 60);
  return mins >= 60 ? `${Math.floor(mins / 60)}h ${mins % 60}m` : `${mins}m ${diffSec % 60}s`;
};

const extractShellPattern = (task) => {
  const args = task?.normalizedArgs;
  if (args && typeof args === "object" && args.command) {
    const argv = Array.isArray(args.args) ? args.args.join(" ") : "";
    return `${args.command}${argv ? ` ${argv}` : ""}`.trim();
  }
  const raw = String(task?.guardianAction || task?.title || "").trim();
  if (raw.startsWith("run_shell ")) return raw.slice("run_shell ".length).trim();
  if (raw.startsWith("run ")) return raw.slice("run ".length).trim();
  return raw;
};

const isShellTask = (task) => {
  const tool = String(task?.toolName || "");
  const act = String(task?.guardianAction || task?.title || "");
  return tool === "terminal_command" || tool === "run_shell" || act.startsWith("run ") || act.startsWith("run_shell ");
};

export function render(container, { store, lifeState, shell, esc }) {
  let filter = "all";
  let viewMode = "list";
  let selectedId = store.state.tasks[0]?.id || null;
  let showNewForm = false;
  let unmounted = false;
  let taskDetails = null;
  let submitting = false;
  let guardRules = [];
  let ruleTestCmd = "";
  let ruleTestResult = null;
  // Discard legacy demo tasks; only server records and explicitly local tasks are real.
  store.state.tasks = store.state.tasks.filter((task) => task.backendType === "local" && String(task.id).startsWith("t-"));

  async function syncTasksFromServer() {
    try {
      const [rtRes, guardRes, rulesRes] = await Promise.allSettled([
        apiGet("/api/runtime/tasks"),
        apiGet("/api/guardian"),
        apiGet("/api/guardian/rules"),
      ]);
      if (unmounted) return;
      if (rulesRes.status === "fulfilled" && Array.isArray(rulesRes.value?.rules)) {
        guardRules = rulesRes.value.rules;
      }
      const merged = [];
      const localTasks = store.state.tasks.filter((task) => task.backendType === "local" && String(task.id).startsWith("t-"));
      const rtTasks = rtRes.status === "fulfilled" && Array.isArray(rtRes.value?.tasks) ? rtRes.value.tasks : [];
      const rtTaskIds = new Set(rtTasks.map((t) => t.id));
      const rtGuardianIds = new Set(rtTasks.map((t) => t.metadata?.guardian_id).filter(Boolean));
      const guardMap = new Map();
      if (guardRes.status === "fulfilled") {
        (guardRes.value?.pending || []).forEach((g) => guardMap.set(g.id, g));
        (guardRes.value?.audit || []).forEach((g) => { if (!guardMap.has(g.id)) guardMap.set(g.id, g); });
      }

      if (guardRes.status === "fulfilled" && Array.isArray(guardRes.value?.pending)) {
        guardRes.value.pending.forEach((g) => {
          if (localTasks.some((task) => task.guardianId === g.id)) return;
          if (rtGuardianIds.has(g.id) || (g.task_id && rtTaskIds.has(g.task_id))) return;
          let parsedArgs = null;
          try { parsedArgs = g.handler_args_json ? JSON.parse(g.handler_args_json) : null; } catch { parsedArgs = null; }
          merged.push({
            id: g.id,
            backendType: g.reason?.startsWith("tasks_module:") ? "local" : "guardian",
            guardianId: g.id,
            title: g.action || "Aprovação Guardian",
            project: g.resource || "oros",
            resource: g.resource || "",
            origin: g.origin || "guardian",
            toolName: g.tool_name || "",
            normalizedArgs: parsedArgs,
            argsSha256: g.args_sha256 || "",
            expiresAt: g.expires_at || null,
            guardianAction: g.action || "",
            guardianStatus: g.status || "pending",
            state: "awaiting_approval",
            priority: "ALTA",
            due: g.created_at ? new Date(g.created_at * 1000).toLocaleTimeString("pt-BR") : "agora",
            estimate: "Guardian",
            permission: g.reason?.startsWith("tasks_module:") ? g.reason.split(":")[1] : guardianPermission(g.risk_level),
            evidence: "",
            vaultNoteId: "etapa-1-arquitetura",
            desc: `Recurso: ${g.resource || "sistema"}`,
          });
        });
      }
      if (guardRes.status === "fulfilled" && Array.isArray(guardRes.value?.audit)) {
        guardRes.value.audit.filter((g) => ["approved", "rejected", "revoked", "expired"].includes(g.status)).forEach((g) => {
          if (localTasks.some((task) => task.guardianId === g.id)) return;
          if (rtGuardianIds.has(g.id) || (g.task_id && rtTaskIds.has(g.task_id))) return;
          const mappedState = g.status === "approved" ? "approved" : (g.status === "expired" || g.status === "revoked" ? g.status : "cancelled");
          merged.push({
            id: g.id,
            backendType: g.reason?.startsWith("tasks_module:") ? "local" : "guardian",
            guardianId: g.id,
            title: g.action || "Aprovação Guardian",
            project: g.resource || "oros",
            resource: g.resource || "",
            origin: g.origin || "guardian",
            toolName: g.tool_name || "",
            argsSha256: g.args_sha256 || "",
            expiresAt: g.expires_at || null,
            guardianAction: g.action || "",
            guardianStatus: g.status,
            state: mappedState,
            priority: "MÉDIA",
            due: g.resolved_at ? new Date(g.resolved_at * 1000).toLocaleString("pt-BR") : "resolvida",
            estimate: "Guardian",
            permission: g.reason?.startsWith("tasks_module:") ? g.reason.split(":")[1] : guardianPermission(g.risk_level),
            evidence: "",
            vaultNoteId: "politica-guardian",
            desc: g.status === "approved"
              ? `Permissão autorizada para ${g.resource || "recurso"} (${g.origin || "guardian"}).`
              : `Status da autorização: ${g.status} (${g.resource || "recurso"}).`,
          });
        });
      }
      rtTasks.forEach((t) => {
        const g = guardMap.get(t.metadata?.guardian_id);
        merged.push({
          id: t.id,
          backendType: "runtime",
          title: t.metadata?.title || t.title || t.description || t.id,
          project: t.metadata?.project || t.task_type || "runtime",
          resource: g?.resource || t.metadata?.project || "",
          origin: t.metadata?.origin || g?.origin || t.origin || "runtime",
          toolName: t.metadata?.handler_name || g?.tool_name || "",
          normalizedArgs: t.input_payload || t.metadata?.handler_args || null,
          argsSha256: g?.args_sha256 || t.metadata?.args_sha256 || "",
          expiresAt: g?.expires_at || null,
          guardianAction: g?.action || t.action_name || "",
          guardianStatus: g?.status || null,
          state: t.state || "queued",
          priority: "MÉDIA",
          due: t.updated_at ? String(t.updated_at).slice(11, 16) : "hoje",
          estimate: t.metadata?.origin || "runtime",
          permission: t.permission_level || "P1",
          evidence: Array.isArray(t.evidences) && t.evidences.length ? String(t.evidences[0].summary || "verificada") : "",
          vaultNoteId: "etapa-1-arquitetura",
          desc: t.description || `Tarefa do Background Runtime (${t.state}).`,
          guardianId: t.metadata?.guardian_id || g?.id || null,
        });
      });
      store.state.tasks = [...localTasks, ...merged];
      if (!store.state.tasks.some((task) => task.id === selectedId)) selectedId = store.state.tasks[0]?.id || null;
      store.notify("tasks");
      draw();
      loadTaskDetails();
    } catch {
      // keep local tasks offline
    }
  }

  async function loadTaskDetails() {
    const id = selectedId;
    const task = store.state.tasks.find((item) => item.id === id);
    if (task?.backendType !== "runtime") { taskDetails = null; draw(); return; }
    try {
      const detail = await apiGet(`/api/runtime/tasks/${encodeURIComponent(id)}`);
      if (unmounted || selectedId !== id) return;
      taskDetails = detail;
      draw();
    } catch (err) {
      if (unmounted || selectedId !== id) return;
      taskDetails = { error: err.message };
      draw();
    }
  }

  function cardActions(task) {
    if (task.state === "awaiting_approval") {
      const label = task.backendType === "runtime" || task.backendType === "local" ? "Aprovar e Executar" : "Aprovar";
      return `<div class="task-card-actions">
        <button type="button" class="btn btn-sm btn-primary" data-task-approve="${esc(task.id)}" aria-label="Aprovar ${esc(task.title)}">${label}</button>
        <button type="button" class="btn btn-sm btn-danger" data-task-reject="${esc(task.id)}" aria-label="Rejeitar ${esc(task.title)}">Rejeitar</button>
      </div>`;
    }
    if (task.state === "approved" && task.guardianId) {
      return `<div class="task-card-actions">
        ${task.backendType === "local" ? `<button type="button" class="btn btn-sm btn-primary" data-task-enqueue="${esc(task.id)}" aria-label="Enfileirar ${esc(task.title)}">Enfileirar</button>` : ""}
        <button type="button" class="btn btn-sm btn-danger" data-task-revoke="${esc(task.id)}" aria-label="Revogar ${esc(task.title)}">Revogar</button>
      </div>`;
    }
    return "";
  }

  async function approveTask(task) {
    if (!task || submitting) return;
    submitting = true;
    try {
      if (task.backendType === "runtime" && task.state === "paused") {
        try {
          await apiPost(`/api/runtime/tasks/${encodeURIComponent(task.id)}/resume`, {});
          await syncTasksFromServer();
        } catch (err) {
          shell.notifyUser({ title: "Falha ao retomar tarefa", detail: err.message, module: "Tasks", level: "danger" });
        }
        return;
      }
      const guardianId = task.guardianId || (task.backendType === "guardian" ? task.id : null);
      if (!guardianId) {
        shell.notifyUser({ title: "Aprovação sem vínculo", detail: "Não foi possível identificar o registro Guardian para enfileirar esta tarefa.", module: "Tasks", level: "danger" });
        return;
      }
      try {
        const res = await apiPost(`/api/guardian/${encodeURIComponent(guardianId)}/approve`, {
          execute: task.backendType === "runtime",
        });
        if (task.backendType === "runtime") {
          selectedId = res?.task?.id || task.id;
        } else if (task.backendType !== "local" && !res?.enqueued) {
          await syncTasksFromServer();
          shell.notifyUser({ title: "Autorização concedida", detail: "Autorização ativa para o módulo solicitante.", module: "Tasks", level: "success" });
          return;
        } else if (!res?.enqueued) {
          const queued = await apiPost("/api/runtime/tasks/submit", {
            title: task.title, prompt: task.title,
            project_dir: task.resource || task.project,
            permission: task.permission, approval_id: guardianId,
          });
          selectedId = queued.task?.id || selectedId;
          store.state.tasks = store.state.tasks.filter((item) => item.guardianId !== guardianId);
        }
      } catch (err) {
        shell.notifyUser({ title: "Falha ao aprovar/enfileirar tarefa", detail: err.message, module: "Tasks", level: "danger" });
        await syncTasksFromServer();
        return;
      }
      lifeState.set("idle", { silentEvent: true });
      store.emitEvent("GUARDIAN", "approval.granted_single_use", { task: task.id, permission: task.permission }, 1.8);
      shell.notifyUser({ title: "Tarefa aprovada e enfileirada", detail: "A tarefa foi validada no Gateway e enviada para execução.", module: "Tasks", statusLabel: "Na fila", level: "success" });
      await syncTasksFromServer();
    } finally {
      submitting = false;
    }
  }

  async function enqueueTask(task) {
    if (!task || task.backendType !== "local" || submitting) return;
    submitting = true;
    try {
      const queued = await apiPost("/api/runtime/tasks/submit", {
        title: task.title, prompt: task.title,
        project_dir: task.resource || task.project,
        permission: task.permission, approval_id: task.guardianId || task.id,
      });
      selectedId = queued.task?.id || selectedId;
      await syncTasksFromServer();
    } catch (err) {
      shell.notifyUser({ title: "Falha ao enfileirar tarefa", detail: err.message, module: "Tasks", level: "danger" });
    } finally {
      submitting = false;
    }
  }

  async function rejectTask(task) {
    if (!task || submitting) return;
    submitting = true;
    try {
      if (task.guardianId && (task.state === "awaiting_approval" || task.backendType !== "runtime")) {
        await apiPost(`/api/guardian/${encodeURIComponent(task.guardianId)}/reject`, {});
        store.state.tasks = store.state.tasks.filter((item) => item.guardianId !== task.guardianId);
      } else if (task.backendType === "runtime") {
        await apiPost(`/api/runtime/tasks/${encodeURIComponent(task.id)}/cancel`, {});
      } else {
        await apiPost(`/api/guardian/${encodeURIComponent(task.id)}/reject`, {});
      }
      await syncTasksFromServer();
    } catch (err) {
      shell.notifyUser({ title: "Falha ao rejeitar tarefa", detail: err.message, module: "Tasks", level: "danger" });
    } finally {
      submitting = false;
    }
  }

  async function revokeTask(task) {
    const guardianId = task?.guardianId || task?.id;
    if (!guardianId || submitting) return;
    submitting = true;
    try {
      await apiPost(`/api/guardian/${encodeURIComponent(guardianId)}/revoke`, {});
      shell.notifyUser({ title: "Autorização revogada", detail: "A autorização não pode mais iniciar execução.", module: "Tasks", level: "warning" });
      await syncTasksFromServer();
    } catch (err) {
      shell.notifyUser({ title: "Falha ao revogar", detail: err.message, module: "Tasks", level: "danger" });
    } finally {
      submitting = false;
    }
  }

  async function createQuickRule(task, effect) {
    const pattern = extractShellPattern(task);
    if (!pattern) return;
    try {
      await apiPost("/api/guardian/rules", {
        effect,
        match_type: effect === "trusted" ? "prefix" : "exact",
        pattern,
        scope: "shell",
        reason: `tasks_quick_${effect}`,
        enabled: true,
      });
      shell.notifyUser({
        title: effect === "trusted" ? "Regra Trusted criada" : "Regra Blocked criada",
        detail: `Padrão "${pattern}" salvo na política do Guard.`,
        module: "Guardian",
        level: effect === "trusted" ? "success" : "warning",
      });
      await syncTasksFromServer();
    } catch (err) {
      shell.notifyUser({ title: "Regra recusada pela política", detail: err.message, module: "Guardian", level: "danger" });
    }
  }

  function draw() {
    const tasks = store.state.tasks;
    const filtered = tasks.filter((t) => filter === "all" || t.state === filter);
    const selected = tasks.find((t) => t.id === selectedId) || filtered[0] || tasks[0];
    if (selected) selectedId = selected.id;

    container.innerHTML = `
      <div class="module-toolbar tasks-toolbar">
        <div class="chip-row" role="tablist" aria-label="Filtrar tarefas">
          <button type="button" class="chip ${filter === "all" ? "active" : ""}" data-t-filter="all">Todas (${tasks.length})</button>
          <button type="button" class="chip ${filter === "awaiting_approval" ? "active" : ""}" data-t-filter="awaiting_approval">Guardian (${tasks.filter((t) => t.state === "awaiting_approval").length})</button>
          <button type="button" class="chip ${filter === "approved" ? "active" : ""}" data-t-filter="approved">Aprovadas (${tasks.filter((t) => t.state === "approved").length})</button>
          <button type="button" class="chip ${filter === "running" ? "active" : ""}" data-t-filter="running">Em Execução (${tasks.filter((t) => t.state === "running").length})</button>
          <button type="button" class="chip ${filter === "queued" ? "active" : ""}" data-t-filter="queued">Na Fila (${tasks.filter((t) => t.state === "queued").length})</button>
          <button type="button" class="chip ${filter === "completed" ? "active" : ""}" data-t-filter="completed">Concluídas (${tasks.filter((t) => t.state === "completed").length})</button>
          <button type="button" class="chip ${filter === "failed" ? "active" : ""}" data-t-filter="failed">Falhas (${tasks.filter((t) => t.state === "failed").length})</button>
        </div>

        <div class="chip-row">
          <button type="button" id="t-sync-btn" class="btn btn-sm">Sincronizar</button>
          <button type="button" id="t-mode-list" class="chip ${viewMode === "list" ? "active" : ""}">Lista</button>
          <button type="button" id="t-mode-kanban" class="chip ${viewMode === "kanban" ? "active" : ""}">Kanban</button>
          <button type="button" id="t-mode-rules" class="chip ${viewMode === "rules" ? "active" : ""}">Regras Guard (${guardRules.length})</button>
          <button type="button" id="t-new-btn" class="btn btn-primary btn-sm">
            <span class="material-symbols-outlined" aria-hidden="true">add</span>
            <span>Nova Tarefa</span>
          </button>
        </div>
      </div>

      ${
        showNewForm
          ? `<form id="t-new-form" class="inline-drawer-form">
              <div class="panel-head">
                <strong style="font-size:var(--text-sm);">Criar Tarefa com Contrato de Evidência</strong>
                <button type="button" id="t-new-cancel" class="btn btn-sm btn-ghost">Cancelar</button>
              </div>
              <div class="task-new-fields">
                <input id="t-new-title" class="field" placeholder="Descrição da tarefa..." required>
                <input id="t-new-proj" class="field" placeholder="Projeto" value="oros">
                <select id="t-new-perm" class="field">
                  <option value="P0">P0 · Somente leitura</option>
                  <option value="P1" selected>P1 · Planejamento local</option>
                  <option value="P2">P2 · Execução com alterações</option>
                  <option value="P3">P3 · Shell Guardian</option>
                </select>
              </div>
              <div style="display:flex;justify-content:flex-end;">
                <button type="submit" class="btn btn-primary btn-sm">Adicionar à Fila</button>
              </div>
            </form>`
          : ""
      }

      ${
        viewMode === "rules"
          ? `<section class="master-detail tasks-master-detail" aria-label="Regras do Guard">
              <div class="panel" style="display:flex;flex-direction:column;gap:12px;">
                <header class="panel-head">
                  <div>
                    <span class="kicker">POLÍTICA DE COMANDOS (OPÇÃO 1B)</span>
                    <h2 class="panel-title">Regras configuráveis do Guard</h2>
                  </div>
                  <span class="badge">${guardRules.length} regra(s)</span>
                </header>
                <p style="margin:0;font-size:var(--text-xs);color:var(--text-soft);">Regras <strong>trusted</strong> exigem allowlist existente com prefix/exact (sem confiar em interpretadores/runners pelo nome) e nunca rebaixam o risco P0.</p>
                ${guardRules.length
                  ? guardRules.map((r) => `
                    <div class="panel-quiet" style="display:flex;justify-content:space-between;align-items:center;gap:8px;">
                      <div style="min-width:0;">
                        <div class="chip-row">
                          <span class="badge ${r.effect === "blocked" ? "badge-danger" : r.effect === "trusted" ? "badge-success" : "badge-warning"}">${esc(String(r.effect || "").toUpperCase())}</span>
                          <span class="mono" style="font-size:11px;">${esc(r.match_type)} · ${esc(r.scope)}</span>
                        </div>
                        <div class="mono" style="font-size:var(--text-xs);margin-top:4px;overflow-wrap:anywhere;">${esc(r.pattern)}</div>
                        ${r.reason ? `<div style="font-size:11px;color:var(--text-muted);">${esc(r.reason)}</div>` : ""}
                      </div>
                      <button type="button" class="btn btn-sm btn-danger" data-rule-delete="${esc(r.id)}">Excluir</button>
                    </div>`).join("")
                  : `<p class="mono" style="font-size:var(--text-xs);color:var(--text-muted);">Nenhuma regra personalizada cadastrada.</p>`}
              </div>
              <aside class="panel" style="display:flex;flex-direction:column;gap:12px;">
                <form id="gr-new-form" style="display:flex;flex-direction:column;gap:8px;">
                  <span class="kicker">NOVA REGRA DO GUARD</span>
                  <select id="gr-effect" class="field">
                    <option value="trusted">trusted (permitir sem popup)</option>
                    <option value="blocked">blocked (bloquear sempre)</option>
                    <option value="require_approval">require_approval (sempre aprovar)</option>
                  </select>
                  <select id="gr-match" class="field">
                    <option value="prefix">prefix (comando + prefixo)</option>
                    <option value="exact">exact (comando exato)</option>
                    <option value="executable">executable (somente blocked/require)</option>
                  </select>
                  <input id="gr-pattern" class="field" placeholder="Ex: git status ou pytest" required>
                  <input id="gr-reason" class="field" placeholder="Motivo (opcional)">
                  <button type="submit" class="btn btn-sm btn-primary">Salvar Regra</button>
                </form>
                <form id="gr-test-form" style="display:flex;flex-direction:column;gap:8px;border-top:1px solid var(--border);padding-top:10px;">
                  <span class="kicker">SIMULADOR / TESTE SECO</span>
                  <input id="gr-test-cmd" class="field" placeholder="Ex: git status --short" value="${esc(ruleTestCmd)}">
                  <button type="submit" class="btn btn-sm">Avaliar Comando</button>
                  ${ruleTestResult ? `<pre class="mono" style="white-space:pre-wrap;font-size:11px;">${esc(JSON.stringify(ruleTestResult, null, 2))}</pre>` : ""}
                </form>
              </aside>
            </section>`
          : viewMode === "kanban"
          ? `<section class="kanban-grid" aria-label="Quadro Kanban de tarefas">
              ${["awaiting_approval", "approved", "running", "queued", "completed", "failed"]
                .map((st) => {
                  const colTasks = tasks.filter((t) => t.state === st);
                  return `
                  <div class="kanban-col">
                    <div class="panel-head">
                      <span class="kicker">${STATE_LABELS[st]}</span>
                      <span class="badge">${colTasks.length}</span>
                    </div>
                    ${colTasks
                      .map(
                        (t) => `
                      <article data-task-id="${esc(t.id)}" class="panel-quiet panel-selectable ${selected?.id === t.id ? "selected" : ""}" style="display:flex;flex-direction:column;gap:6px;">
                        <div style="display:flex;justify-content:space-between;gap:6px;">
                          <span class="badge">${esc(t.permission)}</span>
                          <span class="mono" style="font-size:10px;color:var(--text-muted);">${esc(t.estimate)}</span>
                        </div>
                        <strong style="font-size:var(--text-xs);">${esc(t.title)}</strong>
                        <span class="mono" style="font-size:10px;color:var(--text-muted);">${esc(t.project)}</span>
                        ${cardActions(t)}
                      </article>`
                      )
                      .join("")}
                  </div>`;
                })
                .join("")}
            </section>`
          : `<div class="master-detail tasks-master-detail">
              <section style="display:flex;flex-direction:column;gap:10px;" aria-label="Lista de tarefas">
                ${filtered
                  .map(
                    (t) => `
                  <article data-task-id="${esc(t.id)}" tabindex="0" class="panel panel-selectable task-list-card ${selected?.id === t.id ? "selected" : ""}">
                    <div class="panel-head">
                      <div style="min-width:0;">
                        <h2 class="panel-title">${esc(t.title)}</h2>
                        <span class="mono" style="font-size:11px;color:var(--text-muted);">${esc(t.project)} · ${esc(t.due)} · ${esc(t.estimate)}</span>
                      </div>
                      <div class="chip-row">
                        <span class="badge">${esc(t.permission)}</span>
                        <span class="badge ${t.state === "awaiting_approval" ? "badge-warning" : t.state === "completed" ? "badge-success" : "badge-accent"}">${STATE_LABELS[t.state] || esc(t.state)}</span>
                      </div>
                    </div>
                    ${cardActions(t)}
                  </article>`
                  )
                  .join("")}
              </section>

              ${
                selected
                  ? `<aside class="panel corner-tick sticky-inspector" aria-label="Inspetor de tarefa">
                      <header class="panel-head">
                        <div>
                          <span class="kicker">EXECUTION GATEWAY · ${esc(selected.permission)}</span>
                          <h2 class="panel-title" style="font-size:var(--text-lg);">${esc(selected.title)}</h2>
                          <span class="mono" style="font-size:11px;color:var(--text-muted);">${esc(selected.project)} · ${esc(selected.due)}</span>
                        </div>
                        <span class="badge ${selected.state === "awaiting_approval" ? "badge-warning" : selected.state === "completed" ? "badge-success" : "badge-accent"}">${STATE_LABELS[selected.state] || esc(selected.state)}</span>
                      </header>

                      <p style="margin:0;font-size:var(--text-sm);color:var(--text-soft);">${esc(selected.desc)}</p>
                      <div class="panel-quiet" style="display:flex;flex-direction:column;gap:4px;font-size:var(--text-xs);">
                        <div><span class="kicker">ORIGEM:</span> <span class="mono">${esc(selected.origin || "runtime")}</span> ${selected.toolName ? `· <span class="mono">${esc(selected.toolName)}</span>` : ""}</div>
                        ${selected.expiresAt ? `<div><span class="kicker">VALIDADE:</span> <span class="mono">${esc(formatExpiresAt(selected.expiresAt))}</span></div>` : ""}
                        ${selected.argsSha256 ? `<div><span class="kicker">DIGEST ARGS:</span> <span class="mono">${esc(selected.argsSha256.slice(0, 16))}…</span></div>` : ""}
                        ${selected.normalizedArgs ? `<pre class="mono" style="margin:4px 0 0;white-space:pre-wrap;overflow-wrap:anywhere;max-height:120px;overflow:auto;">${esc(JSON.stringify(selected.normalizedArgs, null, 2))}</pre>` : ""}
                      </div>
                      ${selected.backendType === "runtime" ? `<div class="panel-quiet" style="display:flex;flex-direction:column;gap:8px;">
                        <span class="kicker">RESULTADO, EVIDÊNCIAS E LOGS</span>
                        ${selected.state === "failed" ? `<strong style="color:var(--state-danger);">Erro: ${esc(taskDetails?.task?.result?.error || "Carregando erro...")}</strong>` : ""}
                        ${selected.state === "completed" ? `<strong>Execução concluída com evidência.</strong><pre style="white-space:pre-wrap;overflow-wrap:anywhere;max-height:180px;overflow:auto;">${esc(taskDetails?.task?.result?.result_text || JSON.stringify(taskDetails?.task?.result || {}))}</pre>` : ""}
                        ${taskDetails?.error ? `<span>${esc(taskDetails.error)}</span>` : ""}
                        ${(taskDetails?.task?.evidences || []).map((ev) => `<div style="border-top:1px solid var(--border);padding-top:6px;font-size:var(--text-xs);"><span class="mono">${esc(ev.evidence_type)} · ${esc(ev.source)}</span><div>${esc(ev.observed_result || ev.summary || "")}</div></div>`).join("")}
                        ${(taskDetails?.execution_logs || []).map((log) => `<div style="border-top:1px solid var(--border);padding-top:6px;font-size:var(--text-xs);"><span class="mono">${esc(log.created_at)} · ${esc(log.status)} · ${esc(log.action)}</span><div>${esc(log.details?.error || log.details?.reason || log.details?.stderr || "")}</div></div>`).join("")}
                        ${taskDetails?.progress ? `<div class="mono" style="font-size:var(--text-xs);">${esc(taskDetails.progress.message || taskDetails.progress.kind || "")}</div>` : ""}
                        ${(taskDetails?.state_history || []).map((item) => `<div class="mono" style="font-size:var(--text-xs);">${esc(item.changed_at || "")} · ${esc(item.to_state || "")} · ${esc(item.reason || "")}</div>`).join("")}
                      </div>` : ""}

                      ${
                        selected.state === "awaiting_approval"
                          ? `<div class="panel-quiet" style="border-color:var(--state-warning);display:flex;flex-direction:column;gap:8px;">
                              <span class="kicker" style="color:var(--state-warning);">APROVAÇÃO GUARDIAN NECESSÁRIA (${esc(selected.permission)})</span>
                              <p style="margin:0;font-size:var(--text-xs);color:var(--text-soft);">${selected.backendType === "runtime" ? "Ao aprovar, a tarefa será revalidada no Gateway e executada automaticamente." : selected.backendType === "local" ? "Ao aprovar, a tarefa será enviada ao Background Runtime." : "Autorização pendente vinculada ao recurso solicitado."}</p>
                              <div class="chip-row">
                                <button type="button" id="t-approve-btn" class="btn btn-sm btn-primary">${selected.backendType === "runtime" || selected.backendType === "local" ? "Aprovar e Executar" : "Aprovar autorização"}</button>
                                <button type="button" id="t-reject-btn" class="btn btn-sm btn-danger">Rejeitar</button>
                                ${isShellTask(selected) ? `<button type="button" id="t-rule-trust" class="btn btn-sm">Sempre Confiar</button><button type="button" id="t-rule-block" class="btn btn-sm btn-danger">Sempre Bloquear</button>` : ""}
                              </div>
                            </div>`
                          : selected.state === "approved" && selected.guardianId
                            ? `<div class="panel-quiet" style="display:flex;flex-direction:column;gap:8px;"><p style="margin:0;font-size:var(--text-xs);">Autorização concedida (aguardando execução ou consumo único).</p><div class="chip-row">${selected.backendType === "local" ? `<button type="button" id="t-enqueue-approved" class="btn btn-sm btn-primary">Enviar à Fila de Execução</button>` : ""}<button type="button" id="t-revoke-btn" class="btn btn-sm btn-danger">Revogar Autorização</button></div></div>`
                          : ""
                      }

                      ${
                        selected.backendType === "runtime" && (selected.state === "running" || selected.state === "queued" || selected.state === "paused")
                          ? `<div class="chip-row">
                               ${selected.state === "paused" ? `<button type="button" id="t-rt-resume" class="btn btn-sm btn-primary">Retomar</button>` : `<button type="button" id="t-rt-pause" class="btn btn-sm">Pausar</button>`}
                               <button type="button" id="t-rt-cancel" class="btn btn-sm btn-danger">Cancelar</button>
                             </div>`
                          : ""
                      }

                    </aside>`
                  : ""
              }
            </div>`
      }
    `;

    container.querySelector("#t-sync-btn")?.addEventListener("click", syncTasksFromServer);
    container.querySelectorAll("[data-t-filter]").forEach((btn) => {
      btn.addEventListener("click", () => {
        filter = btn.getAttribute("data-t-filter");
        draw();
        animateStagger(container, ".task-list-card, .kanban-col", store, { stepMs: 22, maxItems: 8, duration: 220, y: 8 });
      });
    });
    container.querySelector("#t-mode-list")?.addEventListener("click", () => {
      viewMode = "list";
      draw();
      animateStagger(container, ".task-list-card", store, { stepMs: 22, maxItems: 8, duration: 230, y: 8 });
    });
    container.querySelector("#t-mode-kanban")?.addEventListener("click", () => {
      viewMode = "kanban";
      draw();
      animateStagger(container, ".kanban-col", store, { stepMs: 28, maxItems: 6, duration: 240, y: 10 });
    });
    container.querySelector("#t-mode-rules")?.addEventListener("click", () => {
      viewMode = "rules";
      draw();
    });
    container.querySelector("#t-new-btn")?.addEventListener("click", () => {
      showNewForm = !showNewForm;
      draw();
      if (showNewForm) animateInlineReveal(container.querySelector("#t-new-form"), store, { y: -8, duration: 220 });
    });
    container.querySelector("#t-new-cancel")?.addEventListener("click", () => { showNewForm = false; draw(); });

    container.querySelector("#t-new-form")?.addEventListener("submit", async (e) => {
      e.preventDefault();
      const title = container.querySelector("#t-new-title").value.trim();
      const project = container.querySelector("#t-new-proj").value.trim() || "oros";
      const permission = container.querySelector("#t-new-perm").value;
      if (!title) return;
      const state = permission === "P2" || permission === "P3" ? "awaiting_approval" : "queued";
      const id = "t-" + Date.now();
      if (state === "awaiting_approval") {
        try {
          const approval = await apiPost("/api/guardian", { action: title, resource: project, require_approval: true, reason: `tasks_module:${permission}` });
          store.state.tasks.unshift({
            id, title, project, state, priority: "MÉDIA", due: "aguardando aprovação", estimate: "runtime",
            permission, evidence: "", vaultNoteId: "etapa-1-arquitetura", desc: "Tarefa local; a aprovação Guardian não dispara execução automaticamente.",
            backendType: "local", guardianId: approval.id,
          });
        } catch (err) {
          shell.notifyUser({ title: "Falha ao solicitar autorização", detail: err.message, module: "Tasks", level: "danger" });
          return;
        }
      } else {
        try {
          const queued = await apiPost("/api/runtime/tasks/submit", {
            title, prompt: title, project_dir: project, permission,
          });
          selectedId = queued.task?.id || null;
          showNewForm = false;
          await syncTasksFromServer();
          shell.notifyUser({ title: "Tarefa enfileirada", detail: `A execução de “${title}” entrou na fila serial do runtime.`, module: "Tasks", statusLabel: "Na fila", level: "success" });
        } catch (err) {
          shell.notifyUser({ title: "Não foi possível enfileirar", detail: err.message, module: "Tasks", level: "danger" });
        }
        return;
      }
      selectedId = id;
      showNewForm = false;
      store.emitEvent("GUARDIAN", "task.created", { id, permission, state }, 2.3);
      store.notify("tasks");
      draw();
    });

    container.querySelectorAll("[data-task-id]").forEach((card) => {
      card.addEventListener("click", () => {
        selectedId = card.getAttribute("data-task-id");
        taskDetails = null;
        if (viewMode === "kanban") viewMode = "list";
        draw();
        loadTaskDetails();
      });
    });

    container.querySelector("#t-approve-btn")?.addEventListener("click", () => approveTask(selected));
    container.querySelector("#t-enqueue-approved")?.addEventListener("click", () => enqueueTask(selected));
    container.querySelector("#t-reject-btn")?.addEventListener("click", () => rejectTask(selected));
    container.querySelector("#t-revoke-btn")?.addEventListener("click", () => revokeTask(selected));
    container.querySelector("#t-rule-trust")?.addEventListener("click", () => createQuickRule(selected, "trusted"));
    container.querySelector("#t-rule-block")?.addEventListener("click", () => createQuickRule(selected, "blocked"));
    for (const [selector, action] of [["[data-task-approve]", approveTask], ["[data-task-enqueue]", enqueueTask], ["[data-task-reject]", rejectTask], ["[data-task-revoke]", revokeTask]]) {
      container.querySelectorAll(selector).forEach((button) => button.addEventListener("click", (event) => {
        event.stopPropagation();
        if (submitting) return;
        const id = button.dataset.taskApprove || button.dataset.taskEnqueue || button.dataset.taskReject || button.dataset.taskRevoke;
        const task = store.state.tasks.find((item) => item.id === id);
        if (task) {
          button.disabled = true;
          action(task).finally(() => {
            if (button.isConnected) button.disabled = false;
          });
        }
      }));
    }

    container.querySelector("#gr-new-form")?.addEventListener("submit", async (e) => {
      e.preventDefault();
      try {
        await apiPost("/api/guardian/rules", {
          effect: container.querySelector("#gr-effect").value,
          match_type: container.querySelector("#gr-match").value,
          pattern: container.querySelector("#gr-pattern").value.trim(),
          scope: "shell",
          reason: container.querySelector("#gr-reason").value.trim(),
          enabled: true,
        });
        await syncTasksFromServer();
        shell.notifyUser({ title: "Regra adicionada", detail: "Política do Guard atualizada.", module: "Guardian", level: "success" });
      } catch (err) {
        shell.notifyUser({ title: "Regra inválida", detail: err.message, module: "Guardian", level: "danger" });
      }
    });
    container.querySelector("#gr-test-form")?.addEventListener("submit", async (e) => {
      e.preventDefault();
      ruleTestCmd = container.querySelector("#gr-test-cmd").value.trim();
      if (!ruleTestCmd) return;
      try {
        ruleTestResult = await apiPost("/api/guardian/rules/test", { command: ruleTestCmd });
      } catch (err) {
        ruleTestResult = { error: err.message };
      }
      draw();
    });
    container.querySelectorAll("[data-rule-delete]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const rid = btn.getAttribute("data-rule-delete");
        try {
          await apiDelete(`/api/guardian/rules/${encodeURIComponent(rid)}`);
          await syncTasksFromServer();
        } catch (err) {
          shell.notifyUser({ title: "Falha ao remover regra", detail: err.message, module: "Guardian", level: "danger" });
        }
      });
    });

    for (const [btnId, action] of [["#t-rt-pause", "pause"], ["#t-rt-resume", "resume"], ["#t-rt-cancel", "cancel"]]) {
      container.querySelector(btnId)?.addEventListener("click", async () => {
        if (!selected) return;
        try {
          await apiPost(`/api/runtime/tasks/${encodeURIComponent(selected.id)}/${action}`, {});
          await syncTasksFromServer();
        } catch (err) {
          shell.notifyUser({ title: `Falha em ${action}`, detail: err.message, module: "Tasks", level: "danger" });
        }
      });
    }

  }

  draw();
  syncTasksFromServer();
  const refreshTimer = setInterval(syncTasksFromServer, 5000);
  return () => {
    unmounted = true;
    clearInterval(refreshTimer);
  };
}
