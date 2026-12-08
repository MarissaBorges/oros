/* Module 14: O.R.O.S. Unified Control Studio (8 Abas, 26 Temas/Pacotes OKLCH, 9 Fontes, 6 Arquiteturas, 24 Fundos, 19 Boots & Dashboard) */

import { WELCOME_SEEN_KEY } from "../store.js";
import { BACKGROUND_MODES } from "../backgrounds.js";
import { BOOT_STYLES, WELCOME_STYLES } from "../boot-welcome.js";
import { playTestSound, playSoundCue } from "../sound.js";
import {
  THEMES,
  UI_DESIGNS,
  FONT_PAIRINGS,
  NOTIF_STYLES,
  getThemePackPatch,
  wireframeForUiStyle,
  previewForBg,
} from "../studio-catalog.js";

export { THEMES, UI_DESIGNS, NOTIF_STYLES, FONT_PAIRINGS };

const DASH_LAYOUTS = [
  { id: "cockpit", name: "Cockpit Clássico", tag: "7 + 5", desc: "Boas-Vindas ampliado à esquerda com Resumo ao lado." },
  { id: "balanced", name: "Grade Simétrica", tag: "6 + 6", desc: "Boas-Vindas e Resumo dividindo a linha principal igualmente." },
  { id: "core-hero", name: "Hero 100%", tag: "FULL", desc: "Card de Boas-Vindas em largura total e widgets 2 por linha." },
  { id: "compact", name: "Densidade Alta", tag: "ÁGIL", desc: "Espaçamento reduzido para visualizar tudo sem rolagem." },
];

const DASH_WELCOME_VARIANTS = [
  { id: "jarvis-cockpit", name: "Cockpit Orbital", tag: "PADRÃO", desc: "Núcleo à esquerda + telemetria, relógio e ações." },
  { id: "hero-banner", name: "Holográfico Aura", tag: "JARVIS", desc: "Brilho dual-tone primária/secundária e borda destacada." },
  { id: "compact-strip", name: "Compacto Rápido", tag: "ENXUTO", desc: "Núcleo reduzido e presença enxuta para ganho vertical." },
  { id: "minimal-editorial", name: "Editorial Aberto", tag: "SUÍÇO", desc: "Sem fundo de cartão, apenas filete superior e tipografia." },
];

const WIDGET_LABELS = {
  welcome: "Card de Boas-Vindas & Núcleo",
  overview: "Resumo Operacional (KPIs)",
  focus: "Focus & Tarefas Pendentes",
  projects: "Observatório /dev",
  health: "Saúde do Sistema (GPU/RAM)",
  pulse: "Pulse · Barramento de Eventos",
  suggestion: "Sugestão do O.R.O.S.",
  notifications: "Cartão de Notificações",
};

