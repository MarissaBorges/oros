# SPECTOR Refactor — Fase 1: Auditoria Completa

Data: 2026-12-21  
Status: **Concluída** (nenhum arquivo de código, `pyproject.toml`, migração ou frontend foi alterado nesta fase)  
Decisão arquitetural: [ADR-0009](../../.session-manager/decisions/0009-spector-business-opportunity-intelligence-refactor.md)

---

## 1. Decisões Travadas (Confirmadas pelo Usuário)

| Ref | Decisão |
| --- | --- |
| **A1** | ~~Remover toda a camada legada de outreach/WhatsApp/campanhas~~ **Revisada em 2026-12-21:** preservar intacta a stack de WhatsApp (`services/spector-whatsapp-bridge/`, `scripts/start-spector-whatsapp.sh`, `data/spector-whatsapp-auth/`, `channels.py`, `conversations.py`, `policies.py`, `approvals.py`, `handoff.py`, `campaigns.py` e rotas `whatsapp/*`) para integração futura. Refatorar o backend de coleta de empresas e **Business Opportunity Intelligence**. |
| **A2** | Coleta **100% determinística (sem IA)** usando **`browser-use==0.13.11`** (versão fixada, sem upgrade, sobre Chromium local via `BrowserSession` + `BrowserProfile` + scripts Playwright/CDP) tanto para o fallback do Google Maps quando o Google Places atingir limites quanto para a investigação complementar multi-fonte. **LLM restrito exclusivamente ao `OpportunityEngine` e `CommercialStrategy`** (via `SpectorInference` → `InferenceRuntime`). |
| **A3** | Reestruturar **ambas** as superfícies de frontend na Fase 3: plugin SPA do OROS (`frontend/js/automations/plugins/spector.js`) **e** templates standalone (`backend/spector/dashboard.html`, `backend/spector/services.html`), além da limpeza de `frontend/js/views/config.js`. |
| **A4** | Executar a Fase 1 (Auditoria Completa + registro no `/session-manager`) sem editar código de produção. |

---

## 2. Escopo Atual e Baseline de Ambiente/Testes

- **Pegada atual:** **24.579 linhas** distribuídas em:
  - 59 arquivos Python em `backend/spector/`
  - 2 templates HTML standalone (`backend/spector/dashboard.html`: 560 L; `backend/spector/services.html`: 170 L)
  - 1 plugin SPA (`frontend/js/automations/plugins/spector.js`: 2.178 L)
  - 17 migrações SQLite (`v006`–`v018` e `v023`–`v026`)
  - 37 arquivos de teste em `tests/spector/`
- **Ambiente:**
  - Python `3.12.11` (`.venv`)
  - Binários presentes: `/usr/bin/chromium`, `/usr/bin/google-chrome-stable`, `/usr/bin/uv`
  - `browser-use==0.13.11`: **ainda não declarado/instalado** em `pyproject.toml` / `.venv`
  - Opcionais ausentes em `.venv`: `duckdb`, `pyarrow`, `rapidfuzz`, `selectolax`, `trafilatura`, `playwright` (fallbacks Python puro/SQLite já existem onde aplicável)
- **Baseline de testes:**
  - `tests/spector/google_places/`: **15 passed** (controlador Zero-Cost sólido e reaproveitável).
  - Suíte legada `tests/spector/test_*_f08..f19.py`: erros pré-existentes de fixtures por drift na contagem de migrações (`ALL_MIGRATIONS`).
  - `tests/spector/test_spector_free_providers.py`: falha pré-existente em `backend/infrastructure/models/inference_runtime.py:131` (`AttributeError: 'LiteLLMAdapter' object has no attribute 'unload'`, arquivo já sujo por trabalho paralelo no repositório).

---

## 3. Matriz Manter / Refatorar / Remover

### 3.1 Manter e Estender (Core Reutilizável)

