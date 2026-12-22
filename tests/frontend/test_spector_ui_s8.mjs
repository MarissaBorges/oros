import assert from "node:assert/strict";
import {
  buildFirstOutreachMessage,
  createSpectorPlugin,
  filterAndSortOpportunities,
  formatBytes,
  formatEpistemicState,
  renderCommercialDossierHtml,
  renderPendingApprovalsHtml,
} from "../../frontend/js/automations/plugins/spector.js";

// 1. All 7 epistemic states clearly differentiated
const states = ["verified", "hypothesis", "estimated", "not_detected", "unknown", "conflicting", "absent"];
const labels = states.map((s) => formatEpistemicState(s).label);
assert.equal(new Set(labels).size, 7, "All 7 epistemic badges must have unique labels");
assert.equal(formatEpistemicState("VERIFIED").label, "Fato verificado");
assert.equal(formatEpistemicState("ABSENCE_CONFIRMED").label, "Ausente confirmado");
assert.equal(formatEpistemicState("CONFLICTING").label, "Conflitante");

// 2. Workspace tabs cover the 5 SPECTOR commercial experience areas (+ Via O.R.O.S. appended by shell)
const plugin = createSpectorPlugin({});
assert.deepEqual(
  plugin.getWorkspaceTabs().map((t) => t.id),
  ["discovery", "opportunities", "dossier", "events", "config"],
);

// 3. Opportunities filtering and sorting
const dossiers = [
  {
    entity_id: "e1",
    company_name: "Clínica Alpha",
    opportunity_score: 88,
    commercial_readiness: "ready",
    intelligence: { competitive: { segment: "healthcare_dental" } },
    pain_intelligence: { clusters: [{ pain_key: "slow_response_support", title: "Demora WhatsApp", solvable_by_portfolio: true }] },
    qualified_opportunities: [{ service_id: "ai_agents", service_name: "Agentes de IA", priority: "high", confidence_score: 82 }],
    pricing: { status: "estimated", primary_estimate: { contract_12m_potential_brl: 20000 } },
  },
  {
    entity_id: "e2",
    company_name: "Loja Beta",
    opportunity_score: 42,
    commercial_readiness: "partial_economic_unknown",
    intelligence: { competitive: { segment: "retail_ecommerce" } },
    pain_intelligence: { clusters: [{ pain_key: "no_online_booking", title: "Sem agenda", solvable_by_portfolio: true }] },
    qualified_opportunities: [{ service_id: "online_scheduling", service_name: "Agendamento Online", priority: "low", confidence_score: 90 }],
    pricing: { status: "pending_configuration", primary_estimate: null },
  },
];

assert.equal(filterAndSortOpportunities(dossiers, { priority: "high" }).length, 1);
assert.equal(filterAndSortOpportunities(dossiers, { segment: "retail_ecommerce" })[0].entity_id, "e2");
assert.equal(filterAndSortOpportunities(dossiers, { service: "ai_agents" })[0].entity_id, "e1");
assert.equal(filterAndSortOpportunities(dossiers, { readiness: "partial_economic_unknown" })[0].entity_id, "e2");
assert.equal(filterAndSortOpportunities(dossiers, { problem: "whatsapp" })[0].entity_id, "e1");
assert.equal(filterAndSortOpportunities(dossiers, { sortBy: "confidence" })[0].entity_id, "e2");
assert.equal(filterAndSortOpportunities(dossiers, { sortBy: "pricing" })[0].entity_id, "e1");
const blockedRows = [
  ...dossiers,
  { entity_id: "e3", company_name: "Inapta Ltda", commercial_readiness: "blocked_registration", opportunity_score: 0 },
];
assert.equal(filterAndSortOpportunities(blockedRows, { readiness: "blocked_registration" })[0].entity_id, "e3");

