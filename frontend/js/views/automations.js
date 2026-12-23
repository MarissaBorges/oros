/* Module 11: Automations & Flows (Card Grid + Push-In Config Drawer + Full-Screen Top-Bar Workspace) */

import { createThemeBridge, renderStatusPill } from "../automations/contract.js";
import { createAutomationRegistry } from "../automations/registry.js";
import {
  animateDrawerEnter,
  animateDrawerExit,
  animateDrillTransition,
  animateInlineReveal,
  animateStagger,
  animateTabSwap,
  captureFlipRects,
  playFlip,
  syncSlidingTabPill,
} from "../motion.js";

export function render(container, { store, lifeState, shell, esc }) {
  const registry = createAutomationRegistry({ store, lifeState, shell });
  const themeBridge = createThemeBridge(store);

  let filter = "all"; // all | active | paused | oros | local
  let mode = "overview"; // overview | workspace
  let selectedId = "spector";
  let activeTab = "";
  let configDrawerId = null;
  let showNewForm = false;
  let drawerTransitioning = false;

  let activeHandle = null;
  let drawerHandle = null;
  let unsubTheme = null;
  let unsubDrawerTheme = null;
  let delegateLog = "";
  let delegateTargetTab = "";

  function unmountWorkspace() {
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

  function unmountDrawer() {
    if (unsubDrawerTheme) {
      unsubDrawerTheme();
      unsubDrawerTheme = null;
    }
    if (drawerHandle && typeof drawerHandle.cleanup === "function") {
      try {
        drawerHandle.cleanup();
      } catch {
        // ignore drawer cleanup error
      }
    }
    drawerHandle = null;
  }

  function unmountAll() {
    unmountWorkspace();
    unmountDrawer();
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

  function getTabsForItem(item) {
    if (!item || item.sourceType !== "oros") {
      return [{ id: "local", label: "Execução & Saída", icon: "play_arrow" }];
    }
    const customTabs =
      typeof item.plugin.getWorkspaceTabs === "function" ? item.plugin.getWorkspaceTabs() : null;
    const baseTabs =
      Array.isArray(customTabs) && customTabs.length
        ? customTabs
        : [{ id: "panel", label: "Painel Integrado", icon: "dashboard" }];
    return [...baseTabs, { id: "oros", label: "Via O.R.O.S.", icon: "smart_toy" }];
  }

  function refreshCardsOnly() {
    const items = buildUnifiedList();
    items.forEach((item) => {
      const card = container.querySelector(`[data-auto-id="${CSS.escape(item.id)}"]`);
      if (card) {
        const badgeSlot = card.querySelector("[data-auto-status-slot]");
        const lastSlot = card.querySelector("[data-auto-last-slot]");
        const sumSlot = card.querySelector("[data-auto-summary-slot]");
        if (badgeSlot) badgeSlot.innerHTML = renderStatusPill({ label: item.label, tone: item.tone });
        if (lastSlot) lastSlot.textContent = `Última: ${item.lastRun}`;
        if (sumSlot && item.summary) sumSlot.textContent = item.summary;
      }
      if (mode === "workspace" && item.id === selectedId) {
        const topStatus = container.querySelector("[data-auto-topbar-status]");
        if (topStatus) topStatus.innerHTML = renderStatusPill({ label: item.label, tone: item.tone });
      }
    });
  }

  function openConfigDrawerFor(id) {
    if (drawerTransitioning) return;
    const flipSel = mode === "workspace" ? ".oros-auto-workspace-main" : ".oros-auto-card";
    const firstRects = captureFlipRects(container, flipSel);

    if (configDrawerId === id || id === null) {
      if (!configDrawerId) return;
      const existingDrawer = container.querySelector(".oros-auto-config-drawer");
      drawerTransitioning = true;
      animateDrawerExit(existingDrawer, store, () => {
        drawerTransitioning = false;
        configDrawerId = null;
        draw();
        playFlip(container, flipSel, firstRects, store);
      });
      return;
    }

    const wasOpen = Boolean(configDrawerId);
    configDrawerId = id;
    draw();
    if (!wasOpen) {
      playFlip(container, flipSel, firstRects, store);
      animateDrawerEnter(container.querySelector(".oros-auto-config-drawer"), store);
    } else {
      animateInlineReveal(container.querySelector("#auto-drawer-host"), store, { y: 6, duration: 200 });
    }
  }

  function mountConfigDrawer(drawerItem) {
    unmountDrawer();
    const host = container.querySelector("#auto-drawer-host");
    if (!host || !drawerItem) return;

    if (drawerItem.sourceType === "oros" && typeof drawerItem.plugin.renderConfigPanel === "function") {
      const handle = drawerItem.plugin.renderConfigPanel(host, {
        store,
        lifeState,
        shell,
        esc,
        theme: themeBridge,
        onStatusUpdated: refreshCardsOnly,
        closeDrawer: () => openConfigDrawerFor(null),
      });
      drawerHandle = handle || null;
      if (drawerHandle && typeof drawerHandle.onThemeChange === "function") {
        unsubDrawerTheme = themeBridge.subscribe((tokens) => drawerHandle.onThemeChange(tokens));
      }
      return;
    }

    if (drawerItem.sourceType === "oros") {
      if (typeof drawerItem.plugin?.renderConfigPanel === "function") {
        drawerHandle = drawerItem.plugin.renderConfigPanel(host, {
          onStatusUpdated: () => refreshAll(),
          openWorkspace: () => {
            selectedId = drawerItem.id;
            mode = "workspace";
            configDrawerId = null;
            renderWorkspace();
          },
        }) || null;
        return;
      }
      host.innerHTML = `
        <div class="oros-auto-drawer-body">
          <div class="oros-auto-alert">
            Este módulo não requer parâmetros extras aqui. Abra o painel em tela cheia para operar e monitorar.
          </div>
          <button type="button" id="auto-drawer-open-ws" class="btn btn-sm btn-primary">
            Abrir Painel Completo
          </button>
        </div>`;
      host.querySelector("#auto-drawer-open-ws")?.addEventListener("click", () => {
        const cardEl = container.querySelector(`[data-auto-id="${CSS.escape(drawerItem.id)}"]`);
        const originRect = cardEl?.getBoundingClientRect() || null;
        animateDrillTransition(container, {
          direction: "in",
          originRect,
          store,
          swapFn: () => {
            selectedId = drawerItem.id;
            mode = "workspace";
            configDrawerId = null;
            activeTab = getTabsForItem(drawerItem)[0].id;
            draw();
          },
        });
      });
      return;
    }

    const local = drawerItem.localRef;
    host.innerHTML = `
      <form id="auto-local-cfg-form" class="oros-auto-drawer-body">
        <div>
          <label class="oros-auto-kpi-label" for="auto-lcfg-name">Nome do Fluxo</label>
          <input id="auto-lcfg-name" class="field" value="${esc(local.name)}" required>
        </div>
        <div>
          <label class="oros-auto-kpi-label" for="auto-lcfg-trigger">Gatilho</label>
          <input id="auto-lcfg-trigger" class="field" value="${esc(local.trigger)}" required>
        </div>
        <div>
          <label class="oros-auto-kpi-label" for="auto-lcfg-desc">Descrição</label>
          <textarea id="auto-lcfg-desc" class="oros-auto-textarea">${esc(local.desc || "")}</textarea>
        </div>
        <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;">
          <button type="button" id="auto-lcfg-toggle" class="btn btn-sm">
            ${local.status === "active" ? "Pausar Fluxo" : "Ativar Fluxo"}
          </button>
          <button type="submit" class="btn btn-sm btn-primary">Salvar</button>
        </div>
      </form>`;

    host.querySelector("#auto-lcfg-toggle")?.addEventListener("click", () => {
      local.status = local.status === "active" ? "paused" : "active";
      store.emitEvent("AUTOMATIONS", "flow.status_changed", { id: local.id, status: local.status }, 1.4);
      store.save();
      draw();
    });
    host.querySelector("#auto-local-cfg-form")?.addEventListener("submit", (e) => {
      e.preventDefault();
      local.name = host.querySelector("#auto-lcfg-name").value.trim() || local.name;
      local.trigger = host.querySelector("#auto-lcfg-trigger").value.trim() || local.trigger;
      local.desc = host.querySelector("#auto-lcfg-desc").value.trim();
      store.save();
      shell?.notifyUser?.({
        title: "Fluxo atualizado",
        detail: `Configurações de "${local.name}" salvas.`,
        module: "Automations",
        statusLabel: "Salvo",
        level: "success",
      });
      draw();
    });
  }

  function mountSelectedWorkspace(active) {
    unmountWorkspace();
    const host = container.querySelector("#auto-workspace-host");
    if (!host || !active) return;

    const tabs = getTabsForItem(active);
    if (!tabs.some((t) => t.id === activeTab)) {
      activeTab = tabs[0].id;
    }

    if (active.sourceType === "oros" && activeTab !== "oros") {
      const handle = active.plugin.renderPanel(host, {
        store,
        lifeState,
        shell,
        esc,
        theme: themeBridge,
        activeTab,
        onStatusUpdated: refreshCardsOnly,
        openConfigDrawer: () => openConfigDrawerFor(active.id),
      });
      activeHandle = handle || null;
      if (activeHandle && typeof activeHandle.onThemeChange === "function") {
        unsubTheme = themeBridge.subscribe((tokens) => activeHandle.onThemeChange(tokens));
      }
      return;
    }

    if (active.sourceType === "oros" && activeTab === "oros") {
      const tabLabels = Object.fromEntries(tabs.map((t) => [t.id, t.label]));
      const quickPrompts = active.id === "spector"
        ? ["Status e cotas", "Ver oportunidades", "Aprovações WhatsApp pendentes", "Listar eventos"]
        : [];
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
            <input id="auto-oros-delegate-input" class="field" placeholder="Ex: busque 3 clínicas odontológicas em Catalão GO, status das cotas ou agendar clínicas às 08:30...">
            ${quickPrompts.length ? `<div style="display:flex;gap:6px;flex-wrap:wrap;margin-top:6px;">${quickPrompts.map((p) => `<button type="button" class="btn btn-sm btn-ghost" data-auto-delegate-chip="${esc(p)}">${esc(p)}</button>`).join("")}</div>` : ""}
            <div style="display:flex;justify-content:flex-end;gap:8px;margin-top:8px;">
              <button type="submit" class="btn btn-sm btn-primary">Delegar ao O.R.O.S.</button>
            </div>
          </form>
          ${delegateLog ? `<div class="code-box">${esc(delegateLog)}</div>` : ""}
          ${delegateTargetTab && tabLabels[delegateTargetTab] ? `<div style="margin-top:8px;"><button type="button" id="auto-delegate-jump-tab" class="btn btn-sm btn-primary">Abrir ${esc(tabLabels[delegateTargetTab])}</button></div>` : ""}
        </div>`;
      host.querySelectorAll("[data-auto-delegate-chip]").forEach((btn) => {
        btn.addEventListener("click", () => {
          const inp = host.querySelector("#auto-oros-delegate-input");
          if (inp) inp.value = btn.getAttribute("data-auto-delegate-chip") || "";
          host.querySelector("#auto-oros-delegate-form")?.requestSubmit();
        });
      });
      host.querySelector("#auto-delegate-jump-tab")?.addEventListener("click", () => {
        activeTab = delegateTargetTab;
        draw();
      });
      host.querySelector("#auto-oros-delegate-form")?.addEventListener("submit", async (e) => {
        e.preventDefault();
        const val = host.querySelector("#auto-oros-delegate-input")?.value.trim();
        if (!val) return;
        lifeState.set("thinking", { source: "AUTOMATIONS", reason: val, durationMs: 1200 });
        try {
          let resultMsg = "";
          delegateTargetTab = "";
          if (typeof active.plugin.onDelegate === "function") {
            const res = await active.plugin.onDelegate(val, { store, lifeState, shell });
            resultMsg = res?.message || "Comando processado.";
            delegateTargetTab = res?.targetTab || "";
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

  function renderDrawerHtml(drawerItem) {
    if (!drawerItem) return "";
    return `
      <aside class="oros-auto-config-drawer" aria-label="Configurações de ${esc(drawerItem.name)}">
        <div class="oros-auto-drawer-head">
          <div style="min-width:0;">
            <span class="kicker">CONFIGURAÇÕES</span>
            <h3 class="oros-auto-drawer-title">${esc(drawerItem.name)}</h3>
          </div>
          <button type="button" id="auto-drawer-close" class="btn btn-sm btn-ghost" title="Fechar configurações" aria-label="Fechar configurações">
            <span class="material-symbols-outlined" aria-hidden="true">close</span>
          </button>
        </div>
        <div id="auto-drawer-host" class="oros-auto-drawer-scroll"></div>
      </aside>
    `;
  }

  function draw() {
    unmountAll();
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
    const drawerItem = configDrawerId ? allItems.find((i) => i.id === configDrawerId) || null : null;

    if (mode === "workspace" && active) {
      const tabs = getTabsForItem(active);
      if (!tabs.some((t) => t.id === activeTab)) {
        activeTab = tabs[0].id;
      }

      container.innerHTML = `
        <div class="oros-auto-fullscreen">
          <header class="oros-auto-topbar">
            <div class="oros-auto-topbar-left">
              <button type="button" id="auto-back-overview" class="btn btn-sm oros-auto-back-btn">
                <span class="material-symbols-outlined" aria-hidden="true">arrow_back</span>
                <span>Automações</span>
              </button>
              <div class="oros-auto-topbar-identity">
                <span class="material-symbols-outlined" style="font-size:20px;color:var(--accent);" aria-hidden="true">${esc(active.icon)}</span>
                <strong style="font-size:var(--text-md);">${esc(active.name)}</strong>
                <span data-auto-topbar-status>${renderStatusPill({ label: active.label, tone: active.tone })}</span>
              </div>
            </div>

            <nav class="oros-auto-topbar-tabs" aria-label="Abas de ${esc(active.name)}">
              ${tabs
                .map(
                  (tab) => `
                <button type="button" data-auto-ws-tab="${esc(tab.id)}" class="oros-auto-tab-btn ${activeTab === tab.id ? "is-active" : ""}">
                  <span class="material-symbols-outlined" aria-hidden="true">${esc(tab.icon || "tab")}</span>
                  <span>${esc(tab.label)}</span>
                </button>`
                )
                .join("")}
            </nav>

            <div class="oros-auto-topbar-right">
              <button type="button" id="auto-workspace-cfg-btn" class="btn btn-sm ${drawerItem?.id === active.id ? "btn-primary" : ""}" title="Configurações de ${esc(active.name)}">
                <span class="material-symbols-outlined" aria-hidden="true">settings</span>
                <span>Configurações</span>
              </button>
            </div>
          </header>

          <div class="oros-auto-stage ${drawerItem ? "has-drawer" : ""}">
            <section class="panel corner-tick oros-auto-workspace-main">
              <div id="auto-workspace-host"></div>
            </section>
            ${renderDrawerHtml(drawerItem)}
          </div>
        </div>
      `;

      container.querySelector("#auto-back-overview")?.addEventListener("click", () => {
        animateDrillTransition(container, {
          direction: "out",
          store,
          swapFn: () => {
            mode = "overview";
            configDrawerId = null;
            draw();
          },
        });
      });

      container.querySelectorAll("[data-auto-ws-tab]").forEach((btn) => {
        btn.addEventListener("click", () => {
          const nextTab = btn.getAttribute("data-auto-ws-tab");
          if (!nextTab || nextTab === activeTab) return;
          const prevIdx = tabs.findIndex((t) => t.id === activeTab);
          const nextIdx = tabs.findIndex((t) => t.id === nextTab);
          activeTab = nextTab;

          const topbarNav = container.querySelector(".oros-auto-topbar-tabs");
          container.querySelectorAll("[data-auto-ws-tab]").forEach((b) => {
            b.classList.toggle("is-active", b.getAttribute("data-auto-ws-tab") === activeTab);
          });
          syncSlidingTabPill(topbarNav, ".oros-auto-tab-btn.is-active", store);

          const host = container.querySelector("#auto-workspace-host");
          animateTabSwap(host, {
            direction: nextIdx >= prevIdx ? 1 : -1,
            store,
            swapFn: () => mountSelectedWorkspace(active),
          });
        });
      });

      container.querySelector("#auto-workspace-cfg-btn")?.addEventListener("click", () => {
        openConfigDrawerFor(active.id);
      });

      container.querySelector("#auto-drawer-close")?.addEventListener("click", () => {
        openConfigDrawerFor(null);
      });

      mountSelectedWorkspace(active);
      requestAnimationFrame(() => {
        syncSlidingTabPill(container.querySelector(".oros-auto-topbar-tabs"), ".oros-auto-tab-btn.is-active", store);
      });
      if (drawerItem) mountConfigDrawer(drawerItem);
      return;
    }

    // Overview Mode: Card Grid + Push-In Right Config Drawer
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

      <div class="oros-auto-stage ${drawerItem ? "has-drawer" : ""}">
        <div class="oros-auto-cards-grid" aria-label="Painel de automações">
          ${filtered
            .map(
              (item) => `
            <div role="button" tabindex="0" data-auto-id="${esc(item.id)}" class="oros-auto-card ${drawerItem?.id === item.id ? "is-configuring" : ""}">
              <div class="oros-auto-card-top">
                <span data-auto-status-slot>${renderStatusPill({ label: item.label, tone: item.tone })}</span>
                <div style="display:flex;align-items:center;gap:6px;">
                  <span class="mono" style="font-size:10px;color:var(--text-muted);">${esc(item.trigger)}</span>
                  <button type="button" class="oros-auto-card-cfg-btn ${drawerItem?.id === item.id ? "is-active" : ""}" data-auto-cfg="${esc(item.id)}" title="Configurar ${esc(item.name)}" aria-label="Configurar ${esc(item.name)}">
                    <span class="material-symbols-outlined" aria-hidden="true">settings</span>
                  </button>
                </div>
              </div>
              <h2 class="oros-auto-card-title">
                <span class="material-symbols-outlined" style="font-size:20px;color:var(--accent);" aria-hidden="true">${esc(item.icon)}</span>
                <span>${esc(item.name)}</span>
              </h2>
              <p class="oros-auto-card-desc">${esc(item.desc)}</p>
              ${item.summary ? `<span data-auto-summary-slot class="mono" style="font-size:11px;color:var(--text-soft);">${esc(item.summary)}</span>` : ""}
              <div class="oros-auto-card-meta">
                <span data-auto-last-slot>Última: ${esc(item.lastRun)}</span>
                <span class="badge">${esc(item.kind)}</span>
              </div>
            </div>`
            )
            .join("")}
        </div>
        ${renderDrawerHtml(drawerItem)}
      </div>
    `;

    container.querySelectorAll("[data-auto-filter]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const firstRects = captureFlipRects(container, ".oros-auto-card");
        filter = btn.getAttribute("data-auto-filter");
        draw();
        playFlip(container, ".oros-auto-card", firstRects, store);
        animateStagger(container, ".oros-auto-card", store, { stepMs: 20, maxItems: 8, duration: 220, y: 8 });
      });
    });

    container.querySelector("#auto-new-btn")?.addEventListener("click", () => {
      showNewForm = !showNewForm;
      draw();
      if (showNewForm) {
        animateInlineReveal(container.querySelector("#auto-new-form"), store, { y: -8, duration: 220 });
      }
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

    container.querySelectorAll("[data-auto-cfg]").forEach((btn) => {
      btn.addEventListener("click", (e) => {
        e.stopPropagation();
        const id = btn.getAttribute("data-auto-cfg");
        openConfigDrawerFor(id);
      });
    });

    container.querySelectorAll("[data-auto-id]").forEach((card) => {
      const openCard = () => {
        const id = card.getAttribute("data-auto-id");
        const item = allItems.find((i) => i.id === id);
        const originRect = card.getBoundingClientRect();
        animateDrillTransition(container, {
          direction: "in",
          originRect,
          store,
          swapFn: () => {
            selectedId = id;
            mode = "workspace";
            configDrawerId = null;
            activeTab = getTabsForItem(item)[0].id;
            draw();
          },
        });
      };
      card.addEventListener("click", openCard);
      card.addEventListener("keydown", (e) => {
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          openCard();
        }
      });
    });

    container.querySelector("#auto-drawer-close")?.addEventListener("click", () => {
      openConfigDrawerFor(null);
    });

    if (drawerItem) {
      mountConfigDrawer(drawerItem);
    }
  }

  draw();
  return () => {
    unmountAll();
    themeBridge.destroy();
  };
}
