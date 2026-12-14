# SPECTOR — Inteligência Comercial Multifonte (Business Intelligence)

Documento técnico consolidado da evolução SPECTOR-BI (Fases I–V) e do controlador financeiro Google Places Zero-Cost (`SPECTOR-GP-01`..`GP-12`).

## 1. Arquitetura preservada

- **Sem runtime paralelo**: o pipeline BI reutiliza `backend/spector/` (`MapsBusinessConnector`, `GoogleMapsWebConnector`, `SpectorRepository`, `SpectorAnalytics`), `SQLiteDatabase`, `CredentialManager` e `NotificationManager` (OROS Pulse).
- **Entrada unificada**: `SpectorBIRuntime` ([runtime.py](file:///home/borges/dev/oros/backend/spector/runtime.py)) orquestra descoberta paralela, resolução de entidades, enriquecimento web e cadastral, verificação cruzada, Quick/Deep Scan, classificação de oportunidades e scoring progressivo via SSE.
- **Endpoints API**:
  - `POST /api/spector/bi/search`, `GET /api/spector/bi/search/<id>`, `GET /api/spector/bi/search/<id>/stream`, `POST /api/spector/bi/search/<id>/cancel`
  - `GET /api/spector/bi/export`, `GET /api/spector/bi/metrics`
  - `POST /api/spector/companies/<id>/deep-scan`
  - `GET /api/spector/google-places/quota`, `POST /api/spector/google-places/config`

## 2. Semântica de evidências e estados

Implementada em [schemas.py](file:///home/borges/dev/oros/backend/spector/business/schemas.py) e [evidence.py](file:///home/borges/dev/oros/backend/spector/business/evidence.py):

| Estado | Significado operacional |
| --- | --- |
| `VERIFIED` | Atributo validado por correspondência/identidade |
| `UNVERIFIED` | Encontrado, aguardando validação cruzada |
| `NOT_FOUND` | Pesquisado nas fontes aplicáveis e não localizado |
| `NOT_SEARCHED` | Ainda não pesquisado |
| `UNAVAILABLE` | Fonte indisponível no momento da verificação |
| `CONFLICTING` | Evidências divergentes preservadas para revisão |
| `ABSENCE_CONFIRMED` | Ausência sustentada após verificação multi-estágio documentada |

Campos vazios nunca são promovidos a inexistentes.

## 3. Motores implementados

- **Entity Resolution** ([normalization.py](file:///home/borges/dev/oros/backend/spector/business/normalization.py), [entity_resolution.py](file:///home/borges/dev/oros/backend/spector/business/entity_resolution.py)): normalização determinística BR, RapidFuzz (com fallback determinístico), separação de homônimos, vínculo `RELATED_BRANCH` matriz/filial e fila `AMBIGUOUS`.
- **Discovery Engine** ([discovery.py](file:///home/borges/dev/oros/backend/spector/business/discovery.py)): interpretação PT-BR, expansão automática de sinônimos por categoria, execução paralela com isolamento de falhas, paginação e cancelamento.
- **Web Enrichment** ([enrichment_engine.py](file:///home/borges/dev/oros/backend/spector/business/enrichment_engine.py)): geração determinística de queries, JSON-LD/Schema.org, Trafilatura, diferenciação telefone fixo vs WhatsApp verificado, detecção de CAPTCHA sem tentativa de contorno.
- **Inteligência Cadastral CNPJ** ([cnpj_local.py](file:///home/borges/dev/oros/backend/spector/providers/cnpj_local.py), [brasilapi.py](file:///home/borges/dev/oros/backend/spector/providers/brasilapi.py)): DuckDB + Parquet quando disponíveis e fallback SQLite/APIs públicas; remoção de PII desnecessária (ex.: CPF de sócios mascarado) e proibição de inferência de faturamento ou quadro de funcionários.
- **Digital Presence & Opportunities & Scoring** (`backend/spector/digital/*`, [opportunity.py](file:///home/borges/dev/oros/backend/spector/business/opportunity.py), [scoring.py](file:///home/borges/dev/oros/backend/spector/business/scoring.py)): Quick Scan vs Deep Scan (Lighthouse/axe-core quando disponíveis com degradação graciosa), 9 classificações orientadas a evidências com regras determinísticas invioláveis (`apply_semantic_safety_rules`) e pontuação comercial separada da cobertura de informações.

## 4. Google Places Zero-Cost Controller (`R$ 0,00`)

- Catálogo oficial com **15 SKUs** em [sku_catalog.yaml](file:///home/borges/dev/oros/backend/spector/billing/google_places/sku_catalog.yaml) e margem de segurança de **5%** (`safety_margin_percent: 5`, `allow_paid_overage: false` imposto no backend).
- **Gateway obrigatório** ([zero_cost_gateway.py](file:///home/borges/dev/oros/backend/spector/billing/google_places/zero_cost_gateway.py)): proíbe `X-Goog-FieldMask: *` e campos desconhecidos, reserva unidades atomicamente em SQLite WAL antes do envio ([quota_manager.py](file:///home/borges/dev/oros/backend/spector/billing/google_places/quota_manager.py)), aplica fuso `America/Los_Angeles`, circuit breaker e reconciliação fail-closed.
- `google_places.enabled` e `google_places.licensing_authorized` permanecem `false` por padrão até confirmação contratual.
- Exportação e persistência removem atributos exclusivos do Google Places (preservando apenas `place_id`), conforme [source_policy.py](file:///home/borges/dev/oros/backend/spector/infrastructure/source_policy.py).

## 5. Segurança, LGPD e Observabilidade (`BI-14`)

- **SSRF & Conteúdo não confiável** ([security.py](file:///home/borges/dev/oros/backend/spector/security.py)): validação de IPs privados/loopback/link-local e bloqueio de redirecionamentos inseguros; sanitização anti prompt-injection e redação de segredos (`sk-...`, `AIza...`, tokens e `Bearer`).
- **Métricas coletadas** ([telemetry.py](file:///home/borges/dev/oros/backend/spector/infrastructure/telemetry.py)):
  `spector.search.duration`, `spector.discovery.first_result_latency`, `spector.providers.requests`, `spector.providers.errors`, `spector.providers.latency`, `spector.enrichment.coverage`, `spector.entity_resolution.conflicts`, `spector.opportunity.false_positives`, `spector.website_scan.duration`, `spector.llm.tokens`, `spector.api.quota_used`, `spector.api.estimated_cost`.

## 6. Limitações conhecidas

- No ambiente atual da `.venv`, pacotes opcionais pesados (`rapidfuzz`, `duckdb`, `pyarrow`, `selectolax`, `playwright`, `lighthouse`/`chromium`) não estão instalados; os fallbacks determinísticos do Python padrão permanecem ativos e reportam capacidades/indisponibilidade explicitamente.
- Os testes de regressão e o benchmark de 50 empresas em Catalão/GO executados nesta entrega validam comportamento determinístico com transporte simulado offline; validações com internet real (OSM/SearXNG/Receita/Sites reais) devem ser executadas manualmente em ambiente conectado antes de uso em produção.