| Módulo / Arquivo | Referência | Papel no Novo SPECTOR |
| --- | --- | --- |
| `backend/spector/billing/google_places/*` | `sku_catalog.yaml`, `policies.py`, `sku_resolver.py`, `zero_cost_gateway.py`, `quota_manager.py`, `quota_repository.py`, `usage_ledger.py`, `billing_cycle.py`, `rate_limiter.py`, `financial_circuit_breaker.py`, `reconciliation.py` | Controlador Zero-Cost da Places API (New): 15 SKUs, margem 5%, ciclo PT (`America/Los_Angeles`), reserva atômica `BEGIN IMMEDIATE`, ledger imutável e circuit breaker financeiro. |
| `backend/spector/providers/google_places/*` | `field_masks.py`, `provider.py`, `quota_router.py`, `request_planner.py`, `transport.py` | Fonte primária de descoberta e avaliações disponíveis (estender na S2). |
| `backend/spector/providers/brasilapi.py`, `cnpj_local.py` | `brasilapi.py:14-257`, `cnpj_local.py:45-509` | Inteligência Econômica/Cadastral (CNPJ). **Pré-requisito S1:** extrair helpers importados de `enrichment.py` (`brasilapi.py:10`, `cnpj_local.py:23`). |
| `backend/spector/business/{schemas,evidence,normalization,entity_resolution,benchmark}.py` | `schemas.py:14-119`, `evidence.py:19-386`, `normalization.py`, `entity_resolution.py:98-559`, `benchmark.py:68-172` | Modelo epistêmico (7 `FieldStatus`), proveniência/confiança, normalização PT-BR (fallback Levenshtein sem `rapidfuzz`), resolução determinística de entidades e scaffolding de benchmark. |
| `backend/spector/digital/{quick_scan,deep_scan,lighthouse,accessibility,technology_detection}.py` | `quick_scan.py:81-394`, `deep_scan.py:31-150`, `lighthouse.py:27-111`, `accessibility.py:32-168`, `technology_detection.py:40-56` | Submódulo técnico de auditoria de site dentro do pilar **Digital Intelligence**. |
| `backend/spector/infrastructure/{telemetry,source_policy,quota_manager,rate_limiter}.py` | `telemetry.py:11-135`, `source_policy.py:15-32` | Telemetria thread-safe com redação de segredos e política de fontes. |
| `backend/spector/services.py` | `services.py:48-112` | `ServiceCatalog` versionado e imutável em SQLite (remover filtro `campaign_id` em `L101,110-112`). |
| `backend/spector/security.py` | `security.py:84-343` | SSRF (`validate_public_url`), `redact_secrets`, `sanitize_untrusted_text`, `build_untrusted_prompt_block` e RBAC (remover import de `policies.py` em `L19` e acoplamento LGPD de outreach em `L345-481`). |
| `backend/spector/analytics.py` | `analytics.py:30-138` | Manter `record_span`, `trace_timeline` e `_usage_by_provider` (remover imports `Campaign`/`CampaignNotFound` em `L13-14` e métricas legadas em `L140-284`). |
| `backend/spector/inference.py` | `inference.py:58-129` | Wrapper central de LLM (`SpectorInference.run` → `InferenceRuntime.infer`) com `free_models_only` e fallback chain. |
| `backend/spector/runtime.py` | `runtime.py:1-718` | `SpectorBIRuntime` (já possui **zero imports** da camada legada de outreach/campanhas). |

### 3.2 Refatorar / Substituir

| Módulo / Arquivo | Referência | Escopo da Refatoração |
| --- | --- | --- |
| `backend/spector/models.py` & `repository.py` | `models.py:20-214`, `repository.py:19-243` | Podar modelos e `TABLES`/`LINKS` legados (`Campaign`, `Contact`, `OutreachDraft`, `Conversation`, `ConversationMessage`, `Handoff`, `ProblemHypothesis`, `LeadQualification`); manter `Company`, `Evidence`, `Service`, `ServiceVersion`; adicionar novos modelos BI (Pain, Benchmark, Dossier, InvestigationSession). |
| `backend/spector/business/{discovery,enrichment_engine,opportunity,scoring}.py` | `discovery.py:107-512`, `enrichment_engine.py:146-456`, `opportunity.py:20-409`, `scoring.py:30-305` | Remover adaptadores OSM/SearXNG e premissas agency-only ("criar site"); reconstruir em torno das 4 dimensões de inteligência, Pain Intelligence, Opportunity Score (20/20/10/20/20/10), Service Catalog e Pricing Engine. |
| `backend/spector/views.py` & `urls.py` | `urls.py:61-120` (58 rotas) | Manter/refatorar **30 rotas** (descoberta/BI/dossiê/catálogo/cotas/SSE/export/config/auth/traces/LGPD) e remover **28 rotas** legadas (`whatsapp/*`, `outreach/send`, `panel`, `campaigns/*`, `approvals/*`, `channels/*/webhook`, `handoffs/*`). Remover `_ensure_manual_campaign` e queries legadas em `_build_overview_payload` (`views.py:1036-1240`) e `companies_lookup` (`views.py:1941-2009`). |

