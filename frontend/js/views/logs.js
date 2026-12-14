/* Unified operational audit timeline. */
import { apiGet } from "../api-client.js";

export function render(container, { esc }) {
  let logs = [];
  let error = "";
  let source = "all";
  let query = "";
  let unmounted = false;

  function draw() {
    const visible = logs.filter((row) =>
      (source === "all" || row.source === source) &&
      (!query || JSON.stringify(row).toLocaleLowerCase("pt-BR").includes(query))
    );
    container.innerHTML = `<div class="module-toolbar">
      <div class="chip-row" aria-label="Filtrar logs">
        ${["all", "execution", "guardian", "system"].map((key) => `<button type="button" class="chip ${source === key ? "active" : ""}" data-log-source="${key}">${{all:"Todos",execution:"Execução",guardian:"Guardian",system:"Sistema"}[key]}</button>`).join("")}
      </div>
      <div class="chip-row"><input id="logs-search" class="field" type="search" placeholder="Buscar nos logs" value="${esc(query)}"><button id="logs-refresh" type="button" class="btn btn-sm">Atualizar</button></div>
    </div>
    ${error ? `<div class="panel" role="alert">${esc(error)}</div>` : ""}
    <section class="panel" aria-label="Logs de auditoria">
      <div class="panel-head"><h2 class="panel-title">Auditoria</h2><span class="badge">${visible.length} registros</span></div>
      ${visible.length ? visible.map((row) => {
        const details = row.details || row.data || {};
        const title = row.event || row.action || row.message || "Evento";
        return `<article class="panel-quiet" style="margin-top:8px;display:grid;gap:5px;overflow-wrap:anywhere;">
          <div class="chip-row"><span class="badge ${row.status === "failed" || row.level === "ERROR" ? "badge-warning" : "badge-accent"}">${esc(row.status || row.level || row.source)}</span><strong>${esc(title)}</strong></div>
          <span class="mono" style="font-size:11px;color:var(--text-muted);">${esc(row.timestamp || row.created_at || "")} · ${esc(row.component || row.source)}${row.task_id ? ` · tarefa ${esc(row.task_id)}` : ""}</span>
          ${row.message ? `<div>${esc(row.message)}</div>` : ""}
          ${Object.keys(details).length ? `<details><summary>Detalhes</summary><pre style="white-space:pre-wrap;overflow-wrap:anywhere;">${esc(JSON.stringify(details, null, 2))}</pre></details>` : ""}
        </article>`;
      }).join("") : `<p class="panel-sub">Nenhum log encontrado.</p>`}
    </section>`;
    container.querySelectorAll("[data-log-source]").forEach((button) => button.addEventListener("click", () => {
      source = button.dataset.logSource;
      draw();
    }));
    container.querySelector("#logs-search")?.addEventListener("input", (event) => {
      query = event.target.value.toLocaleLowerCase("pt-BR");
      draw();
      const input = container.querySelector("#logs-search");
      input?.focus();
      input?.setSelectionRange(query.length, query.length);
    });
    container.querySelector("#logs-refresh")?.addEventListener("click", refresh);
  }

  async function refresh() {
    try {
      const result = await apiGet("/api/audit/logs?limit=1000");
      if (unmounted) return;
      logs = result.logs || [];
      error = "";
    } catch (err) {
      if (unmounted) return;
      error = `Não foi possível carregar os logs: ${err.message}`;
    }
    draw();
  }

  draw();
  refresh();
  return () => { unmounted = true; };
}