// 4. Commercial Dossier HTML rendering (pending_configuration, out-of-portfolio, caveats, XSS escape)
const xssDossier = {
  entity_id: "e_xss",
  company_name: "<script>alert(1)</script> Clínica Teste",
  website: "https://clinica.example",
  opportunity_score: 79,
  digital_maturity_score: 45,
  commercial_readiness: "partial_economic_unknown",
  economic_profile: {
    cnpj_status: "NOT_SEARCHED",
    share_capital_brl: 50000,
    annual_revenue_status: "unknown",
    annual_revenue_label: "Não confirmado",
    economic_certainty: 0.2,
  },
  intelligence: {
    digital: {
      feature_signals: { online_booking: "not_detected", professional_site: "verified" },
      third_party_presence: [{ url: "https://instagram.com/clinica_teste", category: "social_network" }],
    },
    customer: { sources_checked: ["reclame_aqui"], sources_blocked: [] },
    competitive: { segment: "healthcare_dental", entries: [] },
  },
  pain_intelligence: {
    total_reports_analyzed: 3,
    unique_reports_count: 3,
    negative_reports_count: 3,
    pains_identified_count: 2,
    duplicates_removed: 0,
    clusters: [
      {
        title: "Demora no atendimento",
        report_count: 3,
        frequency_score: 70,
        temporal_recurrence_score: 65,
        severity_score: 80,
        recency_score: 95,
        corroboration_score: 75,
        tech_feasibility_score: 90,
        confidence_score: 78,
        resolution_status: "unresolved",
        solvable_by_portfolio: true,
        sources: { reclame_aqui: 3 },
      },
    ],
  },
  opportunity_intelligence: {
    out_of_portfolio_ignored: [{ title: "Preço abusivo", reason: "Fora do escopo tecnológico" }],
  },
  qualified_opportunities: [
    {
      service_id: "ai_agents",
      service_name: "Agentes de IA",
      priority: "high",
      opportunity_score: 79,
      confidence_score: 78,
      justification: "Baseado em 3 relatos.",
      observed_facts: [{ source: "reclame_aqui", statement: "3 relatos de demora." }],
      commercial_hypotheses: [{ statement: "Agente de IA pode reduzir espera.", requires_confirmation: true }],
      consolidated_from_services: ["process_automation"],
    },
  ],
  pricing: { status: "pending_configuration", pending_information: ["hourly_cost_brl"], pricing_confidence: 0 },
};

const html = renderCommercialDossierHtml(xssDossier);
assert.ok(!html.includes("<script>alert(1)</script>"), "Must escape untrusted HTML");
assert.ok(html.includes("&lt;script&gt;alert(1)&lt;/script&gt;"));
assert.ok(html.includes("pending_configuration"));
assert.ok(html.includes("Fatos observados"));
assert.ok(html.includes("Hipóteses a confirmar"));
assert.ok(html.includes("FORA DO PORTFÓLIO"));
assert.ok(html.includes("Preço abusivo"));
assert.ok(html.includes("Capital social não é utilizado para estimar faturamento"));
assert.ok(html.includes("não representa probabilidade estatisticamente calibrada"));
assert.ok(html.includes("Não detectado no HTML não comprova ausência"));
assert.ok(html.includes("process_automation"));
assert.ok(html.includes("Presença em terceiros"));
assert.ok(html.includes("social_network"));

// 4b. Pending WhatsApp approval queue escaping & human-approval label
const pendingHtml = renderPendingApprovalsHtml([
  {
    draft_id: "drf_1",
    company_name: "<img src=x onerror=alert(1)> Clínica",
    recipient: "+5564999990001",
    message: "Olá <script>bad()</script>",
    personalization_context: { opportunity_score: 78, service_name: "Agendamento Online", pain_title: "Espera", event_id: "spector_ev1" },
  },
]);
assert.ok(!pendingHtml.includes("<script>bad()</script>"), "Must escape draft message HTML");
assert.ok(!pendingHtml.includes("<img src=x"), "Must escape draft company HTML");
assert.ok(pendingHtml.includes("Aguardando aprovação humana"));
assert.ok(pendingHtml.includes("Aprovar e Enviar WhatsApp"));
assert.ok(pendingHtml.includes("data-reject-draft=\"drf_1\""));
assert.ok(renderPendingApprovalsHtml([]).includes("Nenhum rascunho"));