### 3.3 Remover na Fase 2

1. **Camada legada de Outreach / WhatsApp / CRM (~5,5k LOC):**
   - `backend/spector/campaigns.py`, `channels.py`, `conversations.py`, `approvals.py`, `handoff.py`, `policies.py`
   - `services/spector-whatsapp-bridge/`, `scripts/start-spector-whatsapp.sh`, `data/spector-whatsapp-auth/`
2. **Buscadores redundantes e motores legados F06–F12 (~4,6k LOC):**
   - `backend/spector/enrichment.py` (2.382 L: `MapsBusinessConnector` OSM/Overpass/Nominatim, `GoogleMapsWebConnector`, `CorporateEnrichmentService`) — **Pré-requisito obrigatório antes da exclusão:** mover `BRAZILIAN_STATES`, `normalize_uf`, `normalize_cnpj`, `is_valid_cnpj`, `format_cnpj`, `extract_cnpjs_from_text`, `is_social_or_directory_url`, `_BLOCKED_WEB_DOMAINS`, `_DIRECTORY_DOMAINS` e `_RE_PHONE_BR` para `backend/spector/business/normalization.py` (ou módulo utils compartilhado), pois `brasilapi.py`, `cnpj_local.py`, `business/normalization.py`, `business/discovery.py` e `business/enrichment_engine.py` dependem deles.
   - `backend/spector/discovery.py`, `research.py`, `problem_detection.py`, `qualification.py`, `strategy.py`, `dossier.py`
   - `OSMProviderAdapter` e `SearXNGProviderAdapter` (`backend/spector/business/discovery.py:194-320`)
   - Acoplamento `SearchConnector` em `WebEnrichmentEngine._run_search` (`backend/spector/business/enrichment_engine.py:390-405`)
   - `backend/spector/agents.py` (avaliar remoção assim que a coleta for 100% determinística e o LLM for invocado apenas via `SpectorInference`)
3. **Preservar fora do escopo:** **NÃO** tocar em `backend/research_runtime/*` nem `backend/research.py` (compartilhados com o Research Lab do OROS).

---

## 4. Acoplamentos Externos e Riscos Mapeados

### 4.1 Acoplamentos fora de `backend/spector/`
- **Atenção a arquivos sujos no working tree (`OROS-20261221-001` e outros):**
  - `backend/app/bootstrap.py:42-59, 932-1010, 1076-1091` (sujo) — instancia os 16 serviços `spector_*` e importa camada legada.
  - `backend/app/lifecycle.py:73-88, 133-148` (sujo) — guarda os 16 atributos `spector_*` em `OrosApplication`.
  - `backend/urls.py:42` (sujo) — monta `api/spector/`.
  - `backend/core/model_router.py:241` (sujo) — fallback `cfg.spector.openai_model`.
  - `backend/infrastructure/persistence/migrations/__init__.py` (sujo) — registra `v006`–`v018` e `v023`–`v026`.
  - `frontend/js/store.js:43, 168-181` (sujo) — endpoint `/api/spector/overview` e projeto `spector-engine`.
  - `frontend/js/views/config.js:85, 96, 1519-1657, 1781-1814` (sujo) — aba `spector` (contém `auto_outreach`) e widget Google Places na aba `contas`.
