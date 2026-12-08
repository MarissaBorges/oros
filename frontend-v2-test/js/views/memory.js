/* Module 09: Memory & Context (SQLite FTS5 Learned Memory + Working/Episodic/Semantic Tiers) */

export function render(container, { store, shell, esc }) {
  let filter = "ALL";
  let query = "";
  let selectedId = store.state.memories[0]?.id || null;
  let showAddForm = false;

  function draw() {
    const memories = store.state.memories;
    const filtered = memories.filter((m) => {
      const okFilter = filter === "ALL" || m.tier === filter;
      const q = query.trim().toLowerCase();
      const okQ = !q || m.title.toLowerCase().includes(q) || m.body.toLowerCase().includes(q) || m.kind.toLowerCase().includes(q);
      return okFilter && okQ;
    });
    const selected = memories.find((m) => m.id === selectedId) || filtered[0] || memories[0];
    if (selected) selectedId = selected.id;

    container.innerHTML = `
      <section class="grid-12">
        <div class="panel col-span-4">
          <span class="kicker">MEMÓRIA DE TRABALHO</span>
          <strong class="kpi-value tabular">12 itens</strong>
          <span style="font-size:var(--text-xs);color:var(--text-soft);">Contexto imediato da sessão atual</span>
        </div>
        <div class="panel col-span-4">
          <span class="kicker">MEMÓRIA EPISÓDICA</span>
          <strong class="kpi-value tabular">348 registros</strong>
          <span style="font-size:var(--text-xs);color:var(--text-soft);">Decisões e sessões indexadas</span>
        </div>
        <div class="panel col-span-4">
          <span class="kicker">LEARNED MEMORY (FTS5)</span>
          <strong class="kpi-value tabular">1.284 entradas</strong>
          <span style="font-size:var(--text-xs);color:var(--text-soft);">data/learned-memory.sqlite3 + Markdown</span>
        </div>
      </section>

      <div class="module-toolbar">
        <div class="chip-row">
          ${["ALL", "Semântica", "Episódica", "Trabalho"]
            .map((t) => `<button type="button" class="chip ${filter === t ? "active" : ""}" data-mem-tier="${t}">${t === "ALL" ? `Todas (${memories.length})` : t}</button>`)
            .join("")}
        </div>
        <div class="chip-row">
          <input id="mem-search" class="field" style="width:220px;" placeholder="Buscar memórias FTS5..." value="${esc(query)}">
          <button type="button" id="mem-add-toggle" class="btn btn-primary btn-sm">+ Registrar Memória</button>
        </div>
      </div>

      ${
        showAddForm
          ? `<form id="mem-add-form" class="inline-drawer-form">
              <div class="panel-head">
                <strong style="font-size:var(--text-sm);">Salvar Aprendizado Autônomo (save_learning)</strong>
                <button type="button" id="mem-add-cancel" class="btn btn-sm btn-ghost">Cancelar</button>
              </div>
              <div style="display:grid;grid-template-columns:2fr 1fr;gap:10px;">
                <input id="mem-new-title" class="field" placeholder="Título do fato ou preferência..." required>
                <select id="mem-new-tier" class="field">
                  <option value="Semântica">Semântica</option>
                  <option value="Episódica">Episódica</option>
                  <option value="Trabalho">Trabalho</option>
                </select>
              </div>
              <textarea id="mem-new-body" class="field" rows="3" placeholder="Conteúdo consolidado para futuras consultas..." required></textarea>
              <div style="display:flex;justify-content:flex-end;">
                <button type="submit" class="btn btn-primary btn-sm">Persistir em FTS5</button>
              </div>
            </form>`
          : ""
      }

      <div class="master-detail">
        <section class="cards-2col">
          ${filtered
            .map(
              (m) => `
            <article data-mem-id="${esc(m.id)}" tabindex="0" class="panel panel-selectable ${selected?.id === m.id ? "selected" : ""}">
              <div class="panel-head">
                <span class="badge badge-accent">${esc(m.kind)}</span>
                <span class="mono" style="font-size:10px;color:var(--text-muted);">${m.confidence}% CONF.</span>
              </div>
              <h2 class="panel-title">${esc(m.title)}</h2>
              <p style="margin:0;font-size:var(--text-xs);color:var(--text-soft);">${esc(m.body)}</p>
              <div class="module-toolbar" style="margin-top:auto;">
                <span class="mono" style="font-size:10px;color:var(--text-muted);">${esc(m.tier)}</span>
                ${m.pinned ? `<span class="badge badge-success">FIXADA</span>` : ""}
              </div>
            </article>`
            )
            .join("")}
        </section>

        ${
          selected
            ? `<aside class="panel corner-tick sticky-inspector">
                <span class="kicker">MEMORY INSPECTOR · ${esc(selected.tier)}</span>
                <h2 class="panel-title" style="font-size:var(--text-lg);">${esc(selected.title)}</h2>
                <div class="chip-row">
                  <span class="badge badge-accent">${esc(selected.kind)}</span>
                  <span class="badge">${esc(selected.source)}</span>
                </div>
                <p class="prose-block" style="margin:0;font-size:var(--text-sm);color:var(--text-soft);">${esc(selected.body)}</p>
                <div class="module-toolbar" style="padding-top:8px;border-top:1px solid var(--border);">
                  <button type="button" id="mem-pin-btn" class="btn btn-sm">${selected.pinned ? "Desafixar" : "Fixar no Contexto"}</button>
                  <button type="button" id="mem-consolidate-btn" class="btn btn-sm btn-primary">Consolidar no Vault</button>
                </div>
              </aside>`
            : ""
        }
      </div>
    `;

    container.querySelectorAll("[data-mem-tier]").forEach((btn) => {
      btn.addEventListener("click", () => { filter = btn.getAttribute("data-mem-tier"); draw(); });
    });
    container.querySelector("#mem-search")?.addEventListener("input", (e) => {
      query = e.target.value;
      draw();
      const inp = container.querySelector("#mem-search");
      inp?.focus();
      inp?.setSelectionRange(query.length, query.length);
    });
    container.querySelector("#mem-add-toggle")?.addEventListener("click", () => { showAddForm = !showAddForm; draw(); });
    container.querySelector("#mem-add-cancel")?.addEventListener("click", () => { showAddForm = false; draw(); });
    container.querySelector("#mem-add-form")?.addEventListener("submit", (e) => {
      e.preventDefault();
      const title = container.querySelector("#mem-new-title").value.trim();
      const tier = container.querySelector("#mem-new-tier").value;
      const body = container.querySelector("#mem-new-body").value.trim();
      if (!title || !body) return;
      const id = "m-" + Date.now();
      store.state.memories.unshift({
        id,
        tier,
        kind: "APRENDIZADO",
        confidence: 96,
        title,
        body,
        source: "save_learning (local)",
        pinned: false,
      });
      selectedId = id;
      showAddForm = false;
      store.emitEvent("MEMORY", "memory.learned", { title, tier }, 5.1);
      store.save();
      shell.notifyUser("Memória persistida", `${title} indexada em FTS5.`, "success");
      draw();
    });

    container.querySelectorAll("[data-mem-id]").forEach((card) => {
      card.addEventListener("click", () => { selectedId = card.getAttribute("data-mem-id"); draw(); });
    });

    container.querySelector("#mem-pin-btn")?.addEventListener("click", () => {
      if (!selected) return;
      selected.pinned = !selected.pinned;
      store.save();
      draw();
    });

    container.querySelector("#mem-consolidate-btn")?.addEventListener("click", () => {
      if (!selected) return;
      const slug = selected.title.replace(/[^a-zA-Z0-9]+/g, "-").slice(0, 28);
      store.state.notes.unshift({
        id: "mem-note-" + Date.now(),
        title: `Memoria-${slug}.md`,
        folder: "arquitetura",
        status: "VALIDADO",
        projectId: "minha-mente-vault",
        tags: ["memory", "fts5"],
        updated: "agora",
        links: ["etapa-1-arquitetura"],
        content: `## ${selected.title}\n\n${selected.body}\n\nOrigem: \`${selected.source}\``,
      });
      store.emitEvent("VAULT", "memory.consolidated_to_vault", { title: selected.title }, 4.6);
      store.notify("notes");
      shell.notifyUser("Consolidado no Vault", `Nota Memoria-${slug}.md criada em arquitetura/.`, "success");
    });
  }

  draw();
  return () => {};
}
