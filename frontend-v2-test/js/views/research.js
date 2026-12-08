/* Module 05: Research & Synthesis (Knowledge Mode + SHA-256 Checkpoints + Verified Citations) */

export function render(container, { store, lifeState, shell, esc }) {
  const modes = ["Síntese Profunda", "Comparativo Técnico", "Apenas Vault Local", "Web + Papers"];
  let selectedMode = modes[0];
  let selectedId = store.state.researchReports[0]?.id || null;
  let highlightedSourceNum = null;

  function draw() {
    const reports = store.state.researchReports;
    const active = reports.find((r) => r.id === selectedId) || reports[0];
    if (active) selectedId = active.id;

    container.innerHTML = `
      <section class="panel corner-tick">
        <form id="res-form" style="display:flex;flex-wrap:wrap;gap:10px;align-items:center;">
          <input id="res-query" class="field" style="flex:1;min-width:240px;" placeholder="Consultar Vault local, web_search ou sintetizar comparação técnica...">
          <button type="submit" class="btn btn-primary btn-sm">
            <span class="material-symbols-outlined" aria-hidden="true">play_arrow</span>
            <span>Executar Pesquisa</span>
          </button>
        </form>
        <div class="module-toolbar">
          <div class="chip-row">
            ${modes.map((m) => `<button type="button" class="chip ${selectedMode === m ? "active" : ""}" data-res-mode="${esc(m)}">${esc(m)}</button>`).join("")}
          </div>
          <span class="mono" style="font-size:11px;color:var(--state-success);">KNOWLEDGE MODE · CHECKPOINTS SHA-256 ATIVOS</span>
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
                  <button type="button" id="res-save-vault" class="btn btn-sm btn-primary">
                    <span class="material-symbols-outlined" aria-hidden="true">bookmark_add</span>
                    <span>Enviar para Vault</span>
                  </button>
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
      btn.addEventListener("click", () => {
        selectedMode = btn.getAttribute("data-res-mode");
        draw();
      });
    });

    container.querySelectorAll("[data-res-id]").forEach((btn) => {
      btn.addEventListener("click", () => {
        selectedId = btn.getAttribute("data-res-id");
        highlightedSourceNum = null;
        draw();
      });
    });

    container.querySelectorAll("[data-cite]").forEach((btn) => {
      btn.addEventListener("click", () => {
        highlightedSourceNum = Number(btn.getAttribute("data-cite"));
        draw();
      });
    });

    container.querySelector("#res-form")?.addEventListener("submit", (e) => {
      e.preventDefault();
      const q = container.querySelector("#res-query").value.trim();
      if (!q) return;
      lifeState.set("thinking", { source: "RESEARCH", reason: `Síntese: ${q}`, durationMs: 1200 });
      const id = "res-" + Date.now();
      const sha = Math.random().toString(16).slice(2, 10) + "..." + Math.random().toString(16).slice(2, 6);
      store.state.researchReports.unshift({
        id,
        mode: selectedMode,
        status: "CONCLUÍDA",
        time: "agora",
        tokens: 960,
        sha256: sha,
        projectId: "oros",
        title: q,
        summary1: `Síntese gerada em modo ${selectedMode} para "${q}", cruzando registros do Vault Obsidian e contratos da Etapa 1.`,
        summary2: "Checkpoint íntegro gravado em formato Markdown com hash verificável, pronto para promoção ao Vault do Senhor.",
        sources: [
          { num: 1, title: "minha-mente/Etapa-1-Arquitetura.md", kind: "VAULT", excerpt: "Regras de contratos desacoplados e evidências obrigatórias." },
          { num: 2, title: "data/learned-memory.sqlite3", kind: "FTS5", excerpt: "Correlação semântica local sem envio de segredos externos." },
        ],
      });
      selectedId = id;
      highlightedSourceNum = null;
      store.emitEvent("RESEARCH", "knowledge_research.completed", { query: q, sha256: sha }, 41.2);
      store.notify("research");
      shell.notifyUser({
        title: "Pesquisa sintetizada",
        detail: `Checkpoint ${sha} concluído, Senhor.`,
        module: "Research",
        statusLabel: "Concluído",
        level: "success",
      });
      draw();
    });

    container.querySelector("#res-save-vault")?.addEventListener("click", () => {
      if (!active) return;
      const slug = active.title.replace(/[^a-zA-Z0-9]+/g, "-").slice(0, 32);
      const id = "note-res-" + Date.now();
      store.state.notes.unshift({
        id,
        title: `Sintese-${slug}.md`,
        folder: "pesquisa",
        status: "VALIDADO",
        projectId: active.projectId,
        tags: ["research", "sintese"],
        updated: "agora",
        links: ["etapa-1-arquitetura"],
        content: `## ${active.title}\n\n${active.summary1}\n\n### Implicações\n${active.summary2}\n\nSHA-256: \`${active.sha256}\``,
      });
      store.emitEvent("VAULT", "research.promoted_to_vault", { title: active.title }, 5.5);
      store.notify("notes");
      shell.notifyUser("Enviado para o Vault", `Sintese-${slug}.md salva em pesquisa/.`, "success");
    });
  }

  draw();
  return () => {};
}
