/* O.R.O.S. Automation Plugin: Spector (Inteligência Comercial & Prospecção) */

import {
  escHtml,
  formatRelativeBr,
  renderKpiStrip,
  renderQrSvgFromText,
  renderSectionHeader,
  renderStatusPill,
} from "../contract.js";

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
  let lastSearchResult = null;
  let lastSendResult = null;
  let selectedSources = new Set();
  let loading = false;
  let runningSearch = false;
  let sendingMsg = false;
  let qrLoading = false;
  let pollTimer = null;

  // Estado preservado do formulário de busca & compositor
  const searchForm = {
    query: "",
    target_market: "",
    target_region: "",
    max_candidates: 8,
  };
  const composer = {
    campaign_id: "",
    company_id: "",
    company_name: "",
    contact_name: "",
    recipient: "",
    content: "",
  };

  function clearPolling() {
    if (pollTimer) {
      clearInterval(pollTimer);
      pollTimer = null;
    }
  }

  function syncDefaultsFromOverview(data) {
    if (!data) return;
    if (selectedSources.size === 0 && Array.isArray(data.sources)) {
      data.sources.forEach((s) => {
        if (s.enabled !== false) selectedSources.add(s.name);
      });
    }
  }

  async function refreshOverview() {
    loading = true;
    lastError = "";
    try {
      const data = await jsonReq("/api/spector/overview");
      overview = data;
      syncDefaultsFromOverview(data);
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
        ? `${overview.counts?.opportunities_total ?? 0} oportunidades · ${overview.counts?.messages_sent ?? 0} envios`
        : "Clique para gerenciar QR WhatsApp, fontes e prospecção",
    };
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
    if (wa.status === "qr_ready") return "AGUARDANDO LEITURA QR";
    if (wa.status === "error") return "ERRO DE CONEXÃO";
    return "DESCONECTADO";
  }

  function renderPanel(container, ctx) {
    const activeTheme = ctx?.theme?.getTokens?.() || {};
    let currentTokens = activeTheme;

    function captureInputs() {
      const qEl = container.querySelector("#spector-search-query");
      const mEl = container.querySelector("#spector-search-market");
      const rEl = container.querySelector("#spector-search-region");
      const lEl = container.querySelector("#spector-search-limit");
      if (qEl) searchForm.query = qEl.value;
      if (mEl) searchForm.target_market = mEl.value;
      if (rEl) searchForm.target_region = rEl.value;
      if (lEl) searchForm.max_candidates = Number(lEl.value) || 8;

      const cName = container.querySelector("#spector-send-company");
      const cRecip = container.querySelector("#spector-send-recipient");
      const cMsg = container.querySelector("#spector-send-content");
      if (cName) composer.company_name = cName.value;
      if (cRecip) composer.recipient = cRecip.value;
      if (cMsg) composer.content = cMsg.value;
    }

    function ensureQrPolling() {
      clearPolling();
      if (overview?.whatsapp?.status === "qr_ready" && !overview?.whatsapp?.connected) {
        pollTimer = setInterval(async () => {
          try {
            const wa = await jsonReq("/api/spector/whatsapp/status");
            if (overview) overview.whatsapp = wa;
            if (wa.connected) {
              clearPolling();
              await refreshOverview();
              ctx?.onStatusUpdated?.();
              draw();
            }
          } catch {
            // ignore transient polling failure
          }
        }, 4500);
      }
    }

    function draw() {
      const ov = overview || {
        enabled: false,
        active: false,
        whatsapp: { connected: false, status: "disconnected", provider: "simulated" },
        timestamps: { last_run_at: null, last_search_at: null, last_message_sent_at: null },
        sources: [],
        counts: { campaigns_active: 0, companies_total: 0, opportunities_total: 0, messages_sent: 0, handoffs_open: 0 },
        recent_opportunities: [],
        recent_runs: [],
      };
      const wa = ov.whatsapp || {};
      const st = getStatus();
      const qrMarkup = wa.qr_svg
        ? wa.qr_svg
        : wa.qr_data_url
          ? `<img src="${escHtml(wa.qr_data_url)}" alt="QR Code WhatsApp Spector">`
          : wa.qr_code
            ? renderQrSvgFromText(wa.qr_code, { ariaLabel: "QR Code WhatsApp Spector" })
            : "";

      const leads = [
        ...(Array.isArray(lastSearchResult?.hits) ? lastSearchResult.hits.map((h) => ({
          company_id: h.company_id || "",
          campaign_id: lastSearchResult.campaign_id || "",
          company_name: h.company_name,
          contact_name: h.public_contact_name || h.company_name,
          recipient: "",
          website: h.website || h.source_url,
          city: h.city || "",
          state: h.state || "",
          status: h.decision || "descoberto",
        })) : []),
        ...(Array.isArray(ov.recent_opportunities) ? ov.recent_opportunities : []),
      ];
      // Deduplicate by company_id when available
      const seenKeys = new Set();
      const uniqueLeads = [];
      for (const item of leads) {
        const key = item.company_id || `${item.company_name}:${item.website}`;
        if (seenKeys.has(key)) continue;
        seenKeys.add(key);
        uniqueLeads.push(item);
      }

      container.innerHTML = `
        <div class="oros-auto-workspace" data-spector-theme="${escHtml(currentTokens.theme || "synaptic")}">
          <header class="oros-auto-header">
            <div style="display:flex;flex-direction:column;gap:6px;">
              <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
                <span class="kicker">AUTOMAÇÃO COMERCIAL · TEMA ${escHtml((currentTokens.theme || "synaptic").toUpperCase())}</span>
                ${renderStatusPill({ label: st.label, tone: st.tone })}
                ${renderStatusPill({ label: `WA: ${whatsappLabel(wa)}`, tone: whatsappTone(wa) })}
              </div>
              <h2 class="panel-title" style="font-size:var(--text-lg);margin:0;">Spector — Prospecção & Inteligência Comercial</h2>
              <p style="margin:0;font-size:var(--text-xs);color:var(--text-soft);">
                Descoberta governada de empresas, pareamento WhatsApp via QR Code, aprovação humana obrigatória e abordagem personalizada.
              </p>
            </div>
            <div class="oros-auto-header-actions">
              <button type="button" id="spector-refresh-btn" class="btn btn-sm" ${loading ? "disabled" : ""}>
                <span class="material-symbols-outlined" aria-hidden="true">refresh</span>
                <span>${loading ? "Atualizando..." : "Atualizar"}</span>
              </button>
              <button type="button" id="spector-toggle-btn" class="btn btn-sm ${ov.enabled ? "" : "btn-primary"}">
                ${ov.enabled ? "Desativar Spector" : "Ativar Spector"}
              </button>
            </div>
          </header>

          ${lastError ? `<div class="oros-auto-alert is-danger" role="alert">${escHtml(lastError)}</div>` : ""}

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
              label: "Última Execução",
              value: formatRelativeBr(ov.timestamps?.last_run_at),
              sub: `${ov.counts?.opportunities_total ?? 0} oportunidades`,
            },
            {
              label: "Última Busca",
              value: formatRelativeBr(ov.timestamps?.last_search_at),
              sub: `${ov.sources?.length ?? 0} fontes configuradas`,
            },
            {
              label: "Última Mensagem",
              value: formatRelativeBr(ov.timestamps?.last_message_sent_at),
              sub: `${ov.counts?.messages_sent ?? 0} enviadas no total`,
            },
          ])}

          <div class="oros-auto-grid-2">
            <!-- Pareamento WhatsApp QR Code -->
            <section class="oros-auto-section" aria-label="Pareamento WhatsApp">
              ${renderSectionHeader({
                kicker: "CANAL WHATSAPP WEB",
                title: "Pareamento por QR Code",
                actionsHtml: `
                  <button type="button" id="spector-qr-btn" class="btn btn-sm btn-primary" ${qrLoading ? "disabled" : ""}>
                    <span class="material-symbols-outlined" aria-hidden="true">qr_code_2</span>
                    <span>${qrLoading ? "Gerando..." : wa.qr_code ? "Atualizar QR" : "Gerar QR Code"}</span>
                  </button>
                  ${
                    wa.connected || wa.status === "qr_ready"
                      ? `<button type="button" id="spector-wa-disc-btn" class="btn btn-sm btn-ghost">Desconectar</button>`
                      : ""
                  }
                `,
              })}

              <div class="oros-auto-qr-card">
                ${
                  wa.connected
                    ? `<span class="material-symbols-outlined" style="font-size:42px;color:var(--state-success);" aria-hidden="true">verified</span>
                       <strong>WhatsApp Conectado</strong>
                       <span class="mono" style="font-size:var(--text-xs);color:var(--text-soft);">Número pareado: ${escHtml(wa.phone_number || "Sessão ativa")}</span>`
                    : qrMarkup
                      ? `<div class="oros-auto-qr-frame">${qrMarkup}</div>
                         <span style="font-size:var(--text-xs);color:var(--text-soft);">
                           Abra o WhatsApp no celular → <strong>Aparelhos conectados</strong> → <strong>Conectar um aparelho</strong> e aponte a câmera para o QR Code acima.
                         </span>
                         ${wa.qr_expires_at ? `<span class="mono" style="font-size:10px;color:var(--text-muted);">Expira em: ${escHtml(formatRelativeBr(wa.qr_expires_at))}</span>` : ""}`
                      : `<span class="material-symbols-outlined" style="font-size:38px;color:var(--accent);" aria-hidden="true">qr_code_scanner</span>
                         <span style="font-size:var(--text-xs);color:var(--text-soft);">
                           Clique em <strong>Gerar QR Code</strong> para iniciar o pareamento do WhatsApp do Spector.
                         </span>`
                }
              </div>

              ${
                wa.provider === "simulated"
                  ? `<div class="oros-auto-alert is-warning">
                       <strong>Modo Simulação Local:</strong> nenhum serviço externo WhatsApp Web configurado (<code>SPECTOR_WHATSAPP_BOT_URL</code>). O QR acima valida o fluxo; para conectar um celular real, aponte <code>SPECTOR_WHATSAPP_BOT_URL</code> para seu serviço bot.
                     </div>`
                  : wa.detail
                    ? `<div class="oros-auto-alert">${escHtml(wa.detail)}</div>`
                    : ""
              }
            </section>

            <!-- Fontes e Busca Manual -->
            <section class="oros-auto-section" aria-label="Fontes e Busca Manual">
              ${renderSectionHeader({
                kicker: "DISCOVERY ENGINE",
                title: "Fontes & Busca Manual de Clientes",
              })}

              <div>
                <span class="oros-auto-kpi-label" style="display:block;margin-bottom:6px;">Fontes em uso pelo Spector</span>
                <div class="oros-auto-source-list">
                  ${
                    (ov.sources || []).length
                      ? ov.sources
                          .map((src) => {
                            const checked = selectedSources.has(src.name);
                            return `
                              <label class="oros-auto-source-chip ${checked ? "is-checked" : ""}" title="${escHtml(src.description || src.kind)}">
                                <input type="checkbox" data-spector-source="${escHtml(src.name)}" ${checked ? "checked" : ""}>
                                <span class="mono">${escHtml(src.name)}</span>
                              </label>`;
                          })
                          .join("")
                      : `<span class="mono" style="font-size:var(--text-xs);color:var(--text-muted);">Nenhuma fonte registrada.</span>`
                  }
                </div>
              </div>

              <form id="spector-search-form" style="display:flex;flex-direction:column;gap:10px;">
                <div class="oros-auto-grid-2" style="gap:10px;">
                  <div>
                    <label class="oros-auto-kpi-label" for="spector-search-query">Tipo de cliente / Busca</label>
                    <input id="spector-search-query" class="field" placeholder="Ex: clínicas odontológicas, indústrias..." value="${escHtml(searchForm.query)}">
                  </div>
                  <div>
                    <label class="oros-auto-kpi-label" for="spector-search-region">Região</label>
                    <input id="spector-search-region" class="field" placeholder="Ex: São Paulo, Curitiba..." value="${escHtml(searchForm.target_region)}">
                  </div>
                </div>
                <div class="oros-auto-grid-2" style="gap:10px;">
                  <div>
                    <label class="oros-auto-kpi-label" for="spector-search-market">Mercado / Segmento</label>
                    <input id="spector-search-market" class="field" placeholder="Ex: Saúde, B2B SaaS, Varejo" value="${escHtml(searchForm.target_market)}">
                  </div>
                  <div>
                    <label class="oros-auto-kpi-label" for="spector-search-limit">Limite de candidatos</label>
                    <input id="spector-search-limit" type="number" min="1" max="50" class="field" value="${escHtml(searchForm.max_candidates)}">
                  </div>
                </div>
                <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;">
                  <span class="mono" style="font-size:10px;color:var(--text-muted);">
                    ${ov.enabled ? "Pronto para buscar via ExecutionGateway." : "Ative o Spector para executar buscas."}
                  </span>
                  <button type="submit" class="btn btn-sm btn-primary" ${runningSearch || !ov.enabled ? "disabled" : ""}>
                    <span class="material-symbols-outlined" aria-hidden="true">travel_explore</span>
                    <span>${runningSearch ? "Buscando..." : "Executar Busca Agora"}</span>
                  </button>
                </div>
              </form>

              ${
                lastSearchResult
                  ? `<div class="oros-auto-alert is-success">
                       Busca <code>${escHtml(lastSearchResult.run?.id || "")}</code> (${escHtml(lastSearchResult.run?.status || "")}):
                       <strong>${escHtml(String((lastSearchResult.hits || []).length))}</strong> resultado(s) retornado(s).
                       ${lastSearchResult.run?.last_error ? `<br><span style="color:var(--state-warning);">Aviso: ${escHtml(lastSearchResult.run.last_error)}</span>` : ""}
                     </div>`
                  : ""
              }
            </section>
          </div>

          <!-- Clientes / Oportunidades + Envio Direto com Aprovação Humana -->
          <div class="oros-auto-grid-2">
            <section class="oros-auto-section" aria-label="Clientes descobertos">
              ${renderSectionHeader({
                kicker: "PIPELINE DE PROSPECÇÃO",
                title: `Clientes & Oportunidades (${uniqueLeads.length})`,
              })}
              <div class="oros-auto-list">
                ${
                  uniqueLeads.length
                    ? uniqueLeads
                        .map(
                          (lead, idx) => `
                        <div class="oros-auto-lead-row ${composer.company_id && composer.company_id === lead.company_id ? "is-selected" : ""}">
                          <div style="min-width:0;flex:1;">
                            <strong style="display:block;font-size:var(--text-sm);">${escHtml(lead.company_name || "Empresa")}</strong>
                            <span class="mono" style="font-size:10px;color:var(--text-muted);display:block;overflow:hidden;text-overflow:ellipsis;">
                              ${escHtml([lead.city, lead.state].filter(Boolean).join("/") || "Região n/d")}
                              ${lead.recipient ? ` · ${escHtml(lead.recipient)}` : ""}
                              ${lead.website ? ` · ${escHtml(lead.website)}` : ""}
                            </span>
                          </div>
                          <div style="display:flex;align-items:center;gap:6px;">
                            <span class="badge">${escHtml(lead.status || "discovered")}</span>
                            <button type="button" class="btn btn-sm" data-spector-pick-lead="${idx}">Selecionar</button>
                          </div>
                        </div>`
                        )
                        .join("")
                    : `<div class="oros-auto-alert">Nenhum cliente descoberto ainda. Rode uma busca manual acima ou informe o cliente manualmente ao lado.</div>`
                }
              </div>
            </section>

            <section class="oros-auto-section" aria-label="Enviar mensagem para cliente">
              ${renderSectionHeader({
                kicker: "OUTREACH COM APROVAÇÃO HUMANA",
                title: "Enviar Mensagem para Cliente",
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

          ${
            (ov.recent_runs || []).length
              ? `<section class="oros-auto-section" aria-label="Histórico de buscas">
                   ${renderSectionHeader({ kicker: "HISTÓRICO RECENTE", title: "Últimas Buscas Executadas" })}
                   <div class="oros-auto-timeline">
                     ${ov.recent_runs
                       .slice(0, 6)
                       .map(
                         (run) => `
                       <div class="oros-auto-timeline-item">
                         <span class="mono">${escHtml(run.id)} · ${escHtml(run.status)} (${escHtml(String(run.hits_count ?? run.candidate_count ?? 0))} hits)</span>
                         <span class="mono" style="color:var(--text-muted);">${escHtml(formatRelativeBr(run.updated_at || run.created_at))}</span>
                       </div>`
                       )
                       .join("")}
                   </div>
                 </section>`
              : ""
          }
        </div>
      `;

      // Bind handlers
      container.querySelector("#spector-refresh-btn")?.addEventListener("click", async () => {
        captureInputs();
        await refreshOverview();
        ctx?.onStatusUpdated?.();
        draw();
      });

      container.querySelector("#spector-toggle-btn")?.addEventListener("click", async () => {
        captureInputs();
        try {
          const nextEnabled = !ov.enabled;
          const res = await jsonReq("/api/spector/toggle", {
            method: "POST",
            body: JSON.stringify({ enabled: nextEnabled }),
          });
          overview = res.overview || overview;
          if (overview) overview.enabled = res.enabled;
          syncDefaultsFromOverview(overview);
          store?.emitEvent?.("SPECTOR", nextEnabled ? "spector.enabled" : "spector.disabled", {}, 2.0);
          shell?.notifyUser?.({
            title: nextEnabled ? "Spector ativado" : "Spector desativado",
            detail: nextEnabled ? "Prospecção e envio liberados sob aprovação humana." : "Módulo Spector pausado.",
            module: "Spector",
            statusLabel: nextEnabled ? "Ativo" : "Pausado",
            level: nextEnabled ? "success" : "info",
          });
          ctx?.onStatusUpdated?.();
          draw();
        } catch (err) {
          lastError = err.message;
          draw();
        }
      });

      container.querySelector("#spector-qr-btn")?.addEventListener("click", async () => {
        captureInputs();
        qrLoading = true;
        lastError = "";
        draw();
        try {
          const waRes = await jsonReq("/api/spector/whatsapp/qr", { method: "POST", body: "{}" });
          if (overview) overview.whatsapp = waRes;
          ensureQrPolling();
        } catch (err) {
          lastError = err.message;
        } finally {
          qrLoading = false;
          ctx?.onStatusUpdated?.();
          draw();
        }
      });

      container.querySelector("#spector-wa-disc-btn")?.addEventListener("click", async () => {
        captureInputs();
        clearPolling();
        try {
          const waRes = await jsonReq("/api/spector/whatsapp/disconnect", { method: "POST", body: "{}" });
          if (overview) overview.whatsapp = waRes;
          ctx?.onStatusUpdated?.();
          draw();
        } catch (err) {
          lastError = err.message;
          draw();
        }
      });

      container.querySelectorAll("[data-spector-source]").forEach((chk) => {
        chk.addEventListener("change", () => {
          const name = chk.getAttribute("data-spector-source");
          if (chk.checked) selectedSources.add(name);
          else selectedSources.delete(name);
          chk.closest(".oros-auto-source-chip")?.classList.toggle("is-checked", chk.checked);
        });
      });

      container.querySelector("#spector-search-form")?.addEventListener("submit", async (e) => {
        e.preventDefault();
        captureInputs();
        if (selectedSources.size === 0) {
          lastError = "Selecione pelo menos uma fonte de prospecção.";
          draw();
          return;
        }
        runningSearch = true;
        lastError = "";
        lifeState?.set?.("executing", { source: "SPECTOR", reason: "Busca de clientes" });
        draw();
        try {
          const res = await jsonReq("/api/spector/discovery/run", {
            method: "POST",
            body: JSON.stringify({
              query: searchForm.query,
              target_market: searchForm.target_market || searchForm.query,
              target_region: searchForm.target_region,
              sources: Array.from(selectedSources),
              max_queries: 2,
              max_candidates: Math.max(1, Math.min(50, searchForm.max_candidates || 8)),
            }),
          });
          lastSearchResult = res;
          if (res.overview) overview = res.overview;
          store?.emitEvent?.("SPECTOR", "discovery.completed", { hits: (res.hits || []).length }, 18.0);
          shell?.notifyUser?.({
            title: "Busca Spector concluída",
            detail: `${(res.hits || []).length} candidato(s) encontrados.`,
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
        }
      });

      container.querySelectorAll("[data-spector-pick-lead]").forEach((btn) => {
        btn.addEventListener("click", () => {
          captureInputs();
          const idx = Number(btn.getAttribute("data-spector-pick-lead"));
          const lead = uniqueLeads[idx];
          if (!lead) return;
          composer.campaign_id = lead.campaign_id || "";
          composer.company_id = lead.company_id || "";
          composer.company_name = lead.company_name || "";
          composer.contact_name = lead.contact_name || lead.company_name || "";
          if (lead.recipient) composer.recipient = lead.recipient;
          if (!composer.content) {
            composer.content = `Olá! Analisei a presença da ${lead.company_name} e identifiquei oportunidades práticas de automação. Posso compartilhar um diagnóstico rápido?`;
          }
          draw();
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

      ensureQrPolling();
    }

    // Carregamento inicial imediato + desenho sincronizado
    draw();
    refreshOverview().then(() => {
      ctx?.onStatusUpdated?.();
      draw();
    });

    return {
      onThemeChange(tokens) {
        currentTokens = tokens;
        const rootEl = container.querySelector("[data-spector-theme]");
        if (rootEl) rootEl.setAttribute("data-spector-theme", tokens.theme || "synaptic");
        const kicker = container.querySelector(".oros-auto-header .kicker");
        if (kicker) {
          kicker.textContent = `AUTOMAÇÃO COMERCIAL · TEMA ${(tokens.theme || "synaptic").toUpperCase()}`;
        }
      },
      cleanup() {
        clearPolling();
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
        sources: selectedSources.size ? Array.from(selectedSources) : undefined,
      }),
    });
    lastSearchResult = res;
    if (res.overview) overview = res.overview;
    return {
      ok: true,
      message: `Busca Spector executada: ${(res.hits || []).length} candidato(s) encontrados.`,
    };
  }

  // Pré-aquece status para o card da lista
  refreshOverview();

  return {
    id: "spector",
    name: "Spector",
    category: "Prospecção Comercial",
    icon: "radar",
    description: "Agente de inteligência comercial, prospecção, pareamento WhatsApp QR e envio aprovado.",
    capabilities: ["customPanel", "qrPairing", "manualRun", "orosDelegate", "telemetry"],
    getStatus,
    renderPanel,
    onDelegate,
  };
}
