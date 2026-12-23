/* Module 14: O.R.O.S. Unified Control Studio (9 Abas Internas, 12 Temas Curados OKLCH, 9 Fontes, 8 Arquiteturas, 32 Fundos, 19 Boots & Dashboard) */

import { apiGet, apiPatch, apiPost } from "../api-client.js";
import { mountGoogleConfig, mountIntegrationSettings } from "../google-config.js";
import { WELCOME_SEEN_KEY } from "../store.js";
import { BACKGROUND_MODES } from "../backgrounds.js";
import { BOOT_STYLES, WELCOME_STYLES } from "../boot-welcome.js";
import { BRAND_KINETIC_STYLES, createOrosBrandMarkup, runOrosBrand } from "../brand-kinetic.js";
import { mountOrosLoader, mountOrosHorizontalLoader } from "../event-motion-reference.js";
import { mountEventIntro } from "../event-intro.js";
import { IMMERSION_FX_MODES } from "../immersion-fx.js";
import {
  VIEW_ENTRANCE_STYLES,
  CARD_HOVER_MODES,
  THEME_TRANSITION_MODES,
  CURSOR_FX_MODES,
  AMBIENT_FX_MODES,
  KINETIC_PRESETS,
  OPTICS_PRESETS,
  BLUR_TARGET_MODES,
  GLOW_STYLE_MODES,
  animateInlineReveal,
  animateStagger,
  animateViewEntrance,
} from "../motion.js";
import { playTestSound, playSoundCue } from "../sound.js";
import {
  THEMES,
  UI_DESIGNS,
  FONT_PAIRINGS,
  NOTIF_STYLES,
  getThemePackPatch,
  getThemeDashboardPatch,
  wireframeForUiStyle,
  previewForBg,
  themePreviewFxClass,
} from "../studio-catalog.js";

export { THEMES, UI_DESIGNS, NOTIF_STYLES, FONT_PAIRINGS };

const DASH_LAYOUTS = [
  { id: "cockpit", name: "Cockpit Clássico", tag: "7 + 5", desc: "Boas-Vindas ampliado à esquerda com Resumo ao lado." },
  { id: "balanced", name: "Grade Simétrica", tag: "6 + 6", desc: "Boas-Vindas e Resumo dividindo a linha principal igualmente." },
  { id: "core-hero", name: "Hero 100%", tag: "FULL", desc: "Card de Boas-Vindas em largura total e widgets 2 por linha." },
  { id: "compact", name: "Densidade Alta", tag: "ÁGIL", desc: "Espaçamento reduzido para visualizar tudo sem rolagem." },
  { id: "cols-1", name: "1 Coluna", tag: "1 COL", desc: "Todos os blocos empilhados em largura total." },
  { id: "cols-2", name: "2 Colunas", tag: "2 COLS", desc: "Capa no topo + blocos simétricos 2 por linha." },
  { id: "cols-3", name: "3 Colunas", tag: "3 COLS", desc: "Capa no topo + grade compacta de 3 blocos por linha." },
];

const DASH_WELCOME_VARIANTS = [
  { id: "jarvis-cockpit", name: "Cockpit Orbital", tag: "PADRÃO", desc: "Núcleo à esquerda + telemetria, relógio e ações." },
  { id: "terminal-shell", name: "Terminal zsh", tag: "ZSH", desc: "Janela com botões tricolores, prompt e cursor de bloco." },
  { id: "hero-banner", name: "Holográfico Aura", tag: "JARVIS", desc: "Brilho dual-tone primária/secundária e borda destacada." },
  { id: "aurora-cover", name: "Aurora Viva", tag: "AURORA", desc: "Capa luminosa com gradiente atmosférico dual-tone." },
  { id: "compact-strip", name: "Compacto Rápido", tag: "ENXUTO", desc: "Núcleo reduzido e presença enxuta para ganho vertical." },
  { id: "minimal-editorial", name: "Editorial Aberto", tag: "SUÍÇO", desc: "Sem fundo de cartão, apenas filete superior e tipografia." },
  { id: "image-cover", name: "Imagem de Capa", tag: "FOTO", desc: "Imagem personalizada com gradiente de legibilidade." },
];

const DASH_BLOCK_STYLES = [
  { id: "default", name: "Padrão", tag: "TEMA" },
  { id: "terminal", name: "Terminal (~/)", tag: "ZSH" },
  { id: "solid", name: "Sólido", tag: "PLANO" },
  { id: "glass", name: "Vidro", tag: "FROSTED" },
  { id: "neon", name: "Neon", tag: "GLOW" },
  { id: "outline", name: "Contorno", tag: "ABERTO" },
  { id: "minimal", name: "Minimal", tag: "FOSCO" },
];

const WIDGET_LABELS = {
  welcome: "Card de Boas-Vindas & Núcleo",
  overview: "Resumo Operacional (KPIs)",
  telemetry_rings: "Telemetria Circular (Anéis CPU/RAM/GPU)",
  weekly_goal: "Objetivos & Tarefas (gráfico de progresso)",
  quick_actions: "Ações Rápidas (6 Atalhos)",
  knowledge_vault: "Conhecimento · Vault",
  projects: "Observatório /dev",
  health: "Saúde do Sistema (GPU/RAM)",
  pulse: "Activity · Auditoria e Eventos",
  suggestion: "Sugestão do O.R.O.S.",
  quick_terminal: "Terminal Rápido (Console)",
  recent_chats: "Conversas Recentes",
};

const STUDIO_SECTIONS = [
  { id: "contas", label: "Contas", title: "Contas e integrações externas", icon: "account_circle" },
  { id: "arquitetura", label: "Desenho & Escala", title: "Desenhos, fontes e escala", icon: "architecture" },
  { id: "avancado", label: "Avançado", title: "Ajustes avançados de aparência", icon: "tune" },
  { id: "temas", label: "Temas & Cores", title: "Temas, pacotes e cores", icon: "palette" },
  { id: "fundos", label: "Fundos", title: "Fundos e atmosfera", icon: "blur_on" },
  { id: "boot", label: "Boot & Boas-vindas", title: "Boot, boas-vindas e núcleo", icon: "rocket_launch" },
  { id: "animacoes", label: "Animações", title: "Acervo de animações", icon: "auto_awesome" },
  { id: "notificacoes", label: "Notificações", title: "Notificações", icon: "notifications_active" },
  { id: "dashboard", label: "Dashboard", title: "Dashboard e cards", icon: "dashboard_customize" },
  { id: "acessibilidade", label: "Acessibilidade", title: "Acessibilidade e som", icon: "accessibility_new" },
  { id: "sistema", label: "Voz & IA", title: "Voz, IA e sistema", icon: "tune" },
  { id: "spector", label: "SPECTOR", title: "Inteligência comercial e Google Places Zero-Cost", icon: "travel_explore" },
  { id: "inteligencia", label: "Inteligência", title: "Provedores, modelos, roteamento e uso", icon: "psychology" },
];

const PRIMARY_SWATCHES = ["", "#00f0ff", "#2effb2", "#f59e0b", "#a855f7", "#ff2e63", "#ff2222", "#ff5533", "#2db2ff", "#4eff88", "#e2e8f0", "#b82810"];
const SECONDARY_SWATCHES = ["", "#0077ff", "#4cc9ff", "#bb9af7", "#08d9d6", "#fb923c", "#2dd4bf", "#a6ff4d", "#2563eb", "#b07d3b"];

