# Auditoria Técnica — SPECTOR-BI-01

Data: 2026-12-14

## 1. Endpoints de busca e operação (`backend/spector/urls.py`)
- `/api/spector/discovery/sources` (`GET`), `/api/spector/discovery/run` (`POST`)
- `/api/spector/companies/<company_id>/enrich` (`POST`), `/api/spector/enrich` (`POST`)
- `/api/spector/overview` (`GET`), `/api/spector/config` (`GET`/`POST`), `/api/spector/location/detect` (`GET`)
- `/api/spector/campaigns/<campaign_id>/events` (`GET` SSE snapshot)
- `/api/spector/campaigns/<campaign_id>/opportunities/<company_id>` (`GET` dossiê 6 seções)
- Demais rotas preservadas: `campaigns`, `approvals`, `channels/<channel>/webhook`, `handoffs`, `services`, `metrics`, `traces/<trace_id>`, `contacts/<contact_id>/erase`.

## 2. Provedores e conectores existentes
- `MapsBusinessConnector` (`google_maps_places` em `backend/spector/enrichment.py:649`): Nominatim (`limit=5`, menor bbox / `class=place`) + Overpass API com failover entre 4 mirrors (`overpass.openstreetmap.fr`, `maps.mail.ru`, `overpass-api.de`, `overpass.kumi.systems`).
- `GoogleMapsWebConnector` (`google_maps_web` em `backend/spector/enrichment.py:960`): usa `web_search` governado (`ToolRegistry` -> `SearchConnector` em `backend/research_runtime/connectors.py` via SearXNG `127.0.0.1:8081` -> Tavily -> DDG) com filtro anti-diretórios (`is_non_business_listing`).
- `WebSearchConnector` (`web_search` em `backend/spector/discovery.py:63`): wrapper governado para `web_search`.
- `CorporateEnrichmentService` (`backend/spector/enrichment.py:1098`): consulta BrasilAPI -> CNPJa -> ReceitaWS, sinais web (`web_search`/`web_extract`) e probe HTTP (`_probe_website_active`).
- `ResearchEngine` (`backend/spector/research.py:98`): coleta claims estruturados e extração web para pesquisa F07.

## 3. Causa raiz do falso positivo "Letícia Rufino Arquitetura Design"
1. `CorporateEnrichmentService.verify_company_website` (`backend/spector/enrichment.py:1468-1550`): quando o OSM não informa `website` (ex.: `Letícia Rufino Interior Design`), executa apenas uma consulta rígida com aspas exatas (`"{name}" {loc} site oficial`). Se o nome comercial variar (`Interior Design` vs `Arquitetura Design`) ou a busca retornar vazio, retorna incondicionalmente `website_status = "no_website"` (ou `"social_only"`).
2. `CorporateEnrichmentService._web_search` (`backend/spector/enrichment.py:1125-1161`): captura exceções e retorna `[]`, além de aplicar circuit breaker (`consecutive_empty >= 4`) e `offline_mode == "strict"` retornando `[]` sem distinguir fonte indisponível de ausência de resultado.
3. `CorporateEnrichmentService._probe_website_active` (`backend/spector/enrichment.py:1437-1466`): converte `httpx.RequestError`/timeout em `False`, classificando instabilidade de rede como `broken_website`.
4. `evaluate_offer_eligibility` (`backend/spector/enrichment.py:547-579`) e `frontend/js/automations/plugins/spector.js:762-774` tratam `no_website`, `social_only` e `broken_website` como `offer_eligible = True` (`OFERTAR SITE`).

## 4. Modelo de dados, paralelismo, streaming e cache
- `Company` (`backend/spector/models.py:36-75`): possui apenas atributos planos e `source_status`/`enrichment_status` globais, sem estado, confiança ou evidência por atributo. Tabelas `spector_evidence` e `spector_research_claim` existem como registros auxiliares.
- `discovery_run` (`backend/spector/views.py:1359-1385`): executa `discovery.execute_next()` e `enrich_batch()` sequencialmente de forma síncrona dentro da requisição HTTP.
- `campaign_events_stream` (`backend/spector/views.py:504-522`): realiza replay pontual de `spector_opportunity_event`, sem streaming progressivo durante descoberta/enriquecimento.

## 5. Componentes reutilizáveis do OROS / SPECTOR
- `SpectorRepository` + `spector_record_history` (`backend/spector/repository.py`)
- `backend/spector/security.py` (`validate_public_url`, `redact_secrets`, `sanitize_untrusted_text`, `build_untrusted_prompt_block`, RBAC, LGPD)
- `validate_public_http_url` (`backend/tools/web/web_tools.py`)
- `SpectorAnalytics` (`spector_trace_span` em `backend/spector/analytics.py`)
- `CampaignManager` (`spector_opportunity_event` em `backend/spector/campaigns.py`)
- `SearchConnector` (SearXNG em `backend/research_runtime/connectors.py`)
- `CredentialManager` (`backend/intelligence/credentials/manager.py`) e `ConsumptionManager` (`backend/infrastructure/models/consumption.py`)

## 6. Baseline de testes e dependências do ambiente
- `tests/spector/test_maps_enrichment_flow.py`: **16 passed**.
- Suíte legada `tests/spector/` (F01–F20): apresenta falhas/erros pré-existentes por drift nas fixtures (`ALL_MIGRATIONS` atual possui 24 migrações vs `range(1, 19)` hardcoded e `SpectorConfig.enabled=True` por padrão).
- Pacotes Python ausentes no `.venv` para fases futuras: `rapidfuzz`, `duckdb`, `pyarrow`, `selectolax`, `playwright`; binários ausentes: `lighthouse`, `chromium`/`google-chrome` (`node` e `npm` presentes).
