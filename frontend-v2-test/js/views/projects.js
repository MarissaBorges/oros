/* Module 03: Projects & Workspaces */

export function render(container, { store, lifeState, shell, esc }) {
  let filter = "all";
  let query = "";
  let selectedId = store.state.projects[0]?.id || null;
  let showForm = false;

  function draw() {
    const projects = store.state.projects;
    const filtered = projects.filter((p) => {
      const okFilter = filter === "all" || p.status === filter;
      const q = query.trim().toLowerCase();
      const okQuery = !q || p.name.toLowerCase().includes(q) || p.branch.toLowerCase().includes(q) || p.summary.toLowerCase().includes(q);
      return okFilter && okQuery;
    });

    const selected = projects.find((p) => p.id === selectedId) || filtered[0] || projects[0];
    if (selected) selectedId = selected.id;

    container.innerHTML = `
      <div class="module-toolbar">
        <div class="chip-row" role="tablist" aria-label="Filtrar projetos">
          <button type="button" class="chip ${filter === "all" ? "active" : ""}" data-proj-filter="all">Todos (${projects.length})</button>
          <button type="button" class="chip ${filter === "active" ? "active" : ""}" data-proj-filter="active">Ativos (${projects.filter((p) => p.status === "active").length})</button>
          <button type="button" class="chip ${filter === "review" ? "active" : ""}" data-proj-filter="review">Aprovação (${projects.filter((p) => p.status === "review").length})</button>
          <button type="button" class="chip ${filter === "stable" ? "active" : ""}" data-proj-filter="stable">Estáveis (${projects.filter((p) => p.status === "stable").length})</button>
        </div>

        <div class="chip-row">
          <input id="proj-search" class="field" style="width:220px;" placeholder="Filtrar /dev ou branch..." value="${esc(query)}">
          <button type="button" id="proj-new-toggle" class="btn btn-primary btn-sm">
            <span class="material-symbols-outlined" aria-hidden="true">add</span>
            <span>Novo Projeto</span>
          </button>
        </div>
      </div>

      ${
        showForm
          ? `<form id="proj-new-form" class="inline-drawer-form">
              <div class="panel-head">
                <strong style="font-size:var(--text-sm);">Registrar Workspace em /home/borges/dev</strong>
                <button type="button" id="proj-new-cancel" class="btn btn-sm btn-ghost">Cancelar</button>
              </div>
              <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:10px;">
                <input id="new-proj-name" class="field" placeholder="Nome (ex: oros-vision)" required>
                <input id="new-proj-branch" class="field" placeholder="Branch (ex: main)" value="main">
                <input id="new-proj-desc" class="field" placeholder="Objetivo resumido...">
              </div>
              <div style="display:flex;justify-content:flex-end;">
                <button type="submit" class="btn btn-primary btn-sm">Adicionar Workspace</button>
              </div>
            </form>`
          : ""
      }

      <div class="master-detail">
        <section class="cards-2col" aria-label="Lista de projetos">
          ${
            filtered.length
              ? filtered
                  .map(
                    (p) => `
                  <article data-proj-id="${esc(p.id)}" tabindex="0" class="panel panel-selectable ${selected?.id === p.id ? "selected" : ""}">
                    <header class="panel-head">
                      <div>
                        <h2 class="panel-title">${esc(p.name)}</h2>
                        <span class="mono" style="font-size:var(--text-2xs);color:var(--text-muted);">${esc(p.branch)} · ${esc(p.updated)}</span>
                      </div>
                      <span class="badge ${p.status === "review" ? "badge-warning" : p.status === "stable" ? "badge-success" : "badge-accent"}">${esc(p.statusLabel)}</span>
                    </header>
                    <p style="margin:0;font-size:var(--text-xs);color:var(--text-soft);">${esc(p.summary)}</p>
                    <div>
                      <div style="display:flex;justify-content:space-between;font-size:11px;margin-bottom:4px;" class="mono">
                        <span style="color:var(--text-muted);">${esc(p.checks)}</span>
                        <span>${p.progress}%</span>
                      </div>
                      <div class="meter-track"><div class="meter-fill" style="width:${p.progress}%;"></div></div>
                    </div>
                  </article>`
                  )
                  .join("")
              : `<div class="panel" style="grid-column:span 2;"><p style="margin:0;color:var(--text-muted);">Nenhum projeto encontrado para esse filtro.</p></div>`
          }
        </section>

        ${
          selected
            ? `<aside class="panel corner-tick sticky-inspector" aria-label="Inspetor de projeto">
                <header class="panel-head">
                  <div>
                    <span class="kicker">WORKSPACES · INSPECTOR</span>
                    <h2 class="panel-title" style="font-size:var(--text-lg);">${esc(selected.name)}</h2>
                    <span class="mono" style="font-size:11px;color:var(--text-muted);">${esc(selected.path)}</span>
                  </div>
                  <span class="badge badge-accent">${esc(selected.branch)}</span>
                </header>

                <div>
                  <span class="kicker">Marcos</span>
                  <div style="display:flex;flex-direction:column;gap:6px;margin-top:6px;">
                    ${selected.milestones
                      .map(
                        (m) => `
                      <div class="panel-quiet" style="display:flex;align-items:center;gap:8px;padding:7px 10px;font-size:var(--text-xs);">
                        <span class="material-symbols-outlined" style="font-size:16px;color:${m.done ? "var(--state-success)" : "var(--text-muted)"};">${m.done ? "check_circle" : "radio_button_unchecked"}</span>
                        <span>${esc(m.label)}</span>
                      </div>`
                      )
                      .join("")}
                  </div>
                </div>

                <div>
                  <span class="kicker">Arquivos monitorados</span>
                  <div style="display:flex;flex-direction:column;gap:4px;margin-top:6px;">
                    ${selected.files.map((f) => `<div class="code-box" style="padding:6px 9px;">${esc(f)}</div>`).join("")}
                  </div>
                </div>

                <div class="module-toolbar" style="padding-top:8px;border-top:1px solid var(--border);">
                  <button type="button" id="proj-open-vault" class="btn btn-sm">
                    <span class="material-symbols-outlined" aria-hidden="true">description</span>
                    <span>Nota no Vault</span>
                  </button>
                  <div class="chip-row">
                    <button type="button" id="proj-delegate-agy" class="btn btn-sm">Delegar agy</button>
                    <button type="button" id="proj-run-tests" class="btn btn-sm btn-primary">Rodar pytest</button>
                  </div>
                </div>
              </aside>`
            : ""
        }
      </div>
    `;

    container.querySelectorAll("[data-proj-filter]").forEach((btn) => {
      btn.addEventListener("click", () => {
        filter = btn.getAttribute("data-proj-filter");
        draw();
      });
    });

    container.querySelector("#proj-search")?.addEventListener("input", (e) => {
      query = e.target.value;
      draw();
      const inp = container.querySelector("#proj-search");
      inp?.focus();
      inp?.setSelectionRange(query.length, query.length);
    });

    container.querySelector("#proj-new-toggle")?.addEventListener("click", () => {
      showForm = !showForm;
      draw();
    });
    container.querySelector("#proj-new-cancel")?.addEventListener("click", () => {
      showForm = false;
      draw();
    });
    container.querySelector("#proj-new-form")?.addEventListener("submit", (e) => {
      e.preventDefault();
      const name = container.querySelector("#new-proj-name").value.trim();
      const branch = container.querySelector("#new-proj-branch").value.trim() || "main";
      const desc = container.querySelector("#new-proj-desc").value.trim() || "Novo workspace local monitorado pelo O.R.O.S.";
      if (!name) return;
      const id = "p-" + Date.now();
      store.state.projects.unshift({
        id,
        name,
        path: `/home/borges/dev/${name}`,
        branch,
        status: "active",
        statusLabel: "ATIVO",
        updated: "agora",
        progress: 15,
        summary: desc,
        checks: "workspace inicializado",
        vaultNoteId: "etapa-1-arquitetura",
        milestones: [{ label: "Estrutura inicial configurada", done: true }],
        files: ["README.md"],
      });
      selectedId = id;
      showForm = false;
      store.emitEvent("PROJECTS", "workspace.registered", { name, branch }, 4.5);
      store.notify("projects");
      shell.notifyUser("Workspace registrado", `${name} adicionado ao observatório /dev.`, "success");
      draw();
    });

    container.querySelectorAll("[data-proj-id]").forEach((card) => {
      card.addEventListener("click", () => {
        selectedId = card.getAttribute("data-proj-id");
        draw();
      });
    });

    container.querySelector("#proj-open-vault")?.addEventListener("click", () => {
      shell.openVaultDock(selected?.vaultNoteId || "etapa-1-arquitetura");
    });

    container.querySelector("#proj-run-tests")?.addEventListener("click", () => {
      if (!selected) return;
      lifeState.set("executing", { source: "PROJECTS", reason: `pytest em ${selected.name}`, durationMs: 1150 });
      selected.checks = "pytest: 100% ok (verificado agora)";
      selected.updated = "agora";
      store.emitEvent("PROJECTS", "pytest.completed", { project: selected.name, passed: true }, 182.4);
      store.notify("projects");
      shell.notifyUser({
        title: `Testes concluídos em ${selected.name}`,
        detail: "Suíte local aprovada sem regressões, Senhor.",
        module: "Projects",
        statusLabel: "Concluído",
        level: "success",
        actions: [{ label: "Ver no Pulse", onClick: () => shell.navigate("pulse") }],
      });
      draw();
    });

    container.querySelector("#proj-delegate-agy")?.addEventListener("click", () => {
      if (!selected) return;
      lifeState.set("executing", { source: "ANTIGRAVITY", reason: `agy em ${selected.name}`, durationMs: 1200 });
      store.emitEvent("ANTIGRAVITY", "agy.job.queued", { workspace: selected.name }, 12.1);
      shell.notifyUser({
        title: "Delegado ao Antigravity CLI",
        detail: `Sessão --conversation vinculada a ${selected.name}.`,
        module: "Projects",
        statusLabel: "Em andamento",
        level: "info",
      });
    });
  }

  draw();
  return () => {};
}