- **Demais arquivos acoplados:** `backend/settings.py:20`, `backend/config/schema.py:13, 212-279, 434`, `backend/config/defaults/default.yaml:271-326`, `frontend/js/views/dashboard.js:1586, 1664-1667`.

### 4.2 Lacunas Críticas do Google Places Zero-Cost (Corrigir na S2)
1. **Sem `place_details`, `search_nearby` ou `enterprise_atmosphere` (reviews):** `field_masks.py:1-54`, `request_planner.py:22-108`, `quota_router.py:48-90` e `provider.py:67-146` cobrem apenas `text_search_*` sem `places.reviews`/`reviewSummary`/`editorialSummary`. Além disso, `zero_cost_gateway.py:72-73` bloqueia `enterprise_atmosphere` porque `config.requests.auto_fetch_reviews` inicia como `False` (`backend/config/schema.py:315`).
2. **Hardening financeiro e consistência:**
   - Corrigir `sku_id` inconsistente em `sku_catalog.yaml:207` (`text_search_enterprise`).
   - Aplicar `config.billing.block_on_billing_discrepancy` em `reconciliation.py:100-106` quando `external_exceeds_internal` ocorrer.
   - Persistir/endurecer `rate_limiter.py:15-17` (atualmente apenas em memória, reseta em restart).
   - Substituir defaults legados de fallback (`["searxng", "openstreetmap", ...]`) em `schema.py:323-325` e `sku_catalog.yaml:300-302` por `browser_use_maps_fallback`.
3. **Política de persistência (`business/evidence.py:45-53`, `repository.py:98`):** hoje `is_source_persistable("google_places", field)` retorna `False` para todos os campos exceto `place_id`, apagando atributos vindos do Google Places ao salvar. Na S2, manter dados brutos do Google Places ToS-safe (efêmeros / ancorados em `place_id`), mas permitir persistência limpa de sinais diagnósticos **derivados/agregados**, clusters de dor, scores e resumos de evidência.

### 4.3 Segurança de Migração (`v030_spector_opportunity_intelligence.py`)
> **Atualização (2026-12-21):** como a stack de WhatsApp/campanhas foi preservada para integração futura, a migração `v030` é **puramente aditiva** (nenhuma tabela ou trigger legado é removido).

- **Nunca** editar ou apagar migrações históricas já aplicadas (`v006`–`v018`, `v023`–`v026`).
- Criar nova migração progressiva `v030` que:
  1. Cria as novas tabelas BI persistentes: `spector_investigation_session`, `spector_pain_report`, `spector_pain_cluster`, `spector_competitor_benchmark`, `spector_opportunity_dossier`.
  2. Adiciona colunas estruturadas de precificação em `spector_service` (setup min/max, mensalidade min/max, `target_pain_keys_json`).

### 4.4 Conformidade e Regras Epistêmicas
- Respeitar permissões e termos de uso de cada plataforma (especialmente Google Maps, Reclame Aqui e redes sociais). **Nunca** contornar CAPTCHAs, bloqueios anti-bot ou login walls.
- Funcionalidades não verificadas devem ser classificadas como `DESCONHECIDO` (`FieldStatus.NOT_FOUND`/`UNAVAILABLE`), nunca como `AUSENTE`.
- Dados econômicos desconhecidos reduzem a certeza da qualificação, nunca são interpretados automaticamente como baixa capacidade financeira.

---

## 5. Plano Mestre em 3 Fases (Alinhado a S1–S9)

### Fase 1 — Auditoria Completa *(Concluída)*
- Inventário completo de backend, persistência/migrações, acoplamentos externos, API, frontend (`spector.js`, `dashboard.html`, `services.html`, `config.js`) e baseline de testes.
- Registro deste documento, da `ADR-0009` e das 3 fases em `.session-manager/TASKS.md`.

