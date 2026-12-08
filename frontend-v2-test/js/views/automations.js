/* Module 11: Automations & Flows (Flow Grid + Dual-Mode Manual / Via O.R.O.S. Console) */

export function render(container, { store, lifeState, shell, esc }) {
  let filter = "all";
  let selectedId = store.state.automations[0]?.id || null;
  let controlMode = "manual"; // manual | oros
  let showNewForm = false;

  function draw() {
    const autos = store.state.automations;
    const filtered = autos.filter((a) => filter === "all" || a.status === filter);
    const active = autos.find((a) => a.id === selectedId) || filtered[0] || autos[0];
    if (active) selectedId = active.id;

    container.innerHTML = `
      <div class="module-toolbar">
        <div class="chip-row">
          <button type="button" class="chip ${filter === "all" ? "active" : ""}" data-auto-filter="all">Todas (${autos.length})</button>
          <button type="button" class="chip ${filter === "active" ? "active" : ""}" data-auto-filter="active">Ativas (${autos.filter((a) => a.status === "active").length})</button>
          <button type="button" class="chip ${filter === "paused" ? "active" : ""}" data-auto-filter="paused">Pausadas (${autos.filter((a) => a.status === "paused").length})</button>
        </div>
        <button type="button" id="auto-new-btn" class="btn btn-primary btn-sm">+ Novo Fluxo</button>
      </div>

      ${
        showNewForm
          ? `<form id="auto-new-form" class="inline-drawer-form">
              <div class="panel-head">
                <strong style="font-size:var(--text-sm);">Criar Fluxo Local</strong>
                <button type="button" id="auto-new-cancel" class="btn btn-sm btn-ghost">Cancelar</button>
              </div>
              <div style="display:grid;grid-template-columns:1.5fr 1fr 1.5fr;gap:10px;">
                <input id="auto-new-name" class="field" placeholder="Nome do fluxo..." required>
                <input id="auto-new-trigger" class="field" placeholder="Gatilho (ex: CRON 19:00)" value="CRON 19:00">
                <input id="auto-new-desc" class="field" placeholder="Ação esperada...">
              </div>
              <div style="display:flex;justify-content:flex-end;">
                <button type="submit" class="btn btn-primary btn-sm">Salvar Fluxo</button>
              </div>
            </form>`
          : ""
      }

      <div class="master-detail">
        <section class="cards-2col">
          ${filtered
            .map(
              (a) => `
            <article data-auto-id="${esc(a.id)}" tabindex="0" class="panel panel-selectable ${active?.id === a.id ? "selected" : ""}">
              <div class="panel-head">
                <span class="badge ${a.status === "active" ? "badge-success" : "badge-warning"}">${a.status === "active" ? "ATIVA" : "PAUSADA"}</span>
                <span class="mono" style="font-size:10px;color:var(--text-muted);">${esc(a.trigger)}</span>
              </div>
              <h2 class="panel-title">${esc(a.name)}</h2>
              <p style="margin:0;font-size:var(--text-xs);color:var(--text-soft);">${esc(a.desc)}</p>
              <div class="module-toolbar" style="margin-top:auto;">
                <span class="mono" style="font-size:10px;color:var(--text-muted);">Última: ${esc(a.lastRun)}</span>
                <span class="badge">${esc(a.kind)}</span>
              </div>
            </article>`
            )
            .join("")}
        </section>

        ${
          active
            ? `<aside class="panel corner-tick sticky-inspector">
                <header class="panel-head">
                  <div>
                    <span class="kicker">CONTROLE DE FLUXO · ${esc(active.trigger)}</span>
                    <h2 class="panel-title" style="font-size:var(--text-lg);">${esc(active.name)}</h2>
                  </div>
                  <button type="button" id="auto-toggle-status" class="btn btn-sm">${active.status === "active" ? "Pausar" : "Ativar"}</button>
                </header>

                <div class="chip-row">
                  <button type="button" id="auto-ctrl-manual" class="chip ${controlMode === "manual" ? "active" : ""}">Manual (UI)</button>
                  <button type="button" id="auto-ctrl-oros" class="chip ${controlMode === "oros" ? "active" : ""}">Via O.R.O.S.</button>
                </div>

                ${
                  controlMode === "manual"
                    ? `<div class="panel-quiet" style="display:flex;flex-direction:column;gap:8px;">
                        <span class="kicker">Última saída verificada</span>
                        <div class="code-box">${esc(active.output)}</div>
                        <div style="display:flex;justify-content:flex-end;">
                          <button type="button" id="auto-exec-now" class="btn btn-sm btn-primary">Executar Agora</button>
                        </div>
                      </div>`
                    : `<form id="auto-oros-form" class="panel-quiet" style="display:flex;flex-direction:column;gap:8px;">
                        <span class="kicker">Instrução natural para o fluxo</span>
                        <input id="auto-oros-cmd" class="field" placeholder="Ex: rode agora e salve resumo no Vault...">
                        <div style="display:flex;justify-content:flex-end;">
                          <button type="submit" class="btn btn-sm btn-primary">Delegar ao O.R.O.S.</button>
                        </div>
                      </form>`
                }
              </aside>`
            : ""
        }
      </div>
    `;

    container.querySelectorAll("[data-auto-filter]").forEach((btn) => {
      btn.addEventListener("click", () => { filter = btn.getAttribute("data-auto-filter"); draw(); });
    });
    container.querySelector("#auto-new-btn")?.addEventListener("click", () => { showNewForm = !showNewForm; draw(); });
    container.querySelector("#auto-new-cancel")?.addEventListener("click", () => { showNewForm = false; draw(); });
    container.querySelector("#auto-new-form")?.addEventListener("submit", (e) => {
      e.preventDefault();
      const name = container.querySelector("#auto-new-name").value.trim();
      const trigger = container.querySelector("#auto-new-trigger").value.trim() || "manual";
      const desc = container.querySelector("#auto-new-desc").value.trim() || "Fluxo automatizado local.";
      if (!name) return;
      const id = "auto-" + Date.now();
      store.state.automations.unshift({
        id,
        name,
        status: "active",
        trigger,
        kind: "Local Flow",
        lastRun: "nunca",
        desc,
        output: "Pronto para primeira execução, Senhor.",
      });
      selectedId = id;
      showNewForm = false;
      store.emitEvent("AUTOMATIONS", "flow.created", { name, trigger }, 3.0);
      store.save();
      draw();
    });

    container.querySelectorAll("[data-auto-id]").forEach((card) => {
      card.addEventListener("click", () => { selectedId = card.getAttribute("data-auto-id"); draw(); });
    });

    container.querySelector("#auto-ctrl-manual")?.addEventListener("click", () => { controlMode = "manual"; draw(); });
    container.querySelector("#auto-ctrl-oros")?.addEventListener("click", () => { controlMode = "oros"; draw(); });

    container.querySelector("#auto-toggle-status")?.addEventListener("click", () => {
      if (!active) return;
      active.status = active.status === "active" ? "paused" : "active";
      store.emitEvent("AUTOMATIONS", "flow.status_changed", { id: active.id, status: active.status }, 1.4);
      store.save();
      draw();
    });

    container.querySelector("#auto-exec-now")?.addEventListener("click", () => {
      if (!active) return;
      const ts = new Date().toTimeString().slice(0, 8);
      active.lastRun = `agora (${ts})`;
      active.output = `[${ts}] Execução concluída com sucesso. Nenhum erro relatado, Senhor.`;
      lifeState.set("executing", { source: "AUTOMATIONS", reason: active.name, durationMs: 1100 });
      store.emitEvent("AUTOMATIONS", "flow.executed", { flow: active.name }, 24.5);
      store.save();
      shell.notifyUser({
        title: `Fluxo executado: ${active.name}`,
        detail: "Saída registrada sem desvios, Senhor.",
        module: "Automations",
        statusLabel: "Concluído",
        level: "success",
      });
      draw();
    });

    container.querySelector("#auto-oros-form")?.addEventListener("submit", (e) => {
      e.preventDefault();
      if (!active) return;
      const val = container.querySelector("#auto-oros-cmd").value.trim();
      if (!val) return;
      const ts = new Date().toTimeString().slice(0, 8);
      active.lastRun = `agora via O.R.O.S.`;
      active.output = `[${ts}] O.R.O.S. interpretou "${val}" e executou o fluxo com segurança.`;
      lifeState.set("thinking", { source: "AUTOMATIONS", reason: val, durationMs: 1200 });
      store.emitEvent("AUTOMATIONS", "flow.orchestrated", { flow: active.name, prompt: val }, 31.2);
      store.save();
      controlMode = "manual";
      shell.notifyUser({
        title: "Delegado ao O.R.O.S.",
        detail: `${active.name} executado via instrução natural.`,
        module: "Automations",
        statusLabel: "Concluído",
        level: "info",
      });
      draw();
    });
  }

  draw();
  return () => {};
}
