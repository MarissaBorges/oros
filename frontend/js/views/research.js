/* Module 05: Research & Synthesis (Real /api/research + Vault Persistence + Checkpoints) */

import { apiPost, streamPostSse } from "../api-client.js";

export function render(container, { store, lifeState, shell, esc }) {
  const modes = ["Síntese Profunda", "Comparativo Técnico", "Apenas Vault Local", "Web + Papers"];
  let selectedMode = modes[0];
  let selectedId = store.state.researchReports[0]?.id || null;
  let highlightedSourceNum = null;
  let searching = false;

  function draw() {
    const reports = store.state.researchReports;
    const active = reports.find((r) => r.id === selectedId) || reports[0];
    if (active) selectedId = active.id;

    container.innerHTML = `
      <section class="panel corner-tick">
        <form id="res-form" style="display:flex;flex-wrap:wrap;gap:10px;align-items:center;">
          <input id="res-query" class="field" style="flex:1;min-width:240px;" placeholder="Consultar web_search, extrair páginas e salvar relatório no Vault...">
          <button type="submit" class="btn btn-primary btn-sm" ${searching ? "disabled" : ""}>
            <span class="material-symbols-outlined" aria-hidden="true">play_arrow</span>
            <span>${searching ? "Pesquisando..." : "Executar Pesquisa"}</span>
          </button>
        </form>
        <div class="module-toolbar">
          <div class="chip-row">
            ${modes.map((m) => `<button type="button" class="chip ${selectedMode === m ? "active" : ""}" data-res-mode="${esc(m)}">${esc(m)}</button>`).join("")}
          </div>
          <span class="mono" style="font-size:11px;color:var(--state-success);">KNOWLEDGE MODE · /api/research</span>
        </div>
      </section>

      <div class="master-detail">
        ${
          active
            ? `<article class="panel">
                <header class="panel-head">
                  <div>
                    <div class="chip-row" style="margin-bottom:6px;">
                      <span class="badge badge-success">${esc(active.status)}</span>
                      <span class="badge">${esc(active.mode)}</span>
                      <span class="mono" style="font-size:11px;color:var(--text-muted);">${esc(active.time)} · ${active.tokens} tokens · SHA ${esc(active.sha256)}</span>
                    </div>
                    <h2 class="panel-title" style="font-size:var(--text-xl);">${esc(active.title)}</h2>
                  </div>
                  <div class="chip-row">
                  ${active.sessionId && active.sources.length && ["success", "partial"].includes(active.semantics) ? `<button type="button" id="res-ask-oros" class="btn btn-sm btn-primary">Perguntar ao OROS</button>` : ""}
                  <button type="button" id="res-save-vault" class="btn btn-sm btn-primary">
                    <span class="material-symbols-outlined" aria-hidden="true">bookmark_add</span>
                    <span>Enviar para Vault</span>
                  </button>
                  </div>
                </header>

                <div class="prose-block" style="display:flex;flex-direction:column;gap:10px;font-size:var(--text-sm);color:var(--text-soft);">
                  <div>
                    <span class="kicker" style="color:var(--accent);">Síntese Executiva</span>
                    <p style="margin:4px 0 0;">${esc(active.summary1)}</p>
                  </div>
                  <div>
                    <span class="kicker" style="color:var(--accent);">Implicações no O.R.O.S.</span>
                    <p style="margin:4px 0 0;">${esc(active.summary2)}</p>
                  </div>
                </div>

                <div style="border-top:1px solid var(--border);padding-top:10px;display:flex;flex-direction:column;gap:8px;">
                  <div class="module-toolbar">
                    <span class="kicker">Citações Verificadas (${active.sources.length})</span>
                    <div class="chip-row">
                      ${active.sources
                        .map(
                          (src) => `
                        <button type="button" class="chip ${highlightedSourceNum === src.num ? "active" : ""}" data-cite="${src.num}">[${src.num}]</button>`
                        )
                        .join("")}
                    </div>
                  </div>
                  ${active.sources
                    .map(
                      (src) => `
                    <div class="panel-quiet" style="border-color:${highlightedSourceNum === src.num ? "var(--accent)" : "var(--border)"};">
                      <div style="display:flex;justify-content:space-between;gap:8px;">
                        <strong style="font-size:var(--text-xs);">[${src.num}] ${esc(src.title)}</strong>
                        <span class="badge">${esc(src.kind)}</span>
                      </div>
                      <p style="margin:4px 0 0;font-size:var(--text-xs);color:var(--text-soft);">${esc(src.excerpt)}</p>
                      ${/^https?:\/\//i.test(src.url || "") ? `<a href="${esc(src.url)}" target="_blank" rel="noopener noreferrer" style="font-size:var(--text-xs);">Abrir referência [${src.num}]</a>` : ""}
                    </div>`
                    )
                    .join("")}
                </div>
              </article>`
            : ""
        }

        <aside class="panel sticky-inspector">
          <div class="panel-head">
            <h2 class="panel-title">Sessões de Pesquisa</h2>
            <span class="mono kicker">${reports.length} REGISTROS</span>
          </div>
          <div style="display:flex;flex-direction:column;gap:8px;">
            ${reports
              .map(
                (r) => `
              <button type="button" data-res-id="${esc(r.id)}" class="panel-quiet panel-selectable ${r.id === active?.id ? "selected" : ""}" style="text-align:left;width:100%;">
                <div style="display:flex;justify-content:space-between;gap:8px;margin-bottom:4px;">
                  <span class="badge badge-accent">${esc(r.mode)}</span>
                  <span class="mono" style="font-size:10px;color:var(--text-muted);">${esc(r.time)}</span>
                </div>
                <strong style="font-size:var(--text-xs);display:block;">${esc(r.title)}</strong>
                <span class="mono" style="font-size:10px;color:var(--text-muted);">${r.sources.length} fontes · SHA ${esc(r.sha256)}</span>
              </button>`
              )
              .join("")}
          </div>
        </aside>
      </div>
    `;

    container.querySelectorAll("[data-res-mode]").forEach((btn) => {
      btn.addEventListener("click", () => { selectedMode = btn.getAttribute("data-res-mode"); draw(); });
    });
    container.querySelectorAll("[data-res-id]").forEach((btn) => {
      btn.addEventListener("click", () => { selectedId = btn.getAttribute("data-res-id"); highlightedSourceNum = null; draw(); });
    });
    container.querySelectorAll("[data-cite]").forEach((btn) => {
      btn.addEventListener("click", () => { highlightedSourceNum = Number(btn.getAttribute("data-cite")); draw(); });
    });

    container.querySelector("#res-form")?.addEventListener("submit", async (e) => {
      e.preventDefault();
      const q = container.querySelector("#res-query").value.trim();
      if (!q || searching) return;
      searching = true;
      lifeState.set("thinking", { source: "RESEARCH", reason: `Pesquisando: ${q}` });
      draw();

      const id = "res-" + Date.now();
      let newReport = null;
      let receivedSources = [];
      let sessionId = null;
      try {
        await streamPostSse("/api/research/stream", { query: q, max_results: 12, save_to_vault: true }, {
          onEvent: (eventName, data) => {
            const kind = data?.event || eventName;
            if (data?.session_id) sessionId = data.session_id;
            if (kind === "searching") {
              receivedSources = data.sources || receivedSources;
              lifeState.set("thinking", {
                source: "RESEARCH",
                reason: `Encontradas ${data.sources_found || 0} fontes…`,
              });
            }
            if (kind === "completed" || kind === "error") {
              const semantics = kind === "error" ? "error" : data.semantics;
              const documents = data.results || data.sources || receivedSources;
              const citations = documents.map((r, idx) => ({
                num: idx + 1,
                title: r.title || r.url || `Fonte ${idx + 1}`,
                kind: (r.source || "WEB").toUpperCase(),
                excerpt: r.snippet || r.text?.slice(0, 300) || r.url || "",
                text: r.text || r.snippet || "",
                url: r.url || "",
              }));
              let statusText = "CONCLUÍDA";
              let summary1 = "";
              let summary2 = "";
              let sources = citations;

              switch (semantics) {
                case "success":
                  statusText = "CONCLUÍDA";
                  summary1 = `Pesquisa concluída com ${documents.length} documento(s).`;
                  summary2 = data.report?.path ? `Relatório salvo no Vault em ${data.report.path}.` : "Pronto para envio ao Vault.";
                  break;
                case "partial":
                  statusText = "PARCIAL";
                  summary1 = `Pesquisa parcial: ${documents.length} documento(s); algumas fontes não responderam.`;
                  summary2 = "Tente novamente para obter resultados completos.";
                  break;
                case "empty":
                  statusText = "SEM RESULTADOS";
                  summary1 = "Fontes consultadas, mas nenhum resultado encontrado para esse termo.";
                  summary2 = "Tente com outro termo de busca.";
                  sources = [];
                  break;
                case "unavailable":
                  statusText = "FONTES INDISPONÍVEIS";
                  summary1 = "Nenhuma fonte de pesquisa está disponível no momento.";
                  summary2 = "Verifique sua conexão ou tente novamente mais tarde.";
                  sources = [];
                  break;
                case "error":
                  statusText = "ERRO";
                  summary1 = data.error || "Falha interna ao executar a pesquisa.";
                  summary2 = sources.length ? "Documentos recebidos antes da falha permanecem disponíveis abaixo." : "Tente novamente mais tarde.";
                  break;
                default:
                  statusText = "ERRO";
                  summary1 = `Estado de pesquisa desconhecido: ${semantics || "ausente"}.`;
                  summary2 = "Verifique a execução e tente novamente.";
              }

              newReport = {
                id,
                mode: selectedMode,
                status: statusText,
                time: "agora",
                tokens: 0,
                sha256: data.report?.sha256 || "—",
                projectId: "oros",
                title: q,
                summary1,
                summary2,
                sources,
                semantics,
                sessionId,
              };
            }
            draw();
          },
        });
        // Um stream sem estado terminal é uma interrupção de execução.
        if (!newReport) {
          newReport = {
            id,
            mode: selectedMode,
            status: "ERRO",
            time: "agora",
            tokens: 0,
            sha256: "local",
            projectId: "oros",
            title: q,
            summary1: "Pesquisa interrompida antes de informar o resultado.",
            summary2: "Tente novamente; os documentos já recebidos estão abaixo.",
            sources: receivedSources.map((r, idx) => ({ num: idx + 1, title: r.title || r.url, kind: (r.source || "WEB").toUpperCase(), excerpt: r.snippet || "", url: r.url || "" })),
            semantics: "error",
            sessionId,
          };
        }
      } catch (err) {
        shell.notifyUser({ title: "Pesquisa offline/erro", detail: err.message, module: "Research", level: "warning" });
        newReport = {
          id,
          mode: selectedMode,
          status: "OFFLINE",
          time: "agora",
          tokens: 0,
          sha256: "local",
          projectId: "oros",
          title: q,
          summary1: `Não foi possível consultar fontes externas (${err.message}).`,
          summary2: "Tente novamente com rede ativa ou use o modo Vault Local.",
          sources: receivedSources.map((r, idx) => ({ num: idx + 1, title: r.title || r.url, kind: (r.source || "WEB").toUpperCase(), excerpt: r.snippet || "", url: r.url || "" })),
          semantics: "error",
          sessionId,
        };
      }

      store.state.researchReports.unshift(newReport);
      selectedId = id;
      highlightedSourceNum = null;
      store.emitEvent("RESEARCH", "knowledge_research.completed", { query: q }, 41.2);
      store.notify("research");
      searching = false;
      lifeState.set("idle", { silentEvent: true });
      draw();
    });

    container.querySelector("#res-save-vault")?.addEventListener("click", async () => {
      if (!active) return;
      const slug = active.title.replace(/[^a-zA-Z0-9]+/g, "-").slice(0, 32);
      const path = `00 Entrada/Sintese-${slug}.md`;
      const content = `# ${active.title}\n\n${active.summary1}\n\n## Implicações\n${active.summary2}\n`;
      try {
        await apiPost("/api/vault/note", { path, content, overwrite: true });
        shell.notifyUser("Enviado para o Vault", `Nota salva em ${path}.`, "success");
      } catch (err) {
        shell.notifyUser({ title: "Falha ao salvar no Vault", detail: err.message, module: "Research", level: "warning" });
      }
      store.emitEvent("VAULT", "research.promoted_to_vault", { title: active.title }, 5.5);
    });
    container.querySelector("#res-ask-oros")?.addEventListener("click", async () => {
      const sid = active?.sessionId || active?.id;
      if (!sid) return;
      try {
        const attached = await apiPost("/api/research/attach", {
          session_id: sid,
          query: active.title || "",
          semantics: active.semantics || "success",
          sources: (active.sources || []).map((s) => ({
            title: s.title || "",
            url: s.url || "",
            source: (s.kind || "web").toLowerCase(),
            snippet: s.excerpt || "",
            text: s.text || s.excerpt || "",
          })),
        });
        const backendId = attached?.conversation_id;
        if (!backendId) throw new Error("Não foi possível criar a conversa.");
        const id = `db-${backendId}`;
        store.state.threads.unshift({ id, backendId, project: "research", updated: "agora",
          title: `Pesquisa: ${active.title}`, researchSessionId: sid,
          vaultNoteId: "etapa-1-arquitetura", messages: [] });
        store.state.activeChatThreadId = id;
        store.save();
        shell.navigate("chat");
      } catch (err) {
        shell.notifyUser({ title: "Não foi possível abrir a conversa", detail: err.message, module: "Research", level: "warning" });
      }
    });
  }

  draw();
  return () => {};
}