### Fase 2 — Refatoração Backend (`S1–S7, S9`)
- **S1 — Limpeza & Migração:** Extrair helpers de `enrichment.py` → remover buscadores redundantes e camada legada de outreach/WhatsApp/campanhas → limpar `bootstrap.py`, `lifecycle.py`, `urls.py`, `views.py`, `config` → criar `v030_spector_opportunity_intelligence.py`.
- **S2 — Google Places Free-Tier & Hardening:** Implementar `place_details`, `search_nearby` e `enterprise_atmosphere` (`reviews`/`reviewSummary`); corrigir `sku_catalog.yaml:207`, `reconciliation.py`, `rate_limiter.py`, fallback defaults e política de persistência ToS-safe.
- **S3 — `browser-use==0.13.11` Determinístico (sem IA):** Adicionar `browser-use==0.13.11` (versão fixada, sem upgrade) usando Chromium local (`BrowserSession` + `BrowserProfile` + Playwright/CDP) para: (a) fallback automático do Google Maps quando Google Places atingir limites/circuit breaker; (b) coletor único determinístico com perfis por segmento e orçamento rígido de passos/tempo/páginas (Site institucional, Google Maps reviews, Reclame Aqui, redes públicas, Consumidor.gov.br, Trustpilot/Tripadvisor, lojas de apps, concorrentes).
- **S4 — 4 Dimensões de Inteligência & Sufficiency Gate:** Unificar Digital, Customer, Economic (BrasilAPI/CNPJ local) e Competitive no `ResearchController`, com `OpportunitySufficiencyGate` determinístico para parada antecipada.
- **S5 — Pain Intelligence & `EvidenceValidator`:** Extração/normalização de relatos, deduplicação multi-fonte (`content_hash` + similaridade), ponderação de viés de plataformas de reclamação, avaliação nos 8 critérios (Frequência, Recência, Gravidade, Recorrência temporal, Corroboração, Resolução, Viabilidade tecnológica, Confiança) e classificação explícita de problemas fora do portfólio.
- **S6 — Opportunity Engine + Service Catalog + Opportunity Score:** Análise assistida por LLM (`SpectorInference` + `build_untrusted_prompt_block`) ligando dores e lacunas → causas prováveis (com ressalva operacional) → soluções do `ServiceCatalog`, ranqueadas pelo `Opportunity Score` determinístico (pesos iniciais: 20/20/10/20/20/10).
- **S7 — Pricing Engine + Commercial Strategy + API Dossiê:** Cálculo determinístico de implantação, mensalidade e potencial do 1º ano (`implantação + 12 × mensalidade`), qualificação econômica com incerteza explícita, `CommercialStrategy` assistida por LLM com validação anti-promessa e contratos REST/SSE finais.
- **S9 — Benchmark & Testes:** Testes unitários, integração e e2e cobrindo precisão, latência, consumo de tokens e garantia zero-cost do Google Places.

### Fase 3 — Reestruturação do Frontend (`S8` — Dual Surface)
- Remover toda a UI legada de WhatsApp/QR/outreach/campanhas de `spector.js`, `dashboard.html` e `config.js` (`auto_outreach`).
- Reestruturar **ambas** as superfícies (`frontend/js/automations/plugins/spector.js` + `backend/spector/dashboard.html` & `backend/spector/services.html`) com destaque para:
  - **Seção 7 — Dossiê Comercial (Resultado final de uma investigação):** cabeçalho (empresa, segmento/cidade, prioridade), Oportunidade (0–100 + breakdown ponderado da Seção 6), Maturidade Digital (0–100), Evidências, Perfil Econômico (Capital Social, Faturamento Anual "Não confirmado" quando ausente, Estrutura), Principais Dores com contagem de relatos, Diagnóstico com ressalva explícita de confirmação operacional, Solução Recomendada, Implantação / Mensalidade / Potencial 1º Ano e Estratégia de Abordagem.
  - **Seção 4 — Pain Intelligence (Classificação das dores):** cards de resumo (`Relatos analisados`, `Relatos negativos`, `Dores identificadas`), distribuição dos principais problemas, origem das evidências por plataforma, tabela de avaliação nos 8 critérios, indicadores de deduplicação/corroboração e marcação de problemas fora do portfólio.
  - **Complementos:** matriz de Benchmark Competitivo (Seção 5) com estados `Verificado` / `Ausente` / `Desconhecido` e badge vivo de status da cota Google Places Zero-Cost / fallback determinístico `browser-use 0.13.11` no cabeçalho.
