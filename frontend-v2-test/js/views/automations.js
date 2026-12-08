/* Module 11: Automations & Flows (Theme-Integrated Plugin Hub + Spector + O.R.O.S. Modules + Local Flows) */

import { createThemeBridge, renderStatusPill } from "../automations/contract.js";
import { createAutomationRegistry } from "../automations/registry.js";

export function render(container, { store, lifeState, shell, esc }) {
  const registry = createAutomationRegistry({ store, lifeState, shell });
  const themeBridge = createThemeBridge(store);

  let filter = "all"; // all | active | paused | oros | local
  let selectedId = "spector";
  let viewTab = "panel"; // panel | oros
  let showNewForm = false;
  let activeHandle = null;
  let unsubTheme = null;
  let delegateLog = "";

  function unmountActivePlugin() {
    if (unsubTheme) {
      unsubTheme();
      unsubTheme = null;
    }
    if (activeHandle && typeof activeHandle.cleanup === "function") {
      try {
        activeHandle.cleanup();
      } catch {
        // ignore plugin cleanup error
      }
    }
    activeHandle = null;
  }

  function buildUnifiedList() {
    const pluginItems = registry.listPlugins().map((plugin) => {
      const st = plugin.getStatus();
      return {
        id: plugin.id,
        name: plugin.name,
        category: plugin.category,
        icon: plugin.icon,
        desc: plugin.description,
        status: st.status || "active",
        label: st.label || "ATIVO",
        tone: st.tone || "active",
        trigger: st.trigger || plugin.category,
        lastRun: st.lastRun || "nunca",
        kind: st.kind || "O.R.O.S.",
        summary: st.summary || "",
        sourceType: "oros",
        plugin,
      };
    });

    const localItems = (store.state.automations || []).map((a) => ({
      id: a.id,
      name: a.name,
      category: a.kind || "Local Flow",
      icon: "account_tree",
      desc: a.desc,
      status: a.status,
      label: a.status === "active" ? "ATIVA" : "PAUSADA",
      tone: a.status === "active" ? "active" : "warning",
      trigger: a.trigger,
      lastRun: a.lastRun,
      kind: a.kind || "Local Flow",
      summary: "",
      sourceType: "local",
      localRef: a,
    }));

    return [...pluginItems, ...localItems];
  }

  function refreshCardsOnly() {
    const items = buildUnifiedList();
    items.forEach((item) => {
      const card = container.querySelector(`[data-auto-id="${CSS.escape(item.id)}"]`);
      if (!card) return;
      const badgeSlot = card.querySelector("[data-auto-status-slot]");
      const lastSlot = card.querySelector("[data-auto-last-slot]");
      if (badgeSlot) badgeSlot.innerHTML = renderStatusPill({ label: item.label, tone: item.tone });
      if (lastSlot) lastSlot.textContent = `Última: ${item.lastRun}`;
    });
  }

  function mountSelectedWorkspace(active) {
    unmountActivePlugin();
    const host = container.querySelector("#auto-workspace-host");
    if (!host || !active) return;

    if (active.sourceType === "oros" && viewTab === "panel") {
      const handle = active.plugin.renderPanel(host, {
        store,
        lifeState,
        shell,
        esc,
        theme: themeBridge,
        onStatusUpdated: refreshCardsOnly,
      });
      activeHandle = handle || null;
      if (activeHandle && typeof activeHandle.onThemeChange === "function") {
        unsubTheme = themeBridge.subscribe((tokens) => activeHandle.onThemeChange(tokens));
      }
      return;
    }

    if (active.sourceType === "oros" && viewTab === "oros") {
      host.innerHTML = `
        <div class="oros-auto-workspace">
          <header class="oros-auto-header">
            <div>
              <span class="kicker">DELEGAÇÃO NATURAL · ${esc(active.category)}</span>
              <h2 class="panel-title" style="margin:4px 0 0;">Controlar ${esc(active.name)} via O.R.O.S.</h2>
            </div>
          </header>
          <form id="auto-oros-delegate-form" class="oros-auto-section">
            <span class="kicker">Instrução natural para ${esc(active.name)}</span>
            <input id="auto-oros-delegate-input" class="field" placeholder="Ex: gere o QR code do WhatsApp ou busque clínicas em Campinas...">
            <div style="display:flex;justify-content:flex-end;gap:8px;">
              <button type="submit" class="btn btn-sm btn-primary">Delegar ao O.R.O.S.</button>
            </div>
          </form>
          ${delegateLog ? `<div class="code-box">${esc(delegateLog)}</div>` : ""}
        </div>`;
      host.querySelector("#auto-oros-delegate-form")?.addEventListener("submit", async (e) => {
        e.preventDefault();
        const val = host.querySelector("#auto-oros-delegate-input")?.value.trim();
        if (!val) return;
        lifeState.set("thinking", { source: "AUTOMATIONS", reason: val, durationMs: 1200 });
        try {
          let resultMsg = "";
          if (typeof active.plugin.onDelegate === "function") {
            const res = await active.plugin.onDelegate(val, { store, lifeState, shell });
            resultMsg = res?.message || "Comando processado.";
          } else {
            const res = await fetch("/api/chat", {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({ message: `[Automação ${active.name}] ${val}` }),
            });
            const data = await res.json().catch(() => ({}));
            resultMsg = data.answer || data.error || "Delegado ao O.R.O.S.";
          }
          delegateLog = `[${new Date().toTimeString().slice(0, 8)}] ${resultMsg}`;
          store.emitEvent("AUTOMATIONS", "plugin.delegated", { plugin: active.id, prompt: val }, 20.0);
          refreshCardsOnly();
        } catch (err) {
          delegateLog = `[Erro] ${err.message}`;
        }
        mountSelectedWorkspace(active);
      });
      return;
    }

    // Fluxo local legado editável pelo operador
    const local = active.localRef;
    host.innerHTML = `
      <div class="oros-auto-workspace">
        <header class="oros-auto-header">
          <div>
            <span class="kicker">FLUXO LOCAL · ${esc(local.trigger)}</span>
            <div style="display:flex;align-items:center;gap:8px;margin-top:4px;">
              <h2 class="panel-title" style="margin:0;">${esc(local.name)}</h2>
              ${renderStatusPill({ label: local.status === "active" ? "ATIVA" : "PAUSADA", tone: local.status === "active" ? "active" : "warning" })}
            </div>
          </div>
          <div class="oros-auto-header-actions">
            <button type="button" id="auto-toggle-status" class="btn btn-sm">${local.status === "active" ? "Pausar" : "Ativar"}</button>
            <button type="button" id="auto-exec-now" class="btn btn-sm btn-primary">Executar Agora</button>
          </div>
        </header>
        <section class="oros-auto-section">
          <span class="kicker">Última saída verificada</span>
          <div class="code-box">${esc(local.output)}</div>
        </section>
      </div>`;

    host.querySelector("#auto-toggle-status")?.addEventListener("click", () => {
      local.status = local.status === "active" ? "paused" : "active";
      store.emitEvent("AUTOMATIONS", "flow.status_changed", { id: local.id, status: local.status }, 1.4);
      store.save();
      draw();
    });
    host.querySelector("#auto-exec-now")?.addEventListener("click", () => {
      const ts = new Date().toTimeString().slice(0, 8);
      local.lastRun = `agora (${ts})`;
      local.output = `[${ts}] Fluxo local "${local.name}" executado sem desvios, Senhor.`;
      lifeState.set("executing", { source: "AUTOMATIONS", reason: local.name, durationMs: 1100 });
      store.emitEvent("AUTOMATIONS", "flow.executed", { flow: local.name }, 24.5);
      store.save();
      shell.notifyUser({
        title: `Fluxo executado: ${local.name}`,
        detail: "Saída registrada sem desvios, Senhor.",
        module: "Automations",
        statusLabel: "Concluído",
        level: "success",
      });
      draw();
    });
  }

  function draw() {
    unmountActivePlugin();
    const allItems = buildUnifiedList();
    const filtered = allItems.filter((item) => {
      if (filter === "all") return true;
      if (filter === "active") return item.status === "active";
      if (filter === "paused") return item.status === "paused";
      if (filter === "oros") return item.sourceType === "oros";
      if (filter === "local") return item.sourceType === "local";
      return true;
    });
    const active = allItems.find((i) => i.id === selectedId) || filtered[0] || allItems[0];
    if (active) selectedId = active.id;

    container.innerHTML = `
      <div class="module-toolbar">
        <div class="chip-row">
          <button type="button" class="chip ${filter === "all" ? "active" : ""}" data-auto-filter="all">Todas (${allItems.length})</button>
          <button type="button" class="chip ${filter === "oros" ? "active" : ""}" data-auto-filter="oros">Módulos O.R.O.S. (${allItems.filter((i) => i.sourceType === "oros").length})</button>
          <button type="button" class="chip ${filter === "local" ? "active" : ""}" data-auto-filter="local">Fluxos Locais (${allItems.filter((i) => i.sourceType === "local").length})</button>
          <button type="button" class="chip ${filter === "active" ? "active" : ""}" data-auto-filter="active">Ativas (${allItems.filter((i) => i.status === "active").length})</button>
          <button type="button" class="chip ${filter === "paused" ? "active" : ""}" data-auto-filter="paused">Pausadas (${allItems.filter((i) => i.status === "paused").length})</button>
        </div>
        <div class="chip-row">
          ${
            active?.sourceType === "oros"
              ? `<button type="button" id="auto-tab-panel" class="chip ${viewTab === "panel" ? "active" : ""}">Painel Integrado</button>
                 <button type="button" id="auto-tab-oros" class="chip ${viewTab === "oros" ? "active" : ""}">Via O.R.O.S.</button>`
              : ""
          }
          <button type="button" id="auto-new-btn" class="btn btn-primary btn-sm">+ Novo Fluxo</button>
        </div>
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

      <div class="oros-auto-hub">
        <aside class="oros-auto-sidebar-list" aria-label="Lista de automações">
          ${filtered
            .map(
              (item) => `
            <button type="button" data-auto-id="${esc(item.id)}" class="oros-auto-card ${active?.id === item.id ? "selected" : ""}">
              <div class="oros-auto-card-top">
                <span data-auto-status-slot>${renderStatusPill({ label: item.label, tone: item.tone })}</span>
                <span class="mono" style="font-size:10px;color:var(--text-muted);">${esc(item.trigger)}</span>
              </div>
              <h2 class="oros-auto-card-title">
                <span class="material-symbols-outlined" style="font-size:18px;color:var(--accent);" aria-hidden="true">${esc(item.icon)}</span>
                <span>${esc(item.name)}</span>
              </h2>
              <p class="oros-auto-card-desc">${esc(item.desc)}</p>
              <div class="oros-auto-card-meta">
                <span data-auto-last-slot>Última: ${esc(item.lastRun)}</span>
                <span class="badge">${esc(item.kind)}</span>
              </div>
            </button>`
            )
            .join("")}
        </aside>

        <section class="panel corner-tick" style="min-width:0;">
          <div id="auto-workspace-host"></div>
        </section>
      </div>
    `;

    container.querySelectorAll("[data-auto-filter]").forEach((btn) => {
      btn.addEventListener("click", () => {
        filter = btn.getAttribute("data-auto-filter");
        draw();
      });
    });

    container.querySelector("#auto-tab-panel")?.addEventListener("click", () => {
      viewTab = "panel";
      draw();
    });
    container.querySelector("#auto-tab-oros")?.addEventListener("click", () => {
      viewTab = "oros";
      draw();
    });

    container.querySelector("#auto-new-btn")?.addEventListener("click", () => {
      showNewForm = !showNewForm;
      draw();
    });
    container.querySelector("#auto-new-cancel")?.addEventListener("click", () => {
      showNewForm = false;
      draw();
    });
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
      card.addEventListener("click", () => {
        selectedId = card.getAttribute("data-auto-id");
        viewTab = "panel";
        draw();
      });
    });

    mountSelectedWorkspace(active);
  }

  draw();
  return () => {
    unmountActivePlugin();
    themeBridge.destroy();
  };
}