const STUDIO_SECTIONS = [
  { id: "arquitetura", label: "Desenhos, Fontes & Escala", icon: "architecture" },
  { id: "temas", label: "Temas, Pacotes & Cores", icon: "palette" },
  { id: "fundos", label: "Fundos & Atmosfera", icon: "blur_on" },
  { id: "boot", label: "Boot, Boas-Vindas & Núcleo", icon: "rocket_launch" },
  { id: "notificacoes", label: "Notificações", icon: "notifications_active" },
  { id: "dashboard", label: "Dashboard & Card", icon: "dashboard_customize" },
  { id: "acessibilidade", label: "Acessibilidade & Som", icon: "accessibility_new" },
  { id: "sistema", label: "Voz, IA & Sistema", icon: "tune" },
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

  function draw() {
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
              <textarea id="cfg-import-textarea" class="field mono" rows="4" placeholder='{"theme":"solaris-gold","uiStyle":"teenage-op1",...}'></textarea>
              <div style="display:flex;justify-content:flex-end;">
                <button type="submit" class="btn btn-sm btn-primary">Aplicar Preset</button>
              </div>
            </form>`
          : ""
      }

      <nav class="studio-subnav" aria-label="Categorias de personalização">
        ${STUDIO_SECTIONS.map(
          (sec) => `
          <button type="button" class="studio-subtab ${activeSection === sec.id ? "active" : ""}" data-studio-sec="${sec.id}">
            <span class="material-symbols-outlined" style="font-size:16px;" aria-hidden="true">${sec.icon}</span>
            <span>${esc(sec.label)}</span>
          </button>`
        ).join("")}
      </nav>

      ${renderActiveSection(p, dc, dw)}
    `;

    bindEvents();
  }

  function renderActiveSection(p, dc, dw) {
    switch (activeSection) {
      case "temas":
        return renderThemesTab(p);
      case "fundos":
        return renderBackgroundsTab(p);
      case "boot":
        return renderBootTab(p);
      case "notificacoes":
        return renderNotificationsTab(p);
      case "dashboard":
        return renderDashboardTab(dc, dw);
      case "acessibilidade":
        return renderAccessibilityTab(p);
      case "sistema":
        return renderSystemTab(p);
      case "arquitetura":
      default:
        return renderArchitectureTab(p);
    }
  }

  function renderArchitectureTab(p) {
    const activeDesignMeta = UI_DESIGNS.find((d) => d.id === p.uiStyle) || UI_DESIGNS[0];
    return `
      <section class="panel corner-tick">
        <header class="panel-head">
          <div>
            <h2 class="panel-title">Desenho da Interface (6 Arquiteturas Distintas)</h2>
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
    const filteredThemes =
      themeCat === "Todos"
        ? THEMES
        : themeCat === "Claro"
          ? THEMES.filter((t) => t.cat === "Claro" || t.mode === "light")
          : THEMES.filter((t) => t.cat === themeCat);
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
            <span>Aplicar Pacote Completo (Tema + Fonte + Fundo + Boot)</span>
          </label>
          <button type="button" class="btn btn-sm btn-primary">Primária</button>
          <button type="button" class="btn btn-sm btn-secondary">Secundária</button>
        </div>
      </section>

      <section class="panel">
        <header class="panel-head">
          <div>
            <h2 class="panel-title">Pacotes &amp; Temas Unificados (${THEMES.length} Paletas OKLCH)</h2>
            <p class="panel-sub">${asPack ? "Clicar em um cartão aplica o pacote completo do O.R.O.S." : "Modo Paleta: aplica apenas as cores preservando fundo, fonte e boot."}</p>
          </div>
          <div class="chip-row">
            ${["Todos", "Profissional", "Futurista", "Moderno", "Industrial", "Claro"]
              .map((cat) => `<button type="button" class="chip ${themeCat === cat ? "active" : ""}" data-theme-cat="${cat}">${cat}</button>`)
              .join("")}
          </div>
        </header>
        <div class="studio-card-grid">
          ${filteredThemes
            .map(
              (t) => `
            <button type="button" data-pick-theme="${esc(t.id)}" class="panel-quiet panel-selectable studio-card ${p.theme === t.id ? "selected" : ""}">
              <div class="theme-swatch-stage" style="background:radial-gradient(circle at 82% 20%, ${t.p}38, transparent 58%), radial-gradient(circle at 18% 88%, ${t.s}2c, transparent 58%), linear-gradient(145deg, ${t.surface}, ${t.bg});">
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

      <section class="panel">
        <header class="panel-head">
          <div>
            <h3 class="panel-title">Substituição Manual de Cores (Primária &amp; Secundária)</h3>
            <p class="panel-sub">Aplicação instantânea na UI, Núcleo 3D, Pulse e nos ${BACKGROUND_MODES.length} fundos Canvas</p>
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
    `;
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

  function renderBootTab(p) {
    const filteredBoots = bootCat === "Todos" ? BOOT_STYLES : BOOT_STYLES.filter((b) => b.cat === bootCat);
    return `
      <section class="panel">
        <header class="panel-head">
          <div>
            <h2 class="panel-title">Telas de Carregamento / Boot (${BOOT_STYLES.length} Sequências)</h2>
            <p class="panel-sub">Todas as 14 sequências do O.R.O.S. atual + 5 sequências v2 com o Núcleo 3D</p>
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
    const order = Array.isArray(dc.widgetOrder) ? dc.widgetOrder : Object.keys(WIDGET_LABELS);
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
          </div>
        </article>
      </section>
    `;
  }

  function renderSystemTab(p) {
    return `
      <section class="grid-12">
        <article class="panel col-span-5">
          <div class="panel-head">
            <div>
              <h2 class="panel-title">Voz do O.R.O.S. (PipeWire)</h2>
              <p class="panel-sub">Faster-Whisper + Piper PT-BR offline</p>
            </div>
            <button type="button" id="cfg-test-voice" class="btn btn-sm">Testar Voz</button>
          </div>
          <select id="cfg-voice-profile" class="field">
            <option value="piper-faber" ${p.voiceProfile === "piper-faber" ? "selected" : ""}>Piper PT-BR : faber-medium (Offline)</option>
            <option value="piper-jeff" ${p.voiceProfile === "piper-jeff" ? "selected" : ""}>Piper PT-BR : jeff-medium (Offline)</option>
            <option value="piper-cadu" ${p.voiceProfile === "piper-cadu" ? "selected" : ""}>Piper PT-BR : cadu-medium (Offline)</option>
            <option value="edge-tts" ${p.voiceProfile === "edge-tts" ? "selected" : ""}>Edge Neural PT-BR (Online fallback)</option>
          </select>
          <div style="display:flex;justify-content:space-between;align-items:center;">
            <span style="font-size:var(--text-xs);">Velocidade de fala (<span id="cfg-speech-val">${p.speechRate}</span>x)</span>
            <input id="cfg-speech-rate" type="range" min="0.8" max="1.4" step="0.1" value="${p.speechRate}" style="width:140px;">
          </div>
          <label style="display:flex;justify-content:space-between;font-size:var(--text-xs);cursor:pointer;">
            <span>Wake word ("OROS") via oros-wake.service</span>
            <input id="cfg-wake-word" type="checkbox" ${p.wakeWord ? "checked" : ""}>
          </label>
        </article>

        <article class="panel col-span-7">
          <div class="panel-head">
            <div>
              <h2 class="panel-title">Roteamento de Inteligência (Local / Híbrido)</h2>
              <p class="panel-sub">Orquestrador qwen2.5:3b (4 GB VRAM) + delegação agy</p>
            </div>
            <span class="badge badge-success">ORÇAMENTO API: US$ ${p.monthlyBudgetUsd}/MÊS</span>
          </div>
          <div style="display:grid;grid-template-columns:1fr 1fr;gap:10px;">
            <label class="panel-quiet" style="display:flex;gap:8px;align-items:flex-start;cursor:pointer;">
              <input type="radio" name="cfg-ai-mode" value="local" ${p.aiMode === "local" ? "checked" : ""}>
              <span><strong style="font-size:var(--text-xs);display:block;">Local (Offline)</strong><small style="color:var(--text-soft);">Ollama CUDA + llama.cpp sm_75</small></span>
            </label>
            <label class="panel-quiet" style="display:flex;gap:8px;align-items:flex-start;cursor:pointer;">
              <input type="radio" name="cfg-ai-mode" value="hybrid" ${p.aiMode === "hybrid" ? "checked" : ""}>
              <span><strong style="font-size:var(--text-xs);display:block;">Híbrido (Com Teto US$ 10)</strong><small style="color:var(--text-soft);">Fallback externo apenas sob demanda</small></span>
            </label>
          </div>
          <div style="display:grid;grid-template-columns:1fr 2fr;gap:10px;">
            <select id="cfg-ai-provider" class="field">
              <option value="ollama-local" ${p.aiProvider === "ollama-local" ? "selected" : ""}>Ollama (127.0.0.1:11434)</option>
              <option value="llamacpp" ${p.aiProvider === "llamacpp" ? "selected" : ""}>llama.cpp (CUDA sm_75)</option>
              <option value="openai" ${p.aiProvider === "openai" ? "selected" : ""}>OpenAI API (Stub Etapa 2)</option>
            </select>
            <div style="display:flex;gap:8px;">
              <input id="cfg-api-key" type="${showKey ? "text" : "password"}" class="field mono" value="${esc(p.apiKey)}">
              <button type="button" id="cfg-toggle-key" class="btn btn-sm">${showKey ? "Ocultar" : "Mostrar"}</button>
            </div>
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

  function bindEvents() {
    container.querySelectorAll("[data-studio-sec]").forEach((btn) => {
      btn.addEventListener("click", () => {
        activeSection = btn.getAttribute("data-studio-sec");
        playSoundCue("click", store.state.prefs);
        draw();
      });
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
      btn.addEventListener("click", () => {
        const themeId = btn.getAttribute("data-pick-theme");
        const meta = THEMES.find((t) => t.id === themeId);
        const asPack = store.state.prefs.applyThemeAsPack !== false;
        const patch = asPack ? getThemePackPatch(themeId) : { theme: themeId, accent: "", secondary: "" };
        store.updatePrefs(patch);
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

    // Tab 8: Sistema
    container.querySelector("#cfg-voice-profile")?.addEventListener("change", (e) => store.updatePrefs({ voiceProfile: e.target.value }));
    container.querySelector("#cfg-speech-rate")?.addEventListener("input", (e) => {
      const v = Number(e.target.value);
      const lbl = container.querySelector("#cfg-speech-val");
      if (lbl) lbl.textContent = String(v);
      store.updatePrefs({ speechRate: v });
    });
    container.querySelector("#cfg-wake-word")?.addEventListener("change", (e) => store.updatePrefs({ wakeWord: e.target.checked }));
    container.querySelector("#cfg-test-voice")?.addEventListener("click", () => {
      lifeState.set("communicating", { source: "VOICE", reason: "Teste de síntese Piper", durationMs: 1300 });
      shell.notifyUser({
        title: "Teste de voz Piper",
        detail: `"Pronto para servir, Senhor." (${store.state.prefs.voiceProfile})`,
        module: "Config",
        statusLabel: "Voz",
        level: "info",
        forcePreview: true,
      });
    });
    container.querySelectorAll("[name='cfg-ai-mode']").forEach((r) => {
      r.addEventListener("change", () => store.updatePrefs({ aiMode: r.value }));
    });
    container.querySelector("#cfg-ai-provider")?.addEventListener("change", (e) => store.updatePrefs({ aiProvider: e.target.value }));
    container.querySelector("#cfg-api-key")?.addEventListener("change", (e) => store.updatePrefs({ apiKey: e.target.value }));
    container.querySelector("#cfg-toggle-key")?.addEventListener("click", () => { showKey = !showKey; draw(); });
    container.querySelectorAll("[data-path-key]").forEach((inp) => {
      inp.addEventListener("change", () => store.updatePrefs({ [inp.getAttribute("data-path-key")]: inp.value }));
    });
    container.querySelector("#cfg-autonomy")?.addEventListener("change", (e) => store.updatePrefs({ autonomyLevel: e.target.value }));
    container.querySelector("#cfg-confirm-vault")?.addEventListener("change", (e) => store.updatePrefs({ confirmVaultWrite: e.target.checked }));
  }

  draw();
  return () => {};
}
