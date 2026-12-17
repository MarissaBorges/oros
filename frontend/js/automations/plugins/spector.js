/* O.R.O.S. Automation Plugin: Spector (Inteligência Comercial & Prospecção) */

import {
  escHtml,
  formatRelativeBr,
  renderKpiStrip,
  renderQrSvgFromText,
  renderSectionHeader,
  renderStatusPill,
} from "../contract.js";
import {
  animateElementPop,
  animateInlineReveal,
  animateStagger,
  isMotionDisabled,
} from "../../motion.js";

const FALLBACK_STATES = [
  { uf: "AC", name: "Acre", capital: "Rio Branco", macro_region: "Norte" },
  { uf: "AL", name: "Alagoas", capital: "Maceió", macro_region: "Nordeste" },
  { uf: "AM", name: "Amazonas", capital: "Manaus", macro_region: "Norte" },
  { uf: "AP", name: "Amapá", capital: "Macapá", macro_region: "Norte" },
  { uf: "BA", name: "Bahia", capital: "Salvador", macro_region: "Nordeste" },
  { uf: "CE", name: "Ceará", capital: "Fortaleza", macro_region: "Nordeste" },
  { uf: "DF", name: "Distrito Federal", capital: "Brasília", macro_region: "Centro-Oeste" },
  { uf: "ES", name: "Espírito Santo", capital: "Vitória", macro_region: "Sudeste" },
  { uf: "GO", name: "Goiás", capital: "Goiânia", macro_region: "Centro-Oeste" },
  { uf: "MA", name: "Maranhão", capital: "São Luís", macro_region: "Nordeste" },
  { uf: "MG", name: "Minas Gerais", capital: "Belo Horizonte", macro_region: "Sudeste" },
  { uf: "MS", name: "Mato Grosso do Sul", capital: "Campo Grande", macro_region: "Centro-Oeste" },
  { uf: "MT", name: "Mato Grosso", capital: "Cuiabá", macro_region: "Centro-Oeste" },
  { uf: "PA", name: "Pará", capital: "Belém", macro_region: "Norte" },
  { uf: "PB", name: "Paraíba", capital: "João Pessoa", macro_region: "Nordeste" },
  { uf: "PE", name: "Pernambuco", capital: "Recife", macro_region: "Nordeste" },
  { uf: "PI", name: "Piauí", capital: "Teresina", macro_region: "Nordeste" },
  { uf: "PR", name: "Paraná", capital: "Curitiba", macro_region: "Sul" },
  { uf: "RJ", name: "Rio de Janeiro", capital: "Rio de Janeiro", macro_region: "Sudeste" },
  { uf: "RN", name: "Rio Grande do Norte", capital: "Natal", macro_region: "Nordeste" },
  { uf: "RO", name: "Rondônia", capital: "Porto Velho", macro_region: "Norte" },
  { uf: "RR", name: "Roraima", capital: "Boa Vista", macro_region: "Norte" },
  { uf: "RS", name: "Rio Grande do Sul", capital: "Porto Alegre", macro_region: "Sul" },
  { uf: "SC", name: "Santa Catarina", capital: "Florianópolis", macro_region: "Sul" },
  { uf: "SE", name: "Sergipe", capital: "Aracaju", macro_region: "Nordeste" },
  { uf: "SP", name: "São Paulo", capital: "São Paulo", macro_region: "Sudeste" },
  { uf: "TO", name: "Tocantins", capital: "Palmas", macro_region: "Norte" },
];

const COMPANY_TYPES = ["MEI", "EI", "SLU", "LTDA", "S/A"];
const COMPANY_SIZES = ["MEI", "ME", "EPP", "Médio/Grande Porte"];
const MACRO_REGIONS = ["", "Sudeste", "Sul", "Nordeste", "Centro-Oeste", "Norte"];
const FAVORITES_STORAGE_KEY = "oros.spector.favorites";
const FAVORITES_DATA_STORAGE_KEY = "oros.spector.favorites.items";

const FIELD_STATUS_LABELS = {
  VERIFIED: { label: "Site identificado", cls: "is-ok" },
  UNVERIFIED: { label: "Observado", cls: "" },
  NOT_FOUND: { label: "Em investigação", cls: "" },
  NOT_SEARCHED: { label: "Não verificado", cls: "" },
  UNAVAILABLE: { label: "Fonte indisponível", cls: "" },
  CONFLICTING: { label: "Conflito de domínio", cls: "" },
  ABSENCE_CONFIRMED: { label: "Sem site confirmado", cls: "is-offer" },
};

export function formatFieldStatus(attr, fallbackLegacyStatus = "unknown") {
  const st = attr && typeof attr === "object" ? attr.status : "";
  if (st && FIELD_STATUS_LABELS[st]) {
    return FIELD_STATUS_LABELS[st];
  }
  if (fallbackLegacyStatus === "has_website") return { label: "Site identificado", cls: "is-ok" };
  if (fallbackLegacyStatus === "no_website") return { label: "Em investigação", cls: "" };
  if (fallbackLegacyStatus === "social_only") return { label: "Só redes sociais", cls: "" };
  if (fallbackLegacyStatus === "broken_website") return { label: "Site indisponível", cls: "" };
  return { label: "Não verificado", cls: "" };
}

export function hasVerifiedWhatsApp(lead) {
  if (!lead || typeof lead !== "object") return false;
  const socialWa = lead.social_profiles && typeof lead.social_profiles === "object" ? lead.social_profiles.whatsapp : "";
  const attrWa = lead.field_attributes?.whatsapp?.value;
  return Boolean((typeof socialWa === "string" && socialWa.trim()) || (typeof attrWa === "string" && attrWa.trim()));
}

async function jsonReq(url, options = {}) {
  const headers = { "Content-Type": "application/json", ...(options.headers || {}) };
  const csrfMatch = document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/);
  if (csrfMatch && !headers["X-CSRFToken"]) {
    headers["X-CSRFToken"] = decodeURIComponent(csrfMatch[1]);
  }
  const res = await fetch(url, { ...options, headers });
  const text = await res.text();
  let data = {};
  try {
    data = text ? JSON.parse(text) : {};
  } catch {
    data = { raw: text };
  }
  if (!res.ok) {
    const err = new Error(data?.error || `HTTP ${res.status}`);
    err.status = res.status;
    err.data = data;
    throw err;
  }
  return data;
}

