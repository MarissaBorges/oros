/* Unified operational & cognitive observability center: Traces, Spans, Evidence & Audit. */
import { apiGet } from "../api-client.js";

const STATUS_META = {
  all: { label: "Todos", badge: "" },
  running: { label: "Em execução", badge: "badge-accent" },
  awaiting_approval: { label: "Aguardando aprovação", badge: "badge-warning" },
  completed: { label: "Concluída", badge: "badge-ok" },
  unverified: { label: "Não verificada", badge: "badge-warning" },
  failed: { label: "Falha", badge: "badge-danger" },
  blocked: { label: "Suprimida", badge: "badge-warning" },
  cancelled: { label: "Cancelada", badge: "" },
  incomplete: { label: "Interrompida", badge: "badge-warning" },
};

const STAGE_BADGE = {
  executed: { label: "Executada", badge: "badge-ok" },
  expected_missing: { label: "Esperada (ausente)", badge: "badge-danger" },
  not_applicable: { label: "Não aplicável", badge: "" },
  not_instrumented: { label: "Não instrumentada", badge: "badge-warning" },
  unavailable_data: { label: "Dados indisponíveis", badge: "badge-warning" },
  interrupted: { label: "Interrompida", badge: "badge-warning" },
};

const when = (value) => {
  if (!value) return "Sem horário";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString("pt-BR");
};

const fmtMs = (ms) => (ms == null ? "—" : `${Math.round(Number(ms))} ms`);

function buildSpanTree(spans) {
  const byId = new Map();
  const children = new Map();
  for (const sp of spans || []) {
    byId.set(sp.span_id, sp);
    children.set(sp.span_id, []);
  }
  const roots = [];
  for (const sp of spans || []) {
    if (sp.parent_span_id && byId.has(sp.parent_span_id)) {
      children.get(sp.parent_span_id).push(sp);
    } else {
      roots.push(sp);
    }
  }
  const flat = [];
  function walk(node, depth, guides, isLast) {
    const kids = children.get(node.span_id) || [];
    flat.push({ span: node, depth, guides, isLast, hasChildren: kids.length > 0 });
    kids.forEach((child, idx) => {
      const childIsLast = idx === kids.length - 1;
      const nextGuides = depth === 0 ? [] : [...guides, !isLast];
      walk(child, depth + 1, nextGuides, childIsLast);
    });
  }
  roots.forEach((r, idx) => walk(r, 0, [], idx === roots.length - 1));
  return flat;
}