export function render(container, { store, lifeState, shell, esc }) {
  let activeSection = shell?.pendingConfigTab || "arquitetura";
  if (shell) shell.pendingConfigTab = null;

  let themeCat = "Todos";
  let bgCat = "Todos";
  let bootCat = "Todos";
  let showKey = false;
  let showImportBox = false;
  let activeBrandCtrl = null;
  let voiceStatus = null;
  let currentTtsVoice = "";
  let configDisposed = false;
  let intelligenceEventsBound = false;
  let spectorCfgState = null;
  let spectorGpState = null;
  let spectorSkuFilter = "all"; // all | alert | blocked
  let routingState = null;
  let routingSaving = false;
  let eventPreviews = [];
  let eventSequencePreview = null;
  let eventMonitors = null;
  let eventPreviewVisibility = null;
  let eventPreviewThemeObserver = null;

  function draw() {
    eventPreviews.forEach((preview) => preview.destroy());
    eventPreviews = [];
    eventSequencePreview?.destroy();
    eventSequencePreview = null;
    eventPreviewVisibility?.disconnect();
    eventPreviewVisibility = null;
    eventPreviewThemeObserver?.disconnect();
    eventPreviewThemeObserver = null;
    activeBrandCtrl?.cancel?.();
    activeBrandCtrl = null;
    const p = store.state.prefs;
    const dc = store.state.dashboardConfig;
    const dw = store.state.dashboardWidgets;

    container.innerHTML = `
      <div class="module-toolbar" style="border-bottom:1px solid var(--border);padding-bottom:10px;">
        <div class="chip-row">
          <span class="badge badge-accent">O.R.O.S. UNIFIED STUDIO</span>
          <span class="badge badge-secondary">${THEMES.length} TEMAS · ${BACKGROUND_MODES.length} FUNDOS · ${BOOT_STYLES.length} BOOTS</span>
          <span class="badge">ESCALA ${p.uiScale}%</span>
        </div>
        <div class="chip-row">
          <button type="button" id="cfg-surprise-btn" class="btn btn-sm btn-secondary">
            <span class="material-symbols-outlined" aria-hidden="true">auto_awesome</span>
            <span>Surpreenda-me</span>
          </button>
          <button type="button" id="cfg-export-json" class="btn btn-sm">Exportar JSON</button>
          <button type="button" id="cfg-import-toggle" class="btn btn-sm">Importar JSON</button>
          <button type="button" id="cfg-reset-btn" class="btn btn-sm">Restaurar Padrão</button>
        </div>
      </div>

      ${
        showImportBox
          ? `<form id="cfg-import-form" class="inline-drawer-form">
              <div class="panel-head">
                <strong style="font-size:var(--text-sm);">Colar Preset JSON de Personalização</strong>
                <button type="button" id="cfg-import-cancel" class="btn btn-sm btn-ghost">Cancelar</button>
              </div>
              <textarea id="cfg-import-textarea" class="field mono" rows="4" placeholder='{"theme":"spatial-vision","uiStyle":"spatial-glass",...}'></textarea>
              <div style="display:flex;justify-content:flex-end;">
                <button type="submit" class="btn btn-sm btn-primary">Aplicar Preset</button>
              </div>
            </form>`
          : ""
      }

      <nav class="studio-subnav" aria-label="Categorias de personalização">
        ${STUDIO_SECTIONS.map(
          (sec) => `
          <button type="button" class="studio-subtab ${activeSection === sec.id ? "active" : ""}" data-studio-sec="${sec.id}" title="${esc(sec.title)}" aria-label="${esc(sec.title)}">
            <span class="material-symbols-outlined" style="font-size:16px;" aria-hidden="true">${sec.icon}</span>
            <span>${esc(sec.label)}</span>
          </button>`
        ).join("")}
      </nav>

      ${renderActiveSection(p, dc, dw)}
    `;

    bindEvents();
    if (activeSection === "contas") {
      const accounts = container.querySelector("#accounts-integrations");
      mountGoogleConfig(accounts);
      mountIntegrationSettings(accounts);
      loadIntelligenceSection("providers");
    }
    if (activeSection === "boot") mountEventPreviews();
  }

  function renderActiveSection(p, dc, dw) {
    switch (activeSection) {
      case "contas":
        return `<section class="panel corner-tick"><header class="panel-head"><div><h2 class="panel-title">Contas</h2><p class="panel-sub">Contas e integrações externas do OROS.</p></div></header><div id="accounts-integrations"></div>        <div id="intel-providers" class="intel-section">
          <div class="panel-head" style="margin-top:12px;">
            <strong>Providers &amp; Credenciais</strong>
            <button type="button" id="intel-add-provider-btn" class="btn btn-sm btn-primary">+ Provedor</button>
          </div>
          <div id="intel-provider-catalog" class="intel-provider-catalog" hidden></div>
          <div id="intel-providers-list" class="panel" style="margin-top:8px;">Carregando provedores...</div>
        </div></section>${renderSpectorTab()}`;
      case "temas":
        return renderThemesTab(p);
      case "avancado":
        return renderAdvancedTab(p);
      case "fundos":
        return renderBackgroundsTab(p);
      case "boot":
        return renderBootTab(p);
      case "animacoes":
        return renderAnimationsVaultTab(p);
      case "notificacoes":
        return renderNotificationsTab(p);
      case "dashboard":
        return renderDashboardTab(dc, dw);
      case "acessibilidade":
        return renderAccessibilityTab(p);
      case "sistema":
        return renderSystemTab(p);
      case "spector":
        return renderSpectorTab();
      case "inteligencia":
        return renderIntelligenceTab(p);
      case "arquitetura":
      default:
        return renderArchitectureTab(p);
    }
  }

  function renderIntelligenceTab(p) {
    return `
      <section class="panel corner-tick">
        <header class="panel-head">
          <div>
            <h2 class="panel-title">Intelligence Control Center</h2>
            <p class="panel-sub">Provedores, modelos, roteamento, uso e saúde da infraestrutura de inteligência.</p>
          </div>
          <span class="badge badge-accent">Interface — sem edição de arquivos</span>
        </header>

        <nav class="studio-subnav" style="margin-top:8px;" aria-label="Áreas de inteligência">
          <button type="button" class="studio-subtab" data-studio-sec="contas">Contas</button>
          <button type="button" class="studio-subtab" data-intel-sec="models">Models</button>
          <button type="button" class="studio-subtab" data-intel-sec="routing">Routing</button>
          <button type="button" class="studio-subtab" data-intel-sec="usage">Usage &amp; Health</button>
        </nav>



        <div id="intel-models" class="intel-section">
          <div class="panel-head" style="margin-top:12px;">
            <strong>Modelos &amp; Grupos de Roteamento</strong>
          </div>
          <div id="intel-models-list" class="panel" style="margin-top:8px;">Carregando modelos...</div>
        </div>

        <div id="intel-routing" class="intel-section" style="display:none;">
          <div class="panel-head" style="margin-top:12px;">
            <strong>Estratégia de Roteamento</strong>
          </div>
          <div id="intel-routing-list" class="panel" style="margin-top:8px;">Carregando roteamento...</div>
        </div>

        <div id="intel-usage" class="intel-section" style="display:none;">
          <div class="panel-head" style="margin-top:12px;">
            <strong>Uso &amp; Saúde</strong>
          </div>
          <div id="intel-usage-list" class="panel" style="margin-top:8px;">Carregando saúde...</div>
        </div>
      </section>
    `;
  }

  function renderArchitectureTab(p) {
    const activeDesignMeta = UI_DESIGNS.find((d) => d.id === p.uiStyle) || UI_DESIGNS[0];
    return `
      <section class="panel corner-tick">
        <header class="panel-head">
          <div>
            <h2 class="panel-title">Desenho da Interface (${UI_DESIGNS.length} Arquiteturas Distintas)</h2>
            <p class="panel-sub">Cada desenho transforma geometria, bordas, botões e estrutura visual</p>
          </div>
          <span class="badge badge-secondary">${esc(activeDesignMeta.name)}</span>
        </header>
        <div class="ui-style-grid">
          ${UI_DESIGNS.map(
            (d) => `
            <button type="button" data-pick-ui-style="${esc(d.id)}" class="panel-quiet panel-selectable ui-style-card ${p.uiStyle === d.id ? "selected" : ""}">
              ${wireframeForUiStyle(d.id)}
              <div style="display:flex;justify-content:space-between;align-items:center;width:100%;">
                <strong style="font-size:var(--text-sm);">${esc(d.name)}</strong>
                <span class="badge ${p.uiStyle === d.id ? "badge-accent" : ""}">${esc(d.tag)}</span>
              </div>
              <span style="font-size:var(--text-xs);color:var(--text-soft);">${esc(d.desc)}</span>
            </button>`
          ).join("")}
        </div>
      </section>

      <section class="panel">
        <header class="panel-head">
          <div>
            <h3 class="panel-title">Composições de Fontes (${FONT_PAIRINGS.length} Pares Tipográficos)</h3>
            <p class="panel-sub">Todos os pares do O.R.O.S. atual + novos pares v2 com amostra real</p>
          </div>
          <span class="badge badge-accent">${esc(FONT_PAIRINGS.find((f) => f.id === p.font)?.name || p.font)}</span>
        </header>
        <div class="studio-card-grid">
          ${FONT_PAIRINGS.map(
            (fp) => `
            <button type="button" data-pick-font="${esc(fp.id)}" class="panel-quiet panel-selectable font-pairing-card ${p.font === fp.id ? "selected" : ""}">
              <div style="display:flex;justify-content:space-between;align-items:center;width:100%;">
                <strong style="font-size:var(--text-xs);">${esc(fp.name)}</strong>
                <span class="badge ${p.font === fp.id ? "badge-accent" : ""}">${esc(fp.tag)}</span>
              </div>
              <span class="font-sample-line" style="font-family:${fp.display};">${esc(fp.sample)}</span>
              <span class="mono" style="font-size:10px;color:var(--text-muted);font-family:${fp.mono};">0123 · TELEMETRY_OK</span>
            </button>`
          ).join("")}
        </div>
      </section>

      <section class="grid-12">
        <article class="panel col-span-6">
          <h3 class="panel-title">Escala Global &amp; Sidebar</h3>
          <div style="display:flex;flex-direction:column;gap:12px;">
            <div>
              <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px;">
                <span style="font-size:var(--text-sm);font-weight:600;">Escala Global da Interface (zoom real)</span>
                <span id="cfg-scale-val" class="badge badge-accent tabular">${p.uiScale}%</span>
              </div>
              <input id="cfg-ui-scale" type="range" min="80" max="130" step="5" value="${p.uiScale}" style="width:100%;">
              <div style="margin-top:6px;" class="chip-row">
                ${[85, 95, 100, 110, 120]
                  .map((v) => `<button type="button" class="chip ${Number(p.uiScale) === v ? "active" : ""}" data-preset-scale="${v}">${v}%</button>`)
                  .join("")}
              </div>
            </div>
            <label><span class="kicker">POSIÇÃO DA BARRA LATERAL</span>
              <select id="cfg-sidebar-side" class="field">
                <option value="left" ${p.sidebarSide === "left" ? "selected" : ""}>Esquerda (Padrão)</option>
                <option value="right" ${p.sidebarSide === "right" ? "selected" : ""}>Direita (Invertida)</option>
              </select>
            </label>
          </div>
        </article>

        <article class="panel col-span-6">
          <h3 class="panel-title">Geometria de Bordas &amp; Densidade</h3>
          <div style="display:flex;flex-direction:column;gap:12px;">
            <div>
              <span class="kicker" style="display:block;margin-bottom:6px;">ARREDONDAMENTO DOS CARTÕES</span>
              <div class="chip-row">
                ${[
                  ["sharp", "Seco (2px)"],
                  ["default", "Padrão (8px)"],
                  ["soft", "Suave (14px)"],
                  ["orbital", "Orbital (20px)"],
                ]
                  .map(([r, lbl]) => `<button type="button" class="chip ${p.radius === r ? "active" : ""}" data-pick-radius="${r}">${lbl}</button>`)
                  .join("")}
              </div>
            </div>
            <div>
              <span class="kicker" style="display:block;margin-bottom:6px;">ESPAÇAMENTO (DENSIDADE)</span>
              <div class="chip-row">
                ${[
                  ["compact", "Compacto"],
                  ["comfortable", "Normal"],
                  ["spacious", "Amplo"],
                ]
                  .map(([d, lbl]) => `<button type="button" class="chip ${p.density === d ? "active" : ""}" data-pick-density="${d}">${lbl}</button>`)
                  .join("")}
              </div>
            </div>
          </div>
        </article>
      </section>
    `;
  }

  function renderThemesTab(p) {
    const activeThemeMeta = THEMES.find((t) => t.id === p.theme) || THEMES[0];
    const filteredThemes = themeCat === "Todos" ? THEMES : THEMES.filter((t) => t.cat === themeCat);
    const asPack = p.applyThemeAsPack !== false;

    return `
      <section class="studio-preview-bar">
        <div style="display:flex;flex-direction:column;gap:4px;">
          <span class="kicker">PACOTE &amp; PALETA ATIVOS</span>
          <div class="chip-row">
            <strong style="font-size:var(--text-md);">${esc(activeThemeMeta.name)}</strong>
            <span class="badge badge-accent">PRIMÁRIA</span>
            <span class="badge badge-secondary">SECUNDÁRIA</span>
          </div>
        </div>
        <div class="chip-row">
          <label class="chip" style="display:inline-flex;align-items:center;gap:6px;cursor:pointer;">
            <input id="cfg-apply-pack-mode" type="checkbox" ${asPack ? "checked" : ""}>
            <span>Aplicar Pacote Completo (Tema + Arquitetura + Óptica + Fundo + Boot)</span>
          </label>
          <button type="button" class="btn btn-sm btn-primary">Primária</button>
          <button type="button" class="btn btn-sm btn-secondary">Secundária</button>
        </div>
      </section>

      <section class="panel">
        <header class="panel-head">
          <div>
            <h3 class="panel-title">Substituição Manual de Cores (Primária &amp; Secundária)</h3>
            <p class="panel-sub">Aplicação instantânea na UI, Núcleo 3D, Activity e nos ${BACKGROUND_MODES.length} fundos Canvas</p>
          </div>
          <button type="button" id="cfg-reset-colors" class="btn btn-sm btn-ghost">Usar Padrão do Tema</button>
        </header>
        <div style="display:flex;flex-direction:column;gap:12px;">
          <div style="display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:8px;">
            <span style="font-size:var(--text-sm);font-weight:600;">Cor Primária</span>
            <div class="chip-row">
              ${PRIMARY_SWATCHES.map(
                (col) => `<button type="button" class="swatch-btn ${p.accent === col ? "active" : ""}" data-pick-accent="${col}" title="${col || "Padrão do tema"}" style="background:${col || "var(--surface-highest)"};"></button>`
              ).join("")}
              <input id="cfg-accent-picker" type="color" class="color-picker-chip" value="${esc(p.accent || activeThemeMeta.p)}" title="Cor primária personalizada">
            </div>
          </div>
          <div style="display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:8px;">
            <span style="font-size:var(--text-sm);font-weight:600;">Cor Secundária</span>
            <div class="chip-row">
              ${SECONDARY_SWATCHES.map(
                (col) => `<button type="button" class="swatch-btn ${p.secondary === col ? "active" : ""}" data-pick-sec="${col}" title="${col || "Padrão do tema"}" style="background:${col || "var(--surface-highest)"};"></button>`
              ).join("")}
              <input id="cfg-sec-picker" type="color" class="color-picker-chip" value="${esc(p.secondary || activeThemeMeta.s)}" title="Cor secundária personalizada">
            </div>
          </div>
        </div>
      </section>

      <section class="panel">
        <header class="panel-head">
          <div>
            <h2 class="panel-title">Pacotes &amp; Temas Curados (${THEMES.length} Identidades Distintas)</h2>
            <p class="panel-sub">${asPack ? "Clicar em um cartão transforma paleta, arquitetura de UI, vidro/glow, fonte, fundo e notificação." : "Modo Paleta: aplica apenas as cores preservando arquitetura, óptica, fonte e boot."}</p>
          </div>
          <div class="chip-row">
            ${["Todos", "Espacial & HUD", "Minimal & Claro", "Terminal & Industrial"]
              .map((cat) => `<button type="button" class="chip ${themeCat === cat ? "active" : ""}" data-theme-cat="${cat}">${cat}</button>`)
              .join("")}
          </div>
        </header>
        <div class="studio-card-grid">
          ${filteredThemes
            .map(
              (t) => `
            <button type="button" data-pick-theme="${esc(t.id)}" class="panel-quiet panel-selectable studio-card ${p.theme === t.id ? "selected" : ""}">
              <div class="theme-swatch-stage ${themePreviewFxClass(t)}" style="--tc-p:${t.p};--tc-s:${t.s};background:radial-gradient(circle at 82% 20%, ${t.p}38, transparent 58%), radial-gradient(circle at 18% 88%, ${t.s}2c, transparent 58%), linear-gradient(145deg, ${t.surface}, ${t.bg});">
                <div class="swatch-mini-bar">
                  <span class="swatch-dots">
                    <i style="background:${t.p}"></i>
                    <i style="background:${t.s}"></i>
                    <i style="background:${t.t3}"></i>
                  </span>
                  <span class="swatch-mode-pill" style="background:${t.p}22;color:${t.mode === "light" ? t.p : t.p};border:1px solid ${t.p}55;">${esc(t.tag)}</span>
                </div>
                <div class="swatch-mock-lines">
                  <span style="width:52%;background:${t.p};opacity:0.9;"></span>
                  <span style="width:30%;background:${t.s};opacity:0.75;"></span>
                  <span style="width:18%;background:${t.t3};opacity:0.45;"></span>
                </div>
              </div>
              <div style="display:flex;justify-content:space-between;align-items:center;width:100%;">
                <strong style="font-size:var(--text-sm);">${esc(t.name)}</strong>
                <span class="mono" style="font-size:10px;color:var(--text-muted);">${esc(t.cat.toUpperCase())}</span>
              </div>
              <span style="font-size:var(--text-xs);color:var(--text-soft);">${esc(t.desc)}</span>
            </button>`
            )
            .join("")}
        </div>
      </section>
    `;
  }

  const GLOW_SWATCHES = ["", "#00f0ff", "#a855f7", "#00ffaa", "#f59e0b", "#ff2e63", "#38bdf8", "#ffffff"];

  function renderOpticsPanel(p) {
    const blurVal = Number(p.surfaceBlur ?? 14);
    const opacityVal = Number(p.surfaceOpacity ?? 78);
    const satVal = Number(p.surfaceSaturate ?? 145);
    const glowVal = Number(p.glowIntensity ?? 55);
    const blurTarget = p.blurTargets || "all";
    const glowStyle = p.glowStyle || "dual";
    const glowColor = p.glowColorOverride || "";

    return `
      <section id="cfg-optics-panel" class="panel corner-tick no-tilt">
        <header class="panel-head">
          <div>
            <h3 class="panel-title">Vidro, Desfoque (Blur) &amp; Glow · Independente do Tema</h3>
            <p class="panel-sub">Aplicado globalmente em barra lateral, header, painéis, botões e popovers — preservado ao trocar de tema</p>
          </div>
          <button type="button" id="cfg-reset-optics" class="btn btn-sm btn-ghost">Restaurar Óptica</button>
        </header>

        <div class="kinetic-preset-grid">
          ${OPTICS_PRESETS.map(
            (op) => `
            <button type="button" class="panel-quiet panel-selectable studio-card" data-apply-optics-preset="${esc(op.id)}">
              <div style="display:flex;justify-content:space-between;align-items:center;width:100%;">
                <strong style="font-size:var(--text-xs);">${esc(op.name)}</strong>
                <span class="badge badge-accent">${esc(op.tag)}</span>
              </div>
              <span style="font-size:11px;color:var(--text-soft);">${esc(op.desc)}</span>
            </button>`
          ).join("")}
        </div>

        <div class="motion-studio-grid">
          <div class="optics-preview-stage">
            <div class="optics-preview-orbs" aria-hidden="true">
              <span></span><span></span><span></span>
            </div>
            <div class="optics-preview-card">
              <div style="display:flex;justify-content:space-between;align-items:center;">
                <strong style="font-size:var(--text-xs);">Superfície Óptica O.R.O.S.</strong>
                <span class="badge badge-accent">LIVE</span>
              </div>
              <span class="mono" id="cfg-optics-live-readout" style="font-size:11px;color:var(--text-soft);">BLUR ${blurVal}px · VIDRO ${opacityVal}% · GLOW ${glowVal}%</span>
              <div class="meter-track"><div class="meter-fill" style="width:72%;"></div></div>
            </div>
          </div>

          <div style="display:flex;flex-direction:column;gap:12px;">
            <div>
              <div style="display:flex;justify-content:space-between;margin-bottom:4px;">
                <span class="kicker">DESFOQUE (BACKDROP BLUR)</span>
                <span id="cfg-surface-blur-val" class="mono" style="font-size:var(--text-xs);color:var(--accent);">${blurVal}px</span>
              </div>
              <input id="cfg-surface-blur" type="range" min="0" max="36" step="1" value="${blurVal}" style="width:100%;">
            </div>

            <div>
              <div style="display:flex;justify-content:space-between;margin-bottom:4px;">
                <span class="kicker">TRANSPARÊNCIA / OPACIDADE DO VIDRO</span>
                <span id="cfg-surface-opacity-val" class="mono" style="font-size:var(--text-xs);color:var(--accent);">${opacityVal}%</span>
              </div>
              <input id="cfg-surface-opacity" type="range" min="35" max="100" step="1" value="${opacityVal}" style="width:100%;">
            </div>

            <div>
              <div style="display:flex;justify-content:space-between;margin-bottom:4px;">
                <span class="kicker">SATURAÇÃO DO VIDRO</span>
                <span id="cfg-surface-saturate-val" class="mono" style="font-size:var(--text-xs);color:var(--secondary);">${satVal}%</span>
              </div>
              <input id="cfg-surface-saturate" type="range" min="100" max="220" step="5" value="${satVal}" style="width:100%;">
            </div>

            <div>
              <div style="display:flex;justify-content:space-between;margin-bottom:4px;">
                <span class="kicker">INTENSIDADE DO GLOW NO SISTEMA</span>
                <span id="cfg-glow-intensity-val" class="mono" style="font-size:var(--text-xs);color:var(--accent);">${glowVal}%</span>
              </div>
              <input id="cfg-glow-intensity" type="range" min="0" max="100" step="2" value="${glowVal}" style="width:100%;">
            </div>
          </div>
        </div>

        <div class="grid-12">
          <div class="col-span-6">
            <span class="kicker" style="display:block;margin-bottom:6px;">APLICAR DESFOQUE EM</span>
            <div class="chip-row">
              ${BLUR_TARGET_MODES.map(
                (m) => `<button type="button" class="chip ${blurTarget === m.id ? "active" : ""}" data-pick-blur-target="${esc(m.id)}" title="${esc(m.desc)}">${esc(m.name)}</button>`
              ).join("")}
            </div>
          </div>

          <div class="col-span-6">
            <span class="kicker" style="display:block;margin-bottom:6px;">ESTILO DO GLOW</span>
            <div class="chip-row">
              ${GLOW_STYLE_MODES.map(
                (g) => `<button type="button" class="chip ${glowStyle === g.id ? "active" : ""}" data-pick-glow-style="${esc(g.id)}" title="${esc(g.desc)}">${esc(g.name)}</button>`
              ).join("")}
            </div>
          </div>
        </div>

        <div style="display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:8px;padding-top:4px;">
          <span class="kicker">COR DO GLOW INDEPENDENTE (${glowColor ? esc(glowColor) : "SEGUE O TEMA ATIVO"})</span>
          <div class="chip-row">
            ${GLOW_SWATCHES.map(
              (col) => `<button type="button" class="swatch-btn ${glowColor === col ? "active" : ""}" data-pick-glow-color="${col}" title="${col || "Seguir cor do tema"}" style="background:${col || "var(--surface-highest)"};"></button>`
            ).join("")}
            <input id="cfg-glow-color-picker" type="color" class="color-picker-chip" value="${esc(glowColor || "#00f0ff")}" title="Cor personalizada do glow">
          </div>
        </div>
      </section>
    `;
  }

  function renderAdvancedTab(p) {
    return `${renderOpticsPanel(p)}
      <section class="panel corner-tick">
        <h3 class="panel-title">Ritmo das animações</h3>
        <p class="panel-sub">Ajuste fino global; afeta prévias sem reiniciar sua linha do tempo.</p>
        <label for="cfg-anim-speed" class="kicker">VELOCIDADE GLOBAL <span id="cfg-anim-spd-val" class="mono">${Number(p.animSpeed || 1).toFixed(2)}×</span></label>
        <input id="cfg-anim-speed" type="range" min="0.5" max="2" step="0.1" value="${p.animSpeed ?? 1}" style="width:100%">
      </section>`;
  }

  function renderBackgroundsTab(p) {
    const filteredBgs = bgCat === "Todos" ? BACKGROUND_MODES : BACKGROUND_MODES.filter((b) => b.cat === bgCat);
    return `
      <section class="panel">
        <header class="panel-head">
          <div>
            <h2 class="panel-title">Fundos Vivos (${BACKGROUND_MODES.length} Motores Canvas 2D)</h2>
            <p class="panel-sub">Todos os fundos do O.R.O.S. atual + novos motores v2 com clique interativo</p>
          </div>
          <div class="chip-row">
            <button type="button" id="cfg-admire-bg-main" class="btn btn-sm btn-secondary">
              <span class="material-symbols-outlined" aria-hidden="true">visibility</span>
              <span>Admirar Fundo</span>
            </button>
            ${["Todos", "HUD", "Orgânico", "Espacial", "Física", "Minimal"]
              .map((cat) => `<button type="button" class="chip ${bgCat === cat ? "active" : ""}" data-bg-cat="${cat}">${cat}</button>`)
              .join("")}
          </div>
        </header>
        <div class="studio-card-grid">
          ${filteredBgs
            .map(
              (b) => `
            <div data-pick-bg="${esc(b.id)}" class="panel-quiet panel-selectable studio-card ${p.bgMode === b.id ? "selected" : ""}">
              <div class="preview-thumb-box">${previewForBg(b.id)}</div>
              <div style="display:flex;justify-content:space-between;align-items:center;width:100%;">
                <strong style="font-size:var(--text-sm);">${esc(b.name)}</strong>
                <span class="badge ${p.bgMode === b.id ? "badge-accent" : ""}">${esc(b.cat.toUpperCase())}</span>
              </div>
              <span style="font-size:var(--text-xs);color:var(--text-soft);flex:1;">${esc(b.desc)}</span>
              <div style="display:flex;justify-content:flex-end;">
                <button type="button" class="btn btn-sm btn-ghost" data-admire-bg="${esc(b.id)}">Admirar</button>
              </div>
            </div>`
            )
            .join("")}
        </div>
      </section>

      <section class="grid-12">
        <article class="panel col-span-6">
          <h3 class="panel-title">Calibração do Motor Canvas</h3>
          <div style="display:flex;flex-direction:column;gap:12px;">
            <div>
              <div style="display:flex;justify-content:space-between;margin-bottom:4px;">
                <span style="font-size:var(--text-xs);">Intensidade visual</span>
                <span id="cfg-bg-int-val" class="mono" style="font-size:var(--text-xs);color:var(--accent);">${p.bgIntensity}%</span>
              </div>
              <input id="cfg-bg-intensity" type="range" min="0" max="100" value="${p.bgIntensity}" style="width:100%;">
            </div>
            <div>
              <div style="display:flex;justify-content:space-between;margin-bottom:4px;">
                <span style="font-size:var(--text-xs);">Velocidade de movimento</span>
                <span id="cfg-bg-spd-val" class="mono" style="font-size:var(--text-xs);color:var(--secondary);">${p.bgSpeed}x</span>
              </div>
              <input id="cfg-bg-speed" type="range" min="0.2" max="2.5" step="0.1" value="${p.bgSpeed}" style="width:100%;">
            </div>
          </div>
        </article>

        <article class="panel col-span-6">
          <h3 class="panel-title">Atmosfera &amp; Micro-detalhes</h3>
          <label class="a11y-row" style="cursor:pointer;">
            <span><strong>Luz orgânica no cursor</strong><br><small style="color:var(--text-soft);">Iluminação radial sutil dentro dos painéis ao passar o mouse</small></span>
            <input id="cfg-pointer-light" type="checkbox" ${p.pointerLight !== false ? "checked" : ""}>
          </label>
          <label class="a11y-row" style="cursor:pointer;">
            <span><strong>Cantoneiras HUD (Primária + Secundária)</strong><br><small style="color:var(--text-soft);">Marcadores técnicos nos vértices dos cartões</small></span>
            <input id="cfg-corner-ticks" type="checkbox" ${p.cornerTicks ? "checked" : ""}>
          </label>
          <label class="a11y-row" style="cursor:pointer;">
            <span><strong>Textura CRT Scanlines</strong><br><small style="color:var(--text-soft);">Sobreposição discreta de linhas de varredura</small></span>
            <input id="cfg-scanlines" type="checkbox" ${p.scanlines ? "checked" : ""}>
          </label>
        </article>
      </section>

    `;
  }

  function renderEventTab(p) {
    const indicator = p.eventLoaderIndicator || "stream";
    return `<section class="panel">
      <header class="panel-head"><div><h2 class="panel-title">Abertura de apresentações</h2><p class="panel-sub">Prévia local com os renderizadores reais; não coleta informações, não chama modelos e não altera monitores.</p></div></header>
      <div class="studio-card-grid">
        <button type="button" data-event-version="core" class="panel-quiet panel-selectable studio-card ${p.eventLoaderVersion !== "horizontal" ? "selected" : ""}"><strong>Formação e ignição do núcleo</strong><canvas data-event-core-preview width="280" height="190" style="width:100%;height:190px"></canvas><span>Versão 01</span></button>
        <button type="button" data-event-version="horizontal" class="panel-quiet panel-selectable studio-card ${p.eventLoaderVersion === "horizontal" ? "selected" : ""}"><strong>Carregamento horizontal</strong><canvas data-event-preview="${esc(indicator)}" width="280" height="34" style="width:100%;height:34px"></canvas><span>Versão 02</span></button>
      </div>
      <h3 class="panel-title">Indicador horizontal</h3>
      <div class="studio-card-grid">${[["stream", "Fluxo de filamentos"], ["lattice", "Malha sináptica"], ["flux", "Corrente quântica"], ["harmonic", "Ressonância harmônica"]].map(([id, name]) => `<button type="button" data-event-indicator="${id}" class="panel-quiet panel-selectable studio-card ${indicator === id ? "selected" : ""}"><strong>${name}</strong><canvas data-event-preview="${id}" width="240" height="28" style="width:100%;height:28px"></canvas></button>`).join("")}</div>
      <div class="chip-row" style="margin-top:16px"><label class="chip"><input type="checkbox" id="cfg-event-fullscreen" ${p.eventFullscreen !== false ? "checked" : ""}> Janela dedicada em tela cheia</label><label class="chip"><input type="checkbox" id="cfg-event-suspend-monitor" ${p.eventSuspendSecondary ? "checked" : ""}> Blackout visual no monitor secundário</label></div>
      <h3 class="panel-title">Monitor da apresentação</h3>
      <div class="studio-card-grid">${[["auto", "Automático · monitor principal"], ...(eventMonitors || []).map((monitor) => [monitor.name, `${monitor.name} · ${monitor.width || "?"} × ${monitor.height || "?"}`])].map(([id, name]) => `<button type="button" data-event-monitor="${esc(id)}" class="panel-quiet panel-selectable studio-card ${p.eventDisplayMonitor === id || (!p.eventDisplayMonitor && id === "auto") ? "selected" : ""}"><strong>${esc(name)}</strong></button>`).join("")}</div>
      <p class="panel-sub">O blackout cobre a imagem com uma janela preta; as saídas e configurações dos monitores permanecem ativas.</p>
      <div id="cfg-event-sequence" class="evt-sequence-preview"><span>Prévia da sequência completa</span></div>
      <button type="button" id="cfg-event-replay" class="btn btn-sm btn-primary">Reproduzir prévias</button>
      <button type="button" id="cfg-event-sequence-play" class="btn btn-sm">Reproduzir abertura e transição</button>
    </section>`;
  }

  function mountEventPreviews() {
    if (eventMonitors === null) {
      eventMonitors = [];
      apiGet("/api/events/presentation/monitors").then((result) => { eventMonitors = result.monitors || []; if (!configDisposed && activeSection === "boot") draw(); }).catch(() => {});
    }
    const previewByCanvas = new Map();
    const core = container.querySelector("[data-event-core-preview]");
    if (core) { const preview = mountOrosLoader(core, { mode: "boot", autoAdvance: true, speed: store.state.prefs.animSpeed }); eventPreviews.push(preview); previewByCanvas.set(core, preview); }
    container.querySelectorAll("[data-event-preview]").forEach((canvas) => { const preview = mountOrosHorizontalLoader(canvas, canvas.dataset.eventPreview, { width: canvas.clientWidth || 240, height: Number(canvas.height) || 28, speed: store.state.prefs.animSpeed }); eventPreviews.push(preview); previewByCanvas.set(canvas, preview); });
    if (typeof IntersectionObserver === "function") {
      eventPreviewVisibility = new IntersectionObserver((entries) => entries.forEach((entry) => {
        const preview = previewByCanvas.get(entry.target);
        preview?.setPaused?.(!entry.isIntersecting);
      }));
      container.querySelectorAll("[data-event-core-preview], [data-event-preview]").forEach((canvas) => eventPreviewVisibility.observe(canvas));
    }
    eventPreviewThemeObserver = new MutationObserver(() => eventPreviews.forEach((preview) => preview.refreshColors?.()));
    eventPreviewThemeObserver.observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme", "style"] });
    container.querySelectorAll("[data-event-version]").forEach((button) => button.addEventListener("click", () => { store.updatePrefs({ eventLoaderVersion: button.dataset.eventVersion }); draw(); }));
    container.querySelectorAll("[data-event-indicator]").forEach((button) => button.addEventListener("click", () => { store.updatePrefs({ eventLoaderIndicator: button.dataset.eventIndicator }); draw(); }));
    container.querySelector("#cfg-event-replay")?.addEventListener("click", () => eventPreviews.forEach((preview) => preview.replay?.()));
    container.querySelector("#cfg-event-sequence-play")?.addEventListener("click", () => {
      eventSequencePreview?.destroy();
      eventSequencePreview = mountEventIntro(container.querySelector("#cfg-event-sequence"), store.state.prefs, () => { eventSequencePreview = null; }, () => true, true);
    });
    container.querySelector("#cfg-event-fullscreen")?.addEventListener("change", (event) => store.updatePrefs({ eventFullscreen: event.target.checked }));
    container.querySelector("#cfg-event-suspend-monitor")?.addEventListener("change", (event) => store.updatePrefs({ eventSuspendSecondary: event.target.checked }));
    container.querySelectorAll("[data-event-monitor]").forEach((button) => button.addEventListener("click", () => { store.updatePrefs({ eventDisplayMonitor: button.dataset.eventMonitor }); draw(); }));
  }

  function renderBootTab(p) {
    const filteredBoots = bootCat === "Todos" ? BOOT_STYLES : BOOT_STYLES.filter((b) => b.cat === bootCat);
    return `
      <section class="panel">
        <header class="panel-head">
          <div>
            <h2 class="panel-title">Telas de Carregamento / Boot (${BOOT_STYLES.length} Sequências)</h2>
            <p class="panel-sub">Ignição Cinética O.R.O.S. + 14 sequências do O.R.O.S. atual + 5 sequências v2 com o Núcleo 3D</p>
          </div>
          <div class="chip-row">
            ${["Todos", "JARVIS / Core", "Canvas Sci-Fi", "Terminal", "Rápido"]
              .map((cat) => `<button type="button" class="chip ${bootCat === cat ? "active" : ""}" data-boot-cat="${cat}">${cat}</button>`)
              .join("")}
          </div>
        </header>
        <div class="module-toolbar" style="padding-bottom:6px;">
          <div class="chip-row">
            <select id="cfg-boot-speed" class="field" style="width:auto;">
              <option value="cinematic" ${p.bootSpeed === "cinematic" ? "selected" : ""}>Ritmo: Cinematográfico</option>
              <option value="balanced" ${p.bootSpeed === "balanced" ? "selected" : ""}>Ritmo: Equilibrado</option>
              <option value="fast" ${p.bootSpeed === "fast" ? "selected" : ""}>Ritmo: Rápido</option>
            </select>
            <label class="chip" style="display:inline-flex;align-items:center;gap:6px;cursor:pointer;">
              <input id="cfg-boot-onload" type="checkbox" ${p.bootOnLoad !== false ? "checked" : ""}>
              <span>Executar Boot ao abrir</span>
            </label>
          </div>
          <button type="button" id="cfg-test-active-boot" class="btn btn-sm btn-primary">Reproduzir Boot Atual</button>
        </div>
        <div class="studio-card-grid">
          ${filteredBoots
            .map(
              (b) => `
            <div class="panel-quiet panel-selectable studio-card ${p.bootStyle === b.id ? "selected" : ""}" data-pick-boot="${esc(b.id)}">
              ${
                b.id === "orbital-kinetic" || b.id === "neural-prism" || b.id === "cymatic-ignition"
                  ? `<div class="preview-thumb-box kinetic-boot-preview kbp-${esc(b.id)}">
                       <span class="kbp-ring"></span>
                       <span class="kbp-txt mono">O.R.O.S.</span>
                     </div>`
                  : ""
              }
              <div style="display:flex;justify-content:space-between;align-items:center;width:100%;">
                <strong style="font-size:var(--text-sm);">${esc(b.name)}</strong>
                <span class="badge ${p.bootStyle === b.id ? "badge-accent" : ""}">${esc(b.tag)}</span>
              </div>
              <span style="font-size:var(--text-xs);color:var(--text-soft);flex:1;">${esc(b.desc)}</span>
              <div style="display:flex;justify-content:space-between;align-items:center;">
                <span class="mono" style="font-size:10px;color:var(--text-muted);">${esc(b.cat.toUpperCase())}</span>
                <button type="button" class="btn btn-sm ${b.id === "none" ? "btn-ghost" : "btn-secondary"}" data-run-boot="${esc(b.id)}">Testar Boot</button>
              </div>
            </div>`
            )
            .join("")}
        </div>
      </section>

      <section class="grid-12">
        <article class="panel col-span-7">
          <header class="panel-head">
            <div>
              <h3 class="panel-title">Tela Inicial de Boas-Vindas (${WELCOME_STYLES.length} Formatos)</h3>
              <p class="panel-sub">Exibida automaticamente apenas na 1ª visita (reabra manualmente a qualquer hora)</p>
            </div>
            <div class="chip-row">
              <button type="button" id="cfg-reset-welcome-seen" class="btn btn-sm">Resetar 1ª Visita</button>
              <button type="button" id="cfg-open-welcome" class="btn btn-sm btn-primary">Abrir Boas-Vindas Agora</button>
            </div>
          </header>
          <label class="a11y-row" style="cursor:pointer;">
            <span><strong>Exibir Tela Inicial apenas na 1ª visita</strong><br><small style="color:var(--text-soft);">Se desativado, nunca abre automaticamente no boot</small></span>
            <input id="cfg-welcome-enabled" type="checkbox" ${p.welcomeScreenEnabled !== false ? "checked" : ""}>
          </label>
          <div class="studio-card-grid">
            ${WELCOME_STYLES.map(
              (w) => `
              <button type="button" data-pick-welcome-style="${esc(w.id)}" class="panel-quiet panel-selectable studio-card ${p.welcomeStyle === w.id ? "selected" : ""}">
                <div style="display:flex;justify-content:space-between;align-items:center;width:100%;">
                  <strong style="font-size:var(--text-sm);">${esc(w.name)}</strong>
                  <span class="badge ${p.welcomeStyle === w.id ? "badge-accent" : ""}">${esc(w.tag)}</span>
                </div>
                <span style="font-size:var(--text-xs);color:var(--text-soft);">${esc(w.desc)}</span>
              </button>`
            ).join("")}
          </div>
        </article>

        <article class="panel col-span-5">
          <h3 class="panel-title">Preset Visual do Núcleo 3D</h3>
          <p class="panel-sub">Controla densidade de anéis e sinapses em todas as telas</p>
          <div style="display:flex;flex-direction:column;gap:8px;">
            ${[
              ["full", "Núcleo Completo", "48 nós + 4 anéis astrolábio + ondas de voz"],
              ["synaptic", "Foco Sináptico", "2 anéis principais + grafo neural em destaque"],
              ["astrolabe", "Foco Astrolábio", "4 anéis giroscópicos + grafo suave"],
              ["minimal", "Minimal Orbital", "Singularidade central calma e ondas sonoras"],
            ]
              .map(
                ([id, name, desc]) => `
              <button type="button" data-pick-core="${id}" class="panel-quiet panel-selectable ${p.corePreset === id ? "selected" : ""}" style="text-align:left;">
                <strong style="font-size:var(--text-xs);display:block;">${esc(name)}</strong>
                <small style="color:var(--text-soft);">${esc(desc)}</small>
              </button>`
              )
              .join("")}
          </div>
        </article>
      </section>
      ${renderEventTab(p)}
    `;
  }

  function renderAnimationsVaultTab(p) {
    return `
      <section class="panel corner-tick">
        <header class="panel-head">
          <div>
            <h2 class="panel-title">Acervo de Animações &amp; Coreografias (${BRAND_KINETIC_STYLES.length} Logos · ${IMMERSION_FX_MODES.length} Imersão · ${THEME_TRANSITION_MODES.length} Transições · ${BACKGROUND_MODES.length} Fundos)</h2>
            <p class="panel-sub">Combos 1-clique e laboratório ao vivo para cada dimensão cinética do O.R.O.S.</p>
          </div>
          <button type="button" id="cfg-kinetic-surprise" class="btn btn-sm btn-secondary">
            <span class="material-symbols-outlined" aria-hidden="true">auto_awesome</span>
            <span>Surpreenda-me Cinético</span>
          </button>
        </header>

        <div class="kinetic-preset-grid">
          ${KINETIC_PRESETS.map(
            (kp) => `
            <button type="button" class="panel-quiet panel-selectable studio-card" data-apply-kinetic-preset="${esc(kp.id)}">
              <div style="display:flex;justify-content:space-between;align-items:center;width:100%;">
                <strong style="font-size:var(--text-sm);">${esc(kp.name)}</strong>
                <span class="badge badge-accent">${esc(kp.tag)}</span>
              </div>
              <span style="font-size:var(--text-xs);color:var(--text-soft);">${esc(kp.desc)}</span>
            </button>`
          ).join("")}
        </div>
      </section>

      <section class="panel corner-tick no-tilt">
        <header class="panel-head">
          <div>
            <h3 class="panel-title">Logotipo Cinético O.R.O.S. (${BRAND_KINETIC_STYLES.length} Coreografias Físicas)</h3>
            <p class="panel-sub">Clique diretamente no emblema ou escolha uma física para testar na hora</p>
          </div>
          <button type="button" id="cfg-replay-brand-btn" class="btn btn-sm btn-primary">Reproduzir Logo</button>
        </header>

        <div class="motion-studio-grid">
          <div class="motion-brand-stage" id="cfg-brand-stage">
            ${createOrosBrandMarkup({ size: "md", interactive: true, subtitle: "CLIQUE NO LOGOTIPO PARA REPRODUZIR" })}
          </div>

          <div style="display:flex;flex-direction:column;gap:14px;">
            <div>
              <span class="kicker" style="display:block;margin-bottom:6px;">COREOGRAFIA DE ENTRADA DO LOGOTIPO</span>
              <div class="chip-row">
                ${BRAND_KINETIC_STYLES.map(
                  (b) => `<button type="button" class="chip ${(p.brandKineticStyle || "orbital-roll") === b.id ? "active" : ""}" data-pick-brand-style="${esc(b.id)}" title="${esc(b.desc)}">${esc(b.name)}</button>`
                ).join("")}
              </div>
            </div>

          </div>
        </div>
      </section>

      <section class="grid-12">
        <article class="panel col-span-6">
          <header class="panel-head">
            <div>
              <h3 class="panel-title">Câmara de Imersão (${IMMERSION_FX_MODES.length} Auras &amp; Holodeck FX)</h3>
              <p class="panel-sub">Camada viva ao redor do Núcleo 3D na aba Immersion</p>
            </div>
            <button type="button" id="cfg-go-immersion-fx" class="btn btn-sm btn-primary">Abrir Imersão</button>
          </header>
          <div class="studio-card-grid">
            ${IMMERSION_FX_MODES.map(
              (m) => `
              <button type="button" class="panel-quiet panel-selectable studio-card ${(p.immersionFx || "holodeck-halo") === m.id ? "selected" : ""}" data-pick-imm-fx="${esc(m.id)}">
                <div style="display:flex;justify-content:space-between;align-items:center;width:100%;">
                  <strong style="font-size:var(--text-xs);">${esc(m.name)}</strong>
                  <span class="badge ${(p.immersionFx || "holodeck-halo") === m.id ? "badge-accent" : ""}">${esc(m.tag)}</span>
                </div>
                <span style="font-size:11px;color:var(--text-soft);">${esc(m.desc)}</span>
              </button>`
            ).join("")}
          </div>
        </article>

        <article class="panel col-span-6">
          <header class="panel-head">
            <div>
              <h3 class="panel-title">Transição de Temas (${THEME_TRANSITION_MODES.length} Efeitos Morph)</h3>
              <p class="panel-sub">Coreografia usada ao trocar de tema ou pacote de cores</p>
            </div>
            <button type="button" id="cfg-test-theme-trans" class="btn btn-sm btn-secondary">Testar Transição</button>
          </header>
          <div class="studio-card-grid">
            ${THEME_TRANSITION_MODES.map(
              (t) => `
              <button type="button" class="panel-quiet panel-selectable studio-card ${(p.themeTransition || "radial-wave") === t.id ? "selected" : ""}" data-pick-theme-trans="${esc(t.id)}">
                <strong style="font-size:var(--text-xs);">${esc(t.name)}</strong>
                <span style="font-size:11px;color:var(--text-soft);">${esc(t.desc)}</span>
              </button>`
            ).join("")}
          </div>
        </article>
      </section>

      <section class="grid-12">
        <article class="panel col-span-6">
          <header class="panel-head">
            <div>
              <h3 class="panel-title">Entrada das Telas (${VIEW_ENTRANCE_STYLES.length}) &amp; Física de Cards (${CARD_HOVER_MODES.length})</h3>
              <p class="panel-sub">Como os módulos aterrissam e reagem ao ponteiro</p>
            </div>
            <button type="button" id="cfg-test-entrance-btn" class="btn btn-sm">Testar Entrada</button>
          </header>
          <div>
            <span class="kicker" style="display:block;margin-bottom:6px;">ENTRADA DOS MÓDULOS</span>
            <div class="chip-row">
              ${VIEW_ENTRANCE_STYLES.map(
                (v) => `<button type="button" class="chip ${(p.viewEntrance || "orbital-wave") === v.id ? "active" : ""}" data-pick-entrance="${esc(v.id)}" title="${esc(v.desc)}">${esc(v.name)}</button>`
              ).join("")}
            </div>
          </div>
          <div>
            <span class="kicker" style="display:block;margin-bottom:6px;">FÍSICA DE HOVER NOS CARDS</span>
            <div class="chip-row">
              ${CARD_HOVER_MODES.map(
                (h) => `<button type="button" class="chip ${(p.cardHoverFx || "tilt-3d") === h.id ? "active" : ""}" data-pick-hover-fx="${esc(h.id)}" title="${esc(h.desc)}">${esc(h.name)}</button>`
              ).join("")}
            </div>
          </div>
        </article>

        <article class="panel col-span-6">
          <h3 class="panel-title">Ponteiro &amp; Camadas Atmosféricas</h3>
          <div>
            <span class="kicker" style="display:block;margin-bottom:6px;">EFEITO DO PONTEIRO GLOBAL</span>
            <div class="chip-row">
              ${CURSOR_FX_MODES.map(
                (c) => `<button type="button" class="chip ${(p.cursorFx || "aura") === c.id ? "active" : ""}" data-pick-cursor-fx="${esc(c.id)}" title="${esc(c.desc)}">${esc(c.name)}</button>`
              ).join("")}
            </div>
          </div>
          <div>
            <span class="kicker" style="display:block;margin-bottom:6px;">ATMOSFERA DA JANELA</span>
            <div class="chip-row">
              ${AMBIENT_FX_MODES.map(
                (a) => `<button type="button" class="chip ${(p.ambientFx || "none") === a.id ? "active" : ""}" data-pick-ambient-fx="${esc(a.id)}" title="${esc(a.desc)}">${esc(a.name)}</button>`
              ).join("")}
            </div>
          </div>
        </article>
      </section>

      <section class="panel-quiet" style="display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:10px;">
        <div>
          <strong style="font-size:var(--text-xs);">Catálogos completos de Fundos, Boots &amp; Escrita</strong>
          <span style="display:block;font-size:11px;color:var(--text-soft);">Acesse os ${BACKGROUND_MODES.length} fundos Canvas, ${BOOT_STYLES.length} telas de boot e controle de escrita HUD nas abas dedicadas.</span>
        </div>
        <div class="chip-row">
          <button type="button" id="cfg-jump-bgs" class="btn btn-sm">Fundos (${BACKGROUND_MODES.length})</button>
          <button type="button" id="cfg-jump-boots" class="btn btn-sm">Boots (${BOOT_STYLES.length})</button>
          <button type="button" id="cfg-jump-a11y-text" class="btn btn-sm">Escrita &amp; Som</button>
        </div>
      </section>
    `;
  }

  function renderNotificationsTab(p) {
    return `
      <section class="panel">
        <header class="panel-head">
          <div>
            <h2 class="panel-title">Estilos de Notificação (${NOTIF_STYLES.length} Formatos)</h2>
            <p class="panel-sub">Clique em qualquer cartão para selecionar e visualizar o toast real imediatamente</p>
          </div>
          <div class="chip-row">
            <button type="button" class="btn btn-sm" data-test-level="info">Testar Info</button>
            <button type="button" class="btn btn-sm btn-secondary" data-test-level="success">Sucesso</button>
            <button type="button" class="btn btn-sm" data-test-level="warning">Alerta</button>
            <button type="button" class="btn btn-sm btn-danger" data-test-level="danger">Crítico</button>
          </div>
        </header>
        <div class="studio-card-grid">
          ${NOTIF_STYLES.map(
            (n) => `
            <button type="button" data-pick-notif-style="${esc(n.id)}" class="panel-quiet panel-selectable studio-card ${p.notifStyle === n.id ? "selected" : ""}">
              <div class="preview-thumb-box">
                <div class="notif-mini-preview" data-mini="${esc(n.id)}">
                  <span style="color:var(--accent);font-weight:700;">O.R.O.S.</span>
                  <span style="color:var(--text-soft);">Telemetria OK</span>
                  <span class="badge">${esc(n.tag)}</span>
                </div>
              </div>
              <div style="display:flex;justify-content:space-between;align-items:center;width:100%;">
                <strong style="font-size:var(--text-sm);">${esc(n.name)}</strong>
                <span class="badge ${p.notifStyle === n.id ? "badge-accent" : ""}">${p.notifStyle === n.id ? "ATIVO" : esc(n.tag)}</span>
              </div>
              <span style="font-size:var(--text-xs);color:var(--text-soft);">${esc(n.desc)}</span>
            </button>`
          ).join("")}
        </div>
      </section>

      <section class="grid-12">
        <article class="panel col-span-6">
          <h3 class="panel-title">Posição na Tela (5 Âncoras)</h3>
          <div class="pos-grid-picker">
            ${[
              ["", ""],
              ["top-center", "Topo Centro"],
              ["top-right", "Topo Direito"],
              ["bottom-left", "Inferior Esq."],
              ["bottom-center", "Inferior Centro"],
              ["bottom-right", "Inferior Dir."],
            ]
              .map(([pos, label]) =>
                pos
                  ? `<button type="button" data-pick-notif-pos="${pos}" class="chip ${p.notifPosition === pos ? "active" : ""}">${esc(label)}</button>`
                  : `<span aria-hidden="true"></span>`
              )
              .join("")}
          </div>
        </article>

        <article class="panel col-span-6">
          <h3 class="panel-title">Duração &amp; Ações de Preview</h3>
          <div>
            <div style="display:flex;justify-content:space-between;margin-bottom:4px;">
              <span style="font-size:var(--text-xs);">Tempo de exposição do toast</span>
              <span id="cfg-notif-dur-val" class="mono" style="font-size:var(--text-xs);color:var(--accent);">${(Number(p.notifDurationMs || 5200) / 1000).toFixed(1)}s</span>
            </div>
            <input id="cfg-notif-dur" type="range" min="2500" max="10000" step="500" value="${p.notifDurationMs || 5200}" style="width:100%;">
          </div>
          <button type="button" id="cfg-test-jarvis-notif" class="btn btn-sm btn-primary">Disparar Briefing Completo com Botões</button>
        </article>
      </section>
    `;
  }

  function renderDashboardTab(dc, dw) {
    const order = Array.isArray(dc.widgetOrder)
      ? dc.widgetOrder.filter((key) => key !== "focus" && key !== "notifications")
      : Object.keys(WIDGET_LABELS);
    return `
      <section class="grid-12">
        <article class="panel col-span-6">
          <header class="panel-head">
            <div>
              <h2 class="panel-title">Card de Boas-Vindas &amp; Saudação</h2>
              <p class="panel-sub">Reflete ao mesmo tempo no Dashboard e na Tela Inicial</p>
            </div>
            <a href="#dashboard" class="btn btn-sm btn-secondary">Ver no Dashboard</a>
          </header>
          <div style="display:grid;grid-template-columns:1fr 1fr;gap:10px;">
            <label><span class="kicker">MODO DA SAUDAÇÃO</span>
              <select id="cfg-dc-greeting-mode" class="field">
                <option value="auto" ${dc.greetingMode === "auto" ? "selected" : ""}>Automática (Bom dia/tarde/noite)</option>
                <option value="custom" ${dc.greetingMode === "custom" ? "selected" : ""}>Personalizada</option>
              </select>
            </label>
            <label><span class="kicker">TRATAMENTO / NOME</span>
              <input id="cfg-dc-operator" type="text" class="field" value="${esc(dc.operatorName || "Senhor")}">
            </label>
          </div>
          <label><span class="kicker">TEXTO PERSONALIZADO (QUANDO ATIVO)</span>
            <input id="cfg-dc-greeting-text" type="text" class="field" value="${esc(dc.customGreeting || "")}">
          </label>
          <label><span class="kicker">SUBTÍTULO TÁTICO DO CARD</span>
            <input id="cfg-dc-subtitle" type="text" class="field" value="${esc(dc.subtitle || "")}">
          </label>

          <span class="kicker">ESTILO VISUAL DO CARD DE BOAS-VINDAS</span>
          <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;">
            ${DASH_WELCOME_VARIANTS.map(
              (v) => `
              <button type="button" data-pick-dc-wstyle="${esc(v.id)}" class="panel-quiet panel-selectable ${dc.welcomeStyle === v.id ? "selected" : ""}" style="text-align:left;">
                <div style="display:flex;justify-content:space-between;align-items:center;">
                  <strong style="font-size:var(--text-xs);">${esc(v.name)}</strong>
                  <span class="badge ${dc.welcomeStyle === v.id ? "badge-accent" : ""}">${esc(v.tag)}</span>
                </div>
                <small style="color:var(--text-soft);">${esc(v.desc)}</small>
              </button>`
            ).join("")}
          </div>
        </article>

        <article class="panel col-span-6">
          <h3 class="panel-title">Layout &amp; Conteúdo do Dashboard</h3>
          <span class="kicker">DISPOSIÇÃO DOS CARDS</span>
          <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;">
            ${DASH_LAYOUTS.map(
              (l) => `
              <button type="button" data-pick-dc-layout="${esc(l.id)}" class="panel-quiet panel-selectable ${dc.layout === l.id ? "selected" : ""}" style="text-align:left;">
                <div style="display:flex;justify-content:space-between;align-items:center;">
                  <strong style="font-size:var(--text-xs);">${esc(l.name)}</strong>
                  <span class="badge ${dc.layout === l.id ? "badge-accent" : ""}">${esc(l.tag)}</span>
                </div>
                <small style="color:var(--text-soft);">${esc(l.desc)}</small>
              </button>`
            ).join("")}
          </div>
          <h3 class="panel-title" style="margin-top:14px;">Comparação dos layouts com o mesmo conteúdo</h3>
          <div class="studio-card-grid">
            ${DASH_LAYOUTS.map((layout) => `
              <article class="panel-quiet studio-card" aria-label="Preview ${esc(layout.name)}">
                <strong>${esc(layout.name)}</strong>
                <div class="dash-grid dash-layout-${esc(layout.id)}" style="--space-4:4px;gap:4px;margin-top:8px;">
                  <div class="panel dash-welcome-panel" style="padding:8px;min-height:32px;font-size:9px">O.R.O.S. · Bom dia, Senhor</div>
                  <div class="panel" style="padding:8px;min-height:32px;font-size:9px">Resumo · 12 tarefas</div>
                  <div class="panel" style="padding:8px;min-height:32px;font-size:9px">Telemetria · CPU 24%</div>
                  <div class="panel" style="padding:8px;min-height:32px;font-size:9px">Projetos · 3 ativos</div>
                </div>
                <small>${esc(layout.desc)}</small>
              </article>`).join("")}
          </div>
          <p class="panel-sub"><strong>Leitura comparativa:</strong> 1/2/3 colunas controlam diretamente a densidade; Hero 100% destaca a saudação; Grade Simétrica fixa a divisão 6+6; Cockpit privilegia saudação 7+5; Densidade Alta reduz espaçamentos. Cockpit e Grade Simétrica compartilham a mesma grade base e diferem principalmente na proporção da saudação. Sugestão para avaliação: manter temporariamente Cockpit, Grade Simétrica e Hero; considerar consolidar Densidade Alta com espaçamento avançado; manter 1/2/3 colunas como opções explícitas. Nenhum layout foi removido.</p>

          <span class="kicker">ESTILO DOS BLOCOS DO DASHBOARD</span>
          <div class="chip-row">
            ${DASH_BLOCK_STYLES.map(
              (bs) => `<button type="button" data-pick-dc-bstyle="${esc(bs.id)}" class="chip ${(dc.blockStyle || "default") === bs.id ? "active" : ""}">${esc(bs.name)}</button>`
            ).join("")}
          </div>

          <span class="kicker">ELEMENTOS DENTRO DO CARD DE BOAS-VINDAS</span>
          <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;">
            ${[
              ["showCoreInWelcome", "Núcleo 3D no Card"],
              ["showClock", "Relógio Ao Vivo"],
              ["showBriefingStats", "Badges de Briefing"],
              ["showQuickCommand", "Ordem Rápida (Input)"],
              ["showQuickActions", "Atalhos de Imersão/Focus"],
              ["showSystemBadges", "Badges da Barra Superior"],
            ]
              .map(
                ([k, lbl]) => `
              <label class="panel-quiet" style="display:flex;justify-content:space-between;align-items:center;font-size:var(--text-xs);cursor:pointer;">
                <span>${esc(lbl)}</span>
                <input type="checkbox" data-dc-toggle="${k}" ${dc[k] !== false ? "checked" : ""}>
              </label>`
              )
              .join("")}
          </div>
        </article>
      </section>

      <section class="panel">
        <header class="panel-head">
          <div>
            <h3 class="panel-title">Ordem e Visibilidade dos Widgets</h3>
            <p class="panel-sub">Ative ou reordene os módulos exatamente na sequência desejada</p>
          </div>
          <button type="button" id="cfg-reset-widget-order" class="btn btn-sm btn-ghost">Resetar Ordem</button>
        </header>
        <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:8px;">
          ${order
            .map(
              (key, idx) => `
            <div class="widget-order-row">
              <label style="display:flex;align-items:center;gap:10px;font-size:var(--text-xs);font-weight:600;cursor:pointer;">
                <input type="checkbox" data-dw-toggle="${key}" ${dw[key] !== false ? "checked" : ""}>
                <span class="mono" style="color:var(--text-muted);">${String(idx + 1).padStart(2, "0")}.</span>
                <span>${esc(WIDGET_LABELS[key] || key)}</span>
              </label>
              <div class="chip-row">
                <button type="button" class="icon-btn" data-widget-move="${key}:up" ${idx === 0 ? "disabled" : ""} title="Subir">
                  <span class="material-symbols-outlined" style="font-size:16px;">arrow_upward</span>
                </button>
                <button type="button" class="icon-btn" data-widget-move="${key}:down" ${idx === order.length - 1 ? "disabled" : ""} title="Descer">
                  <span class="material-symbols-outlined" style="font-size:16px;">arrow_downward</span>
                </button>
              </div>
            </div>`
            )
            .join("")}
        </div>
      </section>
    `;
  }

  function renderAccessibilityTab(p) {
    return `
      <section class="grid-12">
        <article class="panel col-span-7">
          <h2 class="panel-title">Acessibilidade Visual &amp; Cognitiva (100% Real)</h2>
          <p class="panel-sub">Cada opção abaixo modifica instantaneamente tokens, contraste, foco e ergonomia</p>
          <div style="display:flex;flex-direction:column;gap:8px;">
            <label class="a11y-row" style="cursor:pointer;">
              <span><strong>Alto Contraste</strong><br><small style="color:var(--text-soft);">Texto em contraste máximo, bordas 1.5px e divisórias nítidas</small></span>
              <input id="cfg-high-contrast" type="checkbox" ${p.highContrast ? "checked" : ""}>
            </label>
            <label class="a11y-row" style="cursor:pointer;">
              <span><strong>Reduzir Movimento</strong><br><small style="color:var(--text-soft);">Congela transições, fundos e animações para menor estímulo visual</small></span>
              <input id="cfg-reduced-motion" type="checkbox" ${p.reducedMotion ? "checked" : ""}>
            </label>
            <label class="a11y-row" style="cursor:pointer;">
              <span><strong>Reduzir Transparências (Superfícies Sólidas)</strong><br><small style="color:var(--text-soft);">Remove desfoques (blur) e torna painéis e toasts totalmente opacos</small></span>
              <input id="cfg-reduce-transparency" type="checkbox" ${p.reduceTransparency ? "checked" : ""}>
            </label>
            <label class="a11y-row" style="cursor:pointer;">
              <span><strong>Foco de Teclado Reforçado</strong><br><small style="color:var(--text-soft);">Contorno de 3px + halo luminoso ao navegar com Tab</small></span>
              <input id="cfg-enhanced-focus" type="checkbox" ${p.enhancedFocus ? "checked" : ""}>
            </label>
            <label class="a11y-row" style="cursor:pointer;">
              <span><strong>Tipografia de Leitura Confortável</strong><br><small style="color:var(--text-soft);">Aumenta entrelinha (1.72) e espaçamento entre letras e palavras</small></span>
              <input id="cfg-readable-typo" type="checkbox" ${p.readableTypography ? "checked" : ""}>
            </label>
            <label class="a11y-row" style="cursor:pointer;">
              <span><strong>Alvos Táteis Ampliados (44px)</strong><br><small style="color:var(--text-soft);">Botões, chips e itens da barra lateral maiores para clique preciso</small></span>
              <input id="cfg-large-targets" type="checkbox" ${p.largeTargets ? "checked" : ""}>
            </label>
          </div>
        </article>

        <article class="panel col-span-5">
          <h3 class="panel-title">Daltonismo, Movimento &amp; Som Web Audio</h3>
          <label><span class="kicker">FILTRO DE DALTONISMO (SVG MATRIX)</span>
            <select id="cfg-colorblind" class="field">
              <option value="none" ${p.colorblindMode === "none" ? "selected" : ""}>Desativado (Visão padrão)</option>
              <option value="protanopia" ${p.colorblindMode === "protanopia" ? "selected" : ""}>Protanopia (Vermelho reduzido)</option>
              <option value="deuteranopia" ${p.colorblindMode === "deuteranopia" ? "selected" : ""}>Deuteranopia (Verde reduzido)</option>
              <option value="tritanopia" ${p.colorblindMode === "tritanopia" ? "selected" : ""}>Tritanopia (Azul-Amarelo)</option>
              <option value="achromatopsia" ${p.colorblindMode === "achromatopsia" ? "selected" : ""}>Acromatopsia (Escala de cinza)</option>
            </select>
          </label>

          <label><span class="kicker">INTENSIDADE DAS ANIMAÇÕES DE TELA</span>
            <select id="cfg-anim-level" class="field">
              <option value="off" ${p.animLevel === "off" ? "selected" : ""}>Desligado</option>
              <option value="subtle" ${p.animLevel === "subtle" ? "selected" : ""}>Sutil (Rápido)</option>
              <option value="normal" ${p.animLevel === "normal" ? "selected" : ""}>Normal (Equilibrado)</option>
              <option value="vivid" ${p.animLevel === "vivid" ? "selected" : ""}>Vívido (Expressivo)</option>
            </select>
          </label>

          <label class="a11y-row" style="cursor:pointer;">
            <span><strong>Efeitos de Escrita &amp; Decodificação (Typewriter / Scramble)</strong><br><small style="color:var(--text-soft);">Digitação viva, apagar/redigitar e decodificação HUD nos títulos</small></span>
            <input id="cfg-text-effects" type="checkbox" ${p.textEffects !== false ? "checked" : ""}>
          </label>

          <label class="a11y-row" style="cursor:pointer;">
            <span><strong>Feedback Sonoro (Web Audio API)</strong><br><small style="color:var(--text-soft);">Tons sintetizados locais em cliques, notificações e boot</small></span>
            <input id="cfg-sound-feedback" type="checkbox" ${p.soundFeedback ? "checked" : ""}>
          </label>

          <div>
            <div style="display:flex;justify-content:space-between;margin-bottom:4px;">
              <span style="font-size:var(--text-xs);">Volume dos Efeitos Sonoros</span>
              <span id="cfg-sound-vol-val" class="mono" style="font-size:var(--text-xs);color:var(--accent);">${p.soundVolume ?? 55}%</span>
            </div>
            <input id="cfg-sound-volume" type="range" min="10" max="100" step="5" value="${p.soundVolume ?? 55}" style="width:100%;">
          </div>

          <div class="chip-row">
            <button type="button" id="cfg-test-sound-boot" class="btn btn-sm btn-secondary">Testar Som de Boot</button>
            <button type="button" id="cfg-test-sound-notif" class="btn btn-sm">Testar Chime</button>
            <button type="button" id="cfg-open-anim-vault" class="btn btn-sm btn-primary">Abrir Acervo de Animações</button>
          </div>
        </article>
      </section>
    `;
  }

  function renderSystemTab(p) {
    const voices = voiceStatus?.tts?.voices || [];
    const activeVoice = voiceStatus?.active_voice_config?.voice_id || currentTtsVoice || p.ttsVoice || "";
    const activeRate = voiceStatus?.active_voice_config?.speech_rate ?? p.speechRate;
    const asrEngine = voiceStatus?.stt?.engine || p.asrEngine || "nemotron";
    const rt = routingState?.routing || {};
    const voiceProfile = rt.voice_profile || p.realtimeVoiceProfile || "hybrid";
    const execMode = rt.execution_mode || (p.aiMode === "local" ? "local" : "cloud");
    const localProv = rt.local_provider || (p.aiProvider === "llamacpp" ? "llama_cpp" : "local");
    const localModel = rt.local_model || "auto";
    const cloudStrategy = rt.cloud_strategy || "litellm_auto";
    const cloudProviders = routingState?.cloud_providers || [];
    const selectedCloudProvider = rt.cloud_provider || (cloudProviders.find((cp) => cp.has_active_key)?.provider_id || cloudProviders[0]?.provider_id || "");
    const activeCloudObj = cloudProviders.find((cp) => cp.provider_id === selectedCloudProvider) || null;
    const suggestedCloudModels = activeCloudObj?.models || [];
    const cloudModel = rt.cloud_model || suggestedCloudModels[0] || "";
    const allowFallback = rt.allow_local_fallback !== false;
    const localModels = routingState?.local_models || [];
    const litellmCandidates = routingState?.litellm_candidates || [];
    const litellmReady = Boolean(routingState?.litellm_ready);
    const routeBadge = execMode === "local"
      ? `LOCAL · ${localModel === "auto" ? (routingState?.ollama_installed?.[0] || "auto") : localModel}`
      : cloudStrategy === "fixed" && selectedCloudProvider && cloudModel
        ? `NUVEM · ${selectedCloudProvider}:${cloudModel}`
        : `NUVEM · LITELLM AUTO${litellmReady ? "" : " (SEM CHAVE)"}`;

    return `
      <section class="grid-12">
        <article class="panel col-span-5">
          <div class="panel-head">
            <div>
              <h2 class="panel-title">Voz do O.R.O.S. (PipeWire)</h2>
              <p class="panel-sub">Voz neural Edge, modelos Piper locais e provedores configurados</p>
            </div>
            <button type="button" id="cfg-test-voice" class="btn btn-sm">Testar Voz</button>
          </div>
          <select id="cfg-voice-profile" class="field">
            ${voices.length
              ? voices.map((voice) => `<option value="${esc(voice.id)}" ${activeVoice === voice.id ? "selected" : ""} ${voice.configured === false ? "disabled" : ""}>${esc(voice.label || voice.id)}${voice.configured === false ? " · configure API" : ""}</option>`).join("")
              : `<option value="${esc(activeVoice)}">${activeVoice ? esc(activeVoice) : "Carregando catálogo de vozes…"}</option>`}
          </select>
          <span class="panel-sub">${voiceStatus?.tts?.active_voice ? `Ativa: ${esc(voiceStatus.tts.active_voice)}` : "Conectando ao catálogo de vozes…"}</span>
          <h3 class="panel-title" style="font-size:var(--text-sm);margin:12px 0 0;">Voz em tempo real</h3>
          <div class="grid-2" style="gap:8px;">
            <label class="field-label">Perfil de IA da Voz
              <select id="voice-profile-select" class="field" aria-label="Perfil de IA da Voz">
                <option value="local" ${voiceProfile === "local" ? "selected" : ""}>Local (Ollama)</option>
                <option value="hybrid" ${voiceProfile === "hybrid" ? "selected" : ""}>Híbrido (Nuvem LiteLLM)</option>
              </select>
            </label>
            <label class="field-label">Idioma de entrada
              <select id="voice-language-select" class="field" aria-label="Idioma de entrada">
                <option value="auto" ${(p.realtimeVoiceLanguage || "auto") === "auto" ? "selected" : ""}>Detectar automaticamente</option>
                <option value="pt" ${p.realtimeVoiceLanguage === "pt" ? "selected" : ""}>Português (Brasil)</option>
                <option value="en" ${p.realtimeVoiceLanguage === "en" ? "selected" : ""}>English</option>
              </select>
            </label>
            <label class="field-label">Motor de reconhecimento (STT local)
              <select id="asr-engine-select" class="field" aria-label="Motor de reconhecimento">
                <option value="nemotron" ${asrEngine === "nemotron" ? "selected" : ""}>Nemotron 0.6B Streaming (padrão · local)</option>
                <option value="faster-whisper" ${asrEngine === "faster-whisper" ? "selected" : ""}>Faster-Whisper (alternativo · local)</option>
              </select>
              <small class="field-hint">${asrEngine === "nemotron" ? "Nemotron 0.6B ativo com streaming cache-aware no worker local." : "Usando Faster-Whisper como fallback local."}</small>
            </label>
            <label class="field-label">Modelo Faster-Whisper
              <select id="stt-model-select" class="field" aria-label="Modelo Faster-Whisper" ${asrEngine === "nemotron" ? "disabled" : ""}>
                <option value="base" ${(p.sttModel || "base") === "base" ? "selected" : ""}>Whisper base</option>
                <option value="small" ${p.sttModel === "small" ? "selected" : ""}>Whisper small</option>
              </select>
              <small class="field-hint">${asrEngine === "nemotron" ? "Inativo enquanto Nemotron 0.6B estiver selecionado." : "Tamanho usado quando Faster-Whisper estiver ativo."}</small>
            </label>
            <label class="field-label">Microfone
              <select id="voice-input-device" class="field" aria-label="Microfone"><option value="">Padrão do sistema</option></select>
            </label>
            <label class="field-label">Saída de áudio
              <select id="voice-output-device" class="field" aria-label="Saída de áudio"><option value="">Padrão do sistema</option></select>
            </label>
          </div>
          <div style="display:flex;justify-content:space-between;align-items:center;">
            <span style="font-size:var(--text-xs);">Velocidade de fala (<span id="cfg-speech-val">${activeRate}</span>x)</span>
            <input id="cfg-speech-rate" type="range" min="0.8" max="1.4" step="0.1" value="${activeRate}" style="width:140px;">
          </div>
          <label style="display:flex;justify-content:space-between;font-size:var(--text-xs);cursor:pointer;">
            <span>Wake word ("OROS") via oros-wake.service</span>
            <input id="cfg-wake-word" type="checkbox" ${p.wakeWord ? "checked" : ""}>
          </label>
        </article>

        <article class="panel col-span-7">
          <div class="panel-head">
            <div>
              <h2 class="panel-title">Roteamento de Inteligência Artificial</h2>
              <p class="panel-sub">Escolha execução local (Ollama / llama.cpp) ou nuvem via LiteLLM</p>
            </div>
            <span class="badge ${execMode === "cloud" ? (litellmReady ? "badge-success" : "badge-warning") : "badge-accent"}">${esc(routeBadge)}</span>
          </div>
          <div style="display:grid;grid-template-columns:1fr 1fr;gap:10px;">
            <label class="panel-quiet" style="display:flex;gap:8px;align-items:flex-start;cursor:pointer;">
              <input type="radio" name="cfg-ai-mode" value="local" ${execMode === "local" ? "checked" : ""}>
              <span><strong style="font-size:var(--text-xs);display:block;">Local (Offline)</strong><small style="color:var(--text-soft);">Executa apenas no modelo local escolhido</small></span>
            </label>
            <label class="panel-quiet" style="display:flex;gap:8px;align-items:flex-start;cursor:pointer;">
              <input type="radio" name="cfg-ai-mode" value="cloud" ${execMode === "cloud" ? "checked" : ""}>
              <span><strong style="font-size:var(--text-xs);display:block;">Nuvem (LiteLLM)</strong><small style="color:var(--text-soft);">Usa grupos LiteLLM ou modelo cloud específico (teto US$ ${esc(String(rt.monthly_budget_usd ?? p.monthlyBudgetUsd ?? 10))}/mês)</small></span>
            </label>
          </div>
          ${execMode === "local" ? `
            <div style="display:grid;grid-template-columns:1fr 1fr;gap:10px;margin-top:10px;">
              <label class="field-label">Runtime Local
                <select id="cfg-ai-local-provider" class="field">
                  <option value="local" ${localProv === "local" ? "selected" : ""}>Ollama (127.0.0.1:11434)</option>
                  <option value="llama_cpp" ${localProv === "llama_cpp" ? "selected" : ""}>llama.cpp (CUDA sm_75)</option>
                </select>
              </label>
              <label class="field-label">Modelo Local
                <select id="cfg-ai-local-model" class="field">
                  <option value="auto" ${localModel === "auto" ? "selected" : ""}>Automático (melhor modelo instalado)</option>
                  ${localModels.map((m) => `<option value="${esc(m)}" ${localModel === m ? "selected" : ""}>${esc(m)}</option>`).join("")}
                </select>
                <small class="field-hint">${routingState?.ollama_ok ? `Ollama online (${(routingState.ollama_installed || []).length} modelo(s) instalado(s))` : "Ollama offline — usando catálogo/roteador local"}</small>
              </label>
            </div>
          ` : `
            <div style="display:grid;grid-template-columns:1fr;gap:10px;margin-top:10px;">
              <label class="field-label">Modo na Nuvem
                <select id="cfg-ai-cloud-strategy" class="field">
                  <option value="litellm_auto" ${cloudStrategy === "litellm_auto" ? "selected" : ""}>LiteLLM Automático (grupos e failover configurados)</option>
                  <option value="fixed" ${cloudStrategy === "fixed" ? "selected" : ""}>Modelo específico na nuvem (via LiteLLM)</option>
                </select>
              </label>
              ${cloudStrategy === "litellm_auto" ? `
                <div class="panel-quiet" style="padding:10px;">
                  <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:6px;">
                    <strong style="font-size:var(--text-xs);">Cadeia ativa do LiteLLM</strong>
                    <button type="button" id="cfg-open-intel-center" class="btn btn-sm btn-ghost">Gerenciar contas e chaves LiteLLM</button>
                  </div>
                  <div style="display:flex;gap:6px;flex-wrap:wrap;">
                    ${litellmCandidates.length
                      ? litellmCandidates.slice(0, 6).map((c) => `<span class="badge badge-secondary">${esc(c)}</span>`).join("")
                      : `<span class="badge badge-warning">Nenhuma chave cloud ativa encontrada — configure em Inteligência → Provedores</span>`}
                  </div>
                </div>
              ` : `
                <div style="display:grid;grid-template-columns:1fr 1fr;gap:10px;">
                  <label class="field-label">Provedor Cloud (LiteLLM)
                    <select id="cfg-ai-cloud-provider" class="field">
                      ${cloudProviders.length
                        ? cloudProviders.map((cp) => `<option value="${esc(cp.provider_id)}" ${selectedCloudProvider === cp.provider_id ? "selected" : ""}>${esc(cp.name)} (${cp.has_active_key ? "chave ativa" : "sem chave"})</option>`).join("")
                        : `<option value="">Nenhum provedor cloud cadastrado</option>`}
                    </select>
                  </label>
                  <label class="field-label">Modelo na Nuvem
                    <input id="cfg-ai-cloud-model" class="field mono" list="cfg-ai-cloud-models-list" value="${esc(cloudModel)}" placeholder="Ex.: openai/gpt-oss-20b">
                    <datalist id="cfg-ai-cloud-models-list">
                      ${suggestedCloudModels.map((m) => `<option value="${esc(m)}"></option>`).join("")}
                    </datalist>
                  </label>
                </div>
              `}
              <label style="display:flex;justify-content:space-between;font-size:var(--text-xs);cursor:pointer;">
                <span>Permitir fallback para modelo local se todos os provedores cloud falharem</span>
                <input id="cfg-ai-allow-fallback" type="checkbox" ${allowFallback ? "checked" : ""}>
              </label>
            </div>
          `}
          <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;margin-top:12px;">
            <small style="color:var(--text-soft);">Aplicado imediatamente ao Chat, Voz Realtime e Escuta Global.</small>
            <button type="button" id="cfg-ai-routing-save" class="btn btn-sm btn-primary" ${routingSaving ? "disabled" : ""}>${routingSaving ? "Salvando…" : "Salvar Roteamento de IA"}</button>
          </div>
        </article>
      </section>

      <section class="grid-12">
        <article class="panel col-span-8">
          <h2 class="panel-title">Caminhos Reais &amp; Armazenamento</h2>
          <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(230px,1fr));gap:10px;">
            <label><span class="kicker">VAULT OBSIDIAN</span><input data-path-key="pathVault" class="field mono" value="${esc(p.pathVault)}"></label>
            <label><span class="kicker">WORKSPACES DEV</span><input data-path-key="pathDev" class="field mono" value="${esc(p.pathDev)}"></label>
            <label><span class="kicker">LEARNED MEMORY (FTS5)</span><input data-path-key="pathMemory" class="field mono" value="${esc(p.pathMemory)}"></label>
            <label><span class="kicker">LOGS JSONL</span><input data-path-key="pathLogs" class="field mono" value="${esc(p.pathLogs)}"></label>
          </div>
        </article>

        <article class="panel col-span-4">
          <h2 class="panel-title">Autonomia &amp; Guardian</h2>
          <select id="cfg-autonomy" class="field">
            <option value="observer" ${p.autonomyLevel === "observer" ? "selected" : ""}>Observer (Somente propor)</option>
            <option value="collaborator" ${p.autonomyLevel === "collaborator" ? "selected" : ""}>Collaborator (P0-P2 + aprovação P3)</option>
            <option value="autonomous" ${p.autonomyLevel === "autonomous" ? "selected" : ""}>Autonomous (Com teto Guardian)</option>
          </select>
          <label style="display:flex;justify-content:space-between;font-size:var(--text-xs);cursor:pointer;">
            <span>Confirmar escrita no Vault (.trash seguro)</span>
            <input id="cfg-confirm-vault" type="checkbox" ${p.confirmVaultWrite ? "checked" : ""}>
          </label>
        </article>
      </section>
    `;
  }

  function renderSpectorTab() {
    const cfg = spectorCfgState || {
      enabled: true,
      auto_enrich_corporate: true,
      auto_deep_scan: false,
      free_sources_only: true,
      auto_outreach: false,
      enabled_sources: ["google_places", "browser_use_maps_fallback"],
      pricing: { hourly_cost_brl: null, target_margin_rate: null, proportional_tax_rate: null, configured: false },
      browser_use: { version: "0.13.11", chromium_path: null, available: false },
    };
    const gp = spectorGpState || { credential_configured: false, config: { enabled: false, licensing_authorized: false, distribution_mode: "adaptive" }, quota: null };
    const quota = gp.quota || { budget_brl: 0.0, safety_margin_percent: 5, next_reset_at: "", blocked_requests_count: 0, alerts: [], skus: [], circuit_breaker: { blocked: false } };
    const enabledSet = new Set(cfg.enabled_sources || []);
    const pricing = cfg.pricing || {};
    const bu = cfg.browser_use || { version: "0.13.11", available: false };
    const skus = (quota.skus || []).filter((s) => {
      if (spectorSkuFilter === "alert") return s.alert?.level && !["normal", "unlimited"].includes(s.alert.level);
      if (spectorSkuFilter === "blocked") return s.alert?.level === "blocked";
      return true;
    });

    return `${activeSection === "spector" ? `
      <section class="panel corner-tick">
        <div class="panel-head">
          <div>
            <h2 class="panel-title">SPECTOR — Config</h2>
            <p class="panel-sub">Google Places Zero-Cost, Browser Use ${esc(bu.version || "0.13.11")} (${bu.available ? "Chromium local pronto" : "indisponível"}) e precificação determinística.</p>
          </div>
          <span class="badge ${cfg.enabled ? "badge-success" : "badge-secondary"}">${cfg.enabled ? "Ativo" : "Desativado"}</span>
        </div>
        <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:10px;">
          <label class="panel-quiet" style="display:flex;justify-content:space-between;align-items:center;cursor:pointer;">
            <span>Google Places API (New)</span>
            <input type="checkbox" data-spector-src="google_places" ${enabledSet.has("google_places") ? "checked" : ""}>
          </label>
          <label class="panel-quiet" style="display:flex;justify-content:space-between;align-items:center;cursor:pointer;">
            <span>Browser Use 0.13.11 (Fallback)</span>
            <input type="checkbox" data-spector-src="browser_use_maps_fallback" ${enabledSet.has("browser_use_maps_fallback") ? "checked" : ""}>
          </label>
          <label class="panel-quiet" style="display:flex;justify-content:space-between;align-items:center;cursor:pointer;">
            <span>Base cadastral local (CNPJ)</span>
            <input type="checkbox" data-spector-src="cnpj_local" ${enabledSet.has("cnpj_local") ? "checked" : ""}>
          </label>
          <label class="panel-quiet" style="display:flex;justify-content:space-between;align-items:center;cursor:pointer;">
            <span>Enriquecimento automático</span>
            <input id="cfg-spector-auto-enrich" type="checkbox" ${cfg.auto_enrich_corporate !== false ? "checked" : ""}>
          </label>
          <label class="panel-quiet" style="display:flex;justify-content:space-between;align-items:center;cursor:pointer;">
            <span>Deep Scan automático</span>
            <input id="cfg-spector-deep-scan" type="checkbox" ${cfg.auto_deep_scan ? "checked" : ""}>
          </label>
          <label class="panel-quiet" style="display:flex;justify-content:space-between;align-items:center;cursor:pointer;">
            <span>Somente fontes gratuitas</span>
            <input id="cfg-spector-free-only" type="checkbox" ${cfg.free_sources_only !== false ? "checked" : ""}>
          </label>
          <label class="panel-quiet" style="display:flex;justify-content:space-between;align-items:center;cursor:pointer;">
            <span>Abordagem automática (exige revisão)</span>
            <input id="cfg-spector-auto-outreach" type="checkbox" ${cfg.auto_outreach ? "checked" : ""}>
          </label>
        </div>
        <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:10px;margin-top:12px;">
          <label class="panel-quiet">
            <span class="kicker">CUSTO-HORA (R$)</span>
            <input id="cfg-spector-hourly-cost" type="number" step="0.01" min="0.01" class="field mono" placeholder="Ex: 120.00" value="${esc(pricing.hourly_cost_brl ?? "")}">
          </label>
          <label class="panel-quiet">
            <span class="kicker">MARGEM DESEJADA (0–0.99)</span>
            <input id="cfg-spector-margin-rate" type="number" step="0.01" min="0" max="0.99" class="field mono" placeholder="Ex: 0.30" value="${esc(pricing.target_margin_rate ?? "")}">
          </label>
          <label class="panel-quiet">
            <span class="kicker">TRIBUTOS (0–0.99)</span>
            <input id="cfg-spector-tax-rate" type="number" step="0.01" min="0" max="0.99" class="field mono" placeholder="Ex: 0.10" value="${esc(pricing.proportional_tax_rate ?? "")}">
          </label>
        </div>
        <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;margin-top:10px;flex-wrap:wrap;">
          <span class="badge ${pricing.configured ? "badge-success" : "badge-secondary"}">${pricing.configured ? "Precificação configurada" : "pending_configuration"}</span>
          <button type="button" id="cfg-spector-save" class="btn btn-sm btn-primary">Salvar Config SPECTOR</button>
        </div>
      </section>` : ""}

      ${activeSection === "contas" ? `<section class="panel" style="margin-top:12px;">
        <div class="panel-head">
          <div>
            <h2 class="panel-title">Google Places API — Controle Financeiro Zero-Cost</h2>
            <p class="panel-sub">Orçamento R$ 0,00 · Margem ${esc(String(quota.safety_margin_percent ?? 5))}% · Próxima renovação (PT): ${esc(quota.next_reset_at ? quota.next_reset_at.slice(0, 10) : "—")}</p>
          </div>
          <span class="badge ${quota.circuit_breaker?.blocked ? "badge-danger" : "badge-accent"}">${quota.circuit_breaker?.blocked ? "Circuit Breaker Bloqueado" : "Zero-Cost Mode Ativo"}</span>
        </div>

        <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:10px;margin-bottom:12px;">
          <label class="panel-quiet" style="display:flex;justify-content:space-between;align-items:center;cursor:pointer;">
            <span>Ativar Google Places</span>
            <input id="cfg-gp-enabled" type="checkbox" ${gp.config?.enabled ? "checked" : ""}>
          </label>
          <label class="panel-quiet" style="display:flex;justify-content:space-between;align-items:center;cursor:pointer;">
            <span>Autorização explícita do operador (não é comprovação jurídica)</span>
            <input id="cfg-gp-licensed" type="checkbox" ${gp.config?.licensing_authorized ? "checked" : ""}>
          </label>
          <label class="panel-quiet" style="display:flex;justify-content:space-between;align-items:center;cursor:pointer;">
            <span>Conta Google Maps de uso exclusivo do SPECTOR (declaração do operador)</span>
            <input id="cfg-gp-exclusive" type="checkbox" ${gp.config?.exclusive_billing_declared ? "checked" : ""}>
          </label>
          <label class="panel-quiet">
            <span class="kicker">DISTRIBUIÇÃO</span>
            <select id="cfg-gp-mode" class="field">
              <option value="adaptive" ${gp.config?.distribution_mode !== "intensive" ? "selected" : ""}>Distribuído (Adaptativo)</option>
              <option value="intensive" ${gp.config?.distribution_mode === "intensive" ? "selected" : ""}>Intensivo (Mensal)</option>
            </select>
          </label>
          <label class="panel-quiet">
            <span class="kicker">CHAVE API (${gp.credential_configured ? "CONFIGURADA" : "AUSENTE"})</span>
            <input id="cfg-gp-apikey" type="password" class="field mono" placeholder="Substituir chave cifrada (opcional)">
          </label>
        </div>
        <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:10px;">
          <div class="chip-row">
            <button type="button" class="btn btn-sm ${spectorSkuFilter === "all" ? "btn-primary" : ""}" data-gp-sku-filter="all">Todas (${(quota.skus || []).length})</button>
            <button type="button" class="btn btn-sm ${spectorSkuFilter === "alert" ? "btn-primary" : ""}" data-gp-sku-filter="alert">Em alerta</button>
            <button type="button" class="btn btn-sm ${spectorSkuFilter === "blocked" ? "btn-primary" : ""}" data-gp-sku-filter="blocked">Bloqueadas</button>
            <span class="mono" style="font-size:11px;color:var(--text-soft);">Bloqueios: ${esc(String(quota.blocked_requests_count ?? 0))}</span>
          </div>
          <button type="button" id="cfg-gp-save" class="btn btn-sm btn-primary" ${spectorGpState ? "" : "disabled"}>Salvar Google Places</button>
        </div>

        <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:8px;">
          ${skus.map((s) => {
            const capTxt = s.internal_limit === null || s.internal_limit === undefined ? "∞" : String(s.internal_limit);
            const badge = s.alert?.level === "blocked" ? "Bloqueado · Fallback automático" : (s.alert?.level || "normal");
            return `
              <div class="panel-quiet" style="padding:8px 10px;">
                <div style="display:flex;justify-content:space-between;gap:6px;align-items:center;">
                  <strong style="font-size:12px;">${esc(s.display_name)}</strong>
                  <span class="badge">${esc(badge)}</span>
                </div>
                <div class="mono" style="font-size:11px;color:var(--text-soft);margin-top:4px;">${esc(String(s.committed ?? 0))} / ${esc(capTxt)} (${esc(s.category)})</div>
              </div>
            `;
          }).join("")}
        </div>
      </section>` : ""}
    `;
  }

  async function loadSpectorConfigAndQuota() {
    try {
      const [cfgRes, gpRes] = await Promise.all([
        apiGet("/api/spector/config").catch(() => null),
        apiGet("/api/spector/google-places/quota").catch(() => null),
      ]);
      if (configDisposed) return;
      if (cfgRes?.config) spectorCfgState = cfgRes.config;
      if (gpRes?.quota) {
        spectorGpState = gpRes;
        const alerts = gpRes.quota.alerts || [];
        if (alerts.length && Array.isArray(store.state.pulseEvents)) {
          alerts.slice(0, 3).forEach((al) => {
            const id = `gp-${al.sku_key}-${al.level}`;
            if (!store.state.pulseEvents.some((ev) => ev.id === id)) {
              store.state.pulseEvents.unshift({
                id,
                source: "SPECTOR",
                title: `Google Places ${al.display_name}: ${al.percent}%`,
                status: al.level,
                ts: new Date().toLocaleTimeString(),
              });
            }
          });
          store.notify?.("pulse");
        }
      }
      if (["spector", "contas"].includes(activeSection)) draw();
    } catch {
      // ignore offline load failure
    }
  }

  async function loadIntelligenceRouting() {
    try {
      const res = await apiGet("/api/intelligence/routing");
      if (configDisposed || !res?.ok) return;
      routingState = res;
      const rt = res.routing || {};
      store.updatePrefs({
        aiMode: rt.execution_mode || "cloud",
        aiProvider: rt.execution_mode === "local" ? (rt.local_provider === "llama_cpp" ? "llamacpp" : "ollama-local") : "litellm",
        realtimeVoiceProfile: rt.voice_profile || (rt.execution_mode === "local" ? "local" : "hybrid"),
      });
      if (activeSection === "sistema") draw();
    } catch {
      // ignore offline load failure
    }
  }

  async function loadIntelligenceSection(sec) {
    try {
      if (sec === "providers") {
        const data = await apiGet("/api/intelligence/providers");
        const voiceLlm = await apiGet("/api/intelligence/voice-llm").catch(() => ({}));
        container.querySelector("#intel-providers-list").innerHTML = renderIntelligenceProviders(data.providers || [], voiceLlm);
      } else if (sec === "models") {
        const data = await apiGet("/api/intelligence/models");
        container.querySelector("#intel-models-list").innerHTML = renderIntelligenceModels(data.routing_groups || {});
      } else if (sec === "routing") {
        const data = await apiGet("/api/intelligence/routing");
        const rt = data.routing || {};
        container.querySelector("#intel-routing-list").innerHTML = `
          <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;">
            <div>
              <strong>Modo ativo: ${esc(rt.execution_mode === "local" ? "Local" : "Nuvem (LiteLLM)")}</strong>
              <p style="font-size:var(--text-xs);color:var(--text-soft);margin:4px 0 0;">Estratégia: ${esc(rt.cloud_strategy || "litellm_auto")} · Modelo local: ${esc(rt.local_model || "auto")}</p>
            </div>
            <div style="display:flex;gap:6px;flex-wrap:wrap;">
              ${(data.litellm_candidates || []).map((c) => `<span class="badge badge-secondary">${esc(c)}</span>`).join("")}
            </div>
          </div>
        `;
      } else if (sec === "usage") {
        const data = await apiGet("/api/intelligence/usage");
        container.querySelector("#intel-usage-list").innerHTML = renderIntelligenceUsage(data.usage || {});
      } else if (sec === "health") {
        const data = await apiGet("/api/intelligence/health");
        container.querySelector("#intel-usage-list").innerHTML = renderIntelligenceHealth(data.providers || []);
      }
    } catch (e) {
      container.querySelector(`#intel-${sec}-list`)?.insertAdjacentHTML("beforeend", `<p style="color:var(--error);">Erro ao carregar: ${esc(String(e))}</p>`);
    }
  }

  function renderIntelligenceProviders(providers, selection = {}) {
    if (!providers.length) return '<p class="intel-empty-providers">Nenhum provedor adicionado. Clique em + Provedor para escolher no catálogo.</p>';
    return `
      <section class="intel-voice-route" aria-label="Roteamento do LLM da voz">
        <div class="intel-voice-route-head"><div><strong>LLM da voz via API</strong><p>Reconhecimento e síntese de voz locais. Selecione o provedor e o modelo para as respostas.</p></div><span class="badge ${selection.profile === "hybrid" ? "badge-accent" : "badge-secondary"}">${selection.profile === "hybrid" ? "API ativa" : "LLM local"}</span></div>
        <div class="intel-voice-route-controls">
          <label class="intel-field">Provedor<select id="intel-voice-provider" class="field">${providers.filter((p) => p.type === "cloud").map((p) => `<option value="${esc(p.provider_id)}" ${selection.api_provider === p.provider_id ? "selected" : ""}>${esc(p.name)} (${esc(p.provider_id)})</option>`).join("")}</select></label>
          <label class="intel-field">Modelo<input id="intel-voice-model" class="field" value="${esc(selection.api_model || "")}" placeholder="Ex.: gpt-4o-mini"></label>
          <button type="button" id="intel-voice-activate" class="btn btn-primary">Ativar por API</button>
        </div>
      </section>
      <div class="intel-provider-grid">
        ${providers.map((p) => `
          <article class="intel-provider-card">
            <div class="intel-provider-head"><div><strong>${esc(p.name)}</strong><span class="intel-provider-id">${esc(p.provider_id)}</span></div><span class="badge ${p.status === "available" ? "badge-accent" : "badge-secondary"}">${esc(p.status)}</span></div>
            <div class="intel-provider-meta">${esc(p.type)} · LiteLLM: ${esc(p.litellm_provider || p.provider_id)} · prioridade ${p.priority}</div>
            <button type="button" class="btn btn-sm btn-ghost intel-edit-toggle" data-intel-edit-provider="${esc(p.provider_id)}">Editar informações</button>
            <form class="intel-edit-form" data-intel-edit-form="${esc(p.provider_id)}" hidden>
              <label class="intel-field">Nome<input class="field" name="name" value="${esc(p.name)}" maxlength="100" required></label>
              <label class="intel-field">Tipo<select class="field" name="type"><option value="cloud" ${p.type === "cloud" ? "selected" : ""}>Cloud</option><option value="local" ${p.type === "local" ? "selected" : ""}>Local</option></select></label>
              <label class="intel-field">Endpoint<input class="field" name="endpoint" value="${esc(p.endpoint || "")}" placeholder="URL opcional"></label>
              <label class="intel-field">Status<select class="field" name="status"><option value="available" ${p.status === "available" ? "selected" : ""}>Disponível</option><option value="unavailable" ${p.status === "unavailable" ? "selected" : ""}>Indisponível</option><option value="disabled" ${p.status === "disabled" ? "selected" : ""}>Desativado</option></select></label>
              <label class="intel-field">Prioridade<input class="field" name="priority" type="number" min="-100" max="1000" value="${Number(p.priority)}"></label>
              <div class="intel-edit-actions"><button type="button" class="btn btn-sm btn-ghost" data-intel-cancel-edit>Cancelar</button><button type="submit" class="btn btn-sm btn-primary">Salvar alterações</button></div>
            </form>
            <div class="intel-credentials">${(p.credentials || []).map((c) => `<div class="intel-credential"><div class="intel-credential-info"><code>${esc(c.masked_key)}</code><span class="badge ${c.is_active ? "badge-accent" : "badge-secondary"}">${esc(c.auth_state)}</span></div><div class="intel-credential-actions"><button type="button" class="btn btn-sm btn-ghost" data-intel-validate-key="${esc(c.credential_id)}" data-provider="${esc(p.litellm_provider || p.provider_id)}">Testar</button><button type="button" class="btn btn-sm btn-ghost" data-intel-toggle-key="${esc(c.credential_id)}" data-active="${c.is_active ? "0" : "1"}">${c.is_active ? "Desativar" : "Ativar"}</button></div></div>`).join("") || "<span class='intel-no-credentials'>Nenhuma chave cadastrada</span>"}</div>
            <div class="intel-key-form"><input type="password" class="field" autocomplete="new-password" data-intel-key-input="${esc(p.provider_id)}" placeholder="Cole a chave de API" aria-label="Chave de ${esc(p.name)}"><button type="button" class="btn btn-sm btn-secondary" data-intel-add-key="${esc(p.provider_id)}">Salvar chave</button></div>
          </article>
        `).join("")}
      </div>
    `;
  }

  function renderProviderCatalog(providers) {
    return `<div class="intel-catalog-head"><div><strong>Adicionar provedor</strong><p>Escolha um provedor com as configurações padrão do LiteLLM. Você poderá editar os dados depois.</p></div><button type="button" class="btn btn-sm btn-ghost" data-intel-close-catalog>Fechar</button></div>
      <div class="intel-catalog-grid">${providers.map((p) => `<article class="intel-catalog-card"><div><strong>${esc(p.name)}</strong><span>${esc(p.provider_id)}${p.added_count ? ` · ${p.added_count} adicionado${p.added_count > 1 ? "s" : ""}` : ""}</span></div><button type="button" class="btn btn-sm ${p.added ? "btn-secondary" : "btn-primary"}" data-intel-pick-provider="${esc(p.provider_id)}">${p.added ? "Adicionar outro" : "Adicionar"}</button></article>`).join("")}</div>
      <form id="intel-custom-provider-form" class="intel-custom-provider"><strong>Outro provedor LiteLLM</strong><div class="intel-custom-fields"><input class="field" name="provider_id" placeholder="Prefixo LiteLLM" required><input class="field" name="name" placeholder="Nome" required><input class="field" name="endpoint" placeholder="Endpoint opcional"></div><button type="submit" class="btn btn-sm btn-secondary">Adicionar personalizado</button></form>`;
  }

  function renderIntelligenceModels(groups) {
    const order = ["oros-primary", "oros-fast", "oros-reasoning", "oros-backup", "oros-local"];
    return `
      <div class="intel-grid">
        ${order.map((gid) => {
          const models = groups[gid] || [];
          const labels = { "oros-primary": "Conversação padrão", "oros-fast": "Respostas rápidas", "oros-reasoning": "Raciocínio", "oros-backup": "Alternativos", "oros-local": "Local" };
          return `<div class="intel-card"><strong>${labels[gid]}</strong> <span style="font-size:var(--text-xs);color:var(--text-soft);">(${gid})</span><br>${models.map((m) => `<span class="badge badge-secondary">${esc(m)}</span>`).join(" ") || "<span style='color:var(--text-soft);'>sem modelos</span>"}</div>`;
        }).join("")}
      </div>
    `;
  }

  function renderIntelligenceUsage(usage) {
    return `
      <table class="intel-table">
        <thead><tr><th>Métrica</th><th>Valor</th><th>Nota</th></tr></thead>
        <tbody>
          <tr><td>Requisições (período)</td><td>${usage.requests || 0}</td><td>Consumo observado pelo OROS</td></tr>
          <tr><td>Custo (USD, período)</td><td>US$ ${(usage.usd || 0).toFixed(4)}</td><td>Estimativa, não quota oficial</td></tr>
        </tbody>
      </table>
      <p style="font-size:var(--text-xs);color:var(--text-soft);margin-top:8px;">Diferença: quota oficial (provedor) vs consumo observado (OROS) vs estimativa (histórico).</p>
    `;
  }

  function renderIntelligenceHealth(providers) {
    if (!providers.length) return "<p style='color:var(--text-soft);'>Nenhum provedor.</p>";
    return `
      <table class="intel-table">
        <thead><tr><th>Provedor</th><th>Status operacional</th></tr></thead>
        <tbody>
          ${providers.map((p) => `<tr><td>${esc(p.name)}</td><td><span class="badge ${p.status === "available" ? "badge-accent" : "badge-secondary"}">${esc(p.status)}</span></td></tr>`).join("")}
        </tbody>
      </table>
    `;
  }

  function bindEvents() {
    if (!intelligenceEventsBound) {
    container.addEventListener("click", async (event) => {
      const catalogClose = event.target.closest("[data-intel-close-catalog]");
      if (catalogClose) {
        container.querySelector("#intel-provider-catalog").hidden = true;
        return;
      }
      const catalogPick = event.target.closest("[data-intel-pick-provider]");
      if (catalogPick) {
        try {
          await apiPost("/api/intelligence/providers", { provider_id: catalogPick.dataset.intelPickProvider });
          const catalog = container.querySelector("#intel-provider-catalog");
          catalog.innerHTML = renderProviderCatalog((await apiGet("/api/intelligence/providers/catalog")).providers || []);
          await loadIntelligenceSection("providers");
        } catch (error) {
          shell.notifyUser({ title: "Falha ao adicionar provedor", detail: String(error), module: "Config", level: "error" });
        }
        return;
      }
      const edit = event.target.closest("[data-intel-edit-provider]");
      if (edit) {
        const form = [...container.querySelectorAll("[data-intel-edit-form]")].find((item) => item.dataset.intelEditForm === edit.dataset.intelEditProvider);
        if (form) form.hidden = !form.hidden;
        return;
      }
      const cancelEdit = event.target.closest("[data-intel-cancel-edit]");
      if (cancelEdit) {
        cancelEdit.closest("form").hidden = true;
        return;
      }
      if (event.target.closest("#intel-voice-activate")) {
        try {
          await apiPost("/api/intelligence/voice-llm", {
            api_provider: container.querySelector("#intel-voice-provider").value,
            api_model: container.querySelector("#intel-voice-model").value.trim(),
          });
          loadIntelligenceSection("providers");
        } catch (error) {
          shell.notifyUser({ title: "Falha ao ativar LLM por API", detail: String(error), module: "Config", level: "error" });
        }
        return;
      }
      const add = event.target.closest("[data-intel-add-key]");
      const validate = event.target.closest("[data-intel-validate-key]");
      const toggle = event.target.closest("[data-intel-toggle-key]");
      if (!add && !validate && !toggle) return;
      try {
        if (add) {
          const provider = add.dataset.intelAddKey;
          const input = [...container.querySelectorAll("[data-intel-key-input]")].find((item) => item.dataset.intelKeyInput === provider);
          const key = input?.value.trim();
          if (!key) return;
          await apiPost(`/api/intelligence/providers/${encodeURIComponent(provider)}/credentials`, { key });
          input.value = "";
        } else if (validate) {
          const defaultValidationModels = {
            openai: "gpt-4o-mini",
            groq: "openai/gpt-oss-20b",
            gemini: "gemini-3.5-flash-lite",
            openrouter: "openrouter/free",
          };
          const providerKey = String(validate.dataset.provider || "").toLowerCase();
          const suggested = defaultValidationModels[providerKey] || "";
          const model = prompt(`Modelo de ${validate.dataset.provider} para testar a chave:`, suggested);
          if (!model) return;
          await apiPost(`/api/intelligence/credentials/${encodeURIComponent(validate.dataset.intelValidateKey)}/validate`, { model });
        } else {
          await apiPost(`/api/intelligence/credentials/${encodeURIComponent(toggle.dataset.intelToggleKey)}/toggle`, { active: toggle.dataset.active === "1" });
        }
        loadIntelligenceSection("providers");
      } catch (error) {
        shell.notifyUser({ title: "Falha na credencial", detail: String(error), module: "Config", level: "error" });
      }
    });
    container.addEventListener("submit", async (event) => {
      const editForm = event.target.closest("[data-intel-edit-form]");
      const customForm = event.target.closest("#intel-custom-provider-form");
      if (!editForm && !customForm) return;
      event.preventDefault();
      const fields = Object.fromEntries(new FormData(event.target).entries());
      try {
        if (editForm) {
          await apiPatch(`/api/intelligence/providers/${encodeURIComponent(editForm.dataset.intelEditForm)}`, {
            ...fields, priority: Number(fields.priority),
          });
        } else {
          await apiPost("/api/intelligence/providers", fields);
          const catalog = container.querySelector("#intel-provider-catalog");
          catalog.innerHTML = renderProviderCatalog((await apiGet("/api/intelligence/providers/catalog")).providers || []);
        }
        await loadIntelligenceSection("providers");
      } catch (error) {
        shell.notifyUser({ title: "Falha ao salvar provedor", detail: String(error), module: "Config", level: "error" });
      }
    });
    intelligenceEventsBound = true;
    }
    container.querySelectorAll("[data-studio-sec]").forEach((btn) => {
      btn.addEventListener("click", () => {
        activeSection = btn.getAttribute("data-studio-sec");
        playSoundCue("click", store.state.prefs);
        draw();
        if (["spector", "contas"].includes(activeSection)) loadSpectorConfigAndQuota();
        if (activeSection === "sistema") loadIntelligenceRouting();
        const sectionEl = container.querySelector(".studio-subnav")?.nextElementSibling;
        if (sectionEl) animateInlineReveal(sectionEl, store, { y: 8, duration: 220 });
        animateStagger(container, ".studio-card, .panel", store, { stepMs: 22, maxItems: 8, duration: 230, y: 8 });
      });
    });

    container.querySelectorAll("[data-gp-sku-filter]").forEach((btn) => {
      btn.addEventListener("click", () => {
        spectorSkuFilter = btn.getAttribute("data-gp-sku-filter") || "all";
        draw();
      });
    });

    container.querySelector("#cfg-spector-save")?.addEventListener("click", async () => {
      try {
        const sources = Array.from(container.querySelectorAll("[data-spector-src]:checked")).map((el) => el.getAttribute("data-spector-src"));
        const rawHour = (container.querySelector("#cfg-spector-hourly-cost")?.value || "").trim();
        const rawMargin = (container.querySelector("#cfg-spector-margin-rate")?.value || "").trim();
        const rawTax = (container.querySelector("#cfg-spector-tax-rate")?.value || "").trim();
        const res = await apiPost("/api/spector/config", {
          enabled_sources: sources,
          auto_enrich_corporate: Boolean(container.querySelector("#cfg-spector-auto-enrich")?.checked),
          auto_deep_scan: Boolean(container.querySelector("#cfg-spector-deep-scan")?.checked),
          free_sources_only: Boolean(container.querySelector("#cfg-spector-free-only")?.checked),
          auto_outreach: Boolean(container.querySelector("#cfg-spector-auto-outreach")?.checked),
          pricing: {
            hourly_cost_brl: rawHour === "" ? null : Number(rawHour),
            target_margin_rate: rawMargin === "" ? null : Number(rawMargin),
            proportional_tax_rate: rawTax === "" ? null : Number(rawTax),
          },
        });
        if (res?.config) spectorCfgState = res.config;
        shell.notifyUser({ title: "SPECTOR Config salvo", detail: "Preferências e precificação atualizadas.", module: "SPECTOR", level: "success" });
        draw();
      } catch (err) {
        shell.notifyUser({ title: "Falha ao salvar SPECTOR", detail: String(err), module: "SPECTOR", level: "error" });
      }
    });

    container.querySelector("#cfg-gp-save")?.addEventListener("click", async () => {
      try {
        const payload = {
          enabled: Boolean(container.querySelector("#cfg-gp-enabled")?.checked),
          licensing_authorized: Boolean(container.querySelector("#cfg-gp-licensed")?.checked),
          exclusive_billing_declared: Boolean(container.querySelector("#cfg-gp-exclusive")?.checked),
          distribution_mode: container.querySelector("#cfg-gp-mode")?.value || "adaptive",
        };
        const apiKey = (container.querySelector("#cfg-gp-apikey")?.value || "").trim();
        if (apiKey) payload.api_key = apiKey;
        const res = await apiPost("/api/spector/google-places/config", payload);
        if (res?.quota) spectorGpState = res;
        shell.notifyUser({ title: "Google Places Zero-Cost salvo", detail: "Controles e cota atualizados.", module: "SPECTOR", level: "success" });
        draw();
      } catch (err) {
        shell.notifyUser({ title: "Falha ao salvar Google Places", detail: String(err), module: "SPECTOR", level: "error" });
      }
    });

    container.querySelectorAll("[data-intel-sec]").forEach((btn) => {
      btn.addEventListener("click", () => {
        container.querySelectorAll("[data-intel-sec]").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        const sec = btn.getAttribute("data-intel-sec");
        container.querySelectorAll(".intel-section").forEach((s) => (s.style.display = "none"));
        const targetSec = container.querySelector(`#intel-${sec}`);
        if (targetSec) {
          targetSec.style.display = "block";
          animateInlineReveal(targetSec, store, { y: 6, duration: 200 });
        }
        loadIntelligenceSection(sec);
        playSoundCue("click", store.state.prefs);
      });
    });

    container.querySelector("#intel-add-provider-btn")?.addEventListener("click", async () => {
      try {
        const catalog = container.querySelector("#intel-provider-catalog");
        if (!catalog.hidden) { catalog.hidden = true; return; }
        const data = await apiGet("/api/intelligence/providers/catalog");
        catalog.innerHTML = renderProviderCatalog(data.providers || []);
        catalog.hidden = false;
      } catch (e) {
        shell.notifyUser({ title: "Erro ao carregar catálogo", detail: String(e), module: "Config", level: "error" });
      }
    });

    container.querySelector("#cfg-surprise-btn")?.addEventListener("click", () => {
      const randTheme = THEMES[Math.floor(Math.random() * THEMES.length)];
      const randNotif = NOTIF_STYLES[Math.floor(Math.random() * (NOTIF_STYLES.length - 1))];
      store.updatePrefs({
        ...getThemePackPatch(randTheme.id),
        notifStyle: randNotif.id,
      });
      lifeState.pulseAttention("Pacote Surpresa");
      shell.notifyUser({
        title: `Pacote ${randTheme.name} ativado`,
        detail: `${randTheme.desc} (Notificação: ${randNotif.name})`,
        module: "Config",
        statusLabel: randTheme.tag,
        level: "info",
        forcePreview: true,
      });
      draw();
    });

    container.querySelector("#cfg-reset-btn")?.addEventListener("click", () => {
      store.resetPrefs();
      shell.notifyUser({
        title: "Preferências restauradas",
        detail: "Pacote Sináptico-Orbital + Dashboard padrão reativados.",
        module: "Config",
        statusLabel: "Padrão",
        level: "info",
        forcePreview: true,
      });
      draw();
    });

    container.querySelector("#cfg-export-json")?.addEventListener("click", () => {
      const payload = { prefs: store.state.prefs, dashboardConfig: store.state.dashboardConfig, dashboardWidgets: store.state.dashboardWidgets };
      navigator.clipboard?.writeText(JSON.stringify(payload, null, 2)).catch(() => {});
      shell.notifyUser({
        title: "Preset JSON copiado",
        detail: "Configuração completa (Studio + Dashboard) copiada.",
        module: "Config",
        statusLabel: "Exportado",
        level: "success",
        forcePreview: true,
      });
    });

    container.querySelector("#cfg-import-toggle")?.addEventListener("click", () => {
      showImportBox = !showImportBox;
      draw();
    });
    container.querySelector("#cfg-import-cancel")?.addEventListener("click", () => {
      showImportBox = false;
      draw();
    });
    container.querySelector("#cfg-import-form")?.addEventListener("submit", (e) => {
      e.preventDefault();
      try {
        const parsed = JSON.parse(container.querySelector("#cfg-import-textarea").value);
        if (parsed.prefs) store.updatePrefs(parsed.prefs);
        else store.updatePrefs(parsed);
        if (parsed.dashboardConfig) store.updateDashboardConfig(parsed.dashboardConfig);
        if (parsed.dashboardWidgets) {
          store.state.dashboardWidgets = { ...store.state.dashboardWidgets, ...parsed.dashboardWidgets };
          store.notify("widgets");
        }
        showImportBox = false;
        shell.notifyUser({ title: "Preset importado", detail: "Preferências aplicadas com sucesso.", module: "Config", statusLabel: "Concluído", level: "success", forcePreview: true });
        draw();
      } catch {
        shell.notifyUser({ title: "JSON inválido", detail: "Verifique a sintaxe do preset antes de importar.", module: "Config", statusLabel: "Erro", level: "warning", forcePreview: true });
      }
    });

    // Tab 1: Arquitetura, Fontes & Escala
    container.querySelectorAll("[data-pick-ui-style]").forEach((btn) => {
      btn.addEventListener("click", () => {
        store.updatePrefs({ uiStyle: btn.getAttribute("data-pick-ui-style") });
        draw();
      });
    });
    container.querySelectorAll("[data-pick-font]").forEach((btn) => {
      btn.addEventListener("click", () => {
        store.updatePrefs({ font: btn.getAttribute("data-pick-font") });
        draw();
      });
    });
    container.querySelector("#cfg-sidebar-side")?.addEventListener("change", (e) => store.updatePrefs({ sidebarSide: e.target.value }));
    container.querySelectorAll("[data-pick-radius]").forEach((btn) => {
      btn.addEventListener("click", () => { store.updatePrefs({ radius: btn.getAttribute("data-pick-radius") }); draw(); });
    });
    container.querySelectorAll("[data-pick-density]").forEach((btn) => {
      btn.addEventListener("click", () => { store.updatePrefs({ density: btn.getAttribute("data-pick-density") }); draw(); });
    });
    container.querySelector("#cfg-ui-scale")?.addEventListener("input", (e) => {
      const v = Number(e.target.value);
      const badge = container.querySelector("#cfg-scale-val");
      if (badge) badge.textContent = `${v}%`;
      store.updatePrefs({ uiScale: v });
    });
    container.querySelectorAll("[data-preset-scale]").forEach((btn) => {
      btn.addEventListener("click", () => {
        store.updatePrefs({ uiScale: Number(btn.getAttribute("data-preset-scale")) });
        draw();
      });
    });

    // Tab 2: Temas, Pacotes & Cores
    container.querySelector("#cfg-apply-pack-mode")?.addEventListener("change", (e) => {
      store.updatePrefs({ applyThemeAsPack: e.target.checked });
      draw();
    });
    container.querySelectorAll("[data-theme-cat]").forEach((btn) => {
      btn.addEventListener("click", () => { themeCat = btn.getAttribute("data-theme-cat"); draw(); });
    });
    container.querySelectorAll("[data-pick-theme]").forEach((btn) => {
      btn.addEventListener("click", (e) => {
        const themeId = btn.getAttribute("data-pick-theme");
        const meta = THEMES.find((t) => t.id === themeId);
        const asPack = store.state.prefs.applyThemeAsPack !== false;
        const patch = asPack ? getThemePackPatch(themeId) : { theme: themeId, accent: "", secondary: "" };
        if (asPack) {
          const dashPatch = getThemeDashboardPatch(themeId);
          if (dashPatch) store.updateDashboardConfig(dashPatch);
        }
        if (typeof shell?.applyThemePatch === "function") shell.applyThemePatch(patch, e);
        else store.updatePrefs(patch);
        shell.notifyUser({
          title: `${asPack ? "Pacote" : "Paleta"} ${meta?.name || themeId}`,
          detail: meta?.desc || "",
          module: "Studio",
          statusLabel: meta?.tag || "Tema",
          level: "info",
        });
        draw();
      });
    });
    container.querySelector("#cfg-reset-colors")?.addEventListener("click", () => { store.updatePrefs({ accent: "", secondary: "" }); draw(); });
    container.querySelectorAll("[data-pick-accent]").forEach((btn) => {
      btn.addEventListener("click", () => { store.updatePrefs({ accent: btn.getAttribute("data-pick-accent") }); draw(); });
    });
    container.querySelectorAll("[data-pick-sec]").forEach((btn) => {
      btn.addEventListener("click", () => { store.updatePrefs({ secondary: btn.getAttribute("data-pick-sec") }); draw(); });
    });
    container.querySelector("#cfg-accent-picker")?.addEventListener("input", (e) => store.updatePrefs({ accent: e.target.value }));
    container.querySelector("#cfg-sec-picker")?.addEventListener("input", (e) => store.updatePrefs({ secondary: e.target.value }));

    // Tab 3: Fundos & Admirar
    container.querySelectorAll("[data-bg-cat]").forEach((btn) => {
      btn.addEventListener("click", () => { bgCat = btn.getAttribute("data-bg-cat"); draw(); });
    });
    container.querySelectorAll("[data-pick-bg]").forEach((card) => {
      card.addEventListener("click", (e) => {
        if (e.target.closest("[data-admire-bg]")) return;
        store.updatePrefs({ bgMode: card.getAttribute("data-pick-bg") });
        draw();
      });
    });
    container.querySelector("#cfg-admire-bg-main")?.addEventListener("click", () => shell.toggleAdmireBg(true));
    container.querySelectorAll("[data-admire-bg]").forEach((btn) => {
      btn.addEventListener("click", (e) => {
        e.stopPropagation();
        store.updatePrefs({ bgMode: btn.getAttribute("data-admire-bg") });
        shell.toggleAdmireBg(true);
      });
    });
    container.querySelector("#cfg-bg-intensity")?.addEventListener("input", (e) => {
      const v = Number(e.target.value);
      const lbl = container.querySelector("#cfg-bg-int-val");
      if (lbl) lbl.textContent = `${v}%`;
      store.updatePrefs({ bgIntensity: v });
    });
    container.querySelector("#cfg-bg-speed")?.addEventListener("input", (e) => {
      const v = Number(e.target.value);
      const lbl = container.querySelector("#cfg-bg-spd-val");
      if (lbl) lbl.textContent = `${v}x`;
      store.updatePrefs({ bgSpeed: v });
    });
    container.querySelector("#cfg-pointer-light")?.addEventListener("change", (e) => store.updatePrefs({ pointerLight: e.target.checked }));
    container.querySelector("#cfg-corner-ticks")?.addEventListener("change", (e) => store.updatePrefs({ cornerTicks: e.target.checked }));
    container.querySelector("#cfg-scanlines")?.addEventListener("change", (e) => store.updatePrefs({ scanlines: e.target.checked }));

    // Tab 4: Boot, Boas-Vindas & Nucleo
    container.querySelectorAll("[data-boot-cat]").forEach((btn) => {
      btn.addEventListener("click", () => { bootCat = btn.getAttribute("data-boot-cat"); draw(); });
    });
    container.querySelector("#cfg-test-active-boot")?.addEventListener("click", () => shell.previewBoot(store.state.prefs.bootStyle));
    container.querySelectorAll("[data-pick-boot]").forEach((card) => {
      card.addEventListener("click", (e) => {
        if (e.target.closest("[data-run-boot]")) return;
        store.updatePrefs({ bootStyle: card.getAttribute("data-pick-boot") });
        draw();
      });
    });
    container.querySelectorAll("[data-run-boot]").forEach((btn) => {
      btn.addEventListener("click", (e) => {
        e.stopPropagation();
        const bid = btn.getAttribute("data-run-boot");
        store.updatePrefs({ bootStyle: bid });
        shell.previewBoot(bid);
      });
    });
    container.querySelector("#cfg-boot-speed")?.addEventListener("change", (e) => store.updatePrefs({ bootSpeed: e.target.value }));
    container.querySelector("#cfg-boot-onload")?.addEventListener("change", (e) => store.updatePrefs({ bootOnLoad: e.target.checked }));
    container.querySelector("#cfg-welcome-enabled")?.addEventListener("change", (e) => store.updatePrefs({ welcomeScreenEnabled: e.target.checked }));
    container.querySelector("#cfg-reset-welcome-seen")?.addEventListener("click", () => {
      try { localStorage.removeItem(WELCOME_SEEN_KEY); } catch {}
      shell.notifyUser({
        title: "1ª Visita resetada",
        detail: "A Tela Inicial de Boas-Vindas reaparecerá no próximo carregamento, Senhor.",
        module: "Boas-Vindas",
        statusLabel: "Reset",
        level: "info",
        forcePreview: true,
      });
    });
    container.querySelectorAll("[data-pick-welcome-style]").forEach((btn) => {
      btn.addEventListener("click", () => { store.updatePrefs({ welcomeStyle: btn.getAttribute("data-pick-welcome-style") }); draw(); });
    });
    container.querySelector("#cfg-open-welcome")?.addEventListener("click", () => shell.openWelcome());
    container.querySelectorAll("[data-pick-core]").forEach((btn) => {
      btn.addEventListener("click", () => { store.updatePrefs({ corePreset: btn.getAttribute("data-pick-core") }); draw(); });
    });

    // Tab 5: Notificacoes
    container.querySelectorAll("[data-pick-notif-style]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const styleId = btn.getAttribute("data-pick-notif-style");
        const meta = NOTIF_STYLES.find((n) => n.id === styleId);
        store.updatePrefs({ notifStyle: styleId });
        shell.notifyUser({
          title: `Estilo ${meta?.name || styleId} ativado`,
          detail: styleId === "silent" ? "Modo silencioso ativo (preview forçado)." : "Cores primária e secundária aplicadas ao toast.",
          module: "Notificações",
          statusLabel: meta?.tag || "Preview",
          level: "info",
          forcePreview: true,
        });
        draw();
      });
    });
    container.querySelectorAll("[data-pick-notif-pos]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const pos = btn.getAttribute("data-pick-notif-pos");
        store.updatePrefs({ notifPosition: pos });
        shell.notifyUser({
          title: "Âncora atualizada",
          detail: `Notificações posicionadas em ${pos}.`,
          module: "Notificações",
          statusLabel: "Posição",
          level: "success",
          forcePreview: true,
        });
        draw();
      });
    });
    container.querySelector("#cfg-notif-dur")?.addEventListener("input", (e) => {
      const v = Number(e.target.value);
      const lbl = container.querySelector("#cfg-notif-dur-val");
      if (lbl) lbl.textContent = `${(v / 1000).toFixed(1)}s`;
      store.updatePrefs({ notifDurationMs: v });
    });
    container.querySelectorAll("[data-test-level]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const lvl = btn.getAttribute("data-test-level");
        const titles = { info: "Sinal telemétrico 14.8 Hz", success: "Checklist de contratos OK", warning: "Aprovação P2 aguardando", danger: "Queda detectada no serviço Ollama" };
        shell.notifyUser({
          title: titles[lvl] || "Teste O.R.O.S.",
          detail: "Teste ao vivo disparado a partir do Control Studio.",
          module: "Config",
          statusLabel: lvl.toUpperCase(),
          level: lvl,
          forcePreview: true,
        });
      });
    });
    container.querySelector("#cfg-test-jarvis-notif")?.addEventListener("click", () => {
      shell.notifyUser({
        title: "Briefing pronto para revisão",
        detail: "Etapa-1-Arquitetura.md atualizada e 2 tarefas na fila Guardian.",
        module: "Dashboard",
        statusLabel: "JARVIS",
        level: "info",
        forcePreview: true,
        actions: [
          { label: "Abrir Dashboard", onClick: () => shell.navigate("dashboard") },
          { label: "Ver Tasks", onClick: () => shell.navigate("tasks") },
        ],
      });
    });

    // Tab 6: Dashboard & Card
    container.querySelector("#cfg-dc-greeting-mode")?.addEventListener("change", (e) => store.updateDashboardConfig({ greetingMode: e.target.value }));
    container.querySelector("#cfg-dc-operator")?.addEventListener("input", (e) => store.updateDashboardConfig({ operatorName: e.target.value }));
    container.querySelector("#cfg-dc-greeting-text")?.addEventListener("input", (e) => store.updateDashboardConfig({ customGreeting: e.target.value }));
    container.querySelector("#cfg-dc-subtitle")?.addEventListener("input", (e) => store.updateDashboardConfig({ subtitle: e.target.value }));
    container.querySelectorAll("[data-pick-dc-wstyle]").forEach((btn) => {
      btn.addEventListener("click", () => { store.updateDashboardConfig({ welcomeStyle: btn.getAttribute("data-pick-dc-wstyle") }); draw(); });
    });
    container.querySelectorAll("[data-pick-dc-bstyle]").forEach((btn) => {
      btn.addEventListener("click", () => { store.updateDashboardConfig({ blockStyle: btn.getAttribute("data-pick-dc-bstyle") }); draw(); });
    });
    container.querySelectorAll("[data-pick-dc-layout]").forEach((btn) => {
      btn.addEventListener("click", () => { store.updateDashboardConfig({ layout: btn.getAttribute("data-pick-dc-layout") }); draw(); });
    });
    container.querySelectorAll("[data-dc-toggle]").forEach((cb) => {
      cb.addEventListener("change", () => store.updateDashboardConfig({ [cb.getAttribute("data-dc-toggle")]: cb.checked }));
    });
    container.querySelectorAll("[data-dw-toggle]").forEach((cb) => {
      cb.addEventListener("change", () => {
        store.state.dashboardWidgets[cb.getAttribute("data-dw-toggle")] = cb.checked;
        store.notify("widgets");
      });
    });
    container.querySelectorAll("[data-widget-move]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const [key, dir] = btn.getAttribute("data-widget-move").split(":");
        const arr = [...(store.state.dashboardConfig.widgetOrder || Object.keys(WIDGET_LABELS))];
        const idx = arr.indexOf(key);
        if (idx === -1) return;
        const swapIdx = dir === "up" ? idx - 1 : idx + 1;
        if (swapIdx < 0 || swapIdx >= arr.length) return;
        [arr[idx], arr[swapIdx]] = [arr[swapIdx], arr[idx]];
        store.updateDashboardConfig({ widgetOrder: arr });
        draw();
      });
    });
    container.querySelector("#cfg-reset-widget-order")?.addEventListener("click", () => {
      store.updateDashboardConfig({ widgetOrder: Object.keys(WIDGET_LABELS) });
      draw();
    });

    // Tab 7: Acessibilidade & Som
    container.querySelector("#cfg-high-contrast")?.addEventListener("change", (e) => store.updatePrefs({ highContrast: e.target.checked }));
    container.querySelector("#cfg-reduced-motion")?.addEventListener("change", (e) => store.updatePrefs({ reducedMotion: e.target.checked }));
    container.querySelector("#cfg-reduce-transparency")?.addEventListener("change", (e) => store.updatePrefs({ reduceTransparency: e.target.checked }));
    container.querySelector("#cfg-enhanced-focus")?.addEventListener("change", (e) => store.updatePrefs({ enhancedFocus: e.target.checked }));
    container.querySelector("#cfg-readable-typo")?.addEventListener("change", (e) => store.updatePrefs({ readableTypography: e.target.checked }));
    container.querySelector("#cfg-large-targets")?.addEventListener("change", (e) => store.updatePrefs({ largeTargets: e.target.checked }));
    container.querySelector("#cfg-colorblind")?.addEventListener("change", (e) => store.updatePrefs({ colorblindMode: e.target.value }));
    container.querySelector("#cfg-anim-level")?.addEventListener("change", (e) => store.updatePrefs({ animLevel: e.target.value }));
    container.querySelector("#cfg-text-effects")?.addEventListener("change", (e) => store.updatePrefs({ textEffects: e.target.checked }));
    container.querySelector("#cfg-sound-feedback")?.addEventListener("change", (e) => {
      store.updatePrefs({ soundFeedback: e.target.checked });
      if (e.target.checked) playTestSound(store.state.prefs, "click");
    });
    container.querySelector("#cfg-sound-volume")?.addEventListener("input", (e) => {
      const v = Number(e.target.value);
      const lbl = container.querySelector("#cfg-sound-vol-val");
      if (lbl) lbl.textContent = `${v}%`;
      store.updatePrefs({ soundVolume: v });
    });
    container.querySelector("#cfg-test-sound-boot")?.addEventListener("click", () => playTestSound(store.state.prefs, "boot"));
    container.querySelector("#cfg-test-sound-notif")?.addEventListener("click", () => playTestSound(store.state.prefs, "notif-success"));

    // Estúdio de Movimento & Coreografia Cinética
    const cfgBrandEl = container.querySelector("#cfg-brand-stage .oros-brand-anim");
    const runCfgBrand = (force = false) => {
      if (!cfgBrandEl) return;
      activeBrandCtrl?.cancel?.();
      activeBrandCtrl = runOrosBrand(cfgBrandEl, {
        style: store.state.prefs.brandKineticStyle || "orbital-roll",
        speed: store.state.prefs.animSpeed || 1.0,
        force,
        store,
      });
    };
    if (cfgBrandEl) {
      requestAnimationFrame(() => runCfgBrand(false));
      cfgBrandEl.addEventListener("click", () => runCfgBrand(true));
    }
    container.querySelector("#cfg-replay-brand-btn")?.addEventListener("click", () => runCfgBrand(true));
    container.querySelector("#cfg-test-entrance-btn")?.addEventListener("click", () => {
      animateViewEntrance(container, 280, 1.0, store);
    });
    container.querySelectorAll("[data-pick-brand-style]").forEach((btn) => {
      btn.addEventListener("click", () => {
        store.updatePrefs({ brandKineticStyle: btn.getAttribute("data-pick-brand-style") });
        draw();
      });
    });
    container.querySelector("#cfg-anim-speed")?.addEventListener("input", (e) => {
      const v = Number(e.target.value);
      const lbl = container.querySelector("#cfg-anim-spd-val");
      if (lbl) lbl.textContent = `${v.toFixed(2)}x`;
      eventPreviews.forEach((preview) => preview.setSpeed?.(v));
      store.updatePrefs({ animSpeed: v });
    });
    container.querySelectorAll("[data-pick-entrance]").forEach((btn) => {
      btn.addEventListener("click", () => {
        store.updatePrefs({ viewEntrance: btn.getAttribute("data-pick-entrance") });
        draw();
        animateViewEntrance(container, 280, 1.0, store);
      });
    });
    container.querySelectorAll("[data-pick-hover-fx]").forEach((btn) => {
      btn.addEventListener("click", () => {
        store.updatePrefs({ cardHoverFx: btn.getAttribute("data-pick-hover-fx") });
        draw();
      });
    });
    container.querySelector("#cfg-open-anim-vault")?.addEventListener("click", () => {
      activeSection = "animacoes";
      draw();
    });
    container.querySelector("#cfg-kinetic-surprise")?.addEventListener("click", (e) => {
      const pick = (arr) => arr[Math.floor(Math.random() * arr.length)];
      const patch = {
        brandKineticStyle: pick(BRAND_KINETIC_STYLES).id,
        immersionFx: pick(IMMERSION_FX_MODES).id,
        themeTransition: pick(THEME_TRANSITION_MODES).id,
        viewEntrance: pick(VIEW_ENTRANCE_STYLES.filter((v) => v.id !== "none")).id,
        cardHoverFx: pick(CARD_HOVER_MODES.filter((h) => h.id !== "none")).id,
        cursorFx: pick(CURSOR_FX_MODES.filter((c) => c.id !== "none")).id,
        ambientFx: pick(AMBIENT_FX_MODES).id,
        bgMode: pick(BACKGROUND_MODES.filter((b) => b.id !== "solid")).id,
        theme: pick(THEMES).id,
      };
      shell.applyThemePatch(patch, e);
      draw();
    });
    container.querySelectorAll("[data-apply-kinetic-preset]").forEach((btn) => {
      btn.addEventListener("click", (e) => {
        const preset = KINETIC_PRESETS.find((k) => k.id === btn.getAttribute("data-apply-kinetic-preset"));
        if (!preset) return;
        shell.applyThemePatch(preset.patch, e);
        shell.notifyUser({
          title: `Preset ${preset.name}`,
          detail: preset.desc,
          module: "Acervo",
          statusLabel: preset.tag,
          level: "success",
        });
        draw();
      });
    });
    container.querySelectorAll("[data-pick-imm-fx]").forEach((btn) => {
      btn.addEventListener("click", () => {
        store.updatePrefs({ immersionFx: btn.getAttribute("data-pick-imm-fx") });
        draw();
      });
    });
    container.querySelector("#cfg-go-immersion-fx")?.addEventListener("click", () => shell.navigate("immersion"));
    container.querySelectorAll("[data-pick-theme-trans]").forEach((btn) => {
      btn.addEventListener("click", (e) => {
        const tr = btn.getAttribute("data-pick-theme-trans");
        store.updatePrefs({ themeTransition: tr });
        draw();
      });
    });
    container.querySelector("#cfg-test-theme-trans")?.addEventListener("click", (e) => {
      const idx = THEMES.findIndex((t) => t.id === store.state.prefs.theme);
      const nextTheme = THEMES[(Math.max(0, idx) + 1) % THEMES.length];
      shell.applyThemePatch({ theme: nextTheme.id, accent: "", secondary: "" }, e);
      draw();
    });
    container.querySelectorAll("[data-pick-cursor-fx]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const cfx = btn.getAttribute("data-pick-cursor-fx");
        store.updatePrefs({ cursorFx: cfx, ambientCursorAura: cfx !== "none" });
        draw();
      });
    });
    container.querySelectorAll("[data-pick-ambient-fx]").forEach((btn) => {
      btn.addEventListener("click", () => {
        store.updatePrefs({ ambientFx: btn.getAttribute("data-pick-ambient-fx") });
        draw();
      });
    });
    container.querySelector("#cfg-jump-bgs")?.addEventListener("click", () => {
      activeSection = "fundos";
      draw();
    });
    container.querySelector("#cfg-jump-boots")?.addEventListener("click", () => {
      activeSection = "boot";
      draw();
    });
    container.querySelector("#cfg-jump-a11y-text")?.addEventListener("click", () => {
      activeSection = "acessibilidade";
      draw();
    });

    // Óptica Independente (Vidro, Blur & Glow)
    const syncOpticsReadout = () => {
      const r = container.querySelector("#cfg-optics-live-readout");
      if (r) {
        const sp = store.state.prefs;
        r.textContent = `BLUR ${sp.surfaceBlur ?? 14}px · VIDRO ${sp.surfaceOpacity ?? 78}% · GLOW ${sp.glowIntensity ?? 55}%`;
      }
    };
    container.querySelector("#cfg-surface-blur")?.addEventListener("input", (e) => {
      const v = Number(e.target.value);
      const lbl = container.querySelector("#cfg-surface-blur-val");
      if (lbl) lbl.textContent = `${v}px`;
      store.updatePrefs({ surfaceBlur: v });
      syncOpticsReadout();
    });
    container.querySelector("#cfg-surface-opacity")?.addEventListener("input", (e) => {
      const v = Number(e.target.value);
      const lbl = container.querySelector("#cfg-surface-opacity-val");
      if (lbl) lbl.textContent = `${v}%`;
      store.updatePrefs({ surfaceOpacity: v });
      syncOpticsReadout();
    });
    container.querySelector("#cfg-surface-saturate")?.addEventListener("input", (e) => {
      const v = Number(e.target.value);
      const lbl = container.querySelector("#cfg-surface-saturate-val");
      if (lbl) lbl.textContent = `${v}%`;
      store.updatePrefs({ surfaceSaturate: v });
    });
    container.querySelector("#cfg-glow-intensity")?.addEventListener("input", (e) => {
      const v = Number(e.target.value);
      const lbl = container.querySelector("#cfg-glow-intensity-val");
      if (lbl) lbl.textContent = `${v}%`;
      store.updatePrefs({ glowIntensity: v });
      syncOpticsReadout();
    });
    container.querySelectorAll("[data-pick-blur-target]").forEach((btn) => {
      btn.addEventListener("click", () => {
        store.updatePrefs({ blurTargets: btn.getAttribute("data-pick-blur-target") });
        draw();
      });
    });
    container.querySelectorAll("[data-pick-glow-style]").forEach((btn) => {
      btn.addEventListener("click", () => {
        store.updatePrefs({ glowStyle: btn.getAttribute("data-pick-glow-style") });
        draw();
      });
    });
    container.querySelectorAll("[data-pick-glow-color]").forEach((btn) => {
      btn.addEventListener("click", () => {
        store.updatePrefs({ glowColorOverride: btn.getAttribute("data-pick-glow-color") });
        draw();
      });
    });
    container.querySelector("#cfg-glow-color-picker")?.addEventListener("input", (e) => {
      store.updatePrefs({ glowColorOverride: e.target.value });
    });
    container.querySelectorAll("[data-apply-optics-preset]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const op = OPTICS_PRESETS.find((x) => x.id === btn.getAttribute("data-apply-optics-preset"));
        if (!op) return;
        store.updatePrefs(op.patch);
        shell.notifyUser({
          title: `Óptica: ${op.name}`,
          detail: op.desc,
          module: "Studio",
          statusLabel: op.tag,
          level: "info",
        });
        draw();
      });
    });
    container.querySelector("#cfg-reset-optics")?.addEventListener("click", () => {
      store.updatePrefs({
        surfaceBlur: 14,
        surfaceOpacity: 78,
        surfaceSaturate: 145,
        blurTargets: "all",
        glowIntensity: 55,
        glowStyle: "dual",
        glowColorOverride: "",
      });
      draw();
    });

    // Tab 8: Sistema
    container.querySelector("#cfg-voice-profile")?.addEventListener("change", (e) => {
      const chosenVoice = e.target.value;
      apiPost("/api/voice/config", { voice: chosenVoice }).then((cfg) => {
        if (cfg?.ok) {
          currentTtsVoice = cfg.active_voice_config?.voice_id || cfg.voice;
          store.updatePrefs({ ttsVoice: currentTtsVoice,
            speechRate: cfg.active_voice_config?.speech_rate ?? store.state.prefs.speechRate });
          voiceStatus = { ...(voiceStatus || {}), active_voice_config: cfg.active_voice_config,
            tts: { ...(voiceStatus?.tts || {}), active_voice: currentTtsVoice } };
          draw();
        }
      }).catch((err) => shell.notifyUser({ title: "Falha ao trocar voz", detail: err.message, module: "Config", level: "warning" }));
    });
    container.querySelector("#cfg-speech-rate")?.addEventListener("change", (e) => {
      const v = Number(e.target.value);
      apiPost("/api/voice/config", { rate: `${v >= 1 ? "+" : ""}${Math.round((v - 1) * 100)}%` }).then((cfg) => {
        if (!cfg?.ok) return;
        voiceStatus = { ...(voiceStatus || {}), active_voice_config: cfg.active_voice_config };
        store.updatePrefs({ speechRate: cfg.active_voice_config?.speech_rate ?? v });
        draw();
      }).catch((err) => shell.notifyUser({ title: "Falha ao alterar velocidade", detail: err.message, module: "Config", level: "warning" }));
    });
    container.querySelector("#cfg-wake-word")?.addEventListener("change", (e) => {
      const enabled = e.target.checked;
      store.updatePrefs({ wakeWord: enabled });
      apiPost("/api/voice/wake/toggle", { enabled }).catch(() => {});
    });
    window.orosTestApp?.rtVoice?.refreshDevices?.();
    container.querySelector("#cfg-test-voice")?.addEventListener("click", async () => {
      const voice = container.querySelector("#cfg-voice-profile")?.value || currentTtsVoice || voiceStatus?.tts?.active_voice;
      if (!voice) return;
      lifeState.set("communicating", { source: "VOICE", reason: `Teste de síntese ${voice}` });
      try {
        const response = await fetch("/api/voice/speak", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ text: "Pronto para servir, Senhor.", voice }),
        });
        if (!response.ok) {
          const error = await response.json().catch(() => ({}));
          throw new Error(error.error || `HTTP ${response.status}`);
        }
        const usedVoice = response.headers.get("X-OROS-Voice-Used") || voice;
        const engine = response.headers.get("X-OROS-Voice-Engine") || "TTS";
        const fallback = response.headers.get("X-OROS-Voice-Fallback") === "1";
        const url = URL.createObjectURL(await response.blob());
        await new Promise((resolve, reject) => {
          const audio = new Audio(url);
          audio.onended = resolve;
          audio.onerror = () => reject(new Error("Não foi possível reproduzir o áudio de teste."));
          audio.play().catch(reject);
        });
        URL.revokeObjectURL(url);
        shell.notifyUser({
          title: fallback ? "Voz testada com fallback" : "Teste de voz O.R.O.S.",
          detail: `Solicitada: ${voice} · usada: ${usedVoice} (${engine})`,
          module: "Config",
          statusLabel: fallback ? "Fallback" : "Voz ativa",
          level: fallback ? "warning" : "success",
          forcePreview: true,
        });
      } catch (err) {
        shell.notifyUser({ title: "Falha no teste de voz", detail: err.message, module: "Config", level: "warning" });
      } finally {
        lifeState.set("idle", { silentEvent: true });
      }
    });
    container.querySelector("#asr-engine-select")?.addEventListener("change", (e) => {
      const nextEngine = e.target.value;
      store.updatePrefs({ asrEngine: nextEngine });
      if (voiceStatus?.stt) voiceStatus = { ...voiceStatus, stt: { ...voiceStatus.stt, engine: nextEngine } };
      draw();
    });
    const patchDraftRouting = (patch) => {
      routingState = {
        ...(routingState || {}),
        routing: { ...((routingState && routingState.routing) || {}), ...patch },
      };
    };
    container.querySelectorAll("[name='cfg-ai-mode']").forEach((r) => {
      r.addEventListener("change", () => {
        patchDraftRouting({ execution_mode: r.value });
        store.updatePrefs({ aiMode: r.value });
        draw();
      });
    });
    container.querySelector("#cfg-ai-local-provider")?.addEventListener("change", (e) => {
      patchDraftRouting({ local_provider: e.target.value });
    });
    container.querySelector("#cfg-ai-local-model")?.addEventListener("change", (e) => {
      patchDraftRouting({ local_model: e.target.value });
      draw();
    });
    container.querySelector("#cfg-ai-cloud-strategy")?.addEventListener("change", (e) => {
      patchDraftRouting({ cloud_strategy: e.target.value });
      draw();
    });
    container.querySelector("#cfg-ai-cloud-provider")?.addEventListener("change", (e) => {
      const pid = e.target.value;
      const provObj = (routingState?.cloud_providers || []).find((cp) => cp.provider_id === pid);
      const firstModel = provObj?.models?.[0] || "";
      patchDraftRouting({ cloud_provider: pid, cloud_model: firstModel });
      draw();
    });
    container.querySelector("#cfg-ai-cloud-model")?.addEventListener("input", (e) => {
      patchDraftRouting({ cloud_model: e.target.value });
    });
    container.querySelector("#cfg-ai-allow-fallback")?.addEventListener("change", (e) => {
      patchDraftRouting({ allow_local_fallback: e.target.checked });
    });
    container.querySelector("#cfg-open-intel-center")?.addEventListener("click", () => {
      activeSection = "contas";
      draw();
      loadSpectorConfigAndQuota();
    });
    container.querySelector("#cfg-ai-routing-save")?.addEventListener("click", async () => {
      if (routingSaving) return;
      const rt = routingState?.routing || {};
      const executionMode = container.querySelector("[name='cfg-ai-mode']:checked")?.value || rt.execution_mode || "cloud";
      const payload = {
        execution_mode: executionMode,
        local_provider: container.querySelector("#cfg-ai-local-provider")?.value || rt.local_provider || "local",
        local_model: container.querySelector("#cfg-ai-local-model")?.value || rt.local_model || "auto",
        cloud_strategy: container.querySelector("#cfg-ai-cloud-strategy")?.value || rt.cloud_strategy || "litellm_auto",
        cloud_provider: container.querySelector("#cfg-ai-cloud-provider")?.value || rt.cloud_provider || "",
        cloud_model: (container.querySelector("#cfg-ai-cloud-model")?.value ?? rt.cloud_model ?? "").trim(),
        allow_local_fallback: container.querySelector("#cfg-ai-allow-fallback")?.checked ?? (rt.allow_local_fallback !== false),
      };
      routingSaving = true;
      draw();
      try {
        const res = await apiPost("/api/intelligence/routing", payload);
        routingState = res;
        const saved = res.routing || {};
        store.updatePrefs({
          aiMode: saved.execution_mode || executionMode,
          aiProvider: saved.execution_mode === "local" ? (saved.local_provider === "llama_cpp" ? "llamacpp" : "ollama-local") : "litellm",
          realtimeVoiceProfile: saved.voice_profile || (saved.execution_mode === "local" ? "local" : "hybrid"),
        });
        shell.notifyUser({
          title: "Roteamento de IA salvo",
          detail: saved.execution_mode === "local"
            ? `Modo local ativo (${saved.local_model || "auto"}).`
            : saved.cloud_strategy === "fixed"
              ? `Modo nuvem LiteLLM ativo (${saved.cloud_provider}:${saved.cloud_model}).`
              : "Modo nuvem LiteLLM automático ativo.",
          module: "Config",
          statusLabel: saved.execution_mode === "local" ? "LOCAL" : "LITELLM",
          level: "success",
          forcePreview: true,
        });
      } catch (err) {
        shell.notifyUser({
          title: "Falha ao salvar roteamento de IA",
          detail: String(err?.message || err),
          module: "Config",
          level: "error",
          forcePreview: true,
        });
      } finally {
        routingSaving = false;
        draw();
      }
    });
    container.querySelectorAll("[data-path-key]").forEach((inp) => {
      inp.addEventListener("change", () => store.updatePrefs({ [inp.getAttribute("data-path-key")]: inp.value }));
    });
    container.querySelector("#cfg-autonomy")?.addEventListener("change", (e) => store.updatePrefs({ autonomyLevel: e.target.value }));
    container.querySelector("#cfg-confirm-vault")?.addEventListener("change", (e) => store.updatePrefs({ confirmVaultWrite: e.target.checked }));
  }

  draw();
  if (["contas", "spector"].includes(activeSection)) loadSpectorConfigAndQuota();
  loadIntelligenceRouting();
  apiGet("/api/voice/status").then((status) => {
    if (configDisposed || !status?.tts) return;
    voiceStatus = status;
    currentTtsVoice = status.active_voice_config?.voice_id || status.tts.active_voice || currentTtsVoice;
    const patch = {
      speechRate: status.active_voice_config?.speech_rate ?? store.state.prefs.speechRate,
    };
    if (currentTtsVoice) patch.ttsVoice = currentTtsVoice;
    if (status.stt?.engine) patch.asrEngine = status.stt.engine;
    store.updatePrefs(patch);
    draw();
  }).catch(() => {});
  return () => {
    configDisposed = true;
    eventPreviews.forEach((preview) => preview.destroy());
    eventPreviews = [];
    eventSequencePreview?.destroy();
    eventSequencePreview = null;
    eventPreviewVisibility?.disconnect();
    eventPreviewVisibility = null;
    eventPreviewThemeObserver?.disconnect();
    eventPreviewThemeObserver = null;
    activeBrandCtrl?.cancel?.();
    activeBrandCtrl = null;
  };
}
