/* Module 07: Tasks & Execution (Real /api/runtime/tasks + /api/guardian + Evidence Enforcement) */

import { apiGet, apiPost } from "../api-client.js";
import { triggerShake } from "../motion.js";

const STATE_LABELS = {
  running: "EM EXECUÇÃO",
  awaiting_approval: "AGUARDANDO APROVAÇÃO",
  approved: "APROVADA · NÃO EXECUTADA",
  queued: "NA FILA",
  completed: "CONCLUÍDA",
  paused: "PAUSADA",
  cancelled: "CANCELADA",
  failed: "FALHOU",
};

const guardianPermission = (riskLevel) => ["P0", "P2", "P3"][Number(riskLevel)] || "P3";

export function render(container, { store, lifeState, shell, esc }) {
  let filter = "all";
  let viewMode = "list";
  let selectedId = store.state.tasks[0]?.id || null;
  let showNewForm = false;
  let unmounted = false;
  // Discard legacy demo tasks; only server records and explicitly local tasks are real.
  store.state.tasks = store.state.tasks.filter((task) => task.backendType === "local");

  async function syncTasksFromServer() {
    try {
      const [rtRes, guardRes] = await Promise.allSettled([
        apiGet("/api/runtime/tasks"),
        apiGet("/api/guardian"),
      ]);
      if (unmounted) return;
      const merged = [];
      const localTasks = store.state.tasks.filter((task) => task.backendType === "local");
      if (guardRes.status === "fulfilled" && Array.isArray(guardRes.value?.pending)) {
        guardRes.value.pending.forEach((g) => {
          if (localTasks.some((task) => task.guardianId === g.id)) return;
          merged.push({
            id: g.id,
            backendType: "guardian",
            title: g.action || "Aprovação Guardian",
            project: g.resource || "oros",
            resource: g.resource || "",
            state: "awaiting_approval",
            priority: "ALTA",
            due: g.created_at ? new Date(g.created_at * 1000).toLocaleTimeString("pt-BR") : "agora",
            estimate: "P3",
            permission: guardianPermission(g.risk_level),
            evidence: "",
            vaultNoteId: "etapa-1-arquitetura",
            desc: `Recurso: ${g.resource || "sistema"}`,
          });
        });
      }
      if (guardRes.status === "fulfilled" && Array.isArray(guardRes.value?.audit)) {
        guardRes.value.audit.filter((g) => g.status === "approved" || g.status === "rejected").forEach((g) => {
          if (localTasks.some((task) => task.guardianId === g.id)) return;
          if (rtRes.status === "fulfilled" && rtRes.value?.tasks?.some((task) => task.metadata?.guardian_id === g.id)) return;
          merged.push({
            id: g.id,
            backendType: "guardian",
            title: g.action || "Aprovação Guardian",
            project: g.resource || "oros",
            resource: g.resource || "",
            state: g.status === "approved" ? "approved" : "cancelled",
            priority: "MÉDIA",
            due: g.resolved_at ? new Date(g.resolved_at * 1000).toLocaleString("pt-BR") : "resolvida",
            estimate: "P0",
            permission: guardianPermission(g.risk_level),
            evidence: "",
            vaultNoteId: "politica-guardian",
            desc: g.status === "approved"
              ? `Permissão autorizada para ${g.resource || "recurso"}. A autorização não executa a operação; aguarda uma tarefa de runtime.`
              : `Permissão recusada para ${g.resource || "recurso"}.`,
          });
        });
      }
      if (rtRes.status === "fulfilled" && Array.isArray(rtRes.value?.tasks)) {
        rtRes.value.tasks.forEach((t) => {
          merged.push({
            id: t.id,
            backendType: "runtime",
            title: t.metadata?.title || t.title || t.description || t.id,
            project: t.metadata?.project || t.task_type || "runtime",
            state: t.state || "queued",
            priority: "MÉDIA",
            due: t.updated_at ? String(t.updated_at).slice(11, 16) : "hoje",
            estimate: "runtime",
            permission: t.permission_level || "P1",
            evidence: Array.isArray(t.evidences) && t.evidences.length ? String(t.evidences[0].summary || "verificada") : "",
            vaultNoteId: "etapa-1-arquitetura",
            desc: t.description || `Tarefa do Background Runtime (${t.state}).`,
            guardianId: t.metadata?.guardian_id || null,
          });
        });
      }
      store.state.tasks = [...merged, ...localTasks];
      if (!store.state.tasks.some((task) => task.id === selectedId)) selectedId = store.state.tasks[0]?.id || null;
      store.notify("tasks");
      draw();
    } catch {
      // keep local tasks offline
    }
  }

  function draw() {
    const tasks = store.state.tasks;
    const filtered = tasks.filter((t) => filter === "all" || t.state === filter);
    const selected = tasks.find((t) => t.id === selectedId) || filtered[0] || tasks[0];
    if (selected) selectedId = selected.id;

    container.innerHTML = `
      <div class="module-toolbar">
        <div class="chip-row" role="tablist" aria-label="Filtrar tarefas">
          <button type="button" class="chip ${filter === "all" ? "active" : ""}" data-t-filter="all">Todas (${tasks.length})</button>
          <button type="button" class="chip ${filter === "awaiting_approval" ? "active" : ""}" data-t-filter="awaiting_approval">Guardian (${tasks.filter((t) => t.state === "awaiting_approval").length})</button>
          <button type="button" class="chip ${filter === "approved" ? "active" : ""}" data-t-filter="approved">Aprovadas (${tasks.filter((t) => t.state === "approved").length})</button>
          <button type="button" class="chip ${filter === "running" ? "active" : ""}" data-t-filter="running">Em Execução (${tasks.filter((t) => t.state === "running").length})</button>
          <button type="button" class="chip ${filter === "queued" ? "active" : ""}" data-t-filter="queued">Na Fila (${tasks.filter((t) => t.state === "queued").length})</button>
          <button type="button" class="chip ${filter === "completed" ? "active" : ""}" data-t-filter="completed">Concluídas (${tasks.filter((t) => t.state === "completed").length})</button>
        </div>

        <div class="chip-row">
          <button type="button" id="t-sync-btn" class="btn btn-sm">Sincronizar</button>
          <button type="button" id="t-mode-list" class="chip ${viewMode === "list" ? "active" : ""}">Lista</button>
          <button type="button" id="t-mode-kanban" class="chip ${viewMode === "kanban" ? "active" : ""}">Kanban</button>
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
              <div style="display:grid;grid-template-columns:2fr 1fr 1fr;gap:10px;">
                <input id="t-new-title" class="field" placeholder="Descrição da tarefa..." required>
                <input id="t-new-proj" class="field" placeholder="Projeto" value="oros">
                <select id="t-new-perm" class="field">
                  <option value="P0">P0 · Somente leitura</option>
                  <option value="P1" selected>P1 · Operação local</option>
                  <option value="P2">P2 · Escrita Vault</option>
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
        viewMode === "kanban"
          ? `<section class="kanban-grid" aria-label="Quadro Kanban de tarefas">
              ${["awaiting_approval", "approved", "running", "queued", "completed"]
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
                      </article>`
                      )
                      .join("")}
                  </div>`;
                })
                .join("")}
            </section>`
          : `<div class="master-detail">
              <section style="display:flex;flex-direction:column;gap:10px;" aria-label="Lista de tarefas">
                ${filtered
                  .map(
                    (t) => `
                  <article data-task-id="${esc(t.id)}" tabindex="0" class="panel panel-selectable ${selected?.id === t.id ? "selected" : ""}">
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

                      ${
                        selected.state === "awaiting_approval"
                          ? `<div class="panel-quiet" style="border-color:var(--state-warning);display:flex;flex-direction:column;gap:8px;">
                              <span class="kicker" style="color:var(--state-warning);">APROVAÇÃO GUARDIAN NECESSÁRIA (${esc(selected.permission)})</span>
                              <p style="margin:0;font-size:var(--text-xs);color:var(--text-soft);">Ao aprovar, a tarefa será enviada ao Background Runtime. A fila serial evita execuções simultâneas.</p>
                              <div class="chip-row">
                                <button type="button" id="t-approve-btn" class="btn btn-sm btn-primary">Aprovar e Enfileirar</button>
                                <button type="button" id="t-reject-btn" class="btn btn-sm btn-danger">Rejeitar</button>
                              </div>
                            </div>`
                          : selected.backendType === "guardian" && selected.state === "approved"
                            ? `<div class="panel-quiet" style="display:flex;flex-direction:column;gap:8px;">
                                <p style="margin:0;font-size:var(--text-xs);color:var(--text-soft);">Esta autorização foi aprovada antes da fila de tarefas estar ligada. Envie a tarefa autorizada agora.</p>
                                <button type="button" id="t-enqueue-approved" class="btn btn-sm btn-primary">Enviar à Fila de Execução</button>
                              </div>`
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

                      ${selected.backendType !== "guardian" ? `<div class="panel-quiet" style="display:flex;flex-direction:column;gap:6px;">
                        <span class="kicker">Evidência Obrigatória (§22 O.R.O.S.)</span>
                        <input id="t-evidence-input" class="field" placeholder="Descreva ou anexe o registro de evidência (ex: pytest ok)..." value="${esc(selected.evidence || "")}">
                        <div class="module-toolbar">
                          <button type="button" id="t-open-vault" class="btn btn-sm">
                            <span class="material-symbols-outlined" aria-hidden="true">menu_book</span>
                            <span>Nota do Vault</span>
                          </button>
                          ${
                            selected.state !== "completed"
                              ? `<button type="button" id="t-complete-btn" class="btn btn-sm btn-primary">Concluir com Evidência</button>`
                              : `<span class="badge badge-success">EVIDÊNCIA VERIFICADA</span>`
                          }
                        </div>
                      </div>` : ""}
                    </aside>`
                  : ""
              }
            </div>`
      }
    `;

    container.querySelector("#t-sync-btn")?.addEventListener("click", syncTasksFromServer);
    container.querySelectorAll("[data-t-filter]").forEach((btn) => {
      btn.addEventListener("click", () => { filter = btn.getAttribute("data-t-filter"); draw(); });
    });
    container.querySelector("#t-mode-list")?.addEventListener("click", () => { viewMode = "list"; draw(); });
    container.querySelector("#t-mode-kanban")?.addEventListener("click", () => { viewMode = "kanban"; draw(); });
    container.querySelector("#t-new-btn")?.addEventListener("click", () => { showNewForm = !showNewForm; draw(); });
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
          const approval = await apiPost("/api/guardian", { action: title, resource: project, approved: false });
          store.state.tasks.unshift({
            id, title, project, state, priority: "MÉDIA", due: "aguardando aprovação", estimate: "runtime",
            permission, evidence: "", vaultNoteId: "etapa-1-arquitetura", desc: "Tarefa local; a aprovação Guardian não dispara execução automaticamente.",
            backendType: "local", guardianId: approval.id,
          });
        } catch {
          store.state.tasks.unshift({
            id, title, project, state, priority: "MÉDIA", due: "aguardando aprovação", estimate: "runtime",
            permission, evidence: "", vaultNoteId: "etapa-1-arquitetura", desc: "Tarefa local; não foi possível registrar aprovação no Guardian.", backendType: "local",
          });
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
        if (viewMode === "kanban") viewMode = "list";
        draw();
      });
    });

    container.querySelector("#t-approve-btn")?.addEventListener("click", async () => {
      if (!selected) return;
      if (selected.backendType === "runtime") {
        try {
          await apiPost(`/api/runtime/tasks/${encodeURIComponent(selected.id)}/resume`, {});
          await syncTasksFromServer();
        } catch (err) {
          shell.notifyUser({ title: "Falha ao retomar tarefa", detail: err.message, module: "Tasks", level: "danger" });
        }
        return;
      }
      const guardianId = selected.guardianId || (selected.backendType === "guardian" ? selected.id : null);
      if (guardianId) {
        try {
          if (selected.state === "awaiting_approval") {
            await apiPost(`/api/guardian/${encodeURIComponent(guardianId)}/approve`, {});
          }
          await apiPost("/api/runtime/tasks/submit", {
            title: selected.title,
            prompt: selected.title,
            project_dir: selected.resource || selected.project,
            permission: selected.permission,
            approval_id: guardianId,
          });
          store.state.tasks = store.state.tasks.filter((task) => task.guardianId !== guardianId);
        } catch (err) {
          shell.notifyUser({ title: "Falha ao enfileirar tarefa", detail: err.message, module: "Tasks", level: "danger" });
          return;
        }
      } else {
        shell.notifyUser({ title: "Aprovação sem vínculo", detail: "Não foi possível identificar o registro Guardian para enfileirar esta tarefa.", module: "Tasks", level: "danger" });
        return;
      }
      lifeState.set("idle", { silentEvent: true });
      store.emitEvent("GUARDIAN", "approval.granted_single_use", { task: selected.id, permission: selected.permission }, 1.8);
      shell.notifyUser({ title: "Tarefa aprovada e enfileirada", detail: `A tarefa aguarda sua vez na fila serial de execução.`, module: "Tasks", statusLabel: "Na fila", level: "success" });
      await syncTasksFromServer();
      draw();
    });

    container.querySelector("#t-enqueue-approved")?.addEventListener("click", async () => {
      if (!selected || selected.backendType !== "guardian") return;
      try {
        await apiPost("/api/runtime/tasks/submit", {
          title: selected.title, prompt: selected.title,
          project_dir: selected.resource || selected.project,
          permission: selected.permission, approval_id: selected.id,
        });
        await syncTasksFromServer();
      } catch (err) {
        shell.notifyUser({ title: "Falha ao enfileirar tarefa", detail: err.message, module: "Tasks", level: "danger" });
      }
    });

    container.querySelector("#t-reject-btn")?.addEventListener("click", () => {
      if (!selected) return;
      selected.state = "queued";
      lifeState.set("alert", { source: "GUARDIAN", reason: "Operação retida pelo Senhor", durationMs: 1800 });
      store.emitEvent("GUARDIAN", "approval.rejected", { task: selected.id }, 1.5);
      store.notify("tasks");
      draw();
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

    container.querySelector("#t-complete-btn")?.addEventListener("click", () => {
      if (!selected) return;
      const evInput = container.querySelector("#t-evidence-input");
      const ev = (evInput?.value || "").trim();
      if (!ev) {
        lifeState.set("alert", { source: "GUARDIAN", reason: "Tentativa de concluir Task sem Evidence", durationMs: 2000 });
        shell.notifyUser({ title: "Evidência obrigatória", detail: "Princípio O.R.O.S.: nenhuma Task fecha sem Evidence, Senhor.", module: "Tasks", statusLabel: "Bloqueado", level: "warning" });
        if (evInput) {
          evInput.classList.add("input-error");
          triggerShake(evInput, store);
          evInput.focus();
          setTimeout(() => evInput.classList.remove("input-error"), 900);
        }
        return;
      }
      selected.evidence = ev;
      selected.state = "completed";
      selected.due = "concluída";
      store.emitEvent("CORE", "task.completed_with_evidence", { task: selected.id, evidence: ev }, 2.9);
      store.notify("tasks");
      draw();
    });

    container.querySelector("#t-open-vault")?.addEventListener("click", () => {
      shell.openVaultDock(selected?.vaultNoteId || "etapa-1-arquitetura");
    });
  }

  draw();
  syncTasksFromServer();
  return () => {
    unmounted = true;
  };
}