export function render(container, { store, esc }) {
  let tab = "traces"; // "traces" | "audit"
  let traces = [];
  let summary = {};
  let metrics = {};
  let excludeTests = false;
  let selectedTraceId = null;
  let selectedTraceDetail = null;
  let statusFilter = "all";
  let query = "";
  let audit = [];
  let health = null;
  let updatedAt = "";
  let sseState = "conectando";
  let loading = false;
  let errors = [];
  let unmounted = false;
  let es = null;

  async function loadTraceDetail(traceId) {
    if (!traceId) {
      selectedTraceDetail = null;
      return;
    }
    try {
      const res = await apiGet(`/api/observability/traces/${encodeURIComponent(traceId)}`);
      if (!unmounted && res?.ok && selectedTraceId === traceId) {
        selectedTraceDetail = res.trace;
        draw();
      }
    } catch {
      // ignore transient error
    }
  }

  async function refresh() {
    if (loading) return;
    loading = true;
    draw();
    const qs = new URLSearchParams({ limit: "120" });
    if (statusFilter !== "all") qs.set("status", statusFilter);
    if (query) qs.set("q", query);
    if (excludeTests) qs.set("exclude_tests", "1");

    const results = await Promise.allSettled([
      apiGet(`/api/observability/traces?${qs.toString()}`),
      apiGet("/api/audit/logs?limit=150"),
      apiGet("/api/foundation/health"),
    ]);
    if (unmounted) return;
    errors = [];
    const [tracesRes, auditRes, healthRes] = results;
    if (tracesRes.status === "fulfilled" && tracesRes.value?.ok) {
      traces = tracesRes.value.traces || [];
      summary = tracesRes.value.summary || {};
      metrics = tracesRes.value.metrics || {};
      if (!selectedTraceId && traces.length) {
        selectedTraceId = traces[0].trace_id;
      }
      if (selectedTraceId) {
        await loadTraceDetail(selectedTraceId);
      }
    } else {
      const msg = String(tracesRes.reason?.message || tracesRes.value?.error || "");
      errors.push(msg.includes("404") ? "traces (reinicie o servidor OROS para ativar os novos endpoints)" : "traces");
    }
    if (auditRes.status === "fulfilled" && Array.isArray(auditRes.value?.logs)) {
      audit = auditRes.value.logs;
    } else {
      errors.push("auditoria");
    }
    if (healthRes.status === "fulfilled" && healthRes.value?.ok) {
      health = healthRes.value;
    } else {
      health = null;
      errors.push("saúde");
    }
    updatedAt = new Date().toISOString();
    loading = false;
    draw();
  }

  function connectSse() {
    if (unmounted || typeof EventSource === "undefined") return;
    try {
      es = new EventSource("/api/observability/events/stream");
      es.onopen = () => {
        if (unmounted) return;
        sseState = "ao vivo";
        refresh();
      };
      es.onmessage = (ev) => {
        if (unmounted) return;
        try {
          const data = JSON.parse(ev.data || "{}");
          if (data.type === "connected") return;
          if (
            String(data.event_type || "").startsWith("observability.") ||
            String(data.event_type || "").startsWith("task.") ||
            String(data.event_type || "").startsWith("policy.")
            || String(data.event_type || "").startsWith("event.trigger_")
            || String(data.event_type || "").startsWith("system.")
          ) {
            refresh();
          }
        } catch {
          // ignore malformed chunk
        }
      };
      es.onerror = () => {
        if (unmounted) return;
        sseState = "reconectando";
      };
    } catch {
      sseState = "indisponível";
    }
  }

  function renderTraceDetail(detail) {
    if (!detail) {
      return `<aside class="panel sticky-inspector"><span class="kicker">DETALHES DO TRACE</span><p class="panel-sub">Selecione uma atividade à esquerda para inspecionar spans, payloads e evidências.</p></aside>`;
    }
    const meta = STATUS_META[detail.status] || { label: detail.status, badge: "" };
    const flatSpans = buildSpanTree(detail.spans || []);
    const traceStartMs = Date.parse(detail.started_at) || 0;
    const totalMs = Math.max(1, Number(detail.duration_ms || 0));
    const failedSpans = (detail.spans || []).filter((s) => s.status === "error" || s.error);

    const spanRows = flatSpans.map(({ span, depth, guides, isLast, hasChildren }) => {
      const spStartMs = Date.parse(span.started_at) || traceStartMs;
      const offsetPct = traceStartMs && totalMs > 0
        ? Math.min(95, Math.max(0, Math.round(((spStartMs - traceStartMs) / totalMs) * 100)))
        : 0;
      const pct = Math.min(100 - offsetPct, Math.max(3, Math.round((Number(span.duration_ms || 0) / totalMs) * 100)));
      const dotColor = span.status === "error"
        ? "#f85149"
        : (span.status === "awaiting_approval" || span.status === "cancelled" ? "#d29922" : "#3fb950");
      const lineColor = "rgba(148, 163, 184, 0.42)";

      const guideHtml = guides.map((hasLine) => `
        <span style="width:20px;position:relative;flex:none;align-self:stretch;">
          ${hasLine ? `<span style="position:absolute;left:9px;top:0;bottom:0;border-left:1.5px solid ${lineColor};"></span>` : ""}
        </span>
      `).join("");

      const branchHtml = depth > 0 ? `
        <span style="width:20px;position:relative;flex:none;align-self:stretch;">
          <span style="position:absolute;left:9px;top:0;${isLast ? "height:16px;" : "bottom:0;"}border-left:1.5px solid ${lineColor};"></span>
          <span style="position:absolute;left:9px;top:16px;width:11px;border-top:1.5px solid ${lineColor};"></span>
        </span>
      ` : "";

      return `
        <div style="display:flex;align-items:stretch;padding:0 10px;border-bottom:1px solid rgba(148,163,184,0.12);">
          ${guideHtml}${branchHtml}
          <div style="position:relative;width:18px;flex:none;display:flex;justify-content:center;">
            ${hasChildren ? `<span style="position:absolute;left:8.5px;top:20px;bottom:0;border-left:1.5px solid ${lineColor};"></span>` : ""}
            <span title="${esc(span.status)}" style="width:9px;height:9px;border-radius:50%;background:${dotColor};margin-top:12px;z-index:1;box-shadow:0 0 0 2px rgba(15,23,42,0.9);"></span>
          </div>
          <div style="flex:1;min-width:0;padding:7px 0 7px 4px;">
            <div style="display:flex;align-items:center;justify-content:space-between;gap:10px;min-height:20px;">
              <div style="display:flex;align-items:center;min-width:0;flex:1;">
                <strong style="font-size:12.5px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">${esc(span.name)}</strong>
                <span class="mono" style="font-size:11px;color:var(--text-muted);margin-left:6px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">${esc(span.component)}</span>
              </div>
              <div style="display:flex;align-items:center;gap:8px;flex:none;">
                <div title="${esc(fmtMs(span.duration_ms))}" style="width:92px;height:6px;background:rgba(255,255,255,0.06);border-radius:3px;position:relative;overflow:hidden;">
                  <div style="position:absolute;left:${offsetPct}%;width:${pct}%;top:0;bottom:0;background:${dotColor};border-radius:3px;"></div>
                </div>
                <span class="mono tabular" style="font-size:11px;min-width:54px;text-align:right;color:var(--text-muted);">${esc(fmtMs(span.duration_ms))}</span>
              </div>
            </div>
            ${span.error ? `<div class="mono" style="font-size:11.5px;color:#f85149;margin-top:2px;">Erro: ${esc(span.error)}</div>` : ""}
            <details style="margin-top:2px;">
              <summary style="cursor:pointer;font-size:11.5px;color:var(--text-muted);user-select:none;">Inspecionar atributos</summary>
              <pre class="code-box" style="margin-top:6px;white-space:pre-wrap;overflow-wrap:anywhere;font-size:11px;">${esc(JSON.stringify(span.attributes || {}, null, 2))}</pre>
            </details>
          </div>
        </div>
      `;
    }).join("");

    return `
      <aside class="panel sticky-inspector" aria-label="Detalhes da atividade" style="display:grid;gap:12px;max-height:760px;overflow-y:auto;">
        <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:8px;">
          <div>
            <span class="kicker">TRACE ${esc(detail.trace_id)}</span>
            <h2 class="panel-title" style="margin-top:4px;">${esc(detail.title || detail.input_summary || "Interação")}</h2>
          </div>
          <button id="activity-export-json" type="button" class="btn btn-sm">Exportar JSON</button>
        </div>

        ${(() => {
          const sem = detail.semantics || {};
          const comp = sem.comparability || {};
          const modelSpans = (detail.spans || []).filter((s) => s.name === "model.infer" || s.name === "model.stream_infer");
          const toolSpans = (detail.spans || []).filter((s) => String(s.name || "").startsWith("tool.") || String(s.name || "").startsWith("background."));
          return `
            <div class="chip-row" style="flex-wrap:wrap;">
              <span class="badge ${meta.badge}">Proc: ${esc(meta.label)}</span>
              <span class="badge">Intenção: ${esc(sem.request_intent || "—")}</span>
              <span class="badge ${sem.execution_state === "not_executed_no_tool_call" || sem.execution_state === "not_executed_llm_refusal" || sem.execution_state === "not_executed" || sem.execution_state === "blocked" ? "badge-warning" : ""}">Execução: ${esc(sem.execution_state || "—")}</span>
              <span class="badge">Autorização: ${esc(sem.authorization_state || "—")}</span>
              <span class="badge">Verificação: ${esc(sem.verification_state || detail.verification_status)}</span>
              <span class="badge ${sem.goal_outcome === "achieved" ? "badge-ok" : "badge-warning"}">Objetivo: ${esc(sem.goal_outcome || "—")}</span>
              <span class="badge">Duração: ${esc(fmtMs(detail.duration_ms))}</span>
            </div>
            <div class="mono" style="font-size:11px;color:var(--text-muted);">
              Canal: ${esc(detail.channel)} · Modelo: ${esc(comp.model || "—")} · Versão: ${esc(comp.runtime_version || "—")} · Commit: ${esc(comp.app_commit || "—")}${comp.git_dirty ? "+dirty" : ""}${sem.is_test ? " · [TESTE]" : ""}
            </div>
            ${(sem.diagnostics || []).length ? `<div class="panel-quiet" role="alert" style="border-color:var(--warning, #d29922);"><strong>Diagnóstico:</strong> ${sem.diagnostics.map((d) => esc(d)).join(" ")}</div>` : ""}
            ${modelSpans.length || toolSpans.length ? `
              <details>
                <summary style="cursor:pointer;font-size:12px;font-weight:600;">LLM (${modelSpans.length}), Tokens & Ferramentas (${toolSpans.length})</summary>
                <pre class="code-box" style="margin-top:6px;white-space:pre-wrap;overflow-wrap:anywhere;font-size:11px;">${esc(JSON.stringify({
                  llm: modelSpans.map((m) => ({
                    model_request_id: m.model_request_id,
                    status: m.status,
                    routing: m.attributes?.routing_decision,
                    usage: m.attributes?.response_payload?.usage,
                    error: m.error,
                  })),
                  tools: toolSpans.map((t) => ({
                    name: t.name,
                    status: t.status,
                    arguments: t.attributes?.arguments || t.attributes?.handler_args,
                    verification_status: t.attributes?.verification_status,
                    observed_effect: t.attributes?.observed_effect,
                    raw_result: t.attributes?.raw_result || t.attributes?.result,
                    error: t.error,
                  })),
                }, null, 2))}</pre>
              </details>` : ""}
          `;
        })()}

        <div class="chip-row">
          ${detail.conversation_id ? `<button type="button" class="btn btn-sm" data-nav-conv="${esc(String(detail.conversation_id))}">Abrir Conversa #${esc(String(detail.conversation_id))}</button>` : ""}
          ${detail.task_id ? `<button type="button" class="btn btn-sm" data-nav-task="${esc(detail.task_id)}">Abrir Task ${esc(detail.task_id)}</button>` : ""}
          ${detail.approval_id ? `<span class="badge badge-warning">Aprovação: ${esc(detail.approval_id)}</span>` : ""}
        </div>

        ${detail.error ? `<div class="panel-quiet" role="alert" style="border-color:var(--danger, #e05252);"><strong>Falha registrada:</strong> ${esc(detail.error)}</div>` : ""}
        ${failedSpans.length ? `<div class="panel-quiet"><strong>Etapa(s) com falha:</strong> ${failedSpans.map((s) => `${esc(s.component)}.${esc(s.name)}`).join(", ")}</div>` : ""}
        ${detail.truncated_fields?.length ? `<div class="panel-quiet"><strong>Campos truncados:</strong> ${esc(detail.truncated_fields.join(", "))}</div>` : ""}

        <div class="panel-quiet" style="display:grid;gap:6px;">
          <span class="kicker">RESUMO ENTRADA / SAÍDA</span>
          <div><strong>Entrada:</strong> ${esc(detail.input_summary || "—")}</div>
          <div><strong>Saída:</strong> ${esc(detail.output_summary || "—")}</div>
        </div>

        <div style="display:grid;gap:6px;">
          <span class="kicker">ÁRVORE & WATERFALL DE SPANS (${flatSpans.length})</span>
          <div style="border:1px solid var(--border-subtle);border-radius:8px;overflow:hidden;background:rgba(0,0,0,0.16);">
            ${spanRows || `<p class="panel-sub" style="padding:10px;">Nenhum span registrado neste trace.</p>`}
          </div>
        </div>

        ${(detail.stage_analysis || []).length ? `
          <div style="display:grid;gap:6px;">
            <span class="kicker">COBERTURA DE ETAPAS ESPERADAS</span>
            <div class="chip-row" style="flex-wrap:wrap;gap:6px;">
              ${detail.stage_analysis.map((st) => {
                const sb = STAGE_BADGE[st.status] || { label: st.status, badge: "" };
                return `<span class="badge ${sb.badge}" title="${esc(st.stage)}">${esc(st.label)}: ${esc(sb.label)}</span>`;
              }).join("")}
            </div>
          </div>` : ""}

        ${(detail.evidences || []).length ? `
          <details>
            <summary style="cursor:pointer;font-weight:600;">Evidências (${detail.evidences.length})</summary>
            <pre class="code-box" style="margin-top:6px;white-space:pre-wrap;overflow-wrap:anywhere;font-size:11px;">${esc(JSON.stringify(detail.evidences, null, 2))}</pre>
          </details>` : ""}

        ${(detail.execution_logs || []).length ? `
          <details>
            <summary style="cursor:pointer;font-weight:600;">Execution Logs (${detail.execution_logs.length})</summary>
            <pre class="code-box" style="margin-top:6px;white-space:pre-wrap;overflow-wrap:anywhere;font-size:11px;">${esc(JSON.stringify(detail.execution_logs, null, 2))}</pre>
          </details>` : ""}
      </aside>
    `;
  }

  function draw() {
    if (unmounted) return;
    const foundation = health ? `${health.state || "desconhecido"}${health.db_ok === false ? " · banco indisponível" : ""}` : "Indisponível";
    const mFailed = metrics.failed_count ?? traces.filter((t) => t.status === "failed").length;
    const mUnverif = metrics.unverified_count ?? 0;
    const mNotExec = metrics.not_executed_count ?? 0;
    const mBlocked = metrics.blocked_count ?? 0;
    const mIncomp = metrics.incomplete_count ?? 0;

    container.innerHTML = `
      <section class="grid-12" aria-label="Resumo da atividade">
        <div class="panel col-span-3"><span class="kicker">Traces registrados</span><strong class="kpi-value tabular">${summary.total_traces ?? traces.length}</strong><span class="panel-sub">${metrics.real_count ?? traces.length} reais · ${metrics.test_count ?? 0} testes · ${summary.total_spans ?? 0} spans</span></div>
        <div class="panel col-span-3"><span class="kicker">Falhas vs Não exec. / Verif.</span><strong class="kpi-value tabular">${mFailed}</strong><span class="panel-sub">Não verif: ${mUnverif} · Não exec: ${mNotExec} · Bloq: ${mBlocked} · Incomp: ${mIncomp}</span></div>
        <div class="panel col-span-3"><span class="kicker">Foundation</span><strong class="panel-title">${esc(foundation)}</strong><span class="panel-sub">Stream SSE: ${esc(sseState)}</span></div>
        <div class="panel col-span-3"><span class="kicker">Última atualização</span><strong class="panel-title">${updatedAt ? esc(when(updatedAt)) : "Aguardando"}</strong><span class="panel-sub">Atualização ao vivo + fallback 15s</span></div>
      </section>

      <div class="module-toolbar" style="display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap;">
        <div class="chip-row" style="flex:1;min-width:260px;">
          <button type="button" class="chip ${tab === "traces" ? "active" : ""}" data-activity-tab="traces">Traces (${traces.length})</button>
          <button type="button" class="chip ${tab === "audit" ? "active" : ""}" data-activity-tab="audit">Logs brutos (${audit.length})</button>
          ${tab === "traces" ? Object.entries(STATUS_META).map(([key, meta]) => `<button type="button" class="chip ${statusFilter === key ? "active" : ""}" data-trace-status="${key}">${esc(meta.label)}</button>`).join("") : ""}
          ${tab === "traces" ? `<button id="activity-toggle-tests" type="button" class="chip ${excludeTests ? "active" : ""}">Ocultar testes</button>` : ""}
        </div>
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:nowrap;flex:none;">
          <input id="activity-search" class="field" style="width:240px;max-width:45vw;flex:1;" type="search" placeholder="Buscar trace, entrada ou saída" aria-label="Buscar na atividade" value="${esc(query)}">
          <button id="activity-refresh" type="button" class="btn btn-sm" style="white-space:nowrap;flex:none;" ${loading ? "disabled" : ""}>${loading ? "Atualizando…" : "Atualizar"}</button>
        </div>
      </div>

      ${errors.length ? `<div class="panel" role="alert">${esc(`Falha ao carregar: ${errors.join(", ")}.`)}</div>` : ""}

      ${tab === "traces" ? `
        <div class="master-detail">
          <section class="panel" aria-label="Lista de traces">
            <header class="panel-head"><div><h2 class="panel-title">Atividades Rastreadas</h2><p class="panel-sub">Fluxos ponta a ponta com spans, modelos, ferramentas e verificação</p></div><span class="badge">${traces.length} traces</span></header>
            <div style="display:grid;gap:6px;max-height:700px;overflow-y:auto;">
              ${traces.length ? traces.map((t) => {
                const meta = STATUS_META[t.status] || { label: t.status, badge: "" };
                const sem = t.semantics || {};
                const execTag = (sem.execution_state === "not_executed_no_tool_call" || sem.execution_state === "not_executed_llm_refusal")
                  ? `<span class="badge badge-warning">não executada (sem tool call)</span>`
                  : (sem.execution_state === "not_executed"
                    ? `<span class="badge badge-warning">não executada</span>`
                    : (sem.execution_state === "blocked" ? `<span class="badge badge-danger">bloqueada</span>` : ""));
                const isSel = t.trace_id === selectedTraceId;
                return `<button type="button" class="panel-quiet panel-selectable ${isSel ? "selected" : ""}" data-trace-id="${esc(t.trace_id)}" aria-pressed="${isSel}" style="width:100%;text-align:left;display:grid;gap:5px;overflow-wrap:anywhere;">
                  <span class="chip-row">
                    <span class="badge ${meta.badge}">${esc(meta.label)}</span>
                    ${execTag}
                    <strong>${esc(t.title || t.input_summary || t.trace_id)}</strong>
                    ${t.verification_status === "unverified" ? `<span class="badge badge-warning">não verificado</span>` : ""}
                    ${sem.is_test ? `<span class="badge">teste</span>` : ""}
                  </span>
                  <span class="mono" style="font-size:11px;color:var(--text-muted);">${esc(when(t.started_at))} · ${esc(t.channel)} · ${t.span_count ?? 0} spans · ${esc(fmtMs(t.duration_ms))}</span>
                </button>`;
              }).join("") : `<p class="panel-sub">Nenhum trace registrado ainda.</p>`}
            </div>
          </section>
          ${renderTraceDetail(selectedTraceDetail)}
        </div>
      ` : (() => {
        const q = query.toLocaleLowerCase("pt-BR");
        const filteredAudit = audit.filter((row) => !q || JSON.stringify(row).toLocaleLowerCase("pt-BR").includes(q));
        return `
        <section class="panel" aria-label="Logs brutos">
          <header class="panel-head">
            <div>
              <h2 class="panel-title">Logs de Auditoria & Execução</h2>
              <p class="panel-sub">Eventos estruturados de execução, sistema e Guardian</p>
            </div>
            <span class="badge">${filteredAudit.length} registros</span>
          </header>
          <div style="overflow-x:auto;max-height:660px;overflow-y:auto;">
            ${filteredAudit.length ? `
              <table style="width:100%;border-collapse:collapse;font-size:13px;">
                <thead>
                  <tr style="text-align:left;border-bottom:1px solid var(--border-subtle);color:var(--text-muted);">
                    <th style="padding:8px 10px;">Horário</th>
                    <th style="padding:8px 10px;">Origem</th>
                    <th style="padding:8px 10px;">Componente</th>
                    <th style="padding:8px 10px;">Evento / Ação</th>
                    <th style="padding:8px 10px;">Status</th>
                    <th style="padding:8px 10px;">Detalhes</th>
                  </tr>
                </thead>
                <tbody>
                  ${filteredAudit.slice(0, 120).map((row) => {
                    const st = String(row.status || row.level || "");
                    const isErr = /error|fail|denied|reject|critical|warning/i.test(st);
                    const timeVal = row.timestamp || row.created_at || "";
                    const title = row.event || row.action || row.message || "Registro";
                    return `
                      <tr style="border-bottom:1px solid var(--border-subtle);vertical-align:top;">
                        <td class="mono" style="padding:8px 10px;white-space:nowrap;font-size:11px;color:var(--text-muted);">${esc(when(timeVal))}</td>
                        <td style="padding:8px 10px;"><span class="badge badge-accent">${esc(row.source || "system")}</span></td>
                        <td class="mono" style="padding:8px 10px;font-size:12px;">${esc(row.component || "—")}</td>
                        <td style="padding:8px 10px;">
                          <strong>${esc(title)}</strong>
                          ${row.message && row.message !== title ? `<div style="color:var(--text-muted);font-size:12px;margin-top:2px;">${esc(row.message)}</div>` : ""}
                          ${row.task_id ? `<div class="mono" style="font-size:11px;color:var(--text-muted);margin-top:2px;">task: ${esc(row.task_id)}</div>` : ""}
                        </td>
                        <td style="padding:8px 10px;">${st ? `<span class="badge ${isErr ? "badge-warning" : "badge-ok"}">${esc(st)}</span>` : "—"}</td>
                        <td style="padding:8px 10px;min-width:180px;">
                          <details>
                            <summary style="cursor:pointer;font-size:12px;color:var(--text-muted);">Expandir</summary>
                            <pre class="code-box" style="margin-top:6px;white-space:pre-wrap;overflow-wrap:anywhere;font-size:11px;max-width:420px;">${esc(JSON.stringify(row, null, 2))}</pre>
                          </details>
                        </td>
                      </tr>`;
                  }).join("")}
                </tbody>
              </table>
            ` : `<p class="panel-sub">Nenhum log encontrado para este filtro.</p>`}
          </div>
        </section>
      `;
      })()}
    `;

    container.querySelectorAll("[data-activity-tab]").forEach((btn) => btn.addEventListener("click", () => {
      tab = btn.dataset.activityTab;
      draw();
    }));
    container.querySelectorAll("[data-trace-status]").forEach((btn) => btn.addEventListener("click", () => {
      statusFilter = btn.dataset.traceStatus;
      refresh();
    }));
    container.querySelector("#activity-toggle-tests")?.addEventListener("click", () => {
      excludeTests = !excludeTests;
      refresh();
    });
    container.querySelector("#activity-search")?.addEventListener("input", (event) => {
      const cursor = event.target.selectionStart;
      query = event.target.value.trim();
      refresh();
      const input = container.querySelector("#activity-search");
      input?.focus();
      input?.setSelectionRange(cursor, cursor);
    });
    container.querySelector("#activity-refresh")?.addEventListener("click", refresh);
    container.querySelectorAll("[data-trace-id]").forEach((btn) => btn.addEventListener("click", () => {
      selectedTraceId = btn.dataset.traceId;
      loadTraceDetail(selectedTraceId);
    }));
    container.querySelector("#activity-export-json")?.addEventListener("click", () => {
      if (!selectedTraceDetail) return;
      const blob = new Blob([JSON.stringify(selectedTraceDetail, null, 2)], { type: "application/json" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `trace-${selectedTraceDetail.trace_id.slice(0, 16)}.json`;
      a.click();
      URL.revokeObjectURL(url);
    });
    container.querySelectorAll("[data-nav-conv]").forEach((btn) => btn.addEventListener("click", () => {
      store.setState?.({ activeConversationId: Number(btn.dataset.navConv) });
      window.location.hash = "#chat";
    }));
    container.querySelectorAll("[data-nav-task]").forEach((btn) => btn.addEventListener("click", () => {
      window.location.hash = "#tasks";
    }));
  }

  draw();
  refresh();
  connectSse();
  const timer = setInterval(() => { if (!document.hidden) refresh(); }, 15000);
  const unsubscribe = store.subscribe((_state, topic) => { if (topic === "pulse") draw(); });
  return () => {
    unmounted = true;
    clearInterval(timer);
    unsubscribe();
    if (es) {
      es.close();
      es = null;
    }
  };
}
