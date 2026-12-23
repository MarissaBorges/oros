/* O.R.O.S. Automation Plugin: Spector — S8 Commercial Experience (Discovery | Opportunities | Dossier | Config) */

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

const FAVORITES_STORAGE_KEY = "oros.spector.favorites";
const FAVORITES_DATA_STORAGE_KEY = "oros.spector.favorites.items";

export const EPISTEMIC_BADGES = {
  verified: { label: "Fato verificado", cls: "is-verified" },
  hypothesis: { label: "Hipótese", cls: "is-hypothesis" },
  estimated: { label: "Estimativa", cls: "is-estimated" },
  not_detected: { label: "Não detectado", cls: "is-not-detected" },
  unknown: { label: "Desconhecido", cls: "is-unknown" },
  conflicting: { label: "Conflitante", cls: "is-conflicting" },
  absent: { label: "Ausente confirmado", cls: "is-absent" },
};

const FIELD_STATUS_TO_EPISTEMIC = {
  VERIFIED: "verified",
  UNVERIFIED: "estimated",
  NOT_FOUND: "unknown",
  NOT_SEARCHED: "unknown",
  UNAVAILABLE: "unknown",
  CONFLICTING: "conflicting",
  ABSENCE_CONFIRMED: "absent",
};

const FEATURE_LABELS = {
  professional_site: "Site profissional",
  online_booking: "Agendamento online",
  automated_support: "Atendimento automatizado",
  client_portal: "Portal do cliente",
  auto_reminders: "Lembretes automáticos",
  business_whatsapp: "WhatsApp comercial",
};

const PRIORITY_LABELS = {
  high: { label: "Alta", rank: 3, cls: "is-high" },
  medium: { label: "Média", rank: 2, cls: "is-medium" },
  low: { label: "Baixa", rank: 1, cls: "is-low" },
  insufficient_evidence: { label: "Evidência insuficiente", rank: 0, cls: "is-unknown" },
};

const READINESS_LABELS = {
  ready: { label: "Pronto", cls: "is-verified" },
  partial_economic_unknown: { label: "Comercial pronto (econômico pendente)", cls: "is-estimated" },
  insufficient_evidence: { label: "Evidência insuficiente", cls: "is-unknown" },
  blocked_registration: { label: "Bloqueado (cadastro)", cls: "is-conflicting" },
};

const RESOLUTION_LABELS = {
  unresolved: "Não resolvido",
  partially_resolved: "Parcialmente resolvido",
  resolved: "Resolvido",
  unknown: "Desconhecido",
};

const REVENUE_STATUS_MAP = {
  verified: "verified",
  estimated: "estimated",
  conflicting: "conflicting",
  unknown: "unknown",
};

export function formatEpistemicState(rawState) {
  const raw = String(rawState || "").trim();
  if (!raw) return EPISTEMIC_BADGES.unknown;
  if (FIELD_STATUS_TO_EPISTEMIC[raw]) {
    return EPISTEMIC_BADGES[FIELD_STATUS_TO_EPISTEMIC[raw]];
  }
  const key = raw.toLowerCase();
  return EPISTEMIC_BADGES[key] || EPISTEMIC_BADGES.unknown;
}

export function renderEpistemicBadge(rawState, customLabel = "") {
  const info = formatEpistemicState(rawState);
  return `<span class="spector-epistemic-badge ${info.cls}">${escHtml(customLabel || info.label)}</span>`;
}

