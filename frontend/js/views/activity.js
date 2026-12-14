/* Unified operational activity: audit, runtime notifications and session events. */
import { apiGet } from "../api-client.js";

const LABELS = { all: "Todos", system: "Sistema", execution: "Execução", guardian: "Guardian", runtime: "Runtime", session: "Sessão" };
const failure = (row) => /error|fail|denied|reject|critical|warning/i.test(row.status || "");
const when = (value) => {
  if (!value) return "Sem horário";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString("pt-BR");
};

export function render(container, { store, esc }) {
  let audit = [];
  let notifications = [];
  let health = null;
  let source = "all";
  let query = "";
  let selectedKey = null;
  let updatedAt = "";
  let loading = false;
  let errors = [];
  let unmounted = false;

  function rows() {
    const auditRows = audit.map((row, index) => ({
      key: `audit:${row.source}:${row.id || `${row.timestamp}:${index}`}`,
      source: row.source || "system", time: row.timestamp || row.created_at || "",
      title: row.event || row.action || row.message || "Registro",
      message: row.message || "", status: row.status || row.level || "",
      component: row.component || "", taskId: row.task_id || "", raw: row,
    }));
    const runtimeRows = notifications.map((row, index) => ({
      key: `runtime:${row.id || index}`, source: "runtime", time: row.created_at || "",
      title: row.kind || "Notificação", message: row.message || "", status: row.kind || "",
      component: "runtime", taskId: row.task_id || "", raw: row,
    }));
    const sessionRows = store.state.pulseEvents.filter((row) => !/^ev-[1-5]$/.test(row.id)).map((row) => ({
      key: `session:${row.id}`, source: "session", time: row.created_at || (row.id?.match(/^ev-(\d{13})-/) ? new Date(Number(row.id.match(/^ev-(\d{13})-/)[1])).toISOString() : ""),
      title: row.name || "Evento da sessão", message: row.source || "", status: "",
      component: row.source || "", taskId: "", raw: row,
    }));
    return [...auditRows, ...runtimeRows, ...sessionRows].sort((a, b) => {
      const aTime = Date.parse(a.time) || 0;
      const bTime = Date.parse(b.time) || 0;
      return bTime - aTime;
    });
  }

  function draw() {
    if (unmounted) return;
    const all = rows();
    const visible = all.filter((row) =>
      (source === "all" || row.source === source) &&
      (!query || JSON.stringify(row.raw).toLocaleLowerCase("pt-BR").includes(query))
    );
    const selected = visible.find((row) => row.key === selectedKey) || visible[0] || null;
    selectedKey = selected?.key || null;
    const foundation = health ? `${health.state || "desconhecido"}${health.db_ok === false ? " · banco indisponível" : ""}` : "Indisponível";
    container.innerHTML = `
      <section class="grid-12" aria-label="Resumo da atividade">
        <div class="panel col-span-3"><span class="kicker">Registros carregados</span><strong class="kpi-value tabular">${all.length}</strong><span class="panel-sub">Auditoria, runtime e sessão</span></div>
        <div class="panel col-span-3"><span class="kicker">Alertas nos registros</span><strong class="kpi-value tabular">${all.filter(failure).length}</strong><span class="panel-sub">Erros, falhas e avisos</span></div>
        <div class="panel col-span-3"><span class="kicker">Foundation</span><strong class="panel-title">${esc(foundation)}</strong><span class="panel-sub">Estado informado pelo backend</span></div>
        <div class="panel col-span-3"><span class="kicker">Última atualização</span><strong class="panel-title">${updatedAt ? esc(when(updatedAt)) : "Aguardando"}</strong><span class="panel-sub">Atualização automática a cada 15 s</span></div>
      </section>
      <div class="module-toolbar">
        <div class="chip-row" aria-label="Filtrar por origem">
          ${Object.entries(LABELS).map(([key, label]) => `<button type="button" class="chip ${source === key ? "active" : ""}" data-activity-source="${key}" aria-pressed="${source === key}">${label}</button>`).join("")}
        </div>
        <div class="chip-row"><input id="activity-search" class="field" type="search" placeholder="Buscar na atividade" aria-label="Buscar na atividade" value="${esc(query)}"><button id="activity-refresh" type="button" class="btn btn-sm" ${loading ? "disabled" : ""}>${loading ? "Atualizando…" : "Atualizar"}</button></div>
      </div>
      ${errors.length ? `<div class="panel" role="alert">${esc(`Falha ao carregar: ${errors.join(", ")}.`)}</div>` : ""}
      <div class="master-detail">
        <section class="panel" aria-label="Linha do tempo de atividade">
          <header class="panel-head"><div><h2 class="panel-title">Activity</h2><p class="panel-sub">Eventos do sistema, execuções, decisões Guardian e notificações</p></div><span class="badge">${visible.length} registros</span></header>
          <div style="display:grid;gap:6px;max-height:640px;overflow-y:auto;">
            ${visible.length ? visible.map((row) => `<button type="button" class="panel-quiet panel-selectable ${row.key === selectedKey ? "selected" : ""}" data-activity-key="${esc(row.key)}" aria-pressed="${row.key === selectedKey}" style="width:100%;text-align:left;display:grid;gap:5px;overflow-wrap:anywhere;">
              <span class="chip-row"><span class="badge ${failure(row) ? "badge-warning" : "badge-accent"}">${esc(LABELS[row.source] || row.source)}</span><strong>${esc(row.title)}</strong>${row.status ? `<span class="badge">${esc(row.status)}</span>` : ""}</span>
              ${row.message ? `<span>${esc(row.message)}</span>` : ""}
              <span class="mono" style="font-size:11px;color:var(--text-muted);">${esc(when(row.time))}${row.component ? ` · ${esc(row.component)}` : ""}${row.taskId ? ` · tarefa ${esc(row.taskId)}` : ""}</span>
            </button>`).join("") : `<p class="panel-sub">Nenhum registro encontrado para este filtro.</p>`}
          </div>
        </section>
        ${selected ? `<aside class="panel sticky-inspector" aria-label="Detalhes do registro"><span class="kicker">DETALHES DO REGISTRO</span><h2 class="panel-title">${esc(selected.title)}</h2><div class="chip-row"><span class="badge badge-accent">${esc(LABELS[selected.source] || selected.source)}</span><span class="badge">${esc(when(selected.time))}</span></div><pre class="code-box" style="margin-top:12px;white-space:pre-wrap;overflow-wrap:anywhere;">${esc(JSON.stringify(selected.raw, null, 2))}</pre></aside>` : ""}
      </div>`;

    container.querySelectorAll("[data-activity-source]").forEach((button) => button.addEventListener("click", () => {
      source = button.dataset.activitySource;
      draw();
    }));
    container.querySelector("#activity-search")?.addEventListener("input", (event) => {
      const cursor = event.target.selectionStart;
      query = event.target.value.toLocaleLowerCase("pt-BR");
      draw();
      const input = container.querySelector("#activity-search");
      input?.focus();
      input?.setSelectionRange(cursor, cursor);
    });
    container.querySelector("#activity-refresh")?.addEventListener("click", refresh);
    container.querySelectorAll("[data-activity-key]").forEach((button) => button.addEventListener("click", () => {
      selectedKey = button.dataset.activityKey;
      draw();
    }));
  }

  async function refresh() {
    if (loading) return;
    loading = true;
    draw();
    const results = await Promise.allSettled([
      apiGet("/api/audit/logs?limit=200"),
      apiGet("/api/runtime/notifications"),
      apiGet("/api/foundation/health"),
    ]);
    if (unmounted) return;
    errors = [];
    const [auditResult, notificationsResult, healthResult] = results;
    if (auditResult.status === "fulfilled" && Array.isArray(auditResult.value.logs)) audit = auditResult.value.logs;
    else errors.push("auditoria");
    if (notificationsResult.status === "fulfilled" && Array.isArray(notificationsResult.value.notifications)) notifications = notificationsResult.value.notifications;
    else errors.push("notificações");
    if (healthResult.status === "fulfilled" && healthResult.value.ok) health = healthResult.value;
    else { health = null; errors.push("saúde do backend"); }
    updatedAt = new Date().toISOString();
    loading = false;
    draw();
  }

  draw();
  refresh();
  const timer = setInterval(() => { if (!document.hidden) refresh(); }, 15000);
  const unsubscribe = store.subscribe((_state, topic) => { if (topic === "pulse") draw(); });
  return () => {
    unmounted = true;
    clearInterval(timer);
    unsubscribe();
  };
}