// 5. BigQuery Zero-Cost byte formatter & Config tab rendering
assert.equal(formatBytes(0), "0 B");
assert.equal(formatBytes(1024), "1.0 KiB");
assert.equal(formatBytes(10 * 1024 ** 3), "10.0 GiB");
assert.equal(formatBytes(1024 ** 4), "1.0 TiB");
assert.equal(formatBytes(null), "—");

const fakeEl = {
  innerHTML: "",
  querySelector: () => null,
  querySelectorAll: () => [],
};
const cfgPlugin = createSpectorPlugin({});
const mounted = cfgPlugin.renderPanel(fakeEl, { activeTab: "config" });
assert.ok(fakeEl.innerHTML.includes("BIGQUERY + BASE DOS DADOS"), "Config tab must include BigQuery section");
assert.ok(fakeEl.innerHTML.includes("spector-bq-estimate-btn"), "Config tab must include dry-run estimate button");
assert.ok(fakeEl.innerHTML.includes("spector-bq-import-btn"), "Config tab must include regional import button");
assert.ok(fakeEl.innerHTML.includes("spector-bq-project"), "Config tab must include GCP project input");
assert.ok(fakeEl.innerHTML.includes("zero_cost"), "Config tab must show zero_cost policy");
assert.ok(fakeEl.innerHTML.includes("spector-gp-exclusive"), "Config tab must include exclusive billing declaration checkbox");
assert.ok(fakeEl.innerHTML.includes("não verificado"), "Config tab must never claim placeholder billing account is verified");
mounted.cleanup();

// 6. Events tab renders approval queue & autonomous event form
const eventsEl = { innerHTML: "", querySelector: () => null, querySelectorAll: () => [] };
const evMount = cfgPlugin.renderPanel(eventsEl, { activeTab: "events" });
assert.ok(eventsEl.innerHTML.includes("Fila de Aprovação"), "Events tab must show approval queue");
assert.ok(eventsEl.innerHTML.includes("spector-event-form"), "Events tab must show autonomous event form");
assert.ok(eventsEl.innerHTML.includes("Nenhuma mensagem é enviada sem sua aprovação explícita"));
evMount.cleanup();

// 7. Dossier first outreach message & deep_scan rendering
const outreachMsg = buildFirstOutreachMessage({
  trade_name: "Clínica Teste",
  city: "Catalão",
  qualified_opportunities: [{ service_id: "seo_performance", service_name: "SEO Técnico e Otimização de Performance Web" }],
  pain_intelligence: { clusters: [{ title: "Baixa visibilidade orgânica", solvable_by_portfolio: true }] },
});
assert.ok(outreachMsg.includes("Synnet"));
assert.ok(outreachMsg.includes("Catalão"));
assert.ok(!outreachMsg.includes("SEO Técnico e Otimização de Performance Web"));
const dsHtml = renderCommercialDossierHtml({
  company_name: "Clínica Teste",
  phone: "6434410000",
  website: "https://clinicateste.com.br",
  economic_profile: {
    rfb_phone: "64999991111",
    partners: [{ name: "JOÃO CARLOS", role: "Sócio-Administrador" }],
  },
  deep_scan: { seo_score: 72, accessibility_score: 85, responsiveness_score: 90, conversion_score: 65, issues: [{ severity: "medium", summary: "Falta meta description" }] },
});
assert.ok(dsHtml.includes("DEEP SCAN TÉCNICO"));
assert.ok(dsHtml.includes("Falta meta description"));
assert.ok(dsHtml.includes("Tel. RFB/BrasilAPI: 64999991111"));
assert.ok(dsHtml.includes("Sócio/Resp.: João Carlos"));

console.log("test_spector_ui_s8.mjs: OK");