export function formatFieldStatus(attr, fallbackLegacyStatus = "unknown") {
  const st = attr && typeof attr === "object" ? attr.status : "";
  if (st && FIELD_STATUS_TO_EPISTEMIC[st]) {
    const info = formatEpistemicState(st);
    const labelMap = {
      VERIFIED: "Site identificado",
      UNVERIFIED: "Observado",
      NOT_FOUND: "Em investigação",
      NOT_SEARCHED: "Não verificado",
      UNAVAILABLE: "Fonte indisponível",
      CONFLICTING: "Conflito de domínio",
      ABSENCE_CONFIRMED: "Sem site confirmado",
    };
    return { label: labelMap[st] || info.label, cls: st === "VERIFIED" ? "is-ok" : st === "ABSENCE_CONFIRMED" ? "is-offer" : "" };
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

function formatBrl(val) {
  if (val === null || val === undefined || val === "" || Number.isNaN(Number(val))) return "—";
  return Number(val).toLocaleString("pt-BR", { style: "currency", currency: "BRL" });
}

export function formatBytes(val) {
  if (val === null || val === undefined || Number.isNaN(Number(val))) return "—";
  const num = Number(val);
  if (num < 1024) return `${num} B`;
  const units = ["KiB", "MiB", "GiB", "TiB"];
  let v = num / 1024;
  let i = 0;
  while (v >= 1024 && i < units.length - 1) {
    v /= 1024;
    i += 1;
  }
  return `${v.toFixed(v >= 100 ? 0 : 1)} ${units[i]}`;
}

function primaryQualifiedOpp(dossier) {
  const list = Array.isArray(dossier?.qualified_opportunities)
    ? dossier.qualified_opportunities
    : Array.isArray(dossier?.opportunity_intelligence?.opportunities)
      ? dossier.opportunity_intelligence.opportunities
      : [];
  return list[0] || null;
}

function primaryPainCluster(dossier) {
  const clusters = Array.isArray(dossier?.pain_intelligence?.clusters)
    ? dossier.pain_intelligence.clusters
    : [];
  return clusters.find((c) => c.solvable_by_portfolio !== false) || clusters[0] || null;
}

function getDossierSegment(dossier) {
  return String(
    dossier?.intelligence?.competitive?.segment ||
      dossier?.segment_profile ||
      dossier?.category ||
      dossier?.maps_category ||
      "default"
  );
}

export function filterAndSortOpportunities(dossiers, filters = {}) {
  const list = Array.isArray(dossiers) ? [...dossiers] : [];
  const fPriority = String(filters.priority || "all");
  const fSegment = String(filters.segment || "all");
  const fProblem = String(filters.problem || "").trim().toLowerCase();
  const fService = String(filters.service || "all");
  const fReadiness = String(filters.readiness || "all");
  const fMinConf = Number(filters.minConfidence || 0) || 0;
  const sortBy = String(filters.sortBy || "opportunity_score");

  const filtered = list.filter((d) => {
    const opp = primaryQualifiedOpp(d);
    const pain = primaryPainCluster(d);
    const priority = opp?.priority || d?.score?.priority || "insufficient_evidence";
    const readiness = d?.commercial_readiness || d?.opportunity_intelligence?.commercial_readiness || "insufficient_evidence";
    const seg = getDossierSegment(d);
    const conf = Number(opp?.confidence_score ?? (d?.score?.evidence_confidence ?? 0));
    const serviceId = opp?.service_id || "";
    const probText = [
      pain?.title || "",
      pain?.pain_key || "",
      ...(Array.isArray(opp?.related_problems) ? opp.related_problems : []),
    ].join(" ").toLowerCase();

    if (fPriority !== "all" && priority !== fPriority) return false;
    if (fSegment !== "all" && seg !== fSegment) return false;
    if (fService !== "all" && serviceId !== fService) return false;
    if (fReadiness !== "all" && readiness !== fReadiness) return false;
    if (fMinConf > 0 && conf < fMinConf) return false;
    if (fProblem && !probText.includes(fProblem)) return false;
    return true;
  });

  filtered.sort((a, b) => {
    const oppA = primaryQualifiedOpp(a);
    const oppB = primaryQualifiedOpp(b);
    if (sortBy === "confidence") {
      return Number(oppB?.confidence_score ?? 0) - Number(oppA?.confidence_score ?? 0);
    }
    if (sortBy === "priority") {
      const pA = PRIORITY_LABELS[oppA?.priority || a?.score?.priority || "insufficient_evidence"]?.rank ?? 0;
      const pB = PRIORITY_LABELS[oppB?.priority || b?.score?.priority || "insufficient_evidence"]?.rank ?? 0;
      return pB - pA || Number(b?.opportunity_score ?? 0) - Number(a?.opportunity_score ?? 0);
    }
    if (sortBy === "pricing") {
      const vA = Number(a?.pricing?.primary_estimate?.contract_12m_potential_brl ?? -1);
      const vB = Number(b?.pricing?.primary_estimate?.contract_12m_potential_brl ?? -1);
      return vB - vA;
    }
    return Number(b?.opportunity_score ?? b?.score?.commercial_score ?? 0) - Number(a?.opportunity_score ?? a?.score?.commercial_score ?? 0);
  });

  return filtered;
}

const NATURAL_SERVICE_TOPIC = {
  web_development: "estruturar o site e a captação de clientes online",
  ux_ui_design: "melhorar a experiência e conversão no site",
  ai_agents: "automatizar a triagem e o atendimento no WhatsApp",
  process_automation: "automatizar confirmações, lembretes e fluxos internos",
  crm_implementation: "organizar o funil comercial e o acompanhamento de leads",
  custom_systems: "criar um sistema ou portal sob medida para a operação",
  api_integrations: "integrar sistemas, pagamentos e rotinas sem retrabalho manual",
  online_scheduling: "facilitar o agendamento e a remarcação online",
  ecommerce_platform: "estruturar ou evoluir as vendas online",
  seo_performance: "melhorar o posicionamento no Google e a velocidade do site",
  mobile_apps: "avaliar a necessidade de aplicativo próprio",
  business_intelligence: "consolidar indicadores e painéis gerenciais",
};

function primaryManagingPartner(dossier) {
  const econ = dossier?.economic_profile || dossier?.intelligence?.economic || {};
  const partners = Array.isArray(econ.partners) ? econ.partners : [];
  if (!partners.length) return "";
  const roles = ["administrador", "diretor", "presidente", "ceo", "titular"];
  const hit =
    partners.find((p) => p?.name && roles.some((r) => String(p.role || "").toLowerCase().includes(r))) ||
    partners.find((p) => p?.name);
  if (!hit?.name) return "";
  return String(hit.name)
    .trim()
    .toLowerCase()
    .replace(/(^|\s)(\p{L})/gu, (_, sep, ch) => sep + ch.toUpperCase());
}

export function buildFirstOutreachMessage(dossier) {
  if (!dossier) return "";
  const displayName = String(
    dossier.trade_name || dossier.company_name || dossier.legal_name || "sua empresa"
  ).trim();
  const city = String(dossier.city || "").trim();
  const cityPart = city ? ` em ${city}` : "";
  const partnerName = primaryManagingPartner(dossier);
  const opp = primaryQualifiedOpp(dossier) || {};
  const serviceId = String(opp.service_id || "").trim();
  const serviceName = String(opp.service_name || "").trim();
  const topic = NATURAL_SERVICE_TOPIC[serviceId] || (serviceName ? serviceName.toLowerCase() : "");
  const clusters = dossier.pain_intelligence?.clusters || dossier.intelligence?.customer?.pain_report?.clusters || [];
  const solvable = clusters.find((c) => c && c.solvable_by_portfolio !== false && c.title);
  const painTitle = String(solvable?.title || clusters.find((c) => c && c.title)?.title || "").trim();

  if (topic && painTitle) {
    const cta = partnerName
      ? `Você consegue direcionar para ${partnerName} ou para o responsável?`
      : "Vocês já estão cuidando disso internamente ou posso te enviar uma ideia rápida?";
    return (
      `Olá! Tudo bem? Aqui é da Synnet. Vi o perfil da ${displayName}${cityPart} ` +
      `e notei um ponto ligado a ${painTitle.toLowerCase()}, onde costumamos ajudar a ${topic}. ${cta}`
    );
  }
  if (topic) {
    const cta = partnerName
      ? `Você consegue direcionar para ${partnerName} ou para o responsável?`
      : "Faz sentido eu te mostrar em 2 minutos como costumamos resolver isso?";
    return (
      `Olá! Tudo bem? Aqui é da Synnet. Vi a presença digital da ${displayName}${cityPart} ` +
      `e identifiquei uma oportunidade prática para ${topic}. ${cta}`
    );
  }
  if (partnerName) {
    return (
      `Olá! Tudo bem? Aqui é da Synnet. Vi o perfil da ${displayName}${cityPart} ` +
      `e gostaria de falar com ${partnerName} ou com o responsável sobre automação de atendimento e captação digital.`
    );
  }
  return (
    `Olá! Tudo bem? Aqui é da Synnet. Vi o perfil da ${displayName}${cityPart} ` +
    `e queria saber: vocês já estruturaram automação de atendimento e captação digital ` +
    `ou faz sentido trocarmos uma ideia rápida?`
  );
}

export function renderCommercialDossierHtml(dossier, { showActions = true, deepScanning = false } = {}) {
  if (!dossier) {
    return `<div class="oros-auto-alert">Selecione uma empresa em <strong>Descoberta</strong> ou <strong>Oportunidades</strong> para abrir o Dossiê Comercial completo.</div>`;
  }

  const name = dossier.trade_name || dossier.company_name || dossier.legal_name || "Empresa";
  const legalName = dossier.legal_name && dossier.legal_name !== name ? dossier.legal_name : "";
  const econ = dossier.economic_profile || dossier.intelligence?.economic || {};
  const rev = econ.annual_revenue || {};
  const revEpistemic = REVENUE_STATUS_MAP[econ.annual_revenue_status || rev.status || "unknown"] || "unknown";
  const digital = dossier.intelligence?.digital || {};
  const painRep = dossier.pain_intelligence || dossier.intelligence?.customer?.pain_report || {};
  const clusters = Array.isArray(painRep.clusters) ? painRep.clusters : [];
  const solvableClusters = clusters.filter((c) => c.solvable_by_portfolio !== false);
  const outClusters = clusters.filter((c) => c.solvable_by_portfolio === false);
  const comp = dossier.competitive_benchmark || dossier.intelligence?.competitive || {};
  const compEntries = Array.isArray(comp.entries) ? comp.entries : [];
  const oppIntel = dossier.opportunity_intelligence || {};
  const qOpps = Array.isArray(dossier.qualified_opportunities)
    ? dossier.qualified_opportunities
    : Array.isArray(oppIntel.opportunities)
      ? oppIntel.opportunities
      : [];
  const outIgnored = Array.isArray(oppIntel.out_of_portfolio_ignored) ? oppIntel.out_of_portfolio_ignored : [];
  const pricing = dossier.pricing || {};
  const primaryPrice = pricing.primary_estimate || null;
  const readiness = dossier.commercial_readiness || oppIntel.commercial_readiness || "insufficient_evidence";
  const readinessInfo = READINESS_LABELS[readiness] || READINESS_LABELS.insufficient_evidence;
  const loc = [dossier.address, dossier.city, dossier.state].filter(Boolean).join(" · ") || "Localização não informada";
  const primaryPhone = dossier.phone || dossier.company_phone || "";
  const rfbPhone = econ.rfb_phone && String(econ.rfb_phone).replace(/\D/g, "") !== String(primaryPhone).replace(/\D/g, "") ? econ.rfb_phone : "";
  const contacts = [primaryPhone, dossier.email || dossier.company_email].filter(Boolean).join(" · ") || "Sem contato público";
  const managingPartner = primaryManagingPartner(dossier);
  const webAttr = dossier.field_attributes?.website;
  const siteEpistemic = webAttr?.status || (dossier.website ? "VERIFIED" : "NOT_SEARCHED");
  const maturity = dossier.digital_maturity_score ?? digital.digital_maturity_score ?? null;
  const oppScore = dossier.opportunity_score ?? oppIntel.primary_opportunity_score ?? null;
  const featureEntries = Object.entries(digital.feature_signals || {});
  const thirdPartyPresence = Array.isArray(digital.third_party_presence) ? digital.third_party_presence : [];
  const sourcesChecked = Array.isArray(dossier.intelligence?.customer?.sources_checked) ? dossier.intelligence.customer.sources_checked : [];
  const sourcesBlocked = Array.isArray(dossier.intelligence?.customer?.sources_blocked) ? dossier.intelligence.customer.sources_blocked : [];

  return `
    <div class="spector-dossier-shell" data-spector-dossier-id="${escHtml(dossier.entity_id || dossier.company_id || "")}">
      <header class="spector-dossier-header">
        <div>
          <div class="spector-dossier-title-row">
            <h3 style="margin:0;">${escHtml(name)}</h3>
            <span class="spector-epistemic-badge ${readinessInfo.cls}">${escHtml(readinessInfo.label)}</span>
          </div>
          ${legalName ? `<div class="mono" style="font-size:11px;color:var(--text-soft);">Razão social: ${escHtml(legalName)}</div>` : ""}
          <div class="mono" style="font-size:11px;color:var(--text-muted);margin-top:4px;">
            ${escHtml(getDossierSegment(dossier))} · ${escHtml(loc)}
          </div>
        </div>
        <div class="spector-dossier-kpis">
          <div class="spector-mini-kpi">
            <span>Oportunidade</span>
            <strong>${oppScore !== null ? `${escHtml(String(oppScore))}/100` : "—"}</strong>
          </div>
          <div class="spector-mini-kpi">
            <span>Maturidade Digital</span>
            <strong>${maturity !== null ? `${escHtml(String(maturity))}/100` : "—"}</strong>
          </div>
          <div class="spector-mini-kpi">
            <span>Evidências</span>
            <strong>${escHtml(String(painRep.unique_reports_count ?? 0))}</strong>
          </div>
        </div>
      </header>
      <p class="spector-calibration-note">
        Score determinístico de priorização relativa (0–100); não representa probabilidade estatisticamente calibrada.
      </p>

      <div class="spector-dossier-grid">
        <!-- 1. Identificação Empresarial -->
        <section class="spector-dossier-card">
          <span class="kicker">1 · IDENTIFICAÇÃO EMPRESARIAL</span>
          <dl class="spector-dl">
            <div><dt>CNPJ</dt><dd class="mono">${escHtml(econ.cnpj || dossier.document_number || "Não identificado")} ${renderEpistemicBadge(econ.cnpj_status || (dossier.document_number ? "VERIFIED" : "NOT_SEARCHED"))}</dd></div>
            <div><dt>Contatos</dt><dd>${escHtml(contacts)}${rfbPhone ? `<br><span class="mono" style="font-size:11px;color:var(--text-soft);">Tel. RFB/BrasilAPI: ${escHtml(rfbPhone)}</span>` : ""}</dd></div>
            <div><dt>Site oficial</dt><dd>${dossier.website ? `<a href="${escHtml(dossier.website)}" target="_blank" rel="noopener noreferrer">${escHtml(dossier.website)}</a>` : "Não identificado"} ${renderEpistemicBadge(siteEpistemic)}</dd></div>
            ${
              thirdPartyPresence.length
                ? `<div><dt>Presença em terceiros</dt><dd class="mono" style="font-size:11px;">${thirdPartyPresence
                    .slice(0, 6)
                    .map((tp) => {
                      const u = typeof tp === "string" ? tp : tp?.url || "";
                      const cat = typeof tp === "object" && tp?.category ? tp.category : "terceiro";
                      return u ? `<a href="${escHtml(u)}" target="_blank" rel="noopener noreferrer">${escHtml(cat)}</a>` : "";
                    })
                    .filter(Boolean)
                    .join(" · ")}</dd></div>`
                : ""
            }
            <div><dt>Situação cadastral</dt><dd>${escHtml(econ.registration_status || dossier.registration_status || "Não confirmado")}</dd></div>
            <div><dt>Fontes consultadas</dt><dd class="mono">${escHtml(sourcesChecked.join(", ") || "—")}${sourcesBlocked.length ? ` · bloqueadas: ${escHtml(sourcesBlocked.join(", "))}` : ""}</dd></div>
          </dl>
        </section>

        <!-- 2. Qualificação Econômica -->
        <section class="spector-dossier-card">
          <span class="kicker">2 · QUALIFICAÇÃO ECONÔMICA</span>
          <dl class="spector-dl">
            <div><dt>Capital social</dt><dd class="mono">${econ.share_capital_brl != null ? escHtml(formatBrl(econ.share_capital_brl)) : "Não informado"}</dd></div>
            <div>
              <dt>Faturamento anual</dt>
              <dd>
                ${renderEpistemicBadge(revEpistemic, econ.annual_revenue_label || "Não confirmado")}
                ${rev.point_estimate_brl != null ? `<span class="mono">${escHtml(formatBrl(rev.point_estimate_brl))}</span>` : ""}
                ${rev.min_brl != null && rev.max_brl != null && rev.min_brl !== rev.max_brl ? `<div class="mono" style="font-size:10px;color:var(--text-soft);">Faixa: ${escHtml(formatBrl(rev.min_brl))} – ${escHtml(formatBrl(rev.max_brl))}</div>` : ""}
                ${(rev.source || rev.period || rev.methodology) ? `<div class="mono" style="font-size:10px;color:var(--text-muted);">Fonte: ${escHtml(rev.source || "n/d")} · Período: ${escHtml(rev.period || "n/d")} · Método: ${escHtml(rev.methodology || "n/d")} · Conf.: ${Math.round(Number(rev.confidence || 0) * 100)}%</div>` : ""}
              </dd>
            </div>
            <div><dt>Porte / Estrutura</dt><dd>${escHtml(econ.structure_summary || dossier.company_size || "Estrutura não confirmada")}${managingPartner ? `<br><span style="font-size:11px;color:var(--text-soft);">Sócio/Resp.: ${escHtml(managingPartner)}</span>` : ""}</dd></div>
            <div><dt>Certeza econômica</dt><dd class="mono">${Math.round(Number(econ.economic_certainty || 0) * 100)}%</dd></div>
          </dl>
          <p class="spector-caveat">Capital social não é utilizado para estimar faturamento, liquidez ou orçamento disponível.</p>
        </section>
      </div>

      <!-- 3. Diagnóstico Empresarial & Pain Intelligence -->
      <section class="spector-dossier-card">
        <div class="spector-card-head">
          <div>
            <span class="kicker">3 · DIAGNÓSTICO &amp; PAIN INTELLIGENCE</span>
            <h4 style="margin:2px 0 0;">Avaliação nos 8 critérios e sinais digitais</h4>
          </div>
          <div class="spector-summary-pills">
            <span class="spector-badge">Analisados: ${escHtml(String(painRep.total_reports_analyzed ?? 0))}</span>
            <span class="spector-badge">Únicos: ${escHtml(String(painRep.unique_reports_count ?? 0))}</span>
            <span class="spector-badge">Negativos: ${escHtml(String(painRep.negative_reports_count ?? 0))}</span>
            <span class="spector-badge">Dores: ${escHtml(String(painRep.pains_identified_count ?? 0))}</span>
            <span class="spector-badge">Duplicados removidos: ${escHtml(String(painRep.duplicates_removed ?? 0))}</span>
          </div>
        </div>
        ${
          featureEntries.length
            ? `<div class="spector-feature-row">
                 ${featureEntries.map(([fk, fstate]) => `
                   <div class="spector-feature-chip">
                     <span>${escHtml(FEATURE_LABELS[fk] || fk)}</span>
                     ${renderEpistemicBadge(fstate)}
                   </div>
                 `).join("")}
               </div>
               <p class="spector-caveat">Não detectado no HTML não comprova ausência da funcionalidade fora do site analisado.</p>`
            : ""
        }
        ${
          solvableClusters.length
            ? `<div class="spector-table-wrap">
                 <table class="spector-pain-table">
                   <thead>
                     <tr>
                       <th>Dor / Problema</th>
                       <th>Relatos</th>
                       <th>Freq.</th>
                       <th>Recorr.</th>
                       <th>Sev.</th>
                       <th>Atual.</th>
                       <th>Corrob.</th>
                       <th>Viab.</th>
                       <th>Conf.</th>
                       <th>Resolução</th>
                     </tr>
                   </thead>
                   <tbody>
                     ${solvableClusters.map((c) => `
                       <tr>
                         <td><strong>${escHtml(c.title)}</strong><div class="mono" style="font-size:10px;color:var(--text-muted);">${escHtml(Object.entries(c.sources || {}).map(([s, n]) => `${s}: ${n}`).join(" · "))}</div></td>
                         <td class="mono">${escHtml(String(c.report_count ?? 0))}</td>
                         <td class="mono">${escHtml(String(c.frequency_score ?? 0))}</td>
                         <td class="mono">${escHtml(String(c.temporal_recurrence_score ?? 0))}</td>
                         <td class="mono">${escHtml(String(c.severity_score ?? 0))}</td>
                         <td class="mono">${escHtml(String(c.recency_score ?? 0))}</td>
                         <td class="mono">${escHtml(String(c.corroboration_score ?? 0))}</td>
                         <td class="mono">${escHtml(String(c.tech_feasibility_score ?? 0))}</td>
                         <td class="mono">${escHtml(String(c.confidence_score ?? 0))}</td>
                         <td>${escHtml(RESOLUTION_LABELS[c.resolution_status] || c.resolution_status || "Desconhecido")}</td>
                       </tr>
                     `).join("")}
                   </tbody>
                 </table>
               </div>`
            : `<div class="oros-auto-alert">Nenhum cluster de dor recorrente confirmado nas fontes analisadas.</div>`
        }
        ${
          compEntries.length > 1
            ? `<div style="margin-top:10px;">
                 <span class="kicker">BENCHMARK COMPETITIVO</span>
                 <div class="spector-table-wrap" style="margin-top:6px;">
                   <table class="spector-pain-table">
                     <thead>
                       <tr>
                         <th>Empresa</th>
                         ${Object.values(FEATURE_LABELS).map((l) => `<th>${escHtml(l)}</th>`).join("")}
                       </tr>
                     </thead>
                     <tbody>
                       ${compEntries.map((ent) => `
                         <tr class="${ent.is_target ? "is-target-row" : ""}">
                           <td><strong>${escHtml(ent.competitor_name)}</strong>${ent.is_target ? " (Alvo)" : ""}</td>
                           ${Object.keys(FEATURE_LABELS).map((fk) => `<td>${renderEpistemicBadge(ent.features?.[fk] || "unknown")}</td>`).join("")}
                         </tr>
                       `).join("")}
                     </tbody>
                   </table>
                 </div>
               </div>`
            : ""
        }
      </section>

      <div class="spector-dossier-grid">
        <!-- 4. Opportunity Intelligence -->
        <section class="spector-dossier-card">
          <span class="kicker">4 · OPPORTUNITY INTELLIGENCE</span>
          ${
            qOpps.length
              ? qOpps.map((o) => {
                  const pInfo = PRIORITY_LABELS[o.priority] || PRIORITY_LABELS.insufficient_evidence;
                  return `
                    <article class="spector-opp-item">
                      <div class="spector-card-head">
                        <div>
                          <strong>${escHtml(o.service_name)}</strong>
                          <span class="spector-badge ${pInfo.cls}">${escHtml(pInfo.label)}</span>
                        </div>
                        <span class="mono" style="font-size:12px;"><strong>${escHtml(String(o.opportunity_score))}/100</strong> · Conf. ${escHtml(String(o.confidence_score))}</span>
                      </div>
                      <p style="margin:4px 0;font-size:12px;">${escHtml(o.justification)}</p>
                      ${o.consolidated_from_services?.length ? `<div class="mono" style="font-size:10px;color:var(--text-soft);">Consolidada com: ${escHtml(o.consolidated_from_services.join(", "))}</div>` : ""}
                      ${(o.observed_facts || []).length ? `
                        <div class="spector-ev-block">
                          ${renderEpistemicBadge("verified", "Fatos observados")}
                          <ul>${o.observed_facts.slice(0, 3).map((f) => `<li>${escHtml(f.statement)} <span class="mono">(${escHtml(f.source)})</span></li>`).join("")}</ul>
                        </div>` : ""}
                      ${(o.commercial_hypotheses || []).length ? `
                        <div class="spector-ev-block">
                          ${renderEpistemicBadge("hypothesis", "Hipóteses a confirmar")}
                          <ul>${o.commercial_hypotheses.slice(0, 2).map((h) => `<li>${escHtml(h.statement)}</li>`).join("")}</ul>
                        </div>` : ""}
                    </article>
                  `;
                }).join("")
              : `<div class="oros-auto-alert">Sem sustentação suficiente para recomendar serviços neste momento.</div>`
          }
          ${
            outIgnored.length || outClusters.length
              ? `<div class="spector-oop-box">
                   <span class="kicker">FORA DO PORTFÓLIO (NÃO RECOMENDADOS)</span>
                   <ul>
                     ${(outIgnored.length ? outIgnored : outClusters).map((item) => `<li><strong>${escHtml(item.title)}</strong> — ${escHtml(item.reason || item.out_of_portfolio_reason || "Fora do escopo tecnológico")}</li>`).join("")}
                   </ul>
                 </div>`
              : ""
          }
        </section>

        <!-- 5. Pricing -->
        <section class="spector-dossier-card spector-pricing-box">
          <span class="kicker">5 · PRICING &amp; VIABILIDADE</span>
          ${
            !pricing.status || pricing.status === "pending_configuration" || !primaryPrice || primaryPrice.status === "pending_configuration"
              ? `<div class="oros-auto-alert is-warning">
                   <strong>pending_configuration</strong> — Configure custo-hora, margem desejada e tributação proporcional na aba <strong>Configuração</strong> para gerar estimativas reais. Nenhum valor comercial foi inventado.
                   ${Array.isArray(pricing.pending_information) && pricing.pending_information.length ? `<div class="mono" style="font-size:10px;margin-top:4px;">Pendências: ${escHtml(pricing.pending_information.join(", "))}</div>` : ""}
                 </div>
                 ${showActions ? `<button type="button" class="btn btn-sm btn-primary" data-spector-goto-tab="config">Ir para Configuração</button>` : ""}`
              : `<dl class="spector-dl">
                   <div><dt>Escopo</dt><dd>${escHtml(primaryPrice.scope_tier)} · ${renderEpistemicBadge(primaryPrice.status === "calculated" ? "verified" : "estimated", primaryPrice.status === "calculated" ? "Calculado" : "Estimado")}</dd></div>
                   <div><dt>Custo estimado</dt><dd class="mono">${escHtml(formatBrl(primaryPrice.estimated_cost_brl))}</dd></div>
                   <div><dt>Preço mínimo sustentável</dt><dd class="mono">${escHtml(formatBrl(primaryPrice.minimum_sustainable_price_brl))}</dd></div>
                   <div><dt>Faixa comercial</dt><dd class="mono">${escHtml(formatBrl(primaryPrice.suggested_range_min_brl))} – ${escHtml(formatBrl(primaryPrice.suggested_range_max_brl))}</dd></div>
                   <div><dt>Implantação</dt><dd class="mono"><strong>${escHtml(formatBrl(primaryPrice.implementation_brl))}</strong></dd></div>
                   <div><dt>Recorrência mensal</dt><dd class="mono"><strong>${escHtml(formatBrl(primaryPrice.monthly_fee_brl))}</strong></dd></div>
                   <div><dt>Potencial 12 meses</dt><dd class="mono"><strong>${escHtml(formatBrl(primaryPrice.contract_12m_potential_brl))}</strong></dd></div>
                   <div><dt>Margem estimada</dt><dd class="mono">${escHtml(formatBrl(primaryPrice.estimated_margin_brl))} (${Math.round(Number(primaryPrice.estimated_margin_rate || 0) * 1000) / 10}%)</dd></div>
                   <div><dt>Confiança</dt><dd class="mono">${escHtml(String(pricing.pricing_confidence ?? primaryPrice.pricing_confidence ?? 0))}/100</dd></div>
                 </dl>
                 ${(primaryPrice.assumptions || []).length ? `<ul class="spector-assumptions">${primaryPrice.assumptions.map((a) => `<li>${escHtml(a)}</li>`).join("")}</ul>` : ""}`
          }
        </section>
      </div>

      ${
        dossier.deep_scan
          ? `<section class="spector-dossier-card">
               <span class="kicker">DEEP SCAN TÉCNICO</span>
               <dl class="spector-kv-grid" style="margin-top:8px;">
                 <div><dt>SEO</dt><dd class="mono">${escHtml(String(dossier.deep_scan.seo_score ?? "—"))}/100</dd></div>
                 <div><dt>Acessibilidade</dt><dd class="mono">${escHtml(String(dossier.deep_scan.accessibility_score ?? "—"))}/100</dd></div>
                 <div><dt>Responsividade</dt><dd class="mono">${escHtml(String(dossier.deep_scan.responsiveness_score ?? "—"))}/100</dd></div>
                 <div><dt>Conversão</dt><dd class="mono">${escHtml(String(dossier.deep_scan.conversion_score ?? "—"))}/100</dd></div>
                 <div><dt>Lighthouse</dt><dd class="mono">${dossier.deep_scan.lighthouse?.available ? `${escHtml(String(dossier.deep_scan.lighthouse.performance_score ?? "—"))}/100` : escHtml(dossier.deep_scan.lighthouse?.reason || "indisponível")}</dd></div>
                 <div><dt>Achados</dt><dd class="mono">${escHtml(String((dossier.deep_scan.issues || []).length))}</dd></div>
               </dl>
               ${(dossier.deep_scan.issues || []).length ? `<ul class="spector-assumptions">${dossier.deep_scan.issues.map((iss) => `<li><strong>${escHtml(iss.severity || "info")}:</strong> ${escHtml(iss.summary || iss.code)}</li>`).join("")}</ul>` : ""}
             </section>`
          : ""
      }

      ${
        showActions
          ? `<div style="display:flex;gap:8px;flex-wrap:wrap;justify-content:flex-end;">
               <button type="button" class="btn btn-sm" data-spector-dossier-deepscan="1" ${(dossier.website || digital.website) && !deepScanning ? "" : "disabled"}>${deepScanning ? "Executando Deep Scan..." : "Executar Deep Scan"}</button>
               <button type="button" class="btn btn-sm btn-primary" data-spector-dossier-whatsapp="1">Preparar abordagem WhatsApp</button>
             </div>`
          : ""
      }
    </div>
  `;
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

export function renderPendingApprovalsHtml(drafts = []) {
  const list = Array.isArray(drafts) ? drafts : [];
  if (!list.length) {
    return `<div class="oros-auto-alert">Nenhum rascunho de 1ª abordagem aguardando aprovação no momento.</div>`;
  }
  return list
    .map((d) => {
      const ctx = d.personalization_context || {};
      const id = String(d.draft_id || "");
      const company = d.company_name || ctx.company_name || "Empresa";
      const score = ctx.opportunity_score != null ? `${ctx.opportunity_score}/100` : "—";
      const service = ctx.service_name || "Oportunidade qualificada";
      const pain = ctx.pain_title || "";
      const origin = ctx.event_id ? `Evento: ${ctx.event_id}` : ctx.session_id ? `Sessão: ${ctx.session_id}` : "Fila autônoma";
      return `
        <article class="spector-opp-item" data-spector-draft-id="${escHtml(id)}">
          <div class="spector-card-head">
            <div>
              <strong>${escHtml(company)}</strong>
              <span class="spector-badge is-medium">Aguardando aprovação humana</span>
            </div>
            <span class="mono" style="font-size:11px;color:var(--text-soft);">Score: ${escHtml(score)} · ${escHtml(origin)}</span>
          </div>
          <div class="mono" style="font-size:11px;color:var(--text-muted);margin:4px 0 8px;">
            Serviço: <strong>${escHtml(service)}</strong>${pain ? ` · Dor: ${escHtml(pain)}` : ""}
          </div>
          <div class="oros-auto-grid-2" style="gap:8px;margin-bottom:8px;">
            <div>
              <label class="oros-auto-kpi-label">Telefone WhatsApp</label>
              <input class="field mono" data-draft-recipient="${escHtml(id)}" placeholder="+5564999999999" value="${escHtml(d.recipient || "")}">
            </div>
            <div style="display:flex;align-items:flex-end;justify-content:flex-end;gap:8px;">
              <button type="button" class="btn btn-sm btn-ghost" data-reject-draft="${escHtml(id)}">Descartar</button>
              <button type="button" class="btn btn-sm btn-primary" data-approve-draft="${escHtml(id)}">Aprovar e Enviar WhatsApp</button>
            </div>
          </div>
          <textarea class="oros-auto-textarea" rows="3" data-draft-message="${escHtml(id)}">${escHtml(d.message || "")}</textarea>
        </article>
      `;
    })
    .join("");
}

export function createSpectorPlugin({ store, lifeState, shell } = {}) {
  let overview = null;
  let gpState = null;
  let bqState = null;
  let bqEstimate = null;
  let spectorCfg = null;
  let lastError = "";
  let configMsg = "";
  let lastSendResult = null;
  let selectedSources = new Set();
  let loading = false;
  let runningSearch = false;
  let qrLoading = false;
  let savingCfg = false;
  let editingServiceId = null;
  let editingOutOfScope = false;
  let modalError = "";
  let savingGp = false;
  let savingBq = false;
  let estimatingBq = false;
  let importingBq = false;
  let detectingLoc = false;
  let deepScanning = false;
  let pollTimer = null;
  let defaultsApplied = false;
  let activeBiSessionId = "";
  let activeSessionSnapshot = null;
  let activeEventSource = null;
  let lastEventSeq = 0;
  let sseStatus = "idle"; // idle | connecting | live | reconnecting | completed | blocked | error
  let sseLog = [];
  let biDossiers = [];
  let biSessions = [];
  let spectorEvents = [];
  let pendingDrafts = [];
  let selectedSessionFilter = "all";
  let savingEvent = false;
  let runningEventId = "";
  let approvingDraftId = "";
  let selectedDossierId = "";
  let currentWorkspaceTab = "discovery";
  let favoriteIds = new Set();
  let favoriteSnapshots = {};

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

  const bqForm = {
    project_id: "",
    enabled: false,
    sandbox_only: true,
    auto_prepare_region: false,
    max_bytes_per_query_gib: 10,
    uf: "GO",
    municipality_ibge: "5205109",
    municipality_name: "Catalão",
  };

  const configForm = {
    default_city: "",
    default_state: "",
    default_region: "",
    default_radius_km: 30,
    default_max_candidates: 10,
    default_min_rating: 4.0,
    auto_enrich_corporate: true,
    hourly_cost_brl: "",
    target_margin_rate: "",
    proportional_tax_rate: "",
    expenses_brl: "0",
    setup_infra_brl: "0",
    monthly_infra_brl: "0",
    integration_unit_cost_brl: "0",
  };

  const searchForm = {
    query: "",
    objective: "",
    scope: "regional",
    city: "",
    state: "",
    region: "",
    radius_km: 30,
    max_candidates: 10,
    auto_enrich: true,
    auto_quick_scan: true,
  };

  const oppFilters = {
    priority: "all",
    segment: "all",
    problem: "",
    service: "all",
    readiness: "all",
    minConfidence: 0,
    sortBy: "opportunity_score",
  };

  const composer = {
    campaign_id: "",
    company_id: "",
    company_name: "",
    contact_name: "",
    recipient: "",
    content: "",
  };

  const eventForm = {
    name: "",
    query: "",
    city: "",
    state: "",
    objective: "",
    max_candidates: 5,
    min_opportunity_score: 50,
    schedule_time: "",
    prepare_whatsapp_drafts: true,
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

  function closeStream() {
    if (activeEventSource) {
      try {
        activeEventSource.close();
      } catch {
        // ignore
      }
      activeEventSource = null;
    }
  }

  function getStatesList() {
    return Array.isArray(overview?.brazilian_states) && overview.brazilian_states.length
      ? overview.brazilian_states
      : FALLBACK_STATES;
  }

  function applyConfigDefaultsToForms(cfg, force = false) {
    if (!cfg) return;
    if (force || !searchForm.city) searchForm.city = cfg.default_city || "";
    if (force || !searchForm.state) searchForm.state = cfg.default_state || "";
    if (force || !searchForm.region) searchForm.region = cfg.default_region || "";
    if (force) {
      searchForm.radius_km = Number(cfg.default_radius_km) || 30;
      searchForm.max_candidates = Number(cfg.default_max_candidates) || 10;
      searchForm.auto_enrich = cfg.auto_enrich_corporate !== false;
    }
    configForm.default_city = cfg.default_city || "";
    configForm.default_state = cfg.default_state || "";
    configForm.default_region = cfg.default_region || "";
    configForm.default_radius_km = Number(cfg.default_radius_km) || 30;
    configForm.default_max_candidates = Number(cfg.default_max_candidates) || 10;
    configForm.default_min_rating = cfg.default_min_rating !== undefined ? Number(cfg.default_min_rating) : 4.0;
    configForm.auto_enrich_corporate = cfg.auto_enrich_corporate !== false;
    if (cfg.pricing) {
      configForm.hourly_cost_brl = cfg.pricing.hourly_cost_brl ?? "";
      configForm.target_margin_rate = cfg.pricing.target_margin_rate ?? "";
      configForm.proportional_tax_rate = cfg.pricing.proportional_tax_rate ?? "";
      configForm.expenses_brl = String(cfg.pricing.expenses_brl ?? 0);
      configForm.setup_infra_brl = String(cfg.pricing.setup_infra_brl ?? 0);
      configForm.monthly_infra_brl = String(cfg.pricing.monthly_infra_brl ?? 0);
      configForm.integration_unit_cost_brl = String(cfg.pricing.integration_unit_cost_brl ?? 0);
    }
    if (Array.isArray(cfg.enabled_sources)) {
      selectedSources = new Set(cfg.enabled_sources);
    }
  }

  async function refreshAll() {
    loading = true;
    lastError = "";
    try {
      const [ovRes, cfgRes, gpRes, bqRes, dossiersRes, sessionsRes, eventsRes, pendingRes] = await Promise.all([
        jsonReq("/api/spector/overview").catch(() => null),
        jsonReq("/api/spector/config").catch(() => null),
        jsonReq("/api/spector/google-places/quota").catch(() => null),
        jsonReq("/api/spector/bigquery/status").catch(() => null),
        jsonReq(
          selectedSessionFilter && selectedSessionFilter !== "all"
            ? `/api/spector/bi/dossiers?limit=100&session_id=${encodeURIComponent(selectedSessionFilter)}`
            : "/api/spector/bi/dossiers?limit=100"
        ).catch(() => null),
        jsonReq("/api/spector/bi/sessions?limit=20").catch(() => null),
        jsonReq("/api/spector/events").catch(() => null),
        jsonReq("/api/spector/outreach/pending").catch(() => null),
      ]);
      if (ovRes) overview = ovRes;
      if (cfgRes?.config) {
        spectorCfg = cfgRes.config;
        if (!defaultsApplied) {
          applyConfigDefaultsToForms(cfgRes.config, true);
          eventForm.state = cfgRes.config.default_state || "";
          defaultsApplied = true;
        }
      }
      if (gpRes) gpState = gpRes;
      if (bqRes) {
        bqState = bqRes;
        if (bqRes.config && !bqForm.project_id) {
          bqForm.project_id = bqRes.config.project_id || "";
          bqForm.enabled = Boolean(bqRes.config.enabled);
          bqForm.sandbox_only = bqRes.config.sandbox_only !== false;
          bqForm.auto_prepare_region = Boolean(bqRes.config.auto_prepare_region);
          bqForm.max_bytes_per_query_gib = Math.max(1, Math.round(Number(bqRes.config.max_bytes_per_query || 10 * 1024 ** 3) / (1024 ** 3)));
        }
      }
      if (Array.isArray(sessionsRes?.sessions)) {
        biSessions = sessionsRes.sessions;
      }
      if (!runningSearch && Array.isArray(dossiersRes?.dossiers) && (dossiersRes.dossiers.length > 0 || !biDossiers.length || selectedSessionFilter !== "all")) {
        biDossiers = dossiersRes.dossiers;
        if (!selectedDossierId && biDossiers[0]) {
          selectedDossierId = biDossiers[0].entity_id || biDossiers[0].company_id || "";
        }
      }
      if (Array.isArray(eventsRes?.events)) {
        spectorEvents = eventsRes.events;
      }
      if (Array.isArray(pendingRes?.drafts)) {
        pendingDrafts = pendingRes.drafts;
      }
    } catch (err) {
      lastError = err.message || "Falha ao consultar Spector";
    } finally {
      loading = false;
    }
  }

  function isGooglePlacesReady(state) {
    const cfg = state?.config || {};
    const exclOk = cfg.require_exclusive_billing_declaration === false || Boolean(cfg.exclusive_billing_declared);
    return Boolean(state?.credential_configured && cfg.enabled && cfg.licensing_authorized && exclOk);
  }

  function getStatus() {
    const enabled = Boolean(overview?.enabled ?? spectorCfg?.enabled);
    const active = Boolean(runningSearch || overview?.active);
    const gpReady = isGooglePlacesReady(gpState);
    return {
      status: enabled ? "active" : "paused",
      label: active ? "EM EXECUÇÃO" : enabled ? "PRONTO" : "DESATIVADO",
      tone: active ? "active" : enabled ? "warning" : "muted",
      trigger: gpReady ? "GOOGLE PLACES ZERO-COST" : "FALLBACK LOCAL",
      lastRun: formatRelativeBr(overview?.timestamps?.last_run_at),
      kind: "Spector · Business Opportunity Intelligence",
      summary: biDossiers.length
        ? `${biDossiers.length} dossiê(s) na sessão atual`
        : `${overview?.counts?.companies_total ?? 0} empresa(s) catalogada(s)`,
    };
  }

  function getWorkspaceTabs() {
    return [
      { id: "discovery", label: "Descoberta", icon: "travel_explore" },
      { id: "opportunities", label: "Oportunidades", icon: "trending_up" },
      { id: "dossier", label: "Dossiê Comercial", icon: "description" },
      { id: "events", label: pendingDrafts.length ? `Eventos (${pendingDrafts.length})` : "Eventos", icon: "event_repeat" },
      { id: "config", label: "Configuração", icon: "tune" },
    ];
  }

  function findDossier(id) {
    if (!id) return biDossiers[0] || null;
    return biDossiers.find((d) => String(d.entity_id || d.company_id) === String(id)) || biDossiers[0] || null;
  }

  async function refreshBiSnapshot() {
    if (!activeBiSessionId) return;
    try {
      const detail = await jsonReq(`/api/spector/bi/search/${encodeURIComponent(activeBiSessionId)}`);
      if (detail?.session) {
        activeSessionSnapshot = detail.session;
        if (Array.isArray(detail.session.dossiers)) {
          biDossiers = detail.session.dossiers;
          if (!selectedDossierId && biDossiers[0]) {
            selectedDossierId = biDossiers[0].entity_id || biDossiers[0].company_id || "";
          }
        }
        if (typeof detail.session.last_seq === "number" && detail.session.last_seq > lastEventSeq) {
          lastEventSeq = detail.session.last_seq;
        }
        if (["completed", "failed", "cancelled"].includes(detail.session.status)) {
          runningSearch = false;
          sseStatus = detail.session.status;
          closeStream();
        }
        notifyPanels();
      }
    } catch {
      // keep existing partial progress intact on transient network failure
    }
  }

  function connectBiStream(sessionId, afterSeq = 0) {
    closeStream();
    if (!sessionId || typeof EventSource === "undefined") return;
    sseStatus = afterSeq > 0 ? "reconnecting" : "connecting";
    const url = `/api/spector/bi/search/${encodeURIComponent(sessionId)}/stream?after_seq=${encodeURIComponent(String(afterSeq))}`;
    const es = new EventSource(url);
    activeEventSource = es;

    const recordEvent = (ev) => {
      const seq = Number(ev.lastEventId || 0);
      if (seq > 0 && seq <= lastEventSeq) return; // idempotent SSE dedup
      if (seq > lastEventSeq) lastEventSeq = seq;
      sseStatus = "live";
      sseLog = [{ seq, event: ev.type, ts: new Date().toLocaleTimeString() }, ...sseLog].slice(0, 12);
      refreshBiSnapshot();
    };

    [
      "search.started",
      "discovery.started",
      "business.discovered",
      "business.merged",
      "business.updated",
      "analysis.completed",
      "intelligence.updated",
      "opportunity.updated",
      "pricing.updated",
      "provider.unavailable",
    ].forEach((evName) => es.addEventListener(evName, recordEvent));

    ["search.completed", "search.failed", "search.cancelled"].forEach((termEv) => {
      es.addEventListener(termEv, async (ev) => {
        const seq = Number(ev.lastEventId || 0);
        if (seq > lastEventSeq) lastEventSeq = seq;
        sseLog = [{ seq, event: termEv, ts: new Date().toLocaleTimeString() }, ...sseLog].slice(0, 12);
        await refreshBiSnapshot();
        sseStatus = termEv === "search.completed" ? "completed" : termEv === "search.cancelled" ? "idle" : "error";
        runningSearch = false;
        closeStream();
        notifyPanels();
      });
    });

    es.onerror = () => {
      if (!runningSearch) return;
      sseStatus = "reconnecting";
      notifyPanels();
    };
  }

  function renderQrMarkup(wa) {
    if (wa?.qr_svg) return wa.qr_svg;
    if (wa?.qr_data_url) return `<img src="${escHtml(wa.qr_data_url)}" alt="QR Code WhatsApp Spector">`;
    if (wa?.qr_code) return renderQrSvgFromText(wa.qr_code, { ariaLabel: "QR Code WhatsApp Spector" });
    return "";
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
            await refreshAll();
            onTick?.();
            notifyPanels();
          }
        } catch {
          // ignore transient polling failure
        }
      }, 4500);
    }
  }

  // -------------------------------------------------------------------------
  // Side Configuration Drawer (preserved with WhatsApp QR pairing)
  // -------------------------------------------------------------------------
  function renderConfigPanel(container, ctx) {
    function drawCfg() {
      const ov = overview || { enabled: false, whatsapp: { status: "disconnected", provider: "simulated" } };
      const wa = ov.whatsapp || {};
      const qrMarkup = renderQrMarkup(wa);
      const gpReady = isGooglePlacesReady(gpState);

      container.innerHTML = `
        <div class="oros-auto-drawer-body">
          ${lastError ? `<div class="oros-auto-alert is-danger" role="alert">${escHtml(lastError)}</div>` : ""}
          ${configMsg ? `<div class="oros-auto-alert is-success">${escHtml(configMsg)}</div>` : ""}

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
            <div class="mono" style="font-size:11px;color:var(--text-soft);margin-top:6px;">
              Google Places Zero-Cost: <strong>${gpReady ? "Ativo e autorizado" : "Bloqueado (preflight pendente)"}</strong><br>
              Browser Use 0.13.11: <strong>${spectorCfg?.browser_use?.available ? "Chromium local pronto" : "Indisponível"}</strong>
            </div>
          </section>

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
          </section>
        </div>
      `;

      container.querySelector("#spector-cfg-toggle-btn")?.addEventListener("click", async () => {
        try {
          const res = await jsonReq("/api/spector/toggle", {
            method: "POST",
            body: JSON.stringify({ enabled: !ov.enabled }),
          });
          overview = res.overview || overview;
          if (overview) overview.enabled = res.enabled;
          ctx?.onStatusUpdated?.();
          notifyPanels();
          drawCfg();
        } catch (err) {
          lastError = err.message;
          drawCfg();
        }
      });

      container.querySelector("#spector-qr-btn")?.addEventListener("click", async () => {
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
    }

    drawCfg();
    refreshAll().then(() => drawCfg());
    panelListeners.add(drawCfg);
    return {
      cleanup() {
        panelListeners.delete(drawCfg);
        clearPolling();
      },
    };
  }

  // -------------------------------------------------------------------------
  // Full-Screen Workspace: Discovery | Opportunities | Dossier | Config
  // -------------------------------------------------------------------------
  function renderPanel(container, ctx) {
    const notifySpector = (title, detail, level = "success") => {
      ctx?.shell?.notifyUser?.({ title, detail, module: "SPECTOR", level });
    };
    let currentTokens = ctx?.theme?.getTokens?.() || {};
    currentWorkspaceTab = ctx?.activeTab || currentWorkspaceTab || "discovery";
    if (!["discovery", "opportunities", "dossier", "events", "config"].includes(currentWorkspaceTab)) {
      currentWorkspaceTab = "discovery";
    }

    function captureDiscoveryInputs() {
      const qEl = container.querySelector("#spector-search-query");
      const oEl = container.querySelector("#spector-search-objective");
      const cEl = container.querySelector("#spector-search-city");
      const sEl = container.querySelector("#spector-search-state");
      const lEl = container.querySelector("#spector-search-limit");
      const enEl = container.querySelector("#spector-search-enrich");
      if (qEl) searchForm.query = qEl.value;
      if (oEl) searchForm.objective = oEl.value;
      if (cEl) searchForm.city = cEl.value;
      if (sEl) searchForm.state = sEl.value;
      if (lEl) searchForm.max_candidates = Math.max(1, Math.min(50, Number(lEl.value) || 10));
      if (enEl) searchForm.auto_enrich = enEl.checked;
    }

    function captureConfigInputs() {
      const ids = {
        default_city: "#spector-cfg-city",
        default_state: "#spector-cfg-state",
        default_region: "#spector-cfg-region",
        default_radius_km: "#spector-cfg-radius",
        default_max_candidates: "#spector-cfg-max",
        hourly_cost_brl: "#spector-cfg-hourly-cost",
        target_margin_rate: "#spector-cfg-margin-rate",
        proportional_tax_rate: "#spector-cfg-tax-rate",
        expenses_brl: "#spector-cfg-expenses",
        setup_infra_brl: "#spector-cfg-setup-infra",
        monthly_infra_brl: "#spector-cfg-monthly-infra",
        integration_unit_cost_brl: "#spector-cfg-integration-cost",
      };
      for (const [k, sel] of Object.entries(ids)) {
        const el = container.querySelector(sel);
        if (el) configForm[k] = el.value;
      }
      const en = container.querySelector("#spector-cfg-enrich");
      if (en) configForm.auto_enrich_corporate = en.checked;
    }

    function renderDiscoveryTab() {
      const states = getStatesList();
      const quota = gpState?.quota || {};
      const gpCfg = gpState?.config || {};
      const gpCredOk = Boolean(gpState?.credential_configured);
      const gpReady = isGooglePlacesReady(gpState);
      const gpBlockedSub = !gpCfg.licensing_authorized
        ? "Licença não autorizada"
        : gpCfg.require_exclusive_billing_declaration !== false && !gpCfg.exclusive_billing_declared
          ? "Uso exclusivo não declarado"
          : "Verifique config";
      const bu = spectorCfg?.browser_use || {};
      const metrics = activeSessionSnapshot?.metrics || {};
      const provStatus = activeSessionSnapshot?.provider_status || {};
      const disc = Number(metrics.discovered_count || 0);
      const enr = Number(metrics.enriched_count || 0);
      const pct = disc > 0 ? Math.min(100, Math.round((enr / disc) * 100)) : (runningSearch ? 10 : 0);

      return `
        ${renderKpiStrip([
          {
            label: "Google Places",
            value: gpReady ? "Ativo" : gpCredOk ? "Bloqueado" : "Sem chave",
            sub: gpReady ? "Modo Zero-Cost (uso exclusivo declarado)" : gpBlockedSub,
          },
          {
            label: "Browser Use",
            value: bu.available ? "Pronto" : "Indisponível",
            sub: `v${bu.version || "0.13.11"} · 0 LLM`,
          },
          {
            label: "Bloqueios cota",
            value: String(quota.blocked_requests_count ?? 0),
            sub: `Circuito: ${quota.circuit_breaker?.blocked ? "ABERTO" : "fechado"}`,
          },
          {
            label: "Sessão atual",
            value: activeSessionSnapshot ? activeSessionSnapshot.status : "idle",
            sub: `Descobertas: ${disc} · Analisadas: ${enr}`,
          },
        ])}

        <section class="oros-auto-section" aria-label="Descoberta Empresarial">
          ${renderSectionHeader({
            kicker: "GOOGLE PLACES → RESEARCH → BROWSER USE → PAIN → OPPORTUNITY → PRICING",
            title: "Investigação Comercial Progressiva",
            actionsHtml: `
              <button type="button" id="spector-refresh-btn" class="btn btn-sm" ${loading ? "disabled" : ""}>Atualizar estado</button>
              <a href="/api/spector/bi/export?format=csv${activeBiSessionId ? `&session_id=${encodeURIComponent(activeBiSessionId)}` : ""}" class="btn btn-sm btn-ghost">Exportar CSV</a>
              <a href="/api/spector/bi/export?format=json${activeBiSessionId ? `&session_id=${encodeURIComponent(activeBiSessionId)}` : ""}" class="btn btn-sm btn-ghost">Exportar JSON</a>
            `,
          })}

          ${
            !gpReady
              ? `<div class="oros-auto-alert is-warning">
                   <strong>Google Places em modo fail-closed:</strong>
                   ${gpCredOk ? "credencial presente, mas a ativação/licença ainda está pendente." : "credencial ausente."}
                   Nenhuma chamada paga será executada. Ajuste em <strong>Configuração</strong> quando autorizado.
                 </div>`
              : ""
          }

          <form id="spector-discovery-form" style="display:flex;flex-direction:column;gap:12px;">
            <div class="oros-auto-grid-3" style="gap:10px;">
              <div>
                <label class="oros-auto-kpi-label" for="spector-search-query">Segmento ou termo de busca</label>
                <input id="spector-search-query" class="field" placeholder="Ex: clínicas odontológicas, varejo, restaurantes..." value="${escHtml(searchForm.query)}" required>
              </div>
              <div>
                <label class="oros-auto-kpi-label" for="spector-search-objective">Objetivo comercial (opcional)</label>
                <input id="spector-search-objective" class="field" placeholder="Ex: automação de atendimento, agendamento online" value="${escHtml(searchForm.objective)}">
              </div>
              <div>
                <label class="oros-auto-kpi-label" for="spector-search-limit">Quantidade de empresas</label>
                <input id="spector-search-limit" type="number" min="1" max="50" class="field" value="${escHtml(String(searchForm.max_candidates))}">
              </div>
            </div>
            <div class="oros-auto-grid-3" style="gap:10px;align-items:end;">
              <div>
                <label class="oros-auto-kpi-label" for="spector-search-city">Cidade</label>
                <input id="spector-search-city" class="field" placeholder="Ex: Catalão" value="${escHtml(searchForm.city)}">
              </div>
              <div>
                <label class="oros-auto-kpi-label" for="spector-search-state">Estado (UF)</label>
                <select id="spector-search-state" class="field">
                  <option value="">Qualquer UF</option>
                  ${states.map((s) => `<option value="${escHtml(s.uf)}" ${searchForm.state === s.uf ? "selected" : ""}>${escHtml(s.uf)} — ${escHtml(s.name)}</option>`).join("")}
                </select>
              </div>
              <label class="oros-auto-source-chip ${searchForm.auto_enrich ? "is-checked" : ""}" style="justify-content:center;height:38px;">
                <input type="checkbox" id="spector-search-enrich" ${searchForm.auto_enrich ? "checked" : ""}>
                <span>Enriquecimento 4 dimensões</span>
              </label>
            </div>
            <div style="display:flex;justify-content:flex-end;gap:8px;flex-wrap:wrap;">
              ${activeBiSessionId && runningSearch ? `<button type="button" id="spector-cancel-search-btn" class="btn btn-sm">Cancelar</button>` : ""}
              ${activeBiSessionId && !runningSearch && sseStatus === "reconnecting" ? `<button type="button" id="spector-reconnect-btn" class="btn btn-sm">Reconectar SSE</button>` : ""}
              <button type="submit" class="btn btn-sm btn-primary" ${runningSearch ? "disabled" : ""}>
                <span class="material-symbols-outlined" aria-hidden="true">travel_explore</span>
                <span>${runningSearch ? "Investigando..." : "Iniciar Investigação"}</span>
              </button>
            </div>
          </form>

          ${
            activeSessionSnapshot
              ? `<div class="spector-sse-progress">
                   <div style="display:flex;justify-content:space-between;font-size:11px;">
                     <span class="mono">Sessão ${escHtml(activeBiSessionId)} · Estado: <strong>${escHtml(activeSessionSnapshot.status)}</strong> · SSE: ${escHtml(sseStatus)}</span>
                     <span class="mono">${escHtml(String(enr))}/${escHtml(String(disc))} analisadas (${pct}%)</span>
                   </div>
                   <div class="spector-bar-track"><div class="spector-bar-fill" style="width:${pct}%;"></div></div>
                   ${Object.keys(provStatus).length ? `<div class="mono" style="font-size:10px;color:var(--text-soft);">Fontes: ${escHtml(Object.entries(provStatus).map(([k, v]) => `${k}=${v}`).join(" · "))}</div>` : ""}
                   ${sseLog.length ? `<div class="mono" style="font-size:10px;color:var(--text-muted);">Últimos eventos: ${escHtml(sseLog.slice(0, 5).map((e) => `#${e.seq} ${e.event}`).join(" · "))}</div>` : ""}
                 </div>`
              : `<div class="oros-auto-alert">Nenhuma investigação iniciada nesta sessão. Informe segmento e localização acima para iniciar.</div>`
          }
        </section>

        <section class="oros-auto-section" aria-label="Resultados parciais">
          ${renderSectionHeader({ kicker: "RESULTADOS DA SESSÃO", title: `Empresas investigadas (${biDossiers.length})` })}
          ${
            biDossiers.length
              ? `<div class="spector-dossier-grid">
                   ${biDossiers.map((d) => {
                     const opp = primaryQualifiedOpp(d);
                     const pain = primaryPainCluster(d);
                     const pInfo = PRIORITY_LABELS[opp?.priority || "insufficient_evidence"] || PRIORITY_LABELS.insufficient_evidence;
                     return `
                       <article class="spector-dossier-card">
                         <div class="spector-card-head">
                           <strong>${escHtml(d.company_name || d.legal_name || "Empresa")}</strong>
                           <span class="spector-badge ${pInfo.cls}">${escHtml(pInfo.label)}</span>
                         </div>
                         <div class="mono" style="font-size:11px;color:var(--text-soft);">
                           Dor: ${escHtml(pain?.title || "Em análise")} · Score: ${escHtml(String(d.opportunity_score ?? 0))}/100
                         </div>
                         <div style="display:flex;justify-content:space-between;align-items:center;margin-top:8px;">
                           <span class="mono" style="font-size:10px;color:var(--text-muted);">Fontes: ${escHtml((d.sources || []).join(", ") || "—")}</span>
                           <button type="button" class="btn btn-sm btn-primary" data-spector-open-dossier="${escHtml(d.entity_id || d.company_id)}">Abrir Dossiê</button>
                         </div>
                       </article>
                     `;
                   }).join("")}
                 </div>`
              : `<div class="oros-auto-alert">${runningSearch ? "Aguardando primeiras empresas descobertas..." : "Nenhum resultado parcial ainda."}</div>`
          }
        </section>
      `;
    }

    function renderOpportunitiesTab() {
      const segments = Array.from(new Set(biDossiers.map(getDossierSegment)));
      const services = Array.isArray(spectorCfg?.service_catalog) ? spectorCfg.service_catalog : [];
      const rows = filterAndSortOpportunities(biDossiers, oppFilters);

      return `
        <section class="oros-auto-section" aria-label="Oportunidades priorizadas">
          ${renderSectionHeader({
            kicker: "PRIORIZAÇÃO DETERMINÍSTICA",
            title: `Oportunidades (${rows.length}/${biDossiers.length})`,
            actionsHtml: biSessions.length
              ? `<select id="spector-opp-f-session" class="field" style="width:auto;min-width:210px;">
                   <option value="all" ${selectedSessionFilter === "all" ? "selected" : ""}>Todas as sessões salvas</option>
                   ${biSessions.map((ss) => `<option value="${escHtml(ss.session_id)}" ${selectedSessionFilter === ss.session_id ? "selected" : ""}>${escHtml(ss.query)}${ss.city ? ` · ${escHtml(ss.city)}` : ""} (${escHtml(String(ss.dossiers_count ?? 0))})</option>`).join("")}
                 </select>`
              : "",
          })}
          <p class="spector-calibration-note">Score relativo de priorização (0–100); não representa probabilidade estatisticamente calibrada.</p>

          <div class="spector-filter-bar">
            <select id="spector-opp-f-priority" class="field">
              <option value="all" ${oppFilters.priority === "all" ? "selected" : ""}>Todas prioridades</option>
              <option value="high" ${oppFilters.priority === "high" ? "selected" : ""}>Alta</option>
              <option value="medium" ${oppFilters.priority === "medium" ? "selected" : ""}>Média</option>
              <option value="low" ${oppFilters.priority === "low" ? "selected" : ""}>Baixa</option>
              <option value="insufficient_evidence" ${oppFilters.priority === "insufficient_evidence" ? "selected" : ""}>Evidência insuficiente</option>
            </select>
            <select id="spector-opp-f-segment" class="field">
              <option value="all" ${oppFilters.segment === "all" ? "selected" : ""}>Todos segmentos</option>
              ${segments.map((sg) => `<option value="${escHtml(sg)}" ${oppFilters.segment === sg ? "selected" : ""}>${escHtml(sg)}</option>`).join("")}
            </select>
            <select id="spector-opp-f-service" class="field">
              <option value="all" ${oppFilters.service === "all" ? "selected" : ""}>Todos serviços</option>
              ${services.map((sv) => `<option value="${escHtml(sv.service_id)}" ${oppFilters.service === sv.service_id ? "selected" : ""}>${escHtml(sv.name)}</option>`).join("")}
            </select>
            <select id="spector-opp-f-readiness" class="field">
              <option value="all" ${oppFilters.readiness === "all" ? "selected" : ""}>Toda prontidão</option>
              <option value="ready" ${oppFilters.readiness === "ready" ? "selected" : ""}>Pronto</option>
              <option value="partial_economic_unknown" ${oppFilters.readiness === "partial_economic_unknown" ? "selected" : ""}>Econômico pendente</option>
              <option value="insufficient_evidence" ${oppFilters.readiness === "insufficient_evidence" ? "selected" : ""}>Evidência insuficiente</option>
              <option value="blocked_registration" ${oppFilters.readiness === "blocked_registration" ? "selected" : ""}>Bloqueado (cadastro)</option>
            </select>
            <input id="spector-opp-f-problem" class="field" placeholder="Filtrar problema..." value="${escHtml(oppFilters.problem)}">
            <select id="spector-opp-sort" class="field">
              <option value="opportunity_score" ${oppFilters.sortBy === "opportunity_score" ? "selected" : ""}>Ordenar: Score</option>
              <option value="confidence" ${oppFilters.sortBy === "confidence" ? "selected" : ""}>Ordenar: Confiança</option>
              <option value="priority" ${oppFilters.sortBy === "priority" ? "selected" : ""}>Ordenar: Prioridade</option>
              <option value="pricing" ${oppFilters.sortBy === "pricing" ? "selected" : ""}>Ordenar: Potencial 12m</option>
            </select>
          </div>

          ${
            rows.length
              ? `<div class="spector-table-wrap">
                   <table class="spector-pain-table">
                     <thead>
                       <tr>
                         <th>Empresa</th>
                         <th>Problema principal</th>
                         <th>Serviço recomendado</th>
                         <th>Score</th>
                         <th>Confiança</th>
                         <th>Prontidão</th>
                         <th>Econômico</th>
                         <th>Potencial 12m</th>
                         <th></th>
                       </tr>
                     </thead>
                     <tbody>
                       ${rows.map((d) => {
                         const opp = primaryQualifiedOpp(d);
                         const pain = primaryPainCluster(d);
                         const econ = d.economic_profile || d.intelligence?.economic || {};
                         const pInfo = PRIORITY_LABELS[opp?.priority || "insufficient_evidence"] || PRIORITY_LABELS.insufficient_evidence;
                         const rInfo = READINESS_LABELS[d.commercial_readiness || "insufficient_evidence"] || READINESS_LABELS.insufficient_evidence;
                         const pot12 = d.pricing?.primary_estimate?.contract_12m_potential_brl;
                         return `
                           <tr>
                             <td><strong>${escHtml(d.company_name || d.legal_name)}</strong><br><span class="spector-badge ${pInfo.cls}">${escHtml(pInfo.label)}</span></td>
                             <td>${escHtml(pain?.title || "—")}</td>
                             <td>${escHtml(opp?.service_name || "Sem recomendação")}</td>
                             <td class="mono"><strong>${escHtml(String(d.opportunity_score ?? 0))}</strong>/100</td>
                             <td class="mono">${opp ? escHtml(String(opp.confidence_score)) : "—"}</td>
                             <td><span class="spector-epistemic-badge ${rInfo.cls}">${escHtml(rInfo.label)}</span></td>
                             <td>${renderEpistemicBadge(econ.annual_revenue_status || "unknown", econ.annual_revenue_label || "Não confirmado")}</td>
                             <td class="mono">${pot12 != null ? escHtml(formatBrl(pot12)) : "pending_configuration"}</td>
                             <td><button type="button" class="btn btn-sm btn-primary" data-spector-open-dossier="${escHtml(d.entity_id || d.company_id)}">Dossiê</button></td>
                           </tr>
                         `;
                       }).join("")}
                     </tbody>
                   </table>
                 </div>`
              : `<div class="oros-auto-alert">Nenhuma oportunidade encontrada para os filtros atuais.</div>`
          }
        </section>
      `;
    }

    function renderDossierTab() {
      const selected = findDossier(selectedDossierId);
      const selectedPending = selected
        ? pendingDrafts.filter((d) => String(d.company_id) === String(selected.company_id || selected.entity_id))
        : [];
      return `
        <section class="oros-auto-section" aria-label="Dossiê Comercial">
          ${renderSectionHeader({
            kicker: "VISÃO INTEGRADA DA EMPRESA",
            title: "Dossiê Comercial",
            actionsHtml: biDossiers.length
              ? `<select id="spector-dossier-picker" class="field" style="width:auto;min-width:220px;">
                   ${biDossiers.map((d) => {
                     const id = d.entity_id || d.company_id;
                     return `<option value="${escHtml(id)}" ${selected && (selected.entity_id || selected.company_id) === id ? "selected" : ""}>${escHtml(d.company_name || d.legal_name)} (${escHtml(String(d.opportunity_score ?? 0))})</option>`;
                   }).join("")}
                 </select>`
              : "",
          })}
          ${selectedPending.length ? `<div class="oros-auto-alert is-warning">Existe <strong>${selectedPending.length}</strong> rascunho(s) de 1ª abordagem WhatsApp aguardando sua aprovação. <button type="button" class="btn btn-sm" data-spector-goto-tab="events">Revisar em Eventos</button></div>` : ""}
          ${renderCommercialDossierHtml(selected, { showActions: true, deepScanning })}
        </section>

        ${
          selected
            ? `<section class="oros-auto-section" aria-label="Abordagem via WhatsApp">
                 ${renderSectionHeader({ kicker: "EXECUÇÃO SOB APROVAÇÃO HUMANA", title: "Abordagem WhatsApp" })}
                 <form id="spector-send-form" class="oros-auto-composer">
                   <div class="oros-auto-grid-2" style="gap:10px;">
                     <input id="spector-send-company" class="field" placeholder="Empresa" value="${escHtml(composer.company_name || selected.company_name || "")}">
                     <input id="spector-send-recipient" class="field" placeholder="+5564999999999" value="${escHtml(composer.recipient || selected.phone || "")}" required>
                   </div>
                   <textarea id="spector-send-content" class="oros-auto-textarea" placeholder="Revise a mensagem antes de aprovar o envio..." required>${escHtml(composer.content)}</textarea>
                   <div style="display:flex;justify-content:flex-end;">
                     <button type="submit" class="btn btn-sm btn-primary">Aprovar e Enviar</button>
                   </div>
                 </form>
                 ${lastSendResult ? `<div class="oros-auto-alert is-success">Enviado (<code>${escHtml(lastSendResult.approval_id || "")}</code>).</div>` : ""}
               </section>`
            : ""
        }
      `;
    }

    function renderConfigTab() {
      const gpCfg = gpState?.config || {};
      const quota = gpState?.quota || {};
      const skus = Array.isArray(quota.skus) ? quota.skus : [];
      const bu = spectorCfg?.browser_use || {};
      const pricingCfg = spectorCfg?.pricing || {};
      const catalog = Array.isArray(spectorCfg?.service_catalog) ? spectorCfg.service_catalog : [];
      const outOfScope = Array.isArray(spectorCfg?.out_of_scope_items) ? spectorCfg.out_of_scope_items : [];
      const rfbCap = spectorCfg?.rfb_capitals || {};
      const bq = bqState || spectorCfg?.bigquery || {};
      const bqCfg = bq.config || {};
      const bqAuth = bq.auth || {};
      const bqQuota = bq.quota || {};
      const bqIdx = bq.index || {};
      const bqRegions = Array.isArray(bqIdx.regions) ? bqIdx.regions : [];
      const bqProg = bq.import_progress || {};
      const bqAuthOk = bqAuth.status === "adc_available" || bqAuth.status === "service_account_file";
      const bqReady = Boolean(bqCfg.enabled && bqCfg.project_id && bqAuthOk);

      return `
        ${configMsg ? `<div class="oros-auto-alert is-success">${escHtml(configMsg)}</div>` : ""}

        <div class="spector-dossier-grid">
          <section class="oros-auto-section">
            ${renderSectionHeader({
              kicker: "GOOGLE PLACES ZERO-COST",
              title: "Integração e Credencial",
              actionsHtml: `<span class="spector-epistemic-badge ${gpState?.credential_configured ? "is-verified" : "is-unknown"}">${gpState?.credential_configured ? "Credencial presente" : "Credencial ausente"}</span>`,
            })}
            <form id="spector-gp-config-form" style="display:flex;flex-direction:column;gap:10px;">
              <label class="oros-auto-source-chip ${gpCfg.enabled ? "is-checked" : ""}">
                <input id="spector-gp-enabled" type="checkbox" ${gpCfg.enabled ? "checked" : ""}>
                <span>Ativar Google Places API (New)</span>
              </label>
              <label class="oros-auto-source-chip ${gpCfg.licensing_authorized ? "is-checked" : ""}">
                <input id="spector-gp-licensed" type="checkbox" ${gpCfg.licensing_authorized ? "checked" : ""}>
                <span>Autorização explícita do operador (não constitui comprovação jurídica)</span>
              </label>
              <label class="oros-auto-source-chip ${gpCfg.exclusive_billing_declared ? "is-checked" : ""}">
                <input id="spector-gp-exclusive" type="checkbox" ${gpCfg.exclusive_billing_declared ? "checked" : ""}>
                <span>Conta Google Maps de uso exclusivo do SPECTOR (declaração do operador; não verificada independentemente)</span>
              </label>
              <div>
                <label class="oros-auto-kpi-label" for="spector-gp-mode">Modo de distribuição de cotas</label>
                <select id="spector-gp-mode" class="field">
                  <option value="adaptive" ${gpCfg.distribution_mode !== "intensive" ? "selected" : ""}>Adaptativo (diário conservador)</option>
                  <option value="intensive" ${gpCfg.distribution_mode === "intensive" ? "selected" : ""}>Intensivo (mensal)</option>
                </select>
              </div>
              <div class="mono" style="font-size:11px;color:var(--text-soft);">
                Modo financeiro: <strong>zero_cost</strong> · Excedente pago: <strong>bloqueado</strong> · Margem: <strong>${escHtml(String(gpCfg.safety_margin_percent ?? 5))}%</strong> · Chave: <strong>nunca exibida</strong><br>
                Conta: <strong>${escHtml(gpCfg.billing_account_ref || "default-zero-cost")}</strong> (${gpCfg.billing_account_is_placeholder !== false ? "escopo local placeholder — não verificado" : "não verificada independentemente"} · status: <strong>${escHtml(gpCfg.billing_account_status || "unverified_placeholder")}</strong>)
              </div>
              <div style="display:flex;justify-content:flex-end;">
                <button type="submit" class="btn btn-sm btn-primary" ${savingGp ? "disabled" : ""}>${savingGp ? "Salvando..." : "Salvar Google Places"}</button>
              </div>
            </form>
            <div class="mono" style="font-size:11px;color:var(--text-soft);margin-top:8px;">
              Browser Use <strong>v${escHtml(bu.version || "0.13.11")}</strong> · Chromium local: <strong>${escHtml(bu.chromium_path || "não encontrado")}</strong> · 0 LLM
            </div>
          </section>

          <section class="oros-auto-section">
            ${renderSectionHeader({
              kicker: "PRECIFICAÇÃO DETERMINÍSTICA (DECIMAL)",
              title: "Custos, Margem e Tributos",
              actionsHtml: `<span class="spector-epistemic-badge ${pricingCfg.configured ? "is-verified" : "is-estimated"}">${pricingCfg.configured ? "Configurado" : "pending_configuration"}</span>`,
            })}
            <form id="spector-pricing-form" style="display:flex;flex-direction:column;gap:10px;">
              <div class="oros-auto-grid-3" style="gap:8px;">
                <div>
                  <label class="oros-auto-kpi-label" for="spector-cfg-hourly-cost">Custo-hora (R$)</label>
                  <input id="spector-cfg-hourly-cost" type="number" step="0.01" min="0.01" class="field mono" value="${escHtml(String(configForm.hourly_cost_brl))}" placeholder="Ex: 120.00">
                </div>
                <div>
                  <label class="oros-auto-kpi-label" for="spector-cfg-margin-rate">Margem (0–0.99)</label>
                  <input id="spector-cfg-margin-rate" type="number" step="0.01" min="0" max="0.99" class="field mono" value="${escHtml(String(configForm.target_margin_rate))}" placeholder="Ex: 0.30">
                </div>
                <div>
                  <label class="oros-auto-kpi-label" for="spector-cfg-tax-rate">Tributos (0–0.99)</label>
                  <input id="spector-cfg-tax-rate" type="number" step="0.01" min="0" max="0.99" class="field mono" value="${escHtml(String(configForm.proportional_tax_rate))}" placeholder="Ex: 0.10">
                </div>
              </div>
              <div class="oros-auto-grid-2" style="gap:8px;">
                <div>
                  <label class="oros-auto-kpi-label" for="spector-cfg-city">Cidade padrão</label>
                  <input id="spector-cfg-city" class="field" value="${escHtml(configForm.default_city)}">
                </div>
                <div>
                  <label class="oros-auto-kpi-label" for="spector-cfg-state">UF padrão</label>
                  <input id="spector-cfg-state" class="field" maxlength="2" value="${escHtml(configForm.default_state)}">
                </div>
                <div>
                  <label class="oros-auto-kpi-label" for="spector-cfg-max">Limite padrão</label>
                  <input id="spector-cfg-max" type="number" min="1" max="50" class="field" value="${escHtml(String(configForm.default_max_candidates))}">
                </div>
                <div>
                  <label class="oros-auto-kpi-label" for="spector-cfg-expenses">Despesas fixas (R$)</label>
                  <input id="spector-cfg-expenses" type="number" step="0.01" min="0" class="field mono" value="${escHtml(String(configForm.expenses_brl))}">
                </div>
              </div>
              <div style="display:flex;justify-content:flex-end;">
                <button type="submit" class="btn btn-sm btn-primary" ${savingCfg ? "disabled" : ""}>${savingCfg ? "Salvando..." : "Salvar Configuração"}</button>
              </div>
            </form>
          </section>
        </div>

        <section class="oros-auto-section" aria-label="BigQuery Base dos Dados">
          ${renderSectionHeader({
            kicker: "BIGQUERY + BASE DOS DADOS (ZERO-COST) · RECEITA FEDERAL (27 CAPITAIS)",
            title: "Abastecimento Regional do Índice CNPJ",
            actionsHtml: `
              <span class="spector-epistemic-badge ${bqReady ? "is-verified" : "is-unknown"}">${bqReady ? "Pronto" : bqAuthOk ? "Desativado / Pendente" : "Sem autenticação"}</span>
              <span class="spector-badge">Sandbox: ${escHtml(bq.billing_state || "unknown")}</span>
            `,
          })}
          <div class="spector-quota-grid" style="margin-bottom:10px;">
            <div class="panel-quiet" style="padding:8px 10px;">
              <div class="oros-auto-kpi-label">Projeto / Autenticação</div>
              <div class="mono" style="font-size:11px;margin-top:4px;">
                <strong>${escHtml(bqCfg.project_id || "não configurado")}</strong><br>
                Auth: ${escHtml(bqAuth.status || "missing")} (${escHtml(bqAuth.auth_method || "adc")})
              </div>
            </div>
            <div class="panel-quiet" style="padding:8px 10px;">
              <div class="oros-auto-kpi-label">Bytes Zero-Cost (${escHtml(bqQuota.billing_period || "UTC")})</div>
              <div class="mono" style="font-size:11px;margin-top:4px;">
                Disp.: <strong>${escHtml(formatBytes(bqQuota.available_bytes))}</strong> · Res.: ${escHtml(formatBytes(bqQuota.reserved_bytes))}<br>
                Cons.: ${escHtml(formatBytes(bqQuota.consumed_bytes))} · Inc.: ${escHtml(formatBytes(bqQuota.uncertain_bytes))}
              </div>
            </div>
            <div class="panel-quiet" style="padding:8px 10px;">
              <div class="oros-auto-kpi-label">Índice Regional Local</div>
              <div class="mono" style="font-size:11px;margin-top:4px;">
                <strong>${escHtml(String(bqIdx.records_count ?? 0))}</strong> reg. · <strong>${escHtml(String(bqRegions.length))}</strong> munic.<br>
                Comp.: ${escHtml(bqIdx.competencia || "—")} · ${escHtml(bqIdx.imported_at ? formatRelativeBr(bqIdx.imported_at) : "sem importação")}
              </div>
            </div>
          </div>

          <div class="panel-quiet" style="padding:10px;margin-bottom:10px;display:flex;flex-direction:column;gap:8px;">
            <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;">
              <div>
                <strong style="font-size:12px;">Receita Federal — Dados Abertos (27 Capitais)</strong>
                <div style="font-size:11px;color:var(--text-soft);">
                  Baixa os arquivos oficiais da RFB filtrando apenas as 27 capitais (preserva municípios do interior importados via BigQuery). No dossiê, a BrasilAPI complementa os campos faltantes de cada CNPJ.
                </div>
              </div>
            </div>
            <div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap;">
              <label class="oros-auto-source-chip is-checked">
                <input id="spector-rfb-active-only" type="checkbox" checked>
                <span>Apenas empresas ATIVAS</span>
              </label>
              <button type="button" id="spector-rfb-capitals-btn" class="btn btn-sm btn-primary" ${rfbCap.running ? "disabled" : ""}>
                ${rfbCap.running ? "Baixando capitais..." : "Baixar / Atualizar Capitais (RFB)"}
              </button>
              <span class="mono" style="font-size:11px;color:var(--text-soft);">
                RFB: <strong>${escHtml(rfbCap.stage || "idle")}</strong>
                ${rfbCap.file ? ` · ${escHtml(rfbCap.file)} (${escHtml(String(rfbCap.current || 0))}/${escHtml(String(rfbCap.total || 0))})` : ""}
                ${rfbCap.records_imported ? ` · ${escHtml(String(rfbCap.records_imported))} reg.` : ""}
                ${rfbCap.error ? ` · ${escHtml(rfbCap.error)}` : ""}
              </span>
            </div>
          </div>

          <form id="spector-bq-config-form" style="display:flex;flex-direction:column;gap:8px;margin-bottom:10px;">
            <div class="oros-auto-grid-3" style="gap:8px;">
              <div>
                <label class="oros-auto-kpi-label" for="spector-bq-project">Projeto GCP (BigQuery)</label>
                <input id="spector-bq-project" class="field mono" placeholder="Ex: oros-data-prod" value="${escHtml(bqForm.project_id || bqCfg.project_id || "")}">
              </div>
              <div>
                <label class="oros-auto-kpi-label" for="spector-bq-max-gib">Limite por query (GiB)</label>
                <input id="spector-bq-max-gib" type="number" min="1" max="500" class="field mono" value="${escHtml(String(bqForm.max_bytes_per_query_gib))}">
              </div>
              <div style="display:flex;align-items:flex-end;gap:8px;flex-wrap:wrap;">
                <label class="oros-auto-source-chip ${bqForm.enabled ? "is-checked" : ""}">
                  <input id="spector-bq-enabled" type="checkbox" ${bqForm.enabled ? "checked" : ""}>
                  <span>Ativo</span>
                </label>
                <label class="oros-auto-source-chip ${bqForm.sandbox_only ? "is-checked" : ""}">
                  <input id="spector-bq-sandbox" type="checkbox" ${bqForm.sandbox_only ? "checked" : ""}>
                  <span>Somente Sandbox</span>
                </label>
                <label class="oros-auto-source-chip ${bqForm.auto_prepare_region ? "is-checked" : ""}">
                  <input id="spector-bq-autoprep" type="checkbox" ${bqForm.auto_prepare_region ? "checked" : ""}>
                  <span>Auto-preparar</span>
                </label>
              </div>
            </div>
            <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;">
              <span class="mono" style="font-size:11px;color:var(--text-soft);">Política: <strong>zero_cost</strong> · dryRun obrigatório · maximumBytesBilled · 0 tokens LLM</span>
              <button type="submit" class="btn btn-sm" ${savingBq ? "disabled" : ""}>${savingBq ? "Salvando..." : "Salvar BigQuery"}</button>
            </div>
          </form>

          <div class="oros-auto-grid-3" style="gap:8px;align-items:end;">
            <div>
              <label class="oros-auto-kpi-label" for="spector-bq-uf">UF</label>
              <input id="spector-bq-uf" class="field mono" maxlength="2" value="${escHtml(bqForm.uf)}">
            </div>
            <div>
              <label class="oros-auto-kpi-label" for="spector-bq-ibge">Código IBGE (7 dígitos)</label>
              <input id="spector-bq-ibge" class="field mono" maxlength="7" placeholder="5205109" value="${escHtml(bqForm.municipality_ibge)}">
            </div>
            <div>
              <label class="oros-auto-kpi-label" for="spector-bq-city">Município</label>
              <input id="spector-bq-city" class="field" placeholder="Catalão" value="${escHtml(bqForm.municipality_name)}">
            </div>
          </div>
          <div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:8px;align-items:center;">
            <button type="button" id="spector-bq-estimate-btn" class="btn btn-sm" ${estimatingBq ? "disabled" : ""}>${estimatingBq ? "Estimando..." : "Estimar processamento (Dry Run)"}</button>
            <button type="button" id="spector-bq-import-btn" class="btn btn-sm btn-primary" ${importingBq ? "disabled" : ""}>${importingBq ? "Importando..." : "Importar / Atualizar município"}</button>
            <span class="mono" style="font-size:11px;color:var(--text-soft);">
              Status: <strong>${escHtml(bqProg.stage || "idle")}</strong>${bqProg.error ? ` · ${escHtml(bqProg.error)}` : ""}
            </span>
          </div>
          ${
            bqEstimate
              ? `<div class="oros-auto-alert ${bqEstimate.ok ? "is-success" : "is-warning"}" style="margin-top:8px;">
                   <strong>Dry Run:</strong> ${escHtml(formatBytes(bqEstimate.estimated_bytes))} ·
                   Competência: <code>${escHtml(bqEstimate.competencia || "—")}</code> ·
                   Billing: <code>${escHtml(bqEstimate.billing_state || "unknown")}</code>
                   ${bqEstimate.blocked_reason ? ` · Bloqueado: <code>${escHtml(bqEstimate.blocked_reason)}</code>` : " · Dentro da cota Zero-Cost"}
                 </div>`
              : ""
          }
          ${
            bqRegions.length
              ? `<div class="spector-quota-grid" style="margin-top:8px;">
                   ${bqRegions.map((rg) => `
                     <div class="panel-quiet" style="padding:6px 8px;">
                       <strong style="font-size:11px;">${escHtml(rg.municipality_name || rg.municipality_ibge)} (${escHtml(rg.uf)})</strong>
                       <div class="mono" style="font-size:10px;color:var(--text-soft);">
                         ${escHtml(String(rg.records_count))} reg. · ${escHtml(rg.competencia)} · ${escHtml(rg.primary_origin)}
                       </div>
                     </div>
                   `).join("")}
                 </div>`
              : ""
          }
        </section>

        <section class="oros-auto-section">
          ${renderSectionHeader({ kicker: "COTAS POR SKU", title: `Consumo e Limites (${skus.length} SKUs)` })}
          <div class="spector-quota-grid">
            ${skus.map((s) => `
              <div class="panel-quiet" style="padding:8px 10px;">
                <div style="display:flex;justify-content:space-between;gap:6px;align-items:center;">
                  <strong style="font-size:12px;">${escHtml(s.display_name)}</strong>
                  <span class="spector-badge">${escHtml(s.alert?.level || "normal")}</span>
                </div>
                <div class="mono" style="font-size:11px;color:var(--text-soft);margin-top:4px;">
                  ${escHtml(String(s.committed ?? 0))} / ${s.internal_limit == null ? "∞" : escHtml(String(s.internal_limit))} (${escHtml(s.category)})
                </div>
              </div>
            `).join("")}
          </div>
        </section>

        <section class="oros-auto-section">
          ${renderSectionHeader({
            kicker: "PORTFÓLIO DECLARATIVO & LIMITES",
            title: `Catálogo de Serviços (${catalog.length})`,
            actionsHtml: `<button type="button" id="spector-edit-oos-btn" class="btn btn-sm">Editar fora de escopo (${outOfScope.length})</button>`,
          })}
          <div class="spector-quota-grid">
            ${catalog.map((sv) => `
              <div class="panel-quiet" style="padding:10px;display:flex;justify-content:space-between;align-items:flex-start;gap:8px;">
                <div style="min-width:0;">
                  <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap;">
                    <strong style="font-size:12px;">${escHtml(sv.name)}</strong>
                    <span class="spector-epistemic-badge ${sv.enabled !== false ? "is-verified" : "is-unknown"}">${sv.enabled !== false ? "Ativo" : "Inativo"}</span>
                  </div>
                  <div class="mono" style="font-size:10px;color:var(--text-muted);margin-top:3px;">
                    ${escHtml(sv.implementation_hours_range?.[0] ?? 0)}–${escHtml(sv.implementation_hours_range?.[1] ?? 0)}h impl. · ${escHtml((sv.pain_keys || []).join(", "))}
                  </div>
                </div>
                <button type="button" class="btn btn-sm" data-edit-service="${escHtml(sv.service_id)}">Editar</button>
              </div>
            `).join("")}
          </div>
        </section>
      `;
    }

    function renderEventsTab() {
      return `
        ${configMsg ? `<div class="oros-auto-alert is-success">${escHtml(configMsg)}</div>` : ""}

        <section class="oros-auto-section" aria-label="Fila de aprovação WhatsApp">
          ${renderSectionHeader({
            kicker: "APROVAÇÃO HUMANA OBRIGATÓRIA · 1ª ABORDAGEM WHATSAPP",
            title: `Fila de Aprovação (${pendingDrafts.length})`,
            actionsHtml: `<button type="button" id="spector-events-refresh-btn" class="btn btn-sm" ${loading ? "disabled" : ""}>Atualizar fila</button>`,
          })}
          <div class="oros-auto-alert">
            Investigações autônomas <strong>apenas preparam o rascunho</strong> com base nos dossiês qualificados. Nenhuma mensagem é enviada sem sua aprovação explícita.
          </div>
          ${renderPendingApprovalsHtml(pendingDrafts)}
        </section>

        <section class="oros-auto-section" aria-label="Criar evento autônomo">
          ${renderSectionHeader({
            kicker: "OROS-EVT · PROSPECÇÃO DETERMINÍSTICA (0 LLM)",
            title: "Novo Evento Autônomo",
          })}
          <form id="spector-event-form" style="display:flex;flex-direction:column;gap:10px;">
            <div class="oros-auto-grid-3" style="gap:8px;">
              <div>
                <label class="oros-auto-kpi-label" for="spector-ev-name">Nome do evento</label>
                <input id="spector-ev-name" class="field" placeholder="Ex: Clínicas Catalão 08h" value="${escHtml(eventForm.name)}">
              </div>
              <div>
                <label class="oros-auto-kpi-label" for="spector-ev-query">Segmento / busca (vazio = todos)</label>
                <input id="spector-ev-query" class="field" placeholder="Vazio = todos os segmentos" value="${escHtml(eventForm.query)}">
              </div>
              <div>
                <label class="oros-auto-kpi-label" for="spector-ev-objective">Objetivo comercial (vazio = todos)</label>
                <input id="spector-ev-objective" class="field" placeholder="Vazio = todos os objetivos" value="${escHtml(eventForm.objective)}">
              </div>
            </div>
            <div class="oros-auto-grid-3" style="gap:8px;">
              <div>
                <label class="oros-auto-kpi-label" for="spector-ev-city">Cidade (vazio = todo o estado)</label>
                <input id="spector-ev-city" class="field" placeholder="Vazio = todas as cidades" value="${escHtml(eventForm.city)}">
              </div>
              <div>
                <label class="oros-auto-kpi-label" for="spector-ev-state">UF (vazio = nacional)</label>
                <input id="spector-ev-state" class="field mono" maxlength="2" placeholder="GO" value="${escHtml(eventForm.state)}">
              </div>
              <div>
                <label class="oros-auto-kpi-label" for="spector-ev-time">Horário diário HH:MM (opcional)</label>
                <input id="spector-ev-time" class="field mono" placeholder="08:30" value="${escHtml(eventForm.schedule_time)}">
              </div>
            </div>
            <div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap;justify-content:space-between;">
              <div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap;">
                <label class="mono" style="font-size:11px;">Limite:
                  <input id="spector-ev-max" type="number" min="1" max="20" class="field mono" style="width:68px;display:inline-block;" value="${escHtml(String(eventForm.max_candidates))}">
                </label>
                <label class="mono" style="font-size:11px;">Score mín.:
                  <input id="spector-ev-minscore" type="number" min="0" max="100" class="field mono" style="width:74px;display:inline-block;" value="${escHtml(String(eventForm.min_opportunity_score))}">
                </label>
                <label class="oros-auto-source-chip ${eventForm.prepare_whatsapp_drafts ? "is-checked" : ""}">
                  <input id="spector-ev-drafts" type="checkbox" ${eventForm.prepare_whatsapp_drafts ? "checked" : ""}>
                  <span>Preparar 1ª abordagem WhatsApp (aprovação humana)</span>
                </label>
              </div>
              <button type="submit" class="btn btn-sm btn-primary" ${savingEvent ? "disabled" : ""}>${savingEvent ? "Salvando..." : "Salvar Evento"}</button>
            </div>
          </form>
        </section>

        <section class="oros-auto-section" aria-label="Eventos configurados">
          ${renderSectionHeader({
            kicker: "EXECUÇÕES E AGENDAMENTOS",
            title: `Eventos Configurados (${spectorEvents.length})`,
          })}
          ${
            spectorEvents.length
              ? `<div class="spector-table-wrap">
                   <table class="spector-pain-table">
                     <thead>
                       <tr>
                         <th>Evento</th>
                         <th>Busca / Local</th>
                         <th>Gatilho</th>
                         <th>Última execução</th>
                         <th>Ações</th>
                       </tr>
                     </thead>
                     <tbody>
                       ${spectorEvents.map((ev) => {
                         const cfg = ev.config || {};
                         const sched = (ev.triggers || []).find((t) => t.type === "schedule");
                         const schedTime = sched?.parameters?.schedule?.time || "";
                         const last = ev.last_execution;
                         const res = last?.result || {};
                         return `
                           <tr>
                             <td><strong>${escHtml(ev.name)}</strong><br>${renderStatusPill({ label: ev.enabled ? "ATIVO" : "PAUSADO", tone: ev.enabled ? "active" : "muted" })}</td>
                             <td class="mono" style="font-size:11px;">${escHtml(cfg.query || "Todos os segmentos")}${cfg.objective ? ` · ${escHtml(cfg.objective)}` : ""}<br>${escHtml(cfg.city ? [cfg.city, cfg.state].filter(Boolean).join("/") : cfg.state ? `Estado ${cfg.state}` : "Nacional")} · máx. ${escHtml(String(cfg.max_candidates ?? 5))} · mín. ${escHtml(String(cfg.min_opportunity_score ?? 50))}</td>
                             <td class="mono" style="font-size:11px;">${schedTime ? `Diário às ${escHtml(schedTime)}` : "Manual / sob demanda"}</td>
                             <td class="mono" style="font-size:11px;">${last ? `${escHtml(last.status)} · ${escHtml(String(res.dossiers_count ?? 0))} dossiê(s) · ${escHtml(String(res.queued_drafts_count ?? 0))} rasc.` : "Ainda não executado"}</td>
                             <td style="white-space:nowrap;">
                               <button type="button" class="btn btn-sm btn-primary" data-event-run="${escHtml(ev.id)}" ${!ev.enabled || runningEventId === ev.id ? "disabled" : ""}>${runningEventId === ev.id ? "Disparando..." : "Executar agora"}</button>
                               <button type="button" class="btn btn-sm" data-event-toggle="${escHtml(ev.id)}">${ev.enabled ? "Pausar" : "Ativar"}</button>
                               <button type="button" class="btn btn-sm btn-ghost" data-event-delete="${escHtml(ev.id)}">Excluir</button>
                             </td>
                           </tr>
                         `;
                       }).join("")}
                     </tbody>
                   </table>
                 </div>`
              : `<div class="oros-auto-alert">Nenhum evento autônomo configurado ainda. Crie um acima ou peça na aba <strong>Via O.R.O.S.</strong>.</div>`
          }
        </section>
      `;
    }

    function draw() {
      let bodyHtml = "";
      if (currentWorkspaceTab === "opportunities") bodyHtml = renderOpportunitiesTab();
      else if (currentWorkspaceTab === "dossier") bodyHtml = renderDossierTab();
      else if (currentWorkspaceTab === "events") bodyHtml = renderEventsTab();
      else if (currentWorkspaceTab === "config") bodyHtml = renderConfigTab();
      else bodyHtml = renderDiscoveryTab();

      container.innerHTML = `
        <div class="oros-auto-workspace" data-spector-theme="${escHtml(currentTokens.theme || "synaptic")}">
          ${lastError ? `<div class="oros-auto-alert is-danger" role="alert">${escHtml(lastError)}</div>` : ""}
          ${bodyHtml}
        </div>
      `;

      // Shared tab jumps & dossier openers
      container.querySelectorAll("[data-spector-goto-tab]").forEach((btn) => {
        btn.addEventListener("click", () => {
          currentWorkspaceTab = btn.getAttribute("data-spector-goto-tab") || "discovery";
          draw();
        });
      });

      container.querySelectorAll("[data-spector-open-dossier]").forEach((btn) => {
        btn.addEventListener("click", () => {
          selectedDossierId = btn.getAttribute("data-spector-open-dossier") || "";
          currentWorkspaceTab = "dossier";
          draw();
        });
      });

      container.querySelector("#spector-refresh-btn")?.addEventListener("click", async () => {
        await refreshAll();
        draw();
      });

      container.querySelector("#spector-discovery-form")?.addEventListener("submit", async (e) => {
        e.preventDefault();
        captureDiscoveryInputs();
        runningSearch = true;
        lastError = "";
        sseLog = [];
        lastEventSeq = 0;
        biDossiers = [];
        selectedDossierId = "";
        draw();
        try {
          const started = await jsonReq("/api/spector/bi/search", {
            method: "POST",
            body: JSON.stringify({
              query: searchForm.query.trim(),
              objective: searchForm.objective.trim(),
              city: searchForm.city.trim(),
              state: searchForm.state.trim(),
              max_candidates: Number(searchForm.max_candidates) || 10,
              auto_enrich: Boolean(searchForm.auto_enrich),
              auto_quick_scan: true,
              run_async: true,
            }),
          });
          activeBiSessionId = started.session?.session_id || "";
          activeSessionSnapshot = started.session || null;
          if (activeBiSessionId) {
            connectBiStream(activeBiSessionId, 0);
          } else {
            runningSearch = false;
          }
        } catch (err) {
          lastError = err.message;
          runningSearch = false;
          sseStatus = "error";
        } finally {
          ctx?.onStatusUpdated?.();
          draw();
        }
      });

      container.querySelector("#spector-cancel-search-btn")?.addEventListener("click", async () => {
        if (!activeBiSessionId) return;
        closeStream();
        try {
          await jsonReq(`/api/spector/bi/search/${encodeURIComponent(activeBiSessionId)}/cancel`, { method: "POST", body: "{}" });
          runningSearch = false;
          sseStatus = "idle";
          await refreshBiSnapshot();
        } catch (err) {
          lastError = err.message;
        }
        draw();
      });

      container.querySelector("#spector-reconnect-btn")?.addEventListener("click", () => {
        if (activeBiSessionId) connectBiStream(activeBiSessionId, lastEventSeq);
        draw();
      });

      // Opportunity filters
      const bindOppFilter = (sel, key, isNum = false) => {
        container.querySelector(sel)?.addEventListener("change", (e) => {
          oppFilters[key] = isNum ? Number(e.target.value || 0) : e.target.value;
          draw();
        });
      };
      bindOppFilter("#spector-opp-f-priority", "priority");
      bindOppFilter("#spector-opp-f-segment", "segment");
      bindOppFilter("#spector-opp-f-service", "service");
      bindOppFilter("#spector-opp-f-readiness", "readiness");
      bindOppFilter("#spector-opp-sort", "sortBy");
      container.querySelector("#spector-opp-f-problem")?.addEventListener("input", (e) => {
        oppFilters.problem = e.target.value;
        draw();
      });
      container.querySelector("#spector-opp-f-session")?.addEventListener("change", async (e) => {
        selectedSessionFilter = e.target.value || "all";
        await refreshAll();
        draw();
      });

      // Events & Human-Approved WhatsApp Queue
      container.querySelector("#spector-events-refresh-btn")?.addEventListener("click", async () => {
        await refreshAll();
        ctx?.onStatusUpdated?.();
        draw();
      });
      container.querySelector("#spector-event-form")?.addEventListener("submit", async (e) => {
        e.preventDefault();
        eventForm.name = (container.querySelector("#spector-ev-name")?.value || "").trim();
        eventForm.query = (container.querySelector("#spector-ev-query")?.value || "").trim();
        eventForm.objective = (container.querySelector("#spector-ev-objective")?.value || "").trim();
        eventForm.city = (container.querySelector("#spector-ev-city")?.value || "").trim();
        eventForm.state = (container.querySelector("#spector-ev-state")?.value || "").trim().toUpperCase();
        eventForm.schedule_time = (container.querySelector("#spector-ev-time")?.value || "").trim();
        eventForm.max_candidates = Math.max(1, Math.min(20, Number(container.querySelector("#spector-ev-max")?.value) || 5));
        eventForm.min_opportunity_score = Math.max(0, Math.min(100, Number(container.querySelector("#spector-ev-minscore")?.value) || 50));
        eventForm.prepare_whatsapp_drafts = Boolean(container.querySelector("#spector-ev-drafts")?.checked);
        savingEvent = true;
        configMsg = "";
        lastError = "";
        draw();
        try {
          const res = await jsonReq("/api/spector/events", {
            method: "POST",
            body: JSON.stringify(eventForm),
          });
          configMsg = `Evento "${res.event?.name || eventForm.name}" salvo.`;
          notifySpector("Evento salvo", configMsg, "success");
          eventForm.name = "";
          eventForm.query = "";
          eventForm.schedule_time = "";
          await refreshAll();
        } catch (err) {
          lastError = err.message;
          notifySpector("Erro ao salvar evento", err.message, "error");
        } finally {
          savingEvent = false;
          draw();
        }
      });
      container.querySelectorAll("[data-event-run]").forEach((btn) => {
        btn.addEventListener("click", async () => {
          const evId = btn.getAttribute("data-event-run");
          if (!evId) return;
          runningEventId = evId;
          lastError = "";
          configMsg = "";
          draw();
          try {
            const res = await jsonReq(`/api/spector/events/${encodeURIComponent(evId)}/run`, { method: "POST", body: "{}" });
            configMsg = `Evento disparado (${res.execution_id || "ok"}). Os rascunhos aparecerão na fila acima para sua aprovação.`;
            notifySpector("Evento disparado", configMsg, "success");
            await refreshAll();
          } catch (err) {
            lastError = err.message;
            notifySpector("Erro ao disparar evento", err.message, "error");
          } finally {
            runningEventId = "";
            draw();
          }
        });
      });
      container.querySelectorAll("[data-event-toggle]").forEach((btn) => {
        btn.addEventListener("click", async () => {
          const evId = btn.getAttribute("data-event-toggle");
          if (!evId) return;
          try {
            await jsonReq(`/api/spector/events/${encodeURIComponent(evId)}/toggle`, { method: "POST", body: "{}" });
            await refreshAll();
          } catch (err) {
            lastError = err.message;
          }
          draw();
        });
      });
      container.querySelectorAll("[data-event-delete]").forEach((btn) => {
        btn.addEventListener("click", async () => {
          const evId = btn.getAttribute("data-event-delete");
          if (!evId) return;
          try {
            await jsonReq(`/api/spector/events/${encodeURIComponent(evId)}/delete`, { method: "DELETE" });
            configMsg = "Evento removido.";
            notifySpector("Evento removido", configMsg, "success");
            await refreshAll();
          } catch (err) {
            lastError = err.message;
            notifySpector("Erro ao remover evento", err.message, "error");
          }
          draw();
        });
      });
      container.querySelectorAll("[data-approve-draft]").forEach((btn) => {
        btn.addEventListener("click", async () => {
          const draftId = btn.getAttribute("data-approve-draft");
          if (!draftId || approvingDraftId) return;
          const recEl = container.querySelector(`[data-draft-recipient="${CSS.escape(draftId)}"]`);
          const msgEl = container.querySelector(`[data-draft-message="${CSS.escape(draftId)}"]`);
          approvingDraftId = draftId;
          lastError = "";
          configMsg = "";
          try {
            const res = await jsonReq(`/api/spector/outreach/pending/${encodeURIComponent(draftId)}/approve`, {
              method: "POST",
              body: JSON.stringify({
                recipient: (recEl?.value || "").trim(),
                message: (msgEl?.value || "").trim(),
                approved_by: "Senhor",
              }),
            });
            configMsg = `1ª abordagem aprovada e enviada (approval: ${res.approval_id || "ok"}).`;
            notifySpector("Abordagem aprovada", configMsg, "success");
            await refreshAll();
          } catch (err) {
            lastError = err.message;
            notifySpector("Erro ao aprovar abordagem", err.message, "error");
          } finally {
            approvingDraftId = "";
            ctx?.onStatusUpdated?.();
            draw();
          }
        });
      });
      container.querySelectorAll("[data-reject-draft]").forEach((btn) => {
        btn.addEventListener("click", async () => {
          const draftId = btn.getAttribute("data-reject-draft");
          if (!draftId) return;
          lastError = "";
          configMsg = "";
          try {
            await jsonReq(`/api/spector/outreach/pending/${encodeURIComponent(draftId)}/reject`, {
              method: "POST",
              body: JSON.stringify({ reason: "operator_rejected" }),
            });
            configMsg = "Rascunho descartado.";
            notifySpector("Rascunho descartado", configMsg, "success");
            await refreshAll();
          } catch (err) {
            lastError = err.message;
            notifySpector("Erro ao descartar rascunho", err.message, "error");
          }
          draw();
        });
      });

      // Dossier controls
      container.querySelector("#spector-dossier-picker")?.addEventListener("change", (e) => {
        selectedDossierId = e.target.value;
        draw();
      });

      container.querySelector("[data-spector-dossier-deepscan]")?.addEventListener("click", async () => {
        const selected = findDossier(selectedDossierId);
        const siteUrl = selected?.website || selected?.digital?.website || selected?.intelligence?.digital?.website || "";
        if (!selected || !siteUrl || deepScanning) return;
        deepScanning = true;
        lastError = "";
        draw();
        try {
          const res = await jsonReq(`/api/spector/companies/${encodeURIComponent(selected.entity_id || selected.company_id || "adhoc")}/deep-scan`, {
            method: "POST",
            body: JSON.stringify({ url: siteUrl, field_attributes: selected.field_attributes || {} }),
          });
          selected.deep_scan = res.deep_scan;
          if (res.score) selected.score = res.score;
          notifySpector("Deep Scan concluído", `Auditoria técnica concluída para ${siteUrl}.`, "success");
        } catch (err) {
          lastError = err.message;
          notifySpector("Erro no Deep Scan", err.message, "error");
        } finally {
          deepScanning = false;
          draw();
        }
      });

      container.querySelector("[data-spector-dossier-whatsapp]")?.addEventListener("click", () => {
        const selected = findDossier(selectedDossierId);
        if (!selected) return;
        composer.company_name = selected.trade_name || selected.company_name || selected.legal_name || "";
        composer.recipient = selected.phone || selected.company_phone || composer.recipient || "";
        composer.content = buildFirstOutreachMessage(selected);
        notifySpector("Abordagem preparada", `Mensagem inicial preenchida para ${composer.company_name}.`, "info");
        draw();
        animateElementPop(container.querySelector("#spector-send-form"), store);
      });

      container.querySelector("#spector-send-form")?.addEventListener("submit", async (e) => {
        e.preventDefault();
        const selected = findDossier(selectedDossierId);
        composer.company_name = container.querySelector("#spector-send-company")?.value || "";
        composer.recipient = container.querySelector("#spector-send-recipient")?.value || "";
        composer.content = container.querySelector("#spector-send-content")?.value || "";
        try {
          const res = await jsonReq("/api/spector/outreach/send", {
            method: "POST",
            body: JSON.stringify({
              company_id: selected?.company_id || undefined,
              company_name: composer.company_name || undefined,
              recipient: composer.recipient.trim(),
              content: composer.content.trim(),
              channel: "whatsapp",
              approved_by: "Senhor",
            }),
          });
          lastSendResult = res;
        } catch (err) {
          lastError = err.message;
        }
        draw();
      });

      // Config forms
      container.querySelector("#spector-gp-config-form")?.addEventListener("submit", async (e) => {
        e.preventDefault();
        savingGp = true;
        configMsg = "";
        lastError = "";
        draw();
        try {
          const res = await jsonReq("/api/spector/google-places/config", {
            method: "POST",
            body: JSON.stringify({
              enabled: Boolean(container.querySelector("#spector-gp-enabled")?.checked),
              licensing_authorized: Boolean(container.querySelector("#spector-gp-licensed")?.checked),
              exclusive_billing_declared: Boolean(container.querySelector("#spector-gp-exclusive")?.checked),
              distribution_mode: container.querySelector("#spector-gp-mode")?.value || "adaptive",
            }),
          });
          gpState = res;
          configMsg = "Configuração Google Places Zero-Cost atualizada.";
          notifySpector("Google Places atualizado", configMsg, "success");
        } catch (err) {
          lastError = err.message;
          notifySpector("Erro no Google Places", err.message, "error");
        } finally {
          savingGp = false;
          ctx?.onStatusUpdated?.();
          draw();
        }
      });

      container.querySelector("#spector-rfb-capitals-btn")?.addEventListener("click", async () => {
        const activeOnly = Boolean(container.querySelector("#spector-rfb-active-only")?.checked);
        configMsg = "";
        lastError = "";
        try {
          const res = await jsonReq("/api/spector/cnpj-local/rfb/import-capitals", {
            method: "POST",
            body: JSON.stringify({ active_only: activeOnly }),
          });
          if (spectorCfg && res.rfb_capitals) {
            spectorCfg = { ...spectorCfg, rfb_capitals: res.rfb_capitals };
          }
          configMsg = "Download oficial das 27 capitais (RFB) iniciado em segundo plano.";
          notifySpector("Download RFB iniciado", configMsg, "info");
          draw();
          const pollRfb = async () => {
            try {
              const st = await jsonReq("/api/spector/cnpj-local/rfb/status");
              if (spectorCfg && st.rfb_capitals) {
                spectorCfg = { ...spectorCfg, rfb_capitals: st.rfb_capitals };
              }
              if (st.cnpj_local && bqState?.index) {
                bqState = { ...bqState, index: st.cnpj_local };
              }
              if (st.rfb_capitals?.running) {
                draw();
                setTimeout(pollRfb, 2000);
              } else {
                if (st.rfb_capitals?.stage === "completed") {
                  configMsg = `Capitais RFB importadas: ${st.rfb_capitals.records_imported ?? 0} registro(s) em ${st.rfb_capitals.capitals_count ?? 27} capitais.`;
                  notifySpector("Capitais RFB concluídas", configMsg, "success");
                } else if (st.rfb_capitals?.error) {
                  lastError = st.rfb_capitals.error;
                  notifySpector("Erro no download RFB", st.rfb_capitals.error, "error");
                }
                draw();
              }
            } catch (_) {
              /* ignore transient poll errors */
            }
          };
          setTimeout(pollRfb, 2000);
        } catch (err) {
          lastError = err.message;
          notifySpector("Erro ao iniciar download RFB", err.message, "error");
          draw();
        }
      });

      container.querySelector("#spector-bq-config-form")?.addEventListener("submit", async (e) => {
        e.preventDefault();
        bqForm.project_id = (container.querySelector("#spector-bq-project")?.value || "").trim();
        bqForm.enabled = Boolean(container.querySelector("#spector-bq-enabled")?.checked);
        bqForm.sandbox_only = Boolean(container.querySelector("#spector-bq-sandbox")?.checked);
        bqForm.auto_prepare_region = Boolean(container.querySelector("#spector-bq-autoprep")?.checked);
        bqForm.max_bytes_per_query_gib = Math.max(1, Number(container.querySelector("#spector-bq-max-gib")?.value) || 10);
        savingBq = true;
        configMsg = "";
        lastError = "";
        draw();
        try {
          bqState = await jsonReq("/api/spector/bigquery/config", {
            method: "POST",
            body: JSON.stringify({
              project_id: bqForm.project_id,
              enabled: bqForm.enabled,
              sandbox_only: bqForm.sandbox_only,
              auto_prepare_region: bqForm.auto_prepare_region,
              max_bytes_per_query: bqForm.max_bytes_per_query_gib * 1024 ** 3,
            }),
          });
          configMsg = "Configuração BigQuery Zero-Cost atualizada.";
          notifySpector("BigQuery atualizado", configMsg, "success");
        } catch (err) {
          lastError = err.message;
          notifySpector("Erro no BigQuery", err.message, "error");
        } finally {
          savingBq = false;
          draw();
        }
      });

      const captureBqRegion = () => {
        bqForm.uf = (container.querySelector("#spector-bq-uf")?.value || "").trim().toUpperCase();
        bqForm.municipality_ibge = (container.querySelector("#spector-bq-ibge")?.value || "").trim();
        bqForm.municipality_name = (container.querySelector("#spector-bq-city")?.value || "").trim();
      };

      container.querySelector("#spector-bq-estimate-btn")?.addEventListener("click", async () => {
        captureBqRegion();
        estimatingBq = true;
        lastError = "";
        draw();
        try {
          bqEstimate = await jsonReq("/api/spector/bigquery/estimate", {
            method: "POST",
            body: JSON.stringify({
              uf: bqForm.uf,
              municipality_ibge: bqForm.municipality_ibge,
            }),
          });
        } catch (err) {
          bqEstimate = err.data || { ok: false, blocked_reason: err.message };
        } finally {
          estimatingBq = false;
          draw();
        }
      });

      container.querySelector("#spector-bq-import-btn")?.addEventListener("click", async () => {
        captureBqRegion();
        importingBq = true;
        configMsg = "";
        lastError = "";
        draw();
        try {
          const res = await jsonReq("/api/spector/bigquery/import", {
            method: "POST",
            body: JSON.stringify({
              uf: bqForm.uf,
              municipality_ibge: bqForm.municipality_ibge,
              municipality_name: bqForm.municipality_name,
            }),
          });
          if (res.status_snapshot) bqState = res.status_snapshot;
          configMsg = `Importação regional concluída (${res.status}): ${res.records_imported ?? 0} registro(s).`;
          notifySpector("Importação BigQuery concluída", configMsg, "success");
        } catch (err) {
          if (err.data?.status_snapshot) bqState = err.data.status_snapshot;
          lastError = err.data?.reason || err.message;
          notifySpector("Erro na importação BigQuery", lastError, "error");
        } finally {
          importingBq = false;
          draw();
        }
      });

      container.querySelector("#spector-pricing-form")?.addEventListener("submit", async (e) => {
        e.preventDefault();
        captureConfigInputs();
        savingCfg = true;
        configMsg = "";
        lastError = "";
        draw();
        try {
          const res = await jsonReq("/api/spector/config", {
            method: "POST",
            body: JSON.stringify({
              default_city: String(configForm.default_city || "").trim(),
              default_state: String(configForm.default_state || "").trim(),
              default_max_candidates: Number(configForm.default_max_candidates) || 10,
              pricing: {
                hourly_cost_brl: configForm.hourly_cost_brl === "" ? null : Number(configForm.hourly_cost_brl),
                target_margin_rate: configForm.target_margin_rate === "" ? null : Number(configForm.target_margin_rate),
                proportional_tax_rate: configForm.proportional_tax_rate === "" ? null : Number(configForm.proportional_tax_rate),
                expenses_brl: Number(configForm.expenses_brl || 0),
                setup_infra_brl: Number(configForm.setup_infra_brl || 0),
                monthly_infra_brl: Number(configForm.monthly_infra_brl || 0),
                integration_unit_cost_brl: Number(configForm.integration_unit_cost_brl || 0),
              },
            }),
          });
          if (res.config) {
            spectorCfg = res.config;
            applyConfigDefaultsToForms(res.config, false);
          }
          configMsg = "Configurações comerciais salvas.";
          notifySpector("SPECTOR Config salvo", configMsg, "success");
          animateInlineReveal(container.querySelector("#spector-pricing-form"), store, { y: 4, duration: 180 });
        } catch (err) {
          lastError = err.message;
          notifySpector("Falha ao salvar SPECTOR", err.message, "error");
        } finally {
          savingCfg = false;
          draw();
        }
      });

      let modalEscHandler = null;
      const removeCatalogModalPortal = () => {
        if (typeof document === "undefined" || !document.body) return;
        document.getElementById("spector-catalog-modal")?.remove();
        document.body.style.overflow = "";
        if (modalEscHandler) {
          document.removeEventListener("keydown", modalEscHandler);
          modalEscHandler = null;
        }
      };

      const closeCatalogModal = () => {
        editingServiceId = null;
        editingOutOfScope = false;
        modalError = "";
        removeCatalogModalPortal();
        draw();
      };

      const syncCatalogModalPortal = () => {
        if (typeof document === "undefined" || !document.body || typeof document.createElement !== "function") return;
        removeCatalogModalPortal();
        if (!editingServiceId && !editingOutOfScope) return;

        const catalogList = Array.isArray(spectorCfg?.service_catalog) ? spectorCfg.service_catalog : [];
        const oosList = Array.isArray(spectorCfg?.out_of_scope_items) ? spectorCfg.out_of_scope_items : [];
        let innerHtml = "";

        if (editingServiceId) {
          const sv = catalogList.find((item) => item.service_id === editingServiceId);
          if (!sv) return;
          innerHtml = `
            <div class="panel" style="width:92vw;max-width:620px;max-height:88vh;overflow-y:auto;padding:18px;display:flex;flex-direction:column;gap:12px;background:var(--bg-elevated, #12151c);border:1px solid var(--border, #2a3140);border-radius:10px;box-shadow:0 20px 60px rgba(0,0,0,0.5);">
              <div style="display:flex;justify-content:space-between;align-items:center;gap:10px;">
                <div>
                  <div class="mono" style="font-size:10px;color:var(--text-muted);">EDITAR SERVIÇO · ${escHtml(sv.service_id)}</div>
                  <h3 style="margin:2px 0 0;font-size:16px;">${escHtml(sv.name)}</h3>
                </div>
                <button type="button" id="spector-modal-close-btn" class="btn btn-sm" aria-label="Fechar">✕</button>
              </div>
              ${modalError ? `<div class="oros-auto-alert is-warning">${escHtml(modalError)}</div>` : ""}
              <form id="spector-service-modal-form" data-service-id="${escHtml(sv.service_id)}" style="display:flex;flex-direction:column;gap:10px;">
                <label class="oros-auto-source-chip ${sv.enabled !== false ? "is-checked" : ""}" style="align-self:flex-start;">
                  <input id="spector-modal-svc-enabled" type="checkbox" ${sv.enabled !== false ? "checked" : ""}>
                  <span>Serviço ativo no portfólio da Synnet</span>
                </label>
                <div>
                  <label class="oros-auto-kpi-label" for="spector-modal-svc-name">Nome do serviço</label>
                  <input id="spector-modal-svc-name" class="field" value="${escHtml(sv.name || "")}" required>
                </div>
                <div>
                  <label class="oros-auto-kpi-label" for="spector-modal-svc-desc">Descrição (o que a Synnet entrega)</label>
                  <textarea id="spector-modal-svc-desc" class="field" rows="3" required>${escHtml(sv.description || "")}</textarea>
                </div>
                <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;">
                  <div>
                    <label class="oros-auto-kpi-label" for="spector-modal-svc-impl-min">Implantação mín. (h)</label>
                    <input id="spector-modal-svc-impl-min" type="number" step="0.5" min="0" class="field mono" value="${escHtml(String(sv.implementation_hours_range?.[0] ?? 0))}" required>
                  </div>
                  <div>
                    <label class="oros-auto-kpi-label" for="spector-modal-svc-impl-max">Implantação máx. (h)</label>
                    <input id="spector-modal-svc-impl-max" type="number" step="0.5" min="0.5" class="field mono" value="${escHtml(String(sv.implementation_hours_range?.[1] ?? 0))}" required>
                  </div>
                  <div>
                    <label class="oros-auto-kpi-label" for="spector-modal-svc-maint-min">Manutenção mensal mín. (h)</label>
                    <input id="spector-modal-svc-maint-min" type="number" step="0.5" min="0" class="field mono" value="${escHtml(String(sv.monthly_maintenance_hours_range?.[0] ?? 0))}">
                  </div>
                  <div>
                    <label class="oros-auto-kpi-label" for="spector-modal-svc-maint-max">Manutenção mensal máx. (h)</label>
                    <input id="spector-modal-svc-maint-max" type="number" step="0.5" min="0" class="field mono" value="${escHtml(String(sv.monthly_maintenance_hours_range?.[1] ?? 0))}">
                  </div>
                </div>
                <div>
                  <label class="oros-auto-kpi-label" for="spector-modal-svc-pains">Dores atendidas (pain_keys · separadas por vírgula)</label>
                  <input id="spector-modal-svc-pains" class="field mono" value="${escHtml((sv.pain_keys || []).join(", "))}" placeholder="Ex: order_delivery_tracking, broken_digital_experience">
                </div>
                <div>
                  <label class="oros-auto-kpi-label" for="spector-modal-svc-limits">Limitações / O que não inclui (1 por linha)</label>
                  <textarea id="spector-modal-svc-limits" class="field" rows="4">${escHtml((sv.limitations || []).join("\n"))}</textarea>
                </div>
                <div>
                  <label class="oros-auto-kpi-label" for="spector-modal-svc-reqs">Requisitos (1 por linha)</label>
                  <textarea id="spector-modal-svc-reqs" class="field" rows="4">${escHtml((sv.requirements || []).join("\n"))}</textarea>
                </div>
                <div style="display:flex;justify-content:flex-end;gap:8px;margin-top:4px;">
                  <button type="button" id="spector-modal-cancel-btn" class="btn btn-sm">Cancelar</button>
                  <button type="submit" class="btn btn-sm btn-primary" ${savingCfg ? "disabled" : ""}>${savingCfg ? "Salvando..." : "Salvar serviço"}</button>
                </div>
              </form>
            </div>
          `;
        } else if (editingOutOfScope) {
          innerHtml = `
            <div class="panel" style="width:92vw;max-width:600px;max-height:88vh;overflow-y:auto;padding:18px;display:flex;flex-direction:column;gap:12px;background:var(--bg-elevated, #12151c);border:1px solid var(--border, #2a3140);border-radius:10px;box-shadow:0 20px 60px rgba(0,0,0,0.5);">
              <div style="display:flex;justify-content:space-between;align-items:center;gap:10px;">
                <div>
                  <div class="mono" style="font-size:10px;color:var(--text-muted);">PORTFÓLIO SYNNET · LIMITES GERAIS</div>
                  <h3 style="margin:2px 0 0;font-size:16px;">O que a Synnet NÃO faz</h3>
                </div>
                <button type="button" id="spector-modal-close-btn" class="btn btn-sm" aria-label="Fechar">✕</button>
              </div>
              ${modalError ? `<div class="oros-auto-alert is-warning">${escHtml(modalError)}</div>` : ""}
              <form id="spector-oos-modal-form" style="display:flex;flex-direction:column;gap:10px;">
                <div>
                  <label class="oros-auto-kpi-label" for="spector-modal-oos-text">Itens fora de escopo (1 por linha)</label>
                  <textarea id="spector-modal-oos-text" class="field" rows="7" placeholder="Ex: Gestão de tráfego pago e compra de mídia">${escHtml(oosList.join("\n"))}</textarea>
                </div>
                <div style="display:flex;justify-content:flex-end;gap:8px;">
                  <button type="button" id="spector-modal-cancel-btn" class="btn btn-sm">Cancelar</button>
                  <button type="submit" class="btn btn-sm btn-primary" ${savingCfg ? "disabled" : ""}>${savingCfg ? "Salvando..." : "Salvar fora de escopo"}</button>
                </div>
              </form>
            </div>
          `;
        }

        const overlay = document.createElement("div");
        overlay.id = "spector-catalog-modal";
        overlay.setAttribute("role", "dialog");
        overlay.setAttribute("aria-modal", "true");
        overlay.setAttribute("aria-label", editingServiceId ? "Editar serviço" : "Editar fora de escopo");
        overlay.style.cssText =
          "position:fixed;inset:0;z-index:9999;background:rgba(0,0,0,0.65);backdrop-filter:blur(6px);-webkit-backdrop-filter:blur(6px);display:flex;align-items:center;justify-content:center;padding:16px;";
        overlay.innerHTML = innerHtml;
        document.body.appendChild(overlay);
        document.body.style.overflow = "hidden";

        modalEscHandler = (ev) => {
          if (ev.key === "Escape") closeCatalogModal();
        };
        document.addEventListener("keydown", modalEscHandler);
        overlay.addEventListener("click", (e) => {
          if (e.target === overlay) closeCatalogModal();
        });
        overlay.querySelector("#spector-modal-close-btn")?.addEventListener("click", closeCatalogModal);
        overlay.querySelector("#spector-modal-cancel-btn")?.addEventListener("click", closeCatalogModal);

        overlay.querySelector("#spector-service-modal-form")?.addEventListener("submit", async (e) => {
          e.preventDefault();
          const sid = e.currentTarget.getAttribute("data-service-id");
          if (!sid) return;
          const overrides = {};
          for (const item of catalogList) {
            overrides[item.service_id] = {
              enabled: item.enabled !== false,
              name: item.name,
              description: item.description,
              pain_keys: Array.isArray(item.pain_keys) ? item.pain_keys : [],
              implementation_hours_range: Array.isArray(item.implementation_hours_range) ? item.implementation_hours_range : [0, 0],
              monthly_maintenance_hours_range: Array.isArray(item.monthly_maintenance_hours_range) ? item.monthly_maintenance_hours_range : [0, 0],
              limitations: Array.isArray(item.limitations) ? item.limitations : [],
              requirements: Array.isArray(item.requirements) ? item.requirements : [],
            };
          }
          const splitLines = (sel) =>
            String(overlay.querySelector(sel)?.value || "")
              .split(/\r?\n/)
              .map((s) => s.trim())
              .filter(Boolean);
          const painKeys = String(overlay.querySelector("#spector-modal-svc-pains")?.value || "")
            .split(",")
            .map((s) => s.trim())
            .filter(Boolean);
          const implMin = Number(overlay.querySelector("#spector-modal-svc-impl-min")?.value || 0);
          const implMax = Number(overlay.querySelector("#spector-modal-svc-impl-max")?.value || 0);
          const maintMin = Number(overlay.querySelector("#spector-modal-svc-maint-min")?.value || 0);
          const maintMax = Number(overlay.querySelector("#spector-modal-svc-maint-max")?.value || 0);
          overrides[sid] = {
            enabled: Boolean(overlay.querySelector("#spector-modal-svc-enabled")?.checked),
            name: String(overlay.querySelector("#spector-modal-svc-name")?.value || "").trim(),
            description: String(overlay.querySelector("#spector-modal-svc-desc")?.value || "").trim(),
            pain_keys: painKeys,
            implementation_hours_range: [implMin, implMax],
            monthly_maintenance_hours_range: [maintMin, maintMax],
            limitations: splitLines("#spector-modal-svc-limits"),
            requirements: splitLines("#spector-modal-svc-reqs"),
          };
          savingCfg = true;
          configMsg = "";
          lastError = "";
          modalError = "";
          syncCatalogModalPortal();
          try {
            const res = await jsonReq("/api/spector/config", {
              method: "POST",
              body: JSON.stringify({ service_catalog_overrides: overrides }),
            });
            if (res.config) spectorCfg = res.config;
            editingServiceId = null;
            configMsg = "Serviço atualizado no catálogo.";
            notifySpector("Catálogo atualizado", configMsg, "success");
          } catch (err) {
            modalError = err?.data?.error || err.message || "Erro ao salvar serviço.";
            lastError = modalError;
            notifySpector("Erro ao salvar serviço", modalError, "error");
          } finally {
            savingCfg = false;
            draw();
          }
        });

        overlay.querySelector("#spector-oos-modal-form")?.addEventListener("submit", async (e) => {
          e.preventDefault();
          const lines = String(overlay.querySelector("#spector-modal-oos-text")?.value || "")
            .split(/\r?\n/)
            .map((s) => s.trim())
            .filter(Boolean);
          savingCfg = true;
          configMsg = "";
          lastError = "";
          modalError = "";
          syncCatalogModalPortal();
          try {
            const res = await jsonReq("/api/spector/config", {
              method: "POST",
              body: JSON.stringify({ out_of_scope_items: lines }),
            });
            if (res.config) spectorCfg = res.config;
            editingOutOfScope = false;
            configMsg = "Lista de itens fora de escopo salva.";
            notifySpector("Escopo atualizado", configMsg, "success");
          } catch (err) {
            modalError = err?.data?.error || err.message || "Erro ao salvar fora de escopo.";
            lastError = modalError;
            notifySpector("Erro ao salvar fora de escopo", modalError, "error");
          } finally {
            savingCfg = false;
            draw();
          }
        });
      };

      container.querySelectorAll("[data-edit-service]").forEach((btn) => {
        btn.addEventListener("click", () => {
          editingOutOfScope = false;
          modalError = "";
          editingServiceId = btn.getAttribute("data-edit-service");
          syncCatalogModalPortal();
        });
      });

      container.querySelector("#spector-edit-oos-btn")?.addEventListener("click", () => {
        editingServiceId = null;
        modalError = "";
        editingOutOfScope = true;
        syncCatalogModalPortal();
      });

      syncCatalogModalPortal();

      animateStagger(container, ".spector-dossier-card", store, { stepMs: 20, maxItems: 6, duration: 180 });
    }

    draw();
    refreshAll().then(() => {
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
        if (typeof document !== "undefined" && document.body) {
          document.getElementById("spector-catalog-modal")?.remove();
          document.body.style.overflow = "";
        }
      },
    };
  }

  async function onDelegate(prompt) {
    const clean = String(prompt || "").trim();
    if (!clean) return { ok: false, message: "Instrução vazia." };
    const res = await jsonReq("/api/spector/delegate", {
      method: "POST",
      body: JSON.stringify({
        prompt: clean,
        city: searchForm.city,
        state: searchForm.state,
      }),
    });
    if (res.whatsapp && overview) overview.whatsapp = res.whatsapp;
    if (Array.isArray(res.dossiers)) {
      biDossiers = res.dossiers;
      if (!selectedDossierId && biDossiers[0]) {
        selectedDossierId = biDossiers[0].entity_id || biDossiers[0].company_id || "";
      }
    }
    if (Array.isArray(res.drafts)) pendingDrafts = res.drafts;
    if (Array.isArray(res.events)) spectorEvents = res.events;
    if (res.event) await refreshAll();
    if (res.session?.session_id) {
      activeBiSessionId = res.session.session_id;
      activeSessionSnapshot = res.session;
      if (Array.isArray(res.session.dossiers) && res.session.dossiers.length) {
        biDossiers = res.session.dossiers;
      }
      if (res.session.status === "searching") {
        runningSearch = true;
        connectBiStream(activeBiSessionId, 0);
      } else {
        runningSearch = false;
      }
    }
    notifyPanels();
    return {
      ok: true,
      action: res.action,
      targetTab: res.target_tab || "",
      message: res.message || "Comando processado.",
    };
  }

  refreshAll();

  return {
    id: "spector",
    name: "Spector",
    category: "Business Opportunity Intelligence",
    icon: "radar",
    description: "Google Places Zero-Cost + Browser Use 0.13.11 + Pain, Opportunity & Pricing Intelligence.",
    capabilities: ["customPanel", "configDrawer", "workspaceTabs", "qrPairing", "manualRun", "orosDelegate", "telemetry"],
    getStatus,
    getWorkspaceTabs,
    renderConfigPanel,
    renderPanel,
    onDelegate,
  };
}