export function createSpectorPlugin({ store, lifeState, shell } = {}) {
  let overview = null;
  let lastError = "";
  let configMsg = "";
  let lastSearchResult = null;
  let lastSendResult = null;
  let selectedSources = new Set();
  let loading = false;
  let runningSearch = false;
  let enrichingId = "";
  let sendingMsg = false;
  let qrLoading = false;
  let savingCfg = false;
  let detectingLoc = false;
  let pollTimer = null;
  let defaultsApplied = false;
  let deepScanningId = "";
  let activeBiSessionId = "";
  let activeEventSource = null;
  let biDossiers = [];
  let favoriteIds = new Set();
  let favoriteSnapshots = {};
  let resolvedFavorites = [];
  try {
    if (typeof localStorage !== "undefined") {
      const savedFavs = JSON.parse(localStorage.getItem(FAVORITES_STORAGE_KEY) || "[]");
      if (Array.isArray(savedFavs)) favoriteIds = new Set(savedFavs.map(String).filter(Boolean));
      const savedSnaps = JSON.parse(localStorage.getItem(FAVORITES_DATA_STORAGE_KEY) || "{}");
      if (savedSnaps && typeof savedSnaps === "object" && !Array.isArray(savedSnaps)) {
        favoriteSnapshots = savedSnaps;
      }
    }
  } catch {
    favoriteIds = new Set();
    favoriteSnapshots = {};
  }

  function getLeadKey(lead) {
    return String(
      lead?.company_id ||
        lead?.entity_id ||
        lead?.maps_url ||
        lead?.trade_name ||
        lead?.company_name ||
        lead?.legal_name ||
        ""
    ).trim();
  }

  function getLeadCandidateKeys(lead) {
    const out = [];
    for (const raw of [
      lead?.company_id,
      lead?.entity_id,
      lead?.maps_url,
      lead?.trade_name,
      lead?.company_name,
      lead?.legal_name,
    ]) {
      const clean = String(raw || "").trim();
      if (clean && !out.includes(clean)) out.push(clean);
    }
    return out;
  }

  function isLeadFavorite(lead) {
    return getLeadCandidateKeys(lead).some((k) => favoriteIds.has(k));
  }

  function saveFavorites() {
    try {
      if (typeof localStorage !== "undefined") {
        localStorage.setItem(FAVORITES_STORAGE_KEY, JSON.stringify(Array.from(favoriteIds)));
        localStorage.setItem(FAVORITES_DATA_STORAGE_KEY, JSON.stringify(favoriteSnapshots));
      }
    } catch {
      // ignore storage failure
    }
  }

  async function hydrateFavoriteCompanies() {
    if (favoriteIds.size === 0) {
      resolvedFavorites = [];
      return [];
    }
    try {
      const res = await jsonReq("/api/spector/companies/lookup", {
        method: "POST",
        body: JSON.stringify({ ids: Array.from(favoriteIds) }),
      });
      if (Array.isArray(res?.companies)) {
        resolvedFavorites = res.companies;
        res.companies.forEach((c) => {
          const k = getLeadKey(c);
          if (k && isLeadFavorite(c)) {
            favoriteSnapshots[k] = c;
          }
        });
        saveFavorites();
        notifyPanels();
        return res.companies;
      }
    } catch {
      // keep cached snapshots if offline
    }
    return resolvedFavorites;
  }

  const configForm = {
    default_city: "",
    default_state: "",
    default_region: "",
    default_radius_km: 30,
    default_max_candidates: 10,
    default_min_rating: 4.0,
    auto_enrich_corporate: true,
  };

  const searchForm = {
    query: "",
    target_market: "",
    scope: "regional", // regional | estadual | federal
    city: "",
    state: "",
    region: "",
    radius_km: 30,
    state_mode: "all", // all | capital_only | interior_only | specific_cities
    specific_cities: "",
    macro_region: "",
    states: new Set(),
    capitals_only: false,
    company_types: new Set(),
    company_sizes: new Set(),
    offer_mode: false,
    min_rating: "",
    website_filter: "all",
    only_offer_eligible: false,
    leadListTab: "all", // offer | all | without_website | with_website
    opportunityFilter: "all",
    favoritesOnly: false,
    showHistoryLeads: false,
    max_candidates: 10,
    auto_enrich: true,
  };

  const composer = {
    campaign_id: "",
    company_id: "",
    company_name: "",
    contact_name: "",
    recipient: "",
    content: "",
  };

  const panelListeners = new Set();

  function notifyPanels() {
    panelListeners.forEach((fn) => {
      try {
        fn();
      } catch {
        // ignore stale listener
      }
    });
  }

  function clearPolling() {
    if (pollTimer) {
      clearInterval(pollTimer);
      pollTimer = null;
    }
  }

  function getStatesList() {
    return Array.isArray(overview?.brazilian_states) && overview.brazilian_states.length
      ? overview.brazilian_states
      : FALLBACK_STATES;
  }

  function applyConfigDefaultsToSearch(cfg, force = false) {
    if (!cfg) return;
    if (force || !searchForm.city) searchForm.city = cfg.default_city || "";
    if (force || !searchForm.state) searchForm.state = cfg.default_state || "";
    if (force || !searchForm.region) searchForm.region = cfg.default_region || "";
    if (force) {
      searchForm.radius_km = Number(cfg.default_radius_km) || 30;
      searchForm.max_candidates = Number(cfg.default_max_candidates) || 10;
      searchForm.auto_enrich = cfg.auto_enrich_corporate !== false;
    }
  }

  function syncDefaultsFromOverview(data) {
    if (!data) return;
    if (selectedSources.size === 0 && Array.isArray(data.sources)) {
      data.sources.forEach((s) => {
        if (s.enabled !== false) selectedSources.add(s.name);
      });
    }
    if (data.config && !defaultsApplied) {
      configForm.default_city = data.config.default_city || "";
      configForm.default_state = data.config.default_state || "";
      configForm.default_region = data.config.default_region || "";
      configForm.default_radius_km = Number(data.config.default_radius_km) || 30;
      configForm.default_max_candidates = Number(data.config.default_max_candidates) || 10;
      configForm.default_min_rating = data.config.default_min_rating !== undefined ? Number(data.config.default_min_rating) : 4.0;
      configForm.auto_enrich_corporate = data.config.auto_enrich_corporate !== false;
      applyConfigDefaultsToSearch(data.config, true);
      defaultsApplied = true;
    }
  }

  async function refreshOverview() {
    loading = true;
    lastError = "";
    try {
      const data = await jsonReq("/api/spector/overview");
      overview = data;
      syncDefaultsFromOverview(data);
      hydrateFavoriteCompanies();
      return data;
    } catch (err) {
      lastError = err.message || "Falha ao consultar Spector";
      return null;
    } finally {
      loading = false;
    }
  }

  function getStatus() {
    const enabled = Boolean(overview?.enabled);
    const active = Boolean(overview?.active);
    const waConnected = Boolean(overview?.whatsapp?.connected);
    return {
      status: enabled ? "active" : "paused",
      label: active ? "ATIVO" : enabled ? "PRONTO" : "DESATIVADO",
      tone: active ? "active" : enabled ? "warning" : "muted",
      trigger: waConnected ? "WHATSAPP CONECTADO" : "PROSPECÇÃO COMERCIAL",
      lastRun: formatRelativeBr(overview?.timestamps?.last_run_at),
      kind: "Spector · Inteligência Comercial",
      summary: overview
        ? `${overview.counts?.companies_total ?? 0} empresas · ${overview.counts?.messages_sent ?? 0} envios`
        : "Maps + CNPJ + WhatsApp sob aprovação humana",
    };
  }

  function getWorkspaceTabs() {
    return [
      { id: "search_exec", label: "Busca e Execução", icon: "travel_explore" },
      { id: "events", label: "Eventos", icon: "schedule_send" },
      { id: "metrics", label: "Indicadores", icon: "monitoring" },
    ];
  }

  function whatsappTone(wa) {
    if (!wa) return "muted";
    if (wa.connected) return "active";
    if (wa.status === "qr_ready") return "warning";
    if (wa.status === "error") return "danger";
    return "muted";
  }

  function whatsappLabel(wa) {
    if (!wa) return "DESCONHECIDO";
    if (wa.connected) return "CONECTADO";
    if (wa.status === "qr_ready") return "AGUARDANDO QR";
    if (wa.status === "error") return "ERRO";
    return "DESCONECTADO";
  }

  function ensureQrPolling(onTick) {
    clearPolling();
    if (overview?.whatsapp?.status === "qr_ready" && !overview?.whatsapp?.connected) {
      pollTimer = setInterval(async () => {
        try {
          const wa = await jsonReq("/api/spector/whatsapp/status");
          if (overview) overview.whatsapp = wa;
          if (wa.connected) {
            clearPolling();
            await refreshOverview();
            onTick?.();
            notifyPanels();
          }
        } catch {
          // ignore transient polling failure
        }
      }, 4500);
    }
  }

  function renderQrMarkup(wa) {
    if (wa?.qr_svg) return wa.qr_svg;
    if (wa?.qr_data_url) return `<img src="${escHtml(wa.qr_data_url)}" alt="QR Code WhatsApp Spector">`;
    if (wa?.qr_code) return renderQrSvgFromText(wa.qr_code, { ariaLabel: "QR Code WhatsApp Spector" });
    return "";
  }

  function formatCapital(val) {
    if (val === null || val === undefined || Number.isNaN(Number(val))) return "";
    return Number(val).toLocaleString("pt-BR", { style: "currency", currency: "BRL" });
  }

  function mergeLeads(ov) {
    const hasSearch = Boolean(lastSearchResult);
    const fromSearch = Array.isArray(lastSearchResult?.companies) && lastSearchResult.companies.length
      ? lastSearchResult.companies
      : Array.isArray(lastSearchResult?.hits)
        ? lastSearchResult.hits.map((h) => ({
            company_id: h.company_id || "",
            campaign_id: lastSearchResult.campaign_id || "",
            company_name: h.company_name,
            legal_name: h.company_name,
            contact_name: h.public_contact_name || h.company_name,
            recipient: h.phone || "",
            phone: h.phone || "",
            address: h.address || "",
            website: h.website || h.source_url,
            maps_url: h.maps_url || h.source_url,
            city: h.city || "",
            state: h.state || "",
            document_number: h.document_number || "",
            status: h.decision || "descoberto",
            enrichment_status: "maps_only",
          }))
        : [];
    if (hasSearch && !searchForm.showHistoryLeads) {
      return fromSearch;
    }
    const fromOverview = Array.isArray(ov?.recent_opportunities) ? ov.recent_opportunities : [];
    const combined = [...fromSearch, ...fromOverview];
    const seen = new Set();
    const out = [];
    for (const item of combined) {
      const key = item.company_id || `${item.legal_name || item.company_name}:${item.maps_url || item.website || ""}`;
      if (seen.has(key)) continue;
      seen.add(key);
      out.push(item);
    }
    return out;
  }

  // -------------------------------------------------------------------------
  // Push-In Side Configuration Drawer (Separated from Search)
  // -------------------------------------------------------------------------
  function renderConfigPanel(container, ctx) {
    function captureCfgInputs() {
      const st = container.querySelector("#spector-cfg-state");
      const ct = container.querySelector("#spector-cfg-city");
      const rg = container.querySelector("#spector-cfg-region");
      const rd = container.querySelector("#spector-cfg-radius");
      const mx = container.querySelector("#spector-cfg-max");
      const mr = container.querySelector("#spector-cfg-min-rating");
      const en = container.querySelector("#spector-cfg-enrich");
      if (st) configForm.default_state = st.value;
      if (ct) configForm.default_city = ct.value;
      if (rg) configForm.default_region = rg.value;
      if (rd) configForm.default_radius_km = Number(rd.value) || 30;
      if (mx) configForm.default_max_candidates = Number(mx.value) || 10;
      if (mr) configForm.default_min_rating = Number(mr.value) || 4.0;
      if (en) configForm.auto_enrich_corporate = en.checked;
    }

    function drawCfg() {
      const ov = overview || { enabled: false, active: false, whatsapp: { status: "disconnected", provider: "simulated" }, sources: [] };
      const wa = ov.whatsapp || {};
      const qrMarkup = renderQrMarkup(wa);
      const states = getStatesList();

      container.innerHTML = `
        <div class="oros-auto-drawer-body">
          ${lastError ? `<div class="oros-auto-alert is-danger" role="alert">${escHtml(lastError)}</div>` : ""}
          ${configMsg ? `<div class="oros-auto-alert is-success">${escHtml(configMsg)}</div>` : ""}

          <!-- Ativação do Módulo -->
          <section class="oros-auto-section" style="padding:var(--space-3);">
            <div class="oros-auto-section-head">
              <div>
                <span class="kicker">MÓDULO SPECTOR</span>
                <div style="margin-top:4px;">${renderStatusPill({ label: ov.enabled ? "HABILITADO" : "DESATIVADO", tone: ov.enabled ? "active" : "muted" })}</div>
              </div>
              <button type="button" id="spector-cfg-toggle-btn" class="btn btn-sm ${ov.enabled ? "" : "btn-primary"}">
                ${ov.enabled ? "Desativar" : "Ativar Spector"}
              </button>
            </div>
          </section>

          <!-- Localização Padrão -->
          <form id="spector-cfg-form" class="oros-auto-section" style="padding:var(--space-3);">
            ${renderSectionHeader({
              kicker: "LOCALIZAÇÃO PADRÃO",
              title: "Minha Cidade, Região & Estado",
              actionsHtml: `
                <button type="button" id="spector-detect-loc-btn" class="btn btn-sm" ${detectingLoc ? "disabled" : ""}>
                  <span class="material-symbols-outlined" aria-hidden="true">my_location</span>
                  <span>${detectingLoc ? "Detectando..." : "Sugerir"}</span>
                </button>`,
            })}
            <p style="margin:0;font-size:11px;color:var(--text-soft);">
              Usada por padrão nos filtros <strong>Regional</strong> e <strong>Estadual</strong>. Você ainda poderá buscar em qualquer outra cidade ou estado na aba de busca.
            </p>
            <div class="oros-auto-grid-2" style="gap:8px;">
              <div>
                <label class="oros-auto-kpi-label" for="spector-cfg-state">Estado (UF)</label>
                <select id="spector-cfg-state" class="field">
                  <option value="">Não definido</option>
                  ${states
                    .map(
                      (s) =>
                        `<option value="${escHtml(s.uf)}" ${configForm.default_state === s.uf ? "selected" : ""}>${escHtml(s.uf)} — ${escHtml(s.name)}</option>`
                    )
                    .join("")}
                </select>
              </div>
              <div>
                <label class="oros-auto-kpi-label" for="spector-cfg-radius">Raio Regional</label>
                <select id="spector-cfg-radius" class="field">
                  ${[10, 25, 30, 50, 100, 150]
                    .map(
                      (km) =>
                        `<option value="${km}" ${Number(configForm.default_radius_km) === km ? "selected" : ""}>${km} km</option>`
                    )
                    .join("")}
                </select>
              </div>
            </div>
            <div>
              <label class="oros-auto-kpi-label" for="spector-cfg-city">Cidade Padrão</label>
              <input id="spector-cfg-city" class="field" placeholder="Ex: Campinas, Curitiba, São Paulo..." value="${escHtml(configForm.default_city)}">
            </div>
            <div>
              <label class="oros-auto-kpi-label" for="spector-cfg-region">Região / Cidades Próximas</label>
              <input id="spector-cfg-region" class="field" placeholder="Ex: Região Metropolitana, ABC, Vale do Paraíba..." value="${escHtml(configForm.default_region)}">
            </div>

            <div class="oros-auto-grid-2" style="gap:8px;align-items:end;">
              <div>
                <label class="oros-auto-kpi-label" for="spector-cfg-max">Limite Padrão</label>
                <input id="spector-cfg-max" type="number" min="1" max="50" class="field" value="${escHtml(configForm.default_max_candidates)}">
              </div>
              <div>
                <label class="oros-auto-kpi-label" for="spector-cfg-min-rating">Nota Mín. Oferta</label>
                <select id="spector-cfg-min-rating" class="field">
                  ${[3.5, 4.0, 4.3, 4.5]
                    .map(
                      (r) =>
                        `<option value="${r}" ${Number(configForm.default_min_rating) === r ? "selected" : ""}>≥ ${r.toFixed(1)} ★</option>`
                    )
                    .join("")}
                </select>
              </div>
            </div>

            <label class="oros-auto-source-chip ${configForm.auto_enrich_corporate ? "is-checked" : ""}" style="justify-content:center;">
              <input type="checkbox" id="spector-cfg-enrich" ${configForm.auto_enrich_corporate ? "checked" : ""}>
              <span>Enriquecer CNPJ, Porte, Avaliações &amp; Site</span>
            </label>

            <div>
              <span class="oros-auto-kpi-label" style="display:block;margin-bottom:6px;">Fontes de Busca (100% Gratuitas)</span>
              <div class="oros-auto-source-list">
                ${(ov.sources || [])
                  .map((src) => {
                    const checked = selectedSources.has(src.name);
                    return `
                      <label class="oros-auto-source-chip ${checked ? "is-checked" : ""}" title="${escHtml(src.description || src.kind)}">
                        <input type="checkbox" data-spector-cfg-source="${escHtml(src.name)}" ${checked ? "checked" : ""}>
                        <span class="mono">${escHtml(src.name)}</span>
                      </label>`;
                  })
                  .join("")}
              </div>
            </div>

            <div style="display:flex;justify-content:flex-end;">
              <button type="submit" class="btn btn-sm btn-primary" ${savingCfg ? "disabled" : ""}>
                <span>${savingCfg ? "Salvando..." : "Salvar Configurações"}</span>
              </button>
            </div>
          </form>

          <!-- Pareamento WhatsApp QR Code -->
          <section class="oros-auto-section" style="padding:var(--space-3);" aria-label="Pareamento WhatsApp">
            ${renderSectionHeader({
              kicker: "CANAL WHATSAPP WEB",
              title: "Pareamento por QR Code",
              actionsHtml: `
                <button type="button" id="spector-qr-btn" class="btn btn-sm btn-primary" ${qrLoading ? "disabled" : ""}>
                  <span class="material-symbols-outlined" aria-hidden="true">qr_code_2</span>
                  <span>${qrLoading ? "Gerando..." : wa.qr_code ? "Atualizar QR" : "Gerar QR"}</span>
                </button>
                ${
                  wa.connected || wa.status === "qr_ready"
                    ? `<button type="button" id="spector-wa-disc-btn" class="btn btn-sm btn-ghost">Desconectar</button>`
                    : ""
                }
              `,
            })}
            <div class="oros-auto-qr-card" style="padding:var(--space-3);">
              ${
                wa.connected
                  ? `<span class="material-symbols-outlined" style="font-size:36px;color:var(--state-success);" aria-hidden="true">verified</span>
                     <strong>WhatsApp Conectado</strong>
                     <span class="mono" style="font-size:var(--text-xs);color:var(--text-soft);">${escHtml(wa.phone_number || "Sessão ativa")}</span>`
                  : qrMarkup
                    ? `<div class="oros-auto-qr-frame">${qrMarkup}</div>
                       <span style="font-size:11px;color:var(--text-soft);">Aparelhos conectados → Conectar aparelho</span>`
                    : `<span class="material-symbols-outlined" style="font-size:32px;color:var(--accent);" aria-hidden="true">qr_code_scanner</span>
                       <span style="font-size:11px;color:var(--text-soft);">Gere o QR Code para parear o WhatsApp do Spector.</span>`
              }
            </div>
            ${
              wa.provider === "simulated"
                ? `<div class="oros-auto-alert is-warning">
                     <strong>Simulação local:</strong> configure <code>SPECTOR_WHATSAPP_BOT_URL</code> para celular real.
                   </div>`
                : ""
            }
          </section>
        </div>
      `;

      container.querySelector("#spector-cfg-toggle-btn")?.addEventListener("click", async () => {
        captureCfgInputs();
        try {
          const nextEnabled = !ov.enabled;
          const res = await jsonReq("/api/spector/toggle", {
            method: "POST",
            body: JSON.stringify({ enabled: nextEnabled }),
          });
          overview = res.overview || overview;
          if (overview) overview.enabled = res.enabled;
          store?.emitEvent?.("SPECTOR", nextEnabled ? "spector.enabled" : "spector.disabled", {}, 2.0);
          ctx?.onStatusUpdated?.();
          notifyPanels();
          drawCfg();
        } catch (err) {
          lastError = err.message;
          drawCfg();
        }
      });

      container.querySelector("#spector-detect-loc-btn")?.addEventListener("click", async () => {
        captureCfgInputs();
        detectingLoc = true;
        configMsg = "";
        lastError = "";
        drawCfg();
        try {
          const loc = await jsonReq("/api/spector/location/detect");
          if (loc.detected) {
            if (loc.city) configForm.default_city = loc.city;
            if (loc.state) configForm.default_state = loc.state;
            if (loc.region) configForm.default_region = loc.region;
            configMsg = `Localização aproximada sugerida (${loc.city || "?"}/${loc.state || "?"}). Revise e clique em Salvar.`;
          } else {
            lastError = "Não foi possível sugerir a localização automaticamente. Preencha manualmente.";
          }
        } catch (err) {
          lastError = err.message;
        } finally {
          detectingLoc = false;
          drawCfg();
        }
      });

      container.querySelectorAll("[data-spector-cfg-source]").forEach((chk) => {
        chk.addEventListener("change", () => {
          const name = chk.getAttribute("data-spector-cfg-source");
          if (chk.checked) selectedSources.add(name);
          else selectedSources.delete(name);
          chk.closest(".oros-auto-source-chip")?.classList.toggle("is-checked", chk.checked);
        });
      });

      container.querySelector("#spector-cfg-form")?.addEventListener("submit", async (e) => {
        e.preventDefault();
        captureCfgInputs();
        savingCfg = true;
        configMsg = "";
        lastError = "";
        drawCfg();
        try {
          const res = await jsonReq("/api/spector/config", {
            method: "POST",
            body: JSON.stringify({
              default_city: configForm.default_city.trim(),
              default_state: configForm.default_state.trim(),
              default_region: configForm.default_region.trim(),
              default_radius_km: Number(configForm.default_radius_km) || 30,
              default_max_candidates: Number(configForm.default_max_candidates) || 10,
              default_min_rating: Number(configForm.default_min_rating) || 4.0,
              auto_enrich_corporate: Boolean(configForm.auto_enrich_corporate),
              enabled_sources: Array.from(selectedSources),
            }),
          });
          if (res.overview) overview = res.overview;
          applyConfigDefaultsToSearch(res.config, true);
          configMsg = "Configurações salvas e aplicadas à busca.";
          shell?.notifyUser?.({
            title: "Spector configurado",
            detail: configForm.default_city
              ? `Padrão definido: ${configForm.default_city}/${configForm.default_state || "BR"}`
              : "Configurações atualizadas.",
            module: "Spector",
            statusLabel: "Salvo",
            level: "success",
          });
          notifyPanels();
        } catch (err) {
          lastError = err.message;
        } finally {
          savingCfg = false;
          drawCfg();
        }
      });

      container.querySelector("#spector-qr-btn")?.addEventListener("click", async () => {
        captureCfgInputs();
        qrLoading = true;
        lastError = "";
        drawCfg();
        try {
          const waRes = await jsonReq("/api/spector/whatsapp/qr", { method: "POST", body: "{}" });
          if (overview) overview.whatsapp = waRes;
          ensureQrPolling(() => ctx?.onStatusUpdated?.());
        } catch (err) {
          lastError = err.message;
        } finally {
          qrLoading = false;
          ctx?.onStatusUpdated?.();
          drawCfg();
        }
      });

      container.querySelector("#spector-wa-disc-btn")?.addEventListener("click", async () => {
        captureCfgInputs();
        clearPolling();
        try {
          const waRes = await jsonReq("/api/spector/whatsapp/disconnect", { method: "POST", body: "{}" });
          if (overview) overview.whatsapp = waRes;
          ctx?.onStatusUpdated?.();
          drawCfg();
        } catch (err) {
          lastError = err.message;
          drawCfg();
        }
      });

      ensureQrPolling(() => ctx?.onStatusUpdated?.());
    }

    drawCfg();
    refreshOverview().then(() => drawCfg());

    const unsub = () => panelListeners.delete(drawCfg);
    panelListeners.add(drawCfg);

    return {
      cleanup() {
        unsub();
        clearPolling();
      },
    };
  }

  // -------------------------------------------------------------------------
  // Full-Screen Workspace (Busca e Execução | Eventos | Indicadores)
  // -------------------------------------------------------------------------
  function renderPanel(container, ctx) {
    const activeTheme = ctx?.theme?.getTokens?.() || {};
    let currentTokens = activeTheme;
    const currentTab = ctx?.activeTab || "search_exec";

    function captureInputs() {
      const qEl = container.querySelector("#spector-search-query");
      const mEl = container.querySelector("#spector-search-market");
      const cEl = container.querySelector("#spector-search-city");
      const sEl = container.querySelector("#spector-search-state");
      const rEl = container.querySelector("#spector-search-region");
      const radEl = container.querySelector("#spector-search-radius");
      const smEl = container.querySelector("#spector-state-mode");
      const scEl = container.querySelector("#spector-specific-cities");
      const mrEl = container.querySelector("#spector-macro-region");
      const capEl = container.querySelector("#spector-capitals-only");
      const lEl = container.querySelector("#spector-search-limit");
      const enEl = container.querySelector("#spector-search-enrich");
      const minREl = container.querySelector("#spector-min-rating");
      const wfEl = container.querySelector("#spector-website-filter");

      if (qEl) searchForm.query = qEl.value;
      if (mEl) searchForm.target_market = mEl.value;
      if (cEl) searchForm.city = cEl.value;
      if (sEl) searchForm.state = sEl.value;
      if (rEl) searchForm.region = rEl.value;
      if (radEl) searchForm.radius_km = Number(radEl.value) || 30;
      if (smEl) searchForm.state_mode = smEl.value;
      if (scEl) searchForm.specific_cities = scEl.value;
      if (mrEl) searchForm.macro_region = mrEl.value;
      if (capEl) searchForm.capitals_only = capEl.checked;
      if (lEl) searchForm.max_candidates = Number(lEl.value) || 10;
      if (enEl) searchForm.auto_enrich = enEl.checked;
      if (minREl) searchForm.min_rating = minREl.value;
      if (wfEl) searchForm.website_filter = wfEl.value;

      const cName = container.querySelector("#spector-send-company");
      const cRecip = container.querySelector("#spector-send-recipient");
      const cMsg = container.querySelector("#spector-send-content");
      if (cName) composer.company_name = cName.value;
      if (cRecip) composer.recipient = cRecip.value;
      if (cMsg) composer.content = cMsg.value;
    }

    const OSM_CATEGORY_LABELS = {
      restaurant: "Restaurante",
      fast_food: "Lanchonete",
      cafe: "Café",
      bakery: "Padaria",
      bar: "Bar",
      pharmacy: "Farmácia",
      clinic: "Clínica",
      dentist: "Odontologia",
      doctors: "Médico",
      veterinary: "Veterinária",
      supermarket: "Supermercado",
      convenience: "Mercado",
      car_repair: "Oficina",
      car_parts: "Autopeças",
      hairdresser: "Salão / Barbearia",
      beauty: "Estética",
      clothes: "Moda",
      hotel: "Hotel",
      guest_house: "Pousada",
      fuel: "Posto",
      office: "Escritório",
      lawyer: "Advocacia",
      accountant: "Contabilidade",
      estate_agent: "Imobiliária",
      pet: "Pet Shop",
      car_wash: "Lava-jato",
      company: "Empresa",
      consulting: "Consultoria",
      it: "Tecnologia",
      computer: "Informática",
      laboratory: "Laboratório",
    };

    function formatCategoryLabel(rawCat) {
      if (!rawCat) return "";
      const key = String(rawCat).trim().toLowerCase();
      return OSM_CATEGORY_LABELS[key] || key.replace(/_/g, " ");
    }

    function formatEnrichStatusLabel(rawStatus) {
      const map = {
        enriched: "CNPJ Verificado",
        partial: "Parcial",
        maps_only: "Mapa · OSM",
        pending: "Pendente",
      };
      return map[rawStatus] || rawStatus || "Mapa";
    }

    function renderCompanyCard(lead, idx) {
      const displayName = lead.trade_name || lead.company_name || lead.legal_name || "Empresa";
      const legalName = lead.legal_name && lead.legal_name !== displayName ? lead.legal_name : "";
      const partnersText = Array.isArray(lead.partners) && lead.partners.length
        ? lead.partners.map((p) => (p.role ? `${p.name} (${p.role})` : p.name)).join(" · ")
        : "";
      const ownerDisplay = lead.owner_full_name || partnersText || "Não informado publicamente";
      const cnpjDisplay = lead.document_number || "Não identificado";
      const typeDisplay = [lead.company_type, lead.tax_regime].filter(Boolean).join(" · ") || "Não informado";
      const capStr = formatCapital(lead.share_capital);
      const revDisplay = lead.revenue_info || (capStr ? `Capital Social: ${capStr}` : "Não informado publicamente");
      const sizeDisplay = [lead.company_size, lead.employee_count_info].filter(Boolean).join(" · ") || "Não informado publicamente";
      const locDisplay = [lead.address, lead.city, lead.state].filter(Boolean).join(" · ") || "Localização n/d";
      const contactDisplay = [lead.phone || lead.company_phone || lead.recipient, lead.email || lead.company_email]
        .filter(Boolean)
        .join(" · ") || "Sem telefone/e-mail público";
      const isSelected = Boolean(composer.company_id && composer.company_id === lead.company_id);
      const isEnriching = Boolean(enrichingId && enrichingId === (lead.company_id || lead.maps_url || displayName));
      const ratingNum = lead.maps_rating !== null && lead.maps_rating !== undefined ? Number(lead.maps_rating) : null;
      const revCount = lead.maps_reviews_count !== null && lead.maps_reviews_count !== undefined ? Number(lead.maps_reviews_count) : null;
      const ws = lead.website_status || (lead.website ? "has_website" : "unknown");
      const categoryLabel = formatCategoryLabel(lead.maps_category);
      const enrichLabel = formatEnrichStatusLabel(lead.enrichment_status || lead.status);
      const socialEntries = lead.social_profiles && typeof lead.social_profiles === "object"
        ? Object.entries(lead.social_profiles).filter(([, url]) => typeof url === "string" && url.trim())
        : [];
      const webAttr = lead.field_attributes?.website;
      const siteBadge = webAttr
        ? formatFieldStatus(webAttr, ws)
        : ws === "no_website"
          ? { label: "OFERTAR SITE · SEM SITE", cls: "is-offer" }
          : ws === "social_only"
            ? { label: "OFERTAR SITE · SÓ REDES", cls: "is-offer" }
            : ws === "broken_website"
              ? { label: "OFERTAR SITE · SITE OFFLINE", cls: "is-offer" }
              : ws === "has_website"
                ? { label: "SITE ATIVO", cls: "is-ok" }
                : { label: "SITE N/D", cls: "" };
      const leadKey = getLeadKey(lead);
      const isFav = isLeadFavorite(lead);
      const isDeepScanning = Boolean(deepScanningId && deepScanningId === leadKey);
      const hasWa = hasVerifiedWhatsApp(lead);
      const scoreObj = lead.score && typeof lead.score === "object" ? lead.score : null;
      const deepObj = lead.deep_scan && typeof lead.deep_scan === "object" ? lead.deep_scan : null;
      const quickObj = (deepObj?.quick_scan) || (lead.quick_scan && typeof lead.quick_scan === "object" ? lead.quick_scan : null);
      const perfDisplay = deepObj?.performance_score != null ? `${deepObj.performance_score}/100` : "Pendente";
      const seoDisplay = (deepObj?.seo_score ?? quickObj?.seo_score) != null ? `${deepObj?.seo_score ?? quickObj?.seo_score}/100` : "Pendente";
      const respDisplay = deepObj?.responsiveness_score != null
        ? `${deepObj.responsiveness_score}/100`
        : quickObj
          ? (quickObj.has_viewport_meta ? "Responsivo" : "Sem viewport")
          : "Pendente";
      const a11yDisplay = deepObj?.accessibility_score != null ? `${deepObj.accessibility_score}/100` : "Pendente";
      const oppList = Array.isArray(lead.opportunities) ? lead.opportunities : [];
      const blockedList = Array.isArray(lead.blocked_opportunities) ? lead.blocked_opportunities : [];
      const createBlocked = blockedList.some((b) => b.opportunity_type === "CREATE_WEBSITE");
      const attrEntries = lead.field_attributes && typeof lead.field_attributes === "object"
        ? Object.entries(lead.field_attributes).filter(([, a]) => a && a.status && a.status !== "NOT_SEARCHED")
        : [];

      return `
        <article class="spector-company-card ${isSelected ? "is-selected" : ""}">
          <div class="spector-company-head">
            <div style="min-width:0;flex:1;">
              <strong style="display:block;font-size:var(--text-sm);">${escHtml(displayName)}</strong>
              ${legalName ? `<span class="mono" style="font-size:11px;color:var(--text-soft);display:block;">Razão Social: ${escHtml(legalName)}</span>` : ""}
            </div>
            <div class="spector-company-badges">
              ${ratingNum !== null ? `<span class="spector-badge is-rating">★ ${escHtml(ratingNum.toFixed(1))}${revCount !== null ? ` (${escHtml(String(revCount))})` : ""}</span>` : ""}
              <span class="spector-badge ${siteBadge.cls}">${escHtml(siteBadge.label)}</span>
              ${categoryLabel ? `<span class="spector-badge">${escHtml(categoryLabel)}</span>` : ""}
              ${lead.company_type ? `<span class="spector-badge is-accent">${escHtml(lead.company_type)}</span>` : ""}
              ${lead.company_size ? `<span class="spector-badge">${escHtml(lead.company_size)}</span>` : ""}
              <span class="spector-badge ${lead.enrichment_status === "enriched" ? "is-ok" : ""}">
                ${escHtml(enrichLabel)}
              </span>
            </div>
          </div>

          ${
            lead.offer_eligible
              ? `<div class="spector-offer-banner">
                   <span class="material-symbols-outlined" style="font-size:16px;color:var(--state-warning);" aria-hidden="true">campaign</span>
                   <span><strong>Lista para Oferecer:</strong> ${escHtml(lead.offer_reason || "Elegível para oferta de site")}</span>
                 </div>`
              : ""
          }

          <div class="spector-company-meta-grid">
            <div class="spector-data-item">
              <span class="spector-data-label">Nome Completo / Sócios</span>
              <span class="spector-data-value">${escHtml(ownerDisplay)}</span>
            </div>
            <div class="spector-data-item">
              <span class="spector-data-label">CNPJ</span>
              <span class="spector-data-value mono">${escHtml(cnpjDisplay)}</span>
            </div>
            <div class="spector-data-item">
              <span class="spector-data-label">Tipo & Regime</span>
              <span class="spector-data-value">${escHtml(typeDisplay)}</span>
            </div>
            <div class="spector-data-item">
              <span class="spector-data-label">Tamanho & Funcionários</span>
              <span class="spector-data-value">${escHtml(sizeDisplay)}</span>
            </div>
            <div class="spector-data-item">
              <span class="spector-data-label">Faturamento / Porte</span>
              <span class="spector-data-value">${escHtml(revDisplay)}</span>
            </div>
            <div class="spector-data-item">
              <span class="spector-data-label">Contato & Endereço</span>
              <span class="spector-data-value">${escHtml(contactDisplay)} · ${escHtml(locDisplay)}</span>
            </div>
          </div>

          ${
            lead.cnae_description || lead.registration_status
              ? `<span class="mono" style="font-size:10px;color:var(--text-muted);">
                   ${lead.cnae_main ? `CNAE ${escHtml(lead.cnae_main)}: ` : ""}${escHtml(lead.cnae_description || "")}
                   ${lead.registration_status ? ` · Situação: ${escHtml(lead.registration_status)}` : ""}
                 </span>`
              : ""
          }

          <div class="spector-company-meta-grid">
            <div class="spector-data-item">
              <span class="spector-data-label">Análise Digital (Perf · SEO · Resp · A11y)</span>
              <span class="spector-data-value mono">${escHtml(`${perfDisplay} · ${seoDisplay} · ${respDisplay} · ${a11yDisplay}`)}</span>
            </div>
            <div class="spector-data-item">
              <span class="spector-data-label">Score & Cobertura</span>
              <span class="spector-data-value mono">${scoreObj ? escHtml(`${scoreObj.commercial_score}/100 · Cobertura ${scoreObj.information_coverage}%`) : "Não calculado"}</span>
            </div>
          </div>

          ${
            oppList.length || createBlocked
              ? `<div class="oros-auto-alert" style="padding:8px 10px;">
                   <strong>Oportunidade comercial:</strong>
                   ${oppList.length ? escHtml(oppList.map((o) => `${o.title} (${o.opportunity_type})`).join(" · ")) : "Em análise."}
                   ${createBlocked ? `<br><span class="mono" style="font-size:10px;color:var(--text-soft);">Oferta de criação de primeiro site descartada (site verificado).</span>` : ""}
                 </div>`
              : ""
          }

          ${
            attrEntries.length
              ? `<details style="font-size:11px;color:var(--text-soft);">
                   <summary style="cursor:pointer;">Painel de evidências (${attrEntries.length} atributos rastreados)</summary>
                   <div style="display:grid;gap:4px;margin-top:6px;">
                     ${attrEntries
                       .slice(0, 10)
                       .map(([fname, attr]) => {
                         const srcs = Array.isArray(attr.evidence) ? attr.evidence.map((e) => e.source).join(", ") : (attr.checked_sources || []).join(", ");
                         const confPct = Math.round(Number(attr.confidence || 0) * 100);
                         return `<div class="mono" style="font-size:10px;">${escHtml(fname)}: <strong>${escHtml(attr.status)}</strong> (${confPct}%) · fontes: ${escHtml(srcs || "n/d")}</div>`;
                       })
                       .join("")}
                   </div>
                 </details>`
              : ""
          }

          <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;padding-top:4px;">
            <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
              ${
                lead.maps_url
                  ? `<a href="${escHtml(lead.maps_url)}" target="_blank" rel="noopener noreferrer" class="btn btn-sm btn-ghost">Google Maps</a>`
                  : ""
              }
              ${
                lead.website
                  ? `<a href="${escHtml(lead.website)}" target="_blank" rel="noopener noreferrer" class="btn btn-sm btn-ghost">Visitar site</a>`
                  : ""
              }
              ${socialEntries
                .map(([key, url]) => {
                  const label = key === "instagram" ? "Instagram" : key === "facebook" ? "Facebook" : key === "whatsapp" ? "WhatsApp" : "Social";
                  return `<a href="${escHtml(url)}" target="_blank" rel="noopener noreferrer" class="btn btn-sm btn-ghost">${escHtml(label)}</a>`;
                })
                .join("")}
            </div>
            <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap;">
              <button type="button" class="btn btn-sm btn-ghost" data-spector-fav-lead="${idx}">
                ${isFav ? "★ Favorito" : "☆ Favoritar"}
              </button>
              <button type="button" class="btn btn-sm" data-spector-deep-scan="${idx}" ${isDeepScanning || !lead.website ? "disabled" : ""}>
                ${isDeepScanning ? "Auditando..." : "Deep Scan"}
              </button>
              <button type="button" class="btn btn-sm" data-spector-enrich-lead="${idx}" ${isEnriching ? "disabled" : ""}>
                ${isEnriching ? "Enriquecendo..." : "Reenriquecer"}
              </button>
              <button type="button" class="btn btn-sm btn-primary" data-spector-pick-lead="${idx}">
                ${hasWa ? "Abordar no WhatsApp" : "Preparar abordagem"}
              </button>
            </div>
          </div>
        </article>
      `;
    }

    function isWithoutWebsite(lead) {
      const ws = lead.website_status || (lead.website ? "has_website" : "unknown");
      return ws === "no_website" || ws === "social_only" || ws === "broken_website";
    }

    function renderSearchExecTab(ov, leads, visibleLeads) {
      const states = getStatesList();
      const cfg = ov.config || configForm;
      const hasDefaultCity = Boolean((cfg.default_city || "").trim() || (cfg.default_state || "").trim());
      const usingOtherLocation =
        hasDefaultCity &&
        ((searchForm.city || "").trim() !== (cfg.default_city || "").trim() ||
          (searchForm.state || "").trim() !== (cfg.default_state || "").trim());
      const offerCount = leads.filter((l) => Boolean(l.offer_eligible)).length;
      const withoutSiteCount = leads.filter((l) => isWithoutWebsite(l)).length;
      const withSiteCount = leads.filter((l) => l.website_status === "has_website" || (l.website && !l.website_status)).length;
      const isOfferSearch = Boolean(
        searchForm.offer_mode ||
        searchForm.only_offer_eligible ||
        searchForm.website_filter === "without_website" ||
        searchForm.website_filter === "social_only"
      );

      return `
        <!-- Busca Direcionada no Maps + Filtros Regionais / Estaduais / Federais -->
        <section class="oros-auto-section" aria-label="Busca Empresarial no Google Maps">
          ${renderSectionHeader({
            kicker: "GOOGLE MAPS + ENRIQUECIMENTO CNPJ / RECEITA",
            title: "Busca e Qualificação de Empresas",
            actionsHtml: `
              <button type="button" id="spector-refresh-btn" class="btn btn-sm" ${loading ? "disabled" : ""}>
                <span class="material-symbols-outlined" aria-hidden="true">refresh</span>
                <span>${loading ? "Atualizando..." : "Atualizar"}</span>
              </button>
            `,
          })}

          <form id="spector-search-form" style="display:flex;flex-direction:column;gap:12px;">
            <!-- Seletor Clicável de Escopo -->
            <div>
              <span class="oros-auto-kpi-label" style="display:block;margin-bottom:6px;">Abrangência Geográfica da Busca</span>
              <div class="spector-scope-grid">
                <button type="button" data-spector-scope="regional" class="spector-scope-btn ${searchForm.scope === "regional" ? "is-active" : ""}">
                  <span class="spector-scope-head">
                    <span class="material-symbols-outlined" aria-hidden="true">location_on</span>
                    <span>Busca Regional</span>
                  </span>
                  <span class="spector-scope-desc">Limitada à cidade e região próxima (com raio em km).</span>
                </button>
                <button type="button" data-spector-scope="estadual" class="spector-scope-btn ${searchForm.scope === "estadual" ? "is-active" : ""}">
                  <span class="spector-scope-head">
                    <span class="material-symbols-outlined" aria-hidden="true">map</span>
                    <span>Busca Estadual</span>
                  </span>
                  <span class="spector-scope-desc">Restrita ao estado selecionado (capital, interior ou cidades).</span>
                </button>
                <button type="button" data-spector-scope="federal" class="spector-scope-btn ${searchForm.scope === "federal" ? "is-active" : ""}">
                  <span class="spector-scope-head">
                    <span class="material-symbols-outlined" aria-hidden="true">public</span>
                    <span>Busca Federal</span>
                  </span>
                  <span class="spector-scope-desc">País inteiro (Brasil), por macrorregião, UFs ou capitais.</span>
                </button>
              </div>
            </div>

            <!-- Filtros Específicos do Escopo Selecionado -->
            <div class="spector-filter-panel">
              ${
                searchForm.scope === "regional"
                  ? `
                    <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;">
                      <span class="kicker">FILTROS REGIONAIS · CIDADE & REGIÃO PRÓXIMA</span>
                      <div style="display:flex;gap:6px;flex-wrap:wrap;">
                        ${
                          usingOtherLocation
                            ? `<button type="button" id="spector-reset-default-loc" class="btn btn-sm btn-ghost">Voltar para minha cidade (${escHtml(cfg.default_city || cfg.default_state)})</button>`
                            : ""
                        }
                        ${
                          !hasDefaultCity
                            ? `<button type="button" id="spector-open-cfg-shortcut" class="btn btn-sm">Definir minha cidade padrão</button>`
                            : ""
                        }
                      </div>
                    </div>
                    <div class="oros-auto-grid-3" style="gap:10px;">
                      <div>
                        <label class="oros-auto-kpi-label" for="spector-search-city">Cidade</label>
                        <input id="spector-search-city" class="field" placeholder="Sua cidade ou outra cidade..." value="${escHtml(searchForm.city)}">
                      </div>
                      <div>
                        <label class="oros-auto-kpi-label" for="spector-search-state">Estado (UF)</label>
                        <select id="spector-search-state" class="field">
                          <option value="">Qualquer UF</option>
                          ${states
                            .map(
                              (s) =>
                                `<option value="${escHtml(s.uf)}" ${searchForm.state === s.uf ? "selected" : ""}>${escHtml(s.uf)} — ${escHtml(s.name)}</option>`
                            )
                            .join("")}
                        </select>
                      </div>
                      <div>
                        <label class="oros-auto-kpi-label" for="spector-search-radius">Raio da Região</label>
                        <select id="spector-search-radius" class="field">
                          ${[10, 25, 30, 50, 100, 150]
                            .map(
                              (km) =>
                                `<option value="${km}" ${Number(searchForm.radius_km) === km ? "selected" : ""}>Até ${km} km</option>`
                            )
                            .join("")}
                        </select>
                      </div>
                    </div>
                    <div>
                      <label class="oros-auto-kpi-label" for="spector-search-region">Região / Bairro / Cidades vizinhas (opcional)</label>
                      <input id="spector-search-region" class="field" placeholder="Ex: Centro, Região Metropolitana, cidades próximas..." value="${escHtml(searchForm.region)}">
                    </div>
                  `
                  : searchForm.scope === "estadual"
                    ? `
                      <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;">
                        <span class="kicker">FILTROS ESTADUAIS · BUSCA POR ESTADO</span>
                        ${
                          hasDefaultCity && cfg.default_state && searchForm.state !== cfg.default_state
                            ? `<button type="button" id="spector-reset-default-loc" class="btn btn-sm btn-ghost">Usar meu estado (${escHtml(cfg.default_state)})</button>`
                            : ""
                        }
                      </div>
                      <div class="oros-auto-grid-2" style="gap:10px;">
                        <div>
                          <label class="oros-auto-kpi-label" for="spector-search-state">Estado (UF)</label>
                          <select id="spector-search-state" class="field">
                            <option value="">Selecione o estado...</option>
                            ${states
                              .map(
                                (s) =>
                                  `<option value="${escHtml(s.uf)}" ${searchForm.state === s.uf ? "selected" : ""}>${escHtml(s.uf)} — ${escHtml(s.name)}</option>`
                              )
                              .join("")}
                          </select>
                        </div>
                        <div>
                          <label class="oros-auto-kpi-label" for="spector-state-mode">Recorte no Estado</label>
                          <select id="spector-state-mode" class="field">
                            <option value="all" ${searchForm.state_mode === "all" ? "selected" : ""}>Todo o estado</option>
                            <option value="capital_only" ${searchForm.state_mode === "capital_only" ? "selected" : ""}>Somente capital</option>
                            <option value="interior_only" ${searchForm.state_mode === "interior_only" ? "selected" : ""}>Interior</option>
                            <option value="specific_cities" ${searchForm.state_mode === "specific_cities" ? "selected" : ""}>Cidades específicas</option>
                          </select>
                        </div>
                      </div>
                      ${
                        searchForm.state_mode === "specific_cities"
                          ? `<div>
                               <label class="oros-auto-kpi-label" for="spector-specific-cities">Cidades do estado (separadas por vírgula)</label>
                               <input id="spector-specific-cities" class="field" placeholder="Ex: Campinas, Ribeirão Preto, Santos" value="${escHtml(searchForm.specific_cities)}">
                             </div>`
                          : ""
                      }
                    `
                    : `
                      <span class="kicker">FILTROS FEDERAIS · BRASIL INTEIRO</span>
                      <div class="oros-auto-grid-2" style="gap:10px;align-items:end;">
                        <div>
                          <label class="oros-auto-kpi-label" for="spector-macro-region">Macrorregião</label>
                          <select id="spector-macro-region" class="field">
                            ${MACRO_REGIONS.map(
                              (mr) =>
                                `<option value="${escHtml(mr)}" ${searchForm.macro_region === mr ? "selected" : ""}>${mr || "Todas as regiões do Brasil"}</option>`
                            ).join("")}
                          </select>
                        </div>
                        <label class="oros-auto-source-chip ${searchForm.capitals_only ? "is-checked" : ""}" style="justify-content:center;">
                          <input type="checkbox" id="spector-capitals-only" ${searchForm.capitals_only ? "checked" : ""}>
                          <span>Priorizar somente capitais</span>
                        </label>
                      </div>
                      <div>
                        <span class="oros-auto-kpi-label" style="display:block;margin-bottom:6px;">Filtrar Estados específicos (opcional — clique para selecionar)</span>
                        <div class="spector-chip-group">
                          ${states
                            .map((s) => {
                              const active = searchForm.states.has(s.uf);
                              return `<button type="button" data-spector-uf-chip="${escHtml(s.uf)}" class="spector-filter-chip ${active ? "is-active" : ""}">${escHtml(s.uf)}</button>`;
                            })
                            .join("")}
                        </div>
                      </div>
                    `
              }
            </div>

            <!-- Segmento / Empresa + Filtros Empresariais -->
            <div class="oros-auto-grid-3" style="gap:10px;">
              <div>
                <label class="oros-auto-kpi-label" for="spector-search-query">${isOfferSearch ? "Empresa, Segmento ou Atividade (opcional no Modo Oferta)" : "Empresa, Segmento ou Atividade"}</label>
                <input id="spector-search-query" class="field" placeholder="${isOfferSearch ? "Opcional — deixe vazio para buscar empresas locais sem site..." : "Ex: clínicas odontológicas, Acme Ltda, padaria..."}" value="${escHtml(searchForm.query)}" ${isOfferSearch ? "" : "required"}>
              </div>
              <div>
                <label class="oros-auto-kpi-label" for="spector-search-market">Mercado / Nicho (opcional)</label>
                <input id="spector-search-market" class="field" placeholder="Ex: Saúde, B2B, Alimentação" value="${escHtml(searchForm.target_market)}">
              </div>
              <div>
                <label class="oros-auto-kpi-label" for="spector-search-limit">Limite de Empresas</label>
                <input id="spector-search-limit" type="number" min="1" max="50" class="field" value="${escHtml(searchForm.max_candidates)}">
              </div>
            </div>

            <div class="spector-offer-preset">
              <div>
                <span class="kicker">QUALIFICAÇÃO PARA OFERTA DE SITE</span>
                <p style="margin:2px 0 0;font-size:11px;color:var(--text-soft);">
                  Identifica empresas com boas avaliações no Maps, verifica se possuem site próprio ativo e separa quem não tem na <strong>Lista para Oferecer</strong>.
                </p>
              </div>
              <button type="button" id="spector-offer-preset-btn" class="btn btn-sm ${searchForm.offer_mode ? "btn-primary" : ""}">
                <span class="material-symbols-outlined" aria-hidden="true">auto_awesome</span>
                <span>${searchForm.offer_mode ? "Modo Oferta Ativo (≥4.0★ + Sem Site)" : "Boas Avaliações + Sem Site"}</span>
              </button>
            </div>

            <div class="oros-auto-grid-2" style="gap:10px;">
              <div>
                <label class="oros-auto-kpi-label" for="spector-min-rating">Avaliação Mínima (Maps)</label>
                <select id="spector-min-rating" class="field">
                  <option value="" ${searchForm.min_rating === "" ? "selected" : ""}>Qualquer avaliação</option>
                  <option value="4.0" ${searchForm.min_rating === "4.0" ? "selected" : ""}>≥ 4.0 ★ (Boas avaliações)</option>
                  <option value="4.3" ${searchForm.min_rating === "4.3" ? "selected" : ""}>≥ 4.3 ★ (Muito bem avaliadas)</option>
                  <option value="4.5" ${searchForm.min_rating === "4.5" ? "selected" : ""}>≥ 4.5 ★ (Excelência)</option>
                </select>
              </div>
              <div>
                <label class="oros-auto-kpi-label" for="spector-website-filter">Verificação de Site</label>
                <select id="spector-website-filter" class="field">
                  <option value="all" ${searchForm.website_filter === "all" ? "selected" : ""}>Todos (com e sem site)</option>
                  <option value="without_website" ${searchForm.website_filter === "without_website" ? "selected" : ""}>Sem site próprio (incluir na oferta)</option>
                  <option value="social_only" ${searchForm.website_filter === "social_only" ? "selected" : ""}>Apenas redes sociais (sem site)</option>
                  <option value="with_website" ${searchForm.website_filter === "with_website" ? "selected" : ""}>Somente com site próprio ativo</option>
                </select>
              </div>
            </div>

            <div class="oros-auto-grid-2" style="gap:10px;">
              <div>
                <span class="oros-auto-kpi-label" style="display:block;margin-bottom:6px;">Filtrar por Tipo Jurídico (opcional)</span>
                <div class="spector-chip-group">
                  ${COMPANY_TYPES.map((t) => {
                    const active = searchForm.company_types.has(t);
                    return `<button type="button" data-spector-type-chip="${escHtml(t)}" class="spector-filter-chip ${active ? "is-active" : ""}">${escHtml(t)}</button>`;
                  }).join("")}
                </div>
              </div>
              <div>
                <span class="oros-auto-kpi-label" style="display:block;margin-bottom:6px;">Filtrar por Porte / Tamanho (opcional)</span>
                <div class="spector-chip-group">
                  ${COMPANY_SIZES.map((sz) => {
                    const active = searchForm.company_sizes.has(sz);
                    return `<button type="button" data-spector-size-chip="${escHtml(sz)}" class="spector-filter-chip ${active ? "is-active" : ""}">${escHtml(sz)}</button>`;
                  }).join("")}
                </div>
              </div>
            </div>

            <div style="display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;">
              <label class="oros-auto-source-chip ${searchForm.auto_enrich ? "is-checked" : ""}">
                <input type="checkbox" id="spector-search-enrich" ${searchForm.auto_enrich ? "checked" : ""}>
                <span>Enriquecer dados empresariais (CNPJ, Razão Social, Tipo, Faturamento e Funcionários)</span>
              </label>
              <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center;">
                ${
                  activeBiSessionId
                    ? `<button type="button" id="spector-cancel-search-btn" class="btn btn-sm">Cancelar busca</button>`
                    : ""
                }
                <button type="button" id="spector-bi-stream-btn" class="btn btn-sm" ${runningSearch || !ov.enabled ? "disabled" : ""}>
                  <span>Busca Progressiva BI (SSE)</span>
                </button>
                <button type="submit" class="btn btn-sm btn-primary" ${runningSearch || !ov.enabled ? "disabled" : ""}>
                  <span class="material-symbols-outlined" aria-hidden="true">travel_explore</span>
                  <span>${runningSearch ? "Buscando & Enriquecendo..." : "Buscar Empresas Agora"}</span>
                </button>
              </div>
            </div>
          </form>

          ${
            !ov.enabled
              ? `<div class="oros-auto-alert is-warning">Spector está desativado. Abra <strong>Configurações</strong> no topo direito para ativar.</div>`
              : ""
          }
          ${
            lastSearchResult
              ? `<div class="oros-auto-alert is-success">
                   Busca <code>${escHtml(lastSearchResult.run?.id || "")}</code> (${escHtml(lastSearchResult.filters?.scope || searchForm.scope)}):
                   <strong>${escHtml(String((lastSearchResult.companies || []).length || (lastSearchResult.hits || []).length))}</strong> empresa(s) processada(s) ·
                   <strong>${escHtml(String((lastSearchResult.offer_list || []).length))}</strong> pronta(s) na <strong>Lista para Oferecer</strong>.
                   ${lastSearchResult.run?.last_error ? `<br><span style="color:var(--state-warning);">Aviso: ${escHtml(lastSearchResult.run.last_error)}</span>` : ""}
                 </div>`
              : ""
          }
        </section>

        <!-- Empresas Encontradas + Execução de Abordagem WhatsApp -->
        <div class="oros-auto-grid-2">
          <section class="oros-auto-section" aria-label="Empresas encontradas">
            ${renderSectionHeader({
              kicker: "DADOS EMPRESARIAIS, AVALIAÇÕES & SITE",
              title: `Empresas Encontradas (${visibleLeads.length})`,
            })}
            <div class="spector-chip-group">
              <button type="button" data-spector-lead-tab="offer" class="spector-filter-chip ${searchForm.leadListTab === "offer" ? "is-active" : ""}">Lista para Oferecer (${offerCount})</button>
              <button type="button" data-spector-lead-tab="all" class="spector-filter-chip ${searchForm.leadListTab === "all" ? "is-active" : ""}">Todas (${leads.length})</button>
              <button type="button" data-spector-lead-tab="without_website" class="spector-filter-chip ${searchForm.leadListTab === "without_website" ? "is-active" : ""}">Sem Site (${withoutSiteCount})</button>
              <button type="button" data-spector-lead-tab="with_website" class="spector-filter-chip ${searchForm.leadListTab === "with_website" ? "is-active" : ""}">Com Site (${withSiteCount})</button>
              <button type="button" id="spector-toggle-fav-btn" class="spector-filter-chip ${searchForm.favoritesOnly ? "is-active" : ""}">★ Favoritos (${favoriteIds.size})</button>
              <select id="spector-opp-filter" class="field" style="width:auto;min-width:170px;height:30px;padding:2px 8px;font-size:12px;">
                <option value="all" ${searchForm.opportunityFilter === "all" ? "selected" : ""}>Todas oportunidades</option>
                <option value="CREATE_WEBSITE" ${searchForm.opportunityFilter === "CREATE_WEBSITE" ? "selected" : ""}>Criar site</option>
                <option value="REDESIGN_WEBSITE" ${searchForm.opportunityFilter === "REDESIGN_WEBSITE" ? "selected" : ""}>Redesign</option>
                <option value="OPTIMIZE_WEBSITE" ${searchForm.opportunityFilter === "OPTIMIZE_WEBSITE" ? "selected" : ""}>Otimizar performance</option>
                <option value="SEO_SERVICES" ${searchForm.opportunityFilter === "SEO_SERVICES" ? "selected" : ""}>SEO</option>
                <option value="DIGITAL_PRESENCE" ${searchForm.opportunityFilter === "DIGITAL_PRESENCE" ? "selected" : ""}>Presença digital</option>
                <option value="AUTOMATION_SERVICES" ${searchForm.opportunityFilter === "AUTOMATION_SERVICES" ? "selected" : ""}>Automação</option>
                <option value="ACCESSIBILITY_SERVICES" ${searchForm.opportunityFilter === "ACCESSIBILITY_SERVICES" ? "selected" : ""}>Acessibilidade</option>
              </select>
              <a href="/api/spector/bi/export?format=csv${activeBiSessionId ? `&session_id=${encodeURIComponent(activeBiSessionId)}` : ""}" class="btn btn-sm btn-ghost">Exportar CSV</a>
              <a href="/api/spector/bi/export?format=json${activeBiSessionId ? `&session_id=${encodeURIComponent(activeBiSessionId)}` : ""}" class="btn btn-sm btn-ghost">Exportar JSON</a>
              ${
                lastSearchResult && Array.isArray(ov.recent_opportunities) && ov.recent_opportunities.length
                  ? `<button type="button" id="spector-toggle-history-btn" class="spector-filter-chip ${searchForm.showHistoryLeads ? "is-active" : ""}">
                       ${searchForm.showHistoryLeads ? "Apenas última busca" : `Ver histórico (${ov.recent_opportunities.length})`}
                     </button>`
                  : ""
              }
            </div>
            <div class="oros-auto-list">
              ${
                visibleLeads.length
                  ? visibleLeads.map((lead, idx) => renderCompanyCard(lead, idx)).join("")
                  : `<div class="oros-auto-alert">Nenhuma empresa neste filtro. Execute uma busca acima ou troque a aba da lista.</div>`
              }
            </div>
          </section>

          <section class="oros-auto-section" aria-label="Execução de abordagem WhatsApp">
            ${renderSectionHeader({
              kicker: "EXECUÇÃO · APROVAÇÃO HUMANA",
              title: "Abordagem via WhatsApp",
            })}
            <form id="spector-send-form" class="oros-auto-composer">
              <div class="oros-auto-grid-2" style="gap:10px;">
                <div>
                  <label class="oros-auto-kpi-label" for="spector-send-company">Cliente / Empresa</label>
                  <input id="spector-send-company" class="field" placeholder="Nome da empresa ou contato" value="${escHtml(composer.company_name)}">
                </div>
                <div>
                  <label class="oros-auto-kpi-label" for="spector-send-recipient">WhatsApp Destino</label>
                  <input id="spector-send-recipient" class="field" placeholder="+5511999999999" value="${escHtml(composer.recipient)}" required>
                </div>
              </div>
              <div>
                <label class="oros-auto-kpi-label" for="spector-send-content">Mensagem personalizada</label>
                <textarea id="spector-send-content" class="oros-auto-textarea" placeholder="Escreva ou revise a mensagem inicial antes de aprovar o envio..." required>${escHtml(composer.content)}</textarea>
              </div>
              <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;">
                <span class="mono" style="font-size:10px;color:var(--text-muted);">
                  Envio único auditado · Aprovador: Senhor
                </span>
                <button type="submit" class="btn btn-sm btn-primary" ${sendingMsg || !ov.enabled ? "disabled" : ""}>
                  <span class="material-symbols-outlined" aria-hidden="true">send</span>
                  <span>${sendingMsg ? "Enviando..." : "Aprovar e Enviar Mensagem"}</span>
                </button>
              </div>
            </form>

            ${
              lastSendResult
                ? `<div class="oros-auto-alert is-success">
                     Mensagem aprovada (<code>${escHtml(lastSendResult.approval_id || "")}</code>) e enviada para
                     <strong>${escHtml(lastSendResult.outbox?.recipient || composer.recipient)}</strong>
                     às ${escHtml(formatRelativeBr(lastSendResult.last_message_sent_at))}.
                   </div>`
                : ""
            }
          </section>
        </div>
      `;
    }

    function renderEventsTab() {
      return `
        <section class="oros-auto-section" aria-label="Eventos e Automação Agendada">
          ${renderSectionHeader({
            kicker: "AUTOMAÇÃO CONTÍNUA · ROADMAP",
            title: "Eventos — Busca & Execução Automática",
          })}
          <div class="oros-auto-alert">
            Esta aba receberá os gatilhos recorrentes para que o Spector execute buscas regionais, estaduais ou federais, enriqueça CNPJs automaticamente e prepare rascunhos de abordagem na fila de aprovação humana.
          </div>
          <div class="spector-events-grid">
            <article class="oros-auto-kpi-card" style="gap:8px;padding:var(--space-4);">
              <div class="oros-auto-card-top">
                <span class="kicker">AGENDAMENTO CRON</span>
                <span class="spector-badge">Em breve</span>
              </div>
              <strong>Prospecção Recorrente por Escopo</strong>
              <p style="margin:0;font-size:var(--text-xs);color:var(--text-soft);">
                Disparo automático diário ou semanal no Google Maps + CNPJ usando filtros Regional, Estadual ou Federal salvos.
              </p>
            </article>
            <article class="oros-auto-kpi-card" style="gap:8px;padding:var(--space-4);">
              <div class="oros-auto-card-top">
                <span class="kicker">GATILHO DE ENRIQUECIMENTO</span>
                <span class="spector-badge">Em breve</span>
              </div>
              <strong>Enriquecimento Automático de Leads</strong>
              <p style="margin:0;font-size:var(--text-xs);color:var(--text-soft);">
                Consulta automática de CNPJ, QSA, Tipo (MEI/LTDA), Faturamento e Funcionários para cada nova empresa descoberta.
              </p>
            </article>
            <article class="oros-auto-kpi-card" style="gap:8px;padding:var(--space-4);">
              <div class="oros-auto-card-top">
                <span class="kicker">FILA & ALERTAS</span>
                <span class="spector-badge">Em breve</span>
              </div>
              <strong>Preparação Automática de Abordagem</strong>
              <p style="margin:0;font-size:var(--text-xs);color:var(--text-soft);">
                Geração automática de mensagens personalizadas aguardando sua aprovação humana antes de qualquer envio no WhatsApp.
              </p>
            </article>
          </div>
        </section>
      `;
    }

    function renderDistributionBars(title, countsMap, total) {
      const entries = Object.entries(countsMap || {});
      const denom = Math.max(1, total || entries.reduce((acc, [, v]) => acc + v, 0));
      return `
        <section class="oros-auto-section">
          ${renderSectionHeader({ kicker: "SEGMENTAÇÃO", title })}
          ${
            entries.length
              ? entries
                  .map(([label, count]) => {
                    const pct = Math.round((count / denom) * 100);
                    return `
                      <div class="spector-bar-row">
                        <div style="display:flex;justify-content:space-between;font-size:var(--text-xs);">
                          <span>${escHtml(label)}</span>
                          <span class="mono">${escHtml(String(count))} (${pct}%)</span>
                        </div>
                        <div class="spector-bar-track">
                          <div class="spector-bar-fill" style="width:${pct}%;"></div>
                        </div>
                      </div>`;
                  })
                  .join("")
              : `<span class="mono" style="font-size:var(--text-xs);color:var(--text-muted);">Sem empresas catalogadas ainda.</span>`
          }
        </section>
      `;
    }

    function renderMetricsTab(ov) {
      const wa = ov.whatsapp || {};
      const ind = ov.indicators || {};
      const totalCompanies = ov.counts?.companies_total ?? 0;

      return `
        ${renderKpiStrip([
          {
            label: "Status Spector",
            value: ov.enabled ? (ov.active ? "Ativo" : "Habilitado") : "Desativado",
            sub: `${ov.counts?.campaigns_active ?? 0} campanhas ativas`,
          },
          {
            label: "WhatsApp",
            value: wa.connected ? "Conectado" : wa.status === "qr_ready" ? "Aguardando QR" : "Desconectado",
            sub: wa.phone_number || (wa.provider === "simulated" ? "Simulação local" : wa.provider || "WhatsApp Web"),
          },
          {
            label: "Empresas Catalogadas",
            value: String(totalCompanies),
            sub: `${ind.companies_with_cnpj ?? 0} com CNPJ · ${ind.companies_enriched ?? 0} enriquecidas`,
          },
          {
            label: "Lista para Oferecer",
            value: String(ind.offer_eligible_count ?? 0),
            sub: `${ind.without_website_count ?? 0} sem site próprio`,
          },
          {
            label: "Última Busca",
            value: formatRelativeBr(ov.timestamps?.last_search_at),
            sub: `${ind.runs_total ?? 0} buscas executadas`,
          },
          {
            label: "Mensagens Enviadas",
            value: String(ov.counts?.messages_sent ?? 0),
            sub: `Última: ${formatRelativeBr(ov.timestamps?.last_message_sent_at)}`,
          },
        ])}

        <div class="oros-auto-grid-3">
          ${renderDistributionBars("Empresas por Tipo Jurídico", ind.by_company_type, totalCompanies)}
          ${renderDistributionBars("Empresas por Porte", ind.by_company_size, totalCompanies)}
          ${renderDistributionBars("Presença Digital (Site)", ind.by_website_status, totalCompanies)}
        </div>

        <section class="oros-auto-section" aria-label="Histórico de buscas">
          ${renderSectionHeader({ kicker: "HISTÓRICO RECENTE", title: "Últimas Buscas Executadas" })}
          ${
            (ov.recent_runs || []).length
              ? `<div class="oros-auto-timeline">
                   ${ov.recent_runs
                     .slice(0, 8)
                     .map((run) => {
                       const scope = run.filters?.scope ? ` · ${run.filters.scope}` : "";
                       const loc = run.filters?.city || run.filters?.state || "";
                       return `
                         <div class="oros-auto-timeline-item">
                           <span class="mono">${escHtml(run.id)} · ${escHtml(run.status)}${escHtml(scope)}${loc ? ` (${escHtml(loc)})` : ""} · ${escHtml(String(run.hits_count ?? run.candidate_count ?? 0))} resultados</span>
                           <span class="mono" style="color:var(--text-muted);">${escHtml(formatRelativeBr(run.updated_at || run.created_at))}</span>
                         </div>`;
                     })
                     .join("")}
                 </div>`
              : `<div class="oros-auto-alert">Nenhuma busca executada até o momento.</div>`
          }
        </section>
      `;
    }

    function draw() {
      const ov = overview || {
        enabled: false,
        active: false,
        config: configForm,
        whatsapp: { connected: false, status: "disconnected", provider: "simulated" },
        timestamps: { last_run_at: null, last_search_at: null, last_message_sent_at: null },
        sources: [],
        counts: { campaigns_active: 0, companies_total: 0, opportunities_total: 0, messages_sent: 0, handoffs_open: 0 },
        indicators: { companies_enriched: 0, companies_with_cnpj: 0, runs_total: 0, by_company_type: {}, by_company_size: {} },
        recent_opportunities: [],
        recent_runs: [],
      };
      const baseLeads = biDossiers.length && !searchForm.showHistoryLeads ? biDossiers : mergeLeads(ov);
      let leads = baseLeads;
      if (searchForm.favoritesOnly) {
        const prevHistoryFlag = searchForm.showHistoryLeads;
        searchForm.showHistoryLeads = true;
        const historyAndCurrent = mergeLeads(ov);
        searchForm.showHistoryLeads = prevHistoryFlag;
        const combinedPool = [
          ...biDossiers,
          ...historyAndCurrent,
          ...resolvedFavorites,
          ...Object.values(favoriteSnapshots || {}),
        ];
        const seenPool = new Set();
        leads = [];
        for (const item of combinedPool) {
          if (!item || !isLeadFavorite(item)) continue;
          const k = getLeadKey(item);
          if (!k || seenPool.has(k)) continue;
          seenPool.add(k);
          leads.push(item);
        }
      }
      const visibleLeads = leads.filter((lead) => {
        if (searchForm.favoritesOnly && !isLeadFavorite(lead)) return false;
        if (searchForm.opportunityFilter && searchForm.opportunityFilter !== "all") {
          const opps = Array.isArray(lead.opportunities) ? lead.opportunities.map((o) => o.opportunity_type) : [];
          if (lead.primary_opportunity !== searchForm.opportunityFilter && !opps.includes(searchForm.opportunityFilter)) {
            return false;
          }
        }
        if (searchForm.leadListTab === "offer") return Boolean(lead.offer_eligible);
        if (searchForm.leadListTab === "without_website") return isWithoutWebsite(lead);
        if (searchForm.leadListTab === "with_website") {
          return lead.website_status === "has_website" || (Boolean(lead.website) && !lead.website_status);
        }
        return true;
      });

      let bodyHtml = "";
      if (currentTab === "events") {
        bodyHtml = renderEventsTab();
      } else if (currentTab === "metrics") {
        bodyHtml = renderMetricsTab(ov);
      } else {
        bodyHtml = renderSearchExecTab(ov, leads, visibleLeads);
      }

      container.innerHTML = `
        <div class="oros-auto-workspace" data-spector-theme="${escHtml(currentTokens.theme || "synaptic")}">
          ${lastError ? `<div class="oros-auto-alert is-danger" role="alert">${escHtml(lastError)}</div>` : ""}
          ${bodyHtml}
        </div>
      `;

      if (currentTab === "metrics" && !isMotionDisabled(store)) {
        container.querySelectorAll(".spector-bar-fill").forEach((bar, idx) => {
          bar.style.transformOrigin = "left center";
          bar.animate?.(
            [{ transform: "scaleX(0)" }, { transform: "scaleX(1)" }],
            {
              duration: 420,
              delay: Math.min(180, idx * 35),
              easing: "cubic-bezier(0.16, 1, 0.3, 1)",
              fill: "backwards",
            }
          );
        });
      }

      // Bind panel events
      container.querySelector("#spector-refresh-btn")?.addEventListener("click", async () => {
        captureInputs();
        await refreshOverview();
        ctx?.onStatusUpdated?.();
        draw();
      });

      container.querySelector("#spector-open-cfg-shortcut")?.addEventListener("click", () => {
        ctx?.openConfigDrawer?.();
      });

      container.querySelector("#spector-reset-default-loc")?.addEventListener("click", () => {
        captureInputs();
        applyConfigDefaultsToSearch(ov.config || configForm, true);
        draw();
      });

      container.querySelectorAll("[data-spector-scope]").forEach((btn) => {
        btn.addEventListener("click", () => {
          captureInputs();
          searchForm.scope = btn.getAttribute("data-spector-scope") || "regional";
          draw();
          animateInlineReveal(container.querySelector(".spector-filter-panel"), store, { y: 6, duration: 200 });
        });
      });

      container.querySelector("#spector-state-mode")?.addEventListener("change", () => {
        captureInputs();
        draw();
      });

      container.querySelector("#spector-website-filter")?.addEventListener("change", () => {
        captureInputs();
        searchForm.only_offer_eligible =
          searchForm.website_filter === "without_website" || searchForm.website_filter === "social_only";
        draw();
      });

      container.querySelectorAll("[data-spector-uf-chip]").forEach((btn) => {
        btn.addEventListener("click", () => {
          captureInputs();
          const uf = btn.getAttribute("data-spector-uf-chip");
          if (searchForm.states.has(uf)) searchForm.states.delete(uf);
          else searchForm.states.add(uf);
          btn.classList.toggle("is-active", searchForm.states.has(uf));
        });
      });

      container.querySelectorAll("[data-spector-type-chip]").forEach((btn) => {
        btn.addEventListener("click", () => {
          const val = btn.getAttribute("data-spector-type-chip");
          if (searchForm.company_types.has(val)) searchForm.company_types.delete(val);
          else searchForm.company_types.add(val);
          btn.classList.toggle("is-active", searchForm.company_types.has(val));
        });
      });

      container.querySelectorAll("[data-spector-size-chip]").forEach((btn) => {
        btn.addEventListener("click", () => {
          const val = btn.getAttribute("data-spector-size-chip");
          if (searchForm.company_sizes.has(val)) searchForm.company_sizes.delete(val);
          else searchForm.company_sizes.add(val);
          btn.classList.toggle("is-active", searchForm.company_sizes.has(val));
        });
      });

      container.querySelector("#spector-offer-preset-btn")?.addEventListener("click", () => {
        captureInputs();
        searchForm.offer_mode = !searchForm.offer_mode;
        if (searchForm.offer_mode) {
          searchForm.website_filter = "without_website";
          searchForm.min_rating = String(Number(ov.config?.default_min_rating || configForm.default_min_rating || 4.0).toFixed(1));
          searchForm.only_offer_eligible = true;
          searchForm.leadListTab = "offer";
        } else {
          searchForm.website_filter = "all";
          searchForm.min_rating = "";
          searchForm.only_offer_eligible = false;
          searchForm.leadListTab = "all";
        }
        draw();
        animateStagger(container, ".spector-company-card", store, { stepMs: 24, maxItems: 8, duration: 240 });
      });

      container.querySelectorAll("[data-spector-lead-tab]").forEach((btn) => {
        btn.addEventListener("click", () => {
          captureInputs();
          searchForm.leadListTab = btn.getAttribute("data-spector-lead-tab") || "all";
          draw();
          animateStagger(container, ".spector-company-card", store, { stepMs: 24, maxItems: 8, duration: 240 });
        });
      });

      container.querySelector("#spector-toggle-history-btn")?.addEventListener("click", () => {
        captureInputs();
        searchForm.showHistoryLeads = !searchForm.showHistoryLeads;
        draw();
        animateStagger(container, ".spector-company-card", store, { stepMs: 24, maxItems: 8, duration: 240 });
      });

      container.querySelector("#spector-toggle-fav-btn")?.addEventListener("click", () => {
        captureInputs();
        searchForm.favoritesOnly = !searchForm.favoritesOnly;
        if (searchForm.favoritesOnly) {
          searchForm.leadListTab = "all";
          searchForm.opportunityFilter = "all";
          hydrateFavoriteCompanies().then(() => draw());
        }
        draw();
      });

      container.querySelector("#spector-opp-filter")?.addEventListener("change", (e) => {
        searchForm.opportunityFilter = e.target.value || "all";
        draw();
      });

      container.querySelector("#spector-cancel-search-btn")?.addEventListener("click", async () => {
        if (!activeBiSessionId) return;
        try {
          activeEventSource?.close?.();
          await jsonReq(`/api/spector/bi/search/${encodeURIComponent(activeBiSessionId)}/cancel`, { method: "POST", body: "{}" });
          runningSearch = false;
          draw();
        } catch (err) {
          lastError = err.message;
          draw();
        }
      });

      container.querySelectorAll("[data-spector-fav-lead]").forEach((btn) => {
        btn.addEventListener("click", () => {
          const idx = Number(btn.getAttribute("data-spector-fav-lead"));
          const lead = visibleLeads[idx];
          if (!lead) return;
          const key = getLeadKey(lead);
          if (!key) return;
          if (isLeadFavorite(lead)) {
            getLeadCandidateKeys(lead).forEach((cand) => {
              favoriteIds.delete(cand);
              delete favoriteSnapshots[cand];
            });
            resolvedFavorites = resolvedFavorites.filter((item) => getLeadKey(item) !== key);
          } else {
            favoriteIds.add(key);
            favoriteSnapshots[key] = lead;
          }
          saveFavorites();
          draw();
        });
      });

      container.querySelectorAll("[data-spector-deep-scan]").forEach((btn) => {
        btn.addEventListener("click", async () => {
          const idx = Number(btn.getAttribute("data-spector-deep-scan"));
          const lead = visibleLeads[idx];
          if (!lead || !lead.website) return;
          const key = String(lead.company_id || lead.entity_id || lead.maps_url || lead.trade_name || lead.legal_name || "");
          deepScanningId = key;
          lastError = "";
          draw();
          try {
            const res = await jsonReq(`/api/spector/companies/${encodeURIComponent(lead.company_id || lead.entity_id || "adhoc")}/deep-scan`, {
              method: "POST",
              body: JSON.stringify({ url: lead.website, field_attributes: lead.field_attributes || {} }),
            });
            lead.deep_scan = res.deep_scan;
            if (res.assessment) {
              lead.opportunities = res.assessment.opportunities;
              lead.primary_opportunity = res.assessment.primary_opportunity;
              lead.blocked_opportunities = res.assessment.blocked_opportunities;
            }
            if (res.score) lead.score = res.score;
          } catch (err) {
            lastError = err.message;
          } finally {
            deepScanningId = "";
            draw();
          }
        });
      });

      container.querySelector("#spector-bi-stream-btn")?.addEventListener("click", async () => {
        captureInputs();
        const q = searchForm.query.trim() || searchForm.target_market.trim() || "empresas";
        runningSearch = true;
        lastError = "";
        biDossiers = [];
        activeEventSource?.close?.();
        draw();
        try {
          const started = await jsonReq("/api/spector/bi/search", {
            method: "POST",
            body: JSON.stringify({
              query: q,
              city: searchForm.city.trim(),
              state: searchForm.state.trim(),
              auto_enrich: Boolean(searchForm.auto_enrich),
              run_async: true,
            }),
          });
          activeBiSessionId = started.session?.session_id || "";
          if (activeBiSessionId && typeof EventSource !== "undefined") {
            const es = new EventSource(`/api/spector/bi/search/${encodeURIComponent(activeBiSessionId)}/stream`);
            activeEventSource = es;
            const refreshSnapshot = async () => {
              try {
                const detail = await jsonReq(`/api/spector/bi/search/${encodeURIComponent(activeBiSessionId)}`);
                if (Array.isArray(detail.session?.dossiers)) {
                  biDossiers = detail.session.dossiers;
                  draw();
                }
              } catch {
                // ignore transient poll error during stream
              }
            };
            ["business.discovered", "business.merged", "business.updated", "analysis.completed", "opportunity.updated"].forEach((evName) => {
              es.addEventListener(evName, refreshSnapshot);
            });
            ["search.completed", "search.failed", "search.cancelled"].forEach((termEv) => {
              es.addEventListener(termEv, async () => {
                await refreshSnapshot();
                es.close();
                activeEventSource = null;
                runningSearch = false;
                draw();
              });
            });
          } else {
            runningSearch = false;
            draw();
          }
        } catch (err) {
          lastError = err.message;
          runningSearch = false;
          draw();
        }
      });

      container.querySelector("#spector-search-form")?.addEventListener("submit", async (e) => {
        e.preventDefault();
        captureInputs();
        const sourcesToUse = selectedSources.size
          ? Array.from(selectedSources)
          : ["google_maps_places", "google_maps_web"];

        runningSearch = true;
        lastError = "";
        lifeState?.set?.("executing", { source: "SPECTOR", reason: "Busca Maps + CNPJ" });
        draw();
        try {
          const res = await jsonReq("/api/spector/discovery/run", {
            method: "POST",
            body: JSON.stringify({
              query: searchForm.query.trim(),
              target_market: searchForm.target_market.trim(),
              offer_mode: Boolean(searchForm.offer_mode),
              scope: searchForm.scope,
              city: searchForm.city.trim(),
              state: searchForm.state.trim(),
              region: searchForm.region.trim(),
              radius_km: Number(searchForm.radius_km) || 30,
              state_mode: searchForm.state_mode,
              specific_cities: searchForm.specific_cities
                .split(",")
                .map((s) => s.trim())
                .filter(Boolean),
              macro_region: searchForm.macro_region,
              states: Array.from(searchForm.states),
              capitals_only: Boolean(searchForm.capitals_only),
              company_types: Array.from(searchForm.company_types),
              company_sizes: Array.from(searchForm.company_sizes),
              min_rating: searchForm.min_rating ? Number(searchForm.min_rating) : null,
              website_filter: searchForm.website_filter || "all",
              only_offer_eligible: Boolean(searchForm.only_offer_eligible),
              sources: sourcesToUse,
              max_queries: Math.max(2, sourcesToUse.length),
              max_candidates: Math.max(1, Math.min(50, searchForm.max_candidates || 10)),
              auto_enrich: Boolean(searchForm.auto_enrich),
            }),
          });
          lastSearchResult = res;
          searchForm.showHistoryLeads = false;
          const isOfferRun = Boolean(
            searchForm.offer_mode ||
              searchForm.only_offer_eligible ||
              searchForm.website_filter === "without_website" ||
              searchForm.website_filter === "social_only"
          );
          searchForm.leadListTab = isOfferRun && (res.offer_list || []).length > 0 ? "offer" : "all";
          if (res.overview) overview = res.overview;
          const totalFound = (res.companies || []).length || (res.hits || []).length;
          store?.emitEvent?.("SPECTOR", "discovery.completed", { hits: totalFound, scope: searchForm.scope }, 18.0);
          shell?.notifyUser?.({
            title: "Busca Spector concluída",
            detail: `${totalFound} empresa(s) encontrada(s) no escopo ${searchForm.scope}.`,
            module: "Spector",
            statusLabel: "Concluído",
            level: "success",
          });
        } catch (err) {
          lastError = err.message;
        } finally {
          runningSearch = false;
          lifeState?.set?.("idle", { silentEvent: true });
          ctx?.onStatusUpdated?.();
          draw();
          animateStagger(container, ".spector-company-card", store, { stepMs: 24, maxItems: 8, duration: 240 });
        }
      });

      container.querySelectorAll("[data-spector-enrich-lead]").forEach((btn) => {
        btn.addEventListener("click", async () => {
          captureInputs();
          const idx = Number(btn.getAttribute("data-spector-enrich-lead"));
          const lead = visibleLeads[idx];
          if (!lead) return;
          enrichingId = lead.company_id || lead.maps_url || lead.company_name || "pending";
          lastError = "";
          draw();
          try {
            const url = lead.company_id
              ? `/api/spector/companies/${encodeURIComponent(lead.company_id)}/enrich`
              : "/api/spector/enrich";
            const res = await jsonReq(url, {
              method: "POST",
              body: JSON.stringify({
                name: lead.company_name || lead.legal_name,
                city: lead.city,
                state: lead.state,
                website: lead.website,
                document_number: lead.document_number,
                campaign_id: lead.campaign_id,
              }),
            });
            if (res.overview) overview = res.overview;
            if (res.company && Array.isArray(lastSearchResult?.companies)) {
              const i = lastSearchResult.companies.findIndex((c) => c.company_id === res.company.company_id);
              if (i >= 0) lastSearchResult.companies[i] = res.company;
              else lastSearchResult.companies.unshift(res.company);
            }
          } catch (err) {
            lastError = err.message;
          } finally {
            enrichingId = "";
            ctx?.onStatusUpdated?.();
            draw();
          }
        });
      });

      container.querySelectorAll("[data-spector-pick-lead]").forEach((btn) => {
        btn.addEventListener("click", () => {
          captureInputs();
          const idx = Number(btn.getAttribute("data-spector-pick-lead"));
          const lead = visibleLeads[idx];
          if (!lead) return;
          const displayName = lead.trade_name || lead.company_name || lead.legal_name || "";
          composer.campaign_id = lead.campaign_id || "";
          composer.company_id = lead.company_id || "";
          composer.company_name = displayName;
          composer.contact_name = lead.owner_full_name || lead.contact_name || displayName;
          const phone = lead.phone || lead.company_phone || lead.recipient;
          if (phone) composer.recipient = phone;
          const firstName = lead.owner_full_name ? `, ${lead.owner_full_name.split(" ")[0]}` : "";
          const hasRating = lead.maps_rating !== null && lead.maps_rating !== undefined;
          const ratingClause = hasRating ? ` (nota ${Number(lead.maps_rating).toFixed(1)}★ no Google)` : "";
          if (lead.offer_eligible) {
            composer.content = `Olá${firstName}! Vi as ótimas avaliações da ${displayName}${ratingClause} e notei que vocês ainda não têm um site próprio ativo no Google. Podemos criar um site profissional para converter mais clientes na região — posso te mostrar um exemplo rápido?`;
          } else if (!composer.content) {
            composer.content = `Olá${firstName}! Analisei a presença da ${displayName} e identifiquei oportunidades práticas de automação. Posso compartilhar um diagnóstico rápido?`;
          }
          draw();
          animateElementPop(container.querySelector("#spector-send-form"), store);
        });
      });

      container.querySelector("#spector-send-form")?.addEventListener("submit", async (e) => {
        e.preventDefault();
        captureInputs();
        if (!composer.recipient.trim() || !composer.content.trim()) {
          lastError = "Informe o WhatsApp de destino e o texto da mensagem.";
          draw();
          return;
        }
        sendingMsg = true;
        lastError = "";
        lifeState?.set?.("communicating", { source: "SPECTOR", reason: "Enviando abordagem aprovada" });
        draw();
        try {
          const res = await jsonReq("/api/spector/outreach/send", {
            method: "POST",
            body: JSON.stringify({
              campaign_id: composer.campaign_id || undefined,
              company_id: composer.company_id || undefined,
              company_name: composer.company_name || undefined,
              contact_name: composer.contact_name || composer.company_name || undefined,
              recipient: composer.recipient.trim(),
              content: composer.content.trim(),
              channel: "whatsapp",
              approved_by: "Senhor",
            }),
          });
          lastSendResult = res;
          if (res.overview) overview = res.overview;
          store?.emitEvent?.("SPECTOR", "outreach.sent", { recipient: composer.recipient }, 14.2);
          shell?.notifyUser?.({
            title: "Mensagem enviada pelo Spector",
            detail: `Entrega registrada para ${composer.recipient}.`,
            module: "Spector",
            statusLabel: "Enviado",
            level: "success",
          });
        } catch (err) {
          lastError = err.message;
        } finally {
          sendingMsg = false;
          lifeState?.set?.("idle", { silentEvent: true });
          ctx?.onStatusUpdated?.();
          draw();
        }
      });
    }

    draw();
    refreshOverview().then(() => {
      ctx?.onStatusUpdated?.();
      draw();
    });

    panelListeners.add(draw);
    return {
      onThemeChange(tokens) {
        currentTokens = tokens;
        const rootEl = container.querySelector("[data-spector-theme]");
        if (rootEl) rootEl.setAttribute("data-spector-theme", tokens.theme || "synaptic");
      },
      cleanup() {
        panelListeners.delete(draw);
      },
    };
  }

  async function onDelegate(prompt) {
    const clean = String(prompt || "").trim();
    if (!clean) return { ok: false, message: "Instrução vazia." };
    const low = clean.toLowerCase();
    if (low.includes("qr") || low.includes("whatsapp")) {
      const wa = await jsonReq("/api/spector/whatsapp/qr", { method: "POST", body: "{}" });
      if (overview) overview.whatsapp = wa;
      return { ok: true, message: `QR Code WhatsApp atualizado (${wa.status}).` };
    }
    if (low.includes("ativar") || low.includes("ligar")) {
      const res = await jsonReq("/api/spector/toggle", { method: "POST", body: JSON.stringify({ enabled: true }) });
      overview = res.overview || overview;
      return { ok: true, message: "Spector ativado pelo O.R.O.S., Senhor." };
    }
    const res = await jsonReq("/api/spector/discovery/run", {
      method: "POST",
      body: JSON.stringify({
        query: clean,
        target_market: clean,
        scope: searchForm.scope,
        city: searchForm.city,
        state: searchForm.state,
        sources: selectedSources.size ? Array.from(selectedSources) : ["google_maps_places", "google_maps_web"],
      }),
    });
    lastSearchResult = res;
    if (res.overview) overview = res.overview;
    const count = (res.companies || []).length || (res.hits || []).length;
    return {
      ok: true,
      message: `Busca Spector executada: ${count} empresa(s) encontrada(s).`,
    };
  }

  refreshOverview();

  return {
    id: "spector",
    name: "Spector",
    category: "Prospecção Comercial",
    icon: "radar",
    description: "Prospecção via Maps, enriquecimento CNPJ/Receita (faturamento e porte) e WhatsApp QR.",
    capabilities: ["customPanel", "configDrawer", "workspaceTabs", "qrPairing", "manualRun", "orosDelegate", "telemetry"],
    getStatus,
    getWorkspaceTabs,
    renderConfigPanel,
    renderPanel,
    onDelegate,
  };
}
