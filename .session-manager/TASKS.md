# Tasks

<!-- Session Manager task records. Markdown is authoritative. -->

## Active

- Nenhuma tarefa SPECTOR-BI ativa em código offline; resta apenas validação manual em execução real com internet/browser e instalação opcional de dependências (`duckdb`, `pyarrow`, `rapidfuzz`, `selectolax`, `playwright`, `lighthouse`).

### VOICE-VAL-01 — Validação real e visual do Voice Manager
- Status: blocked
- Created: 2026-12-11
- Updated: 2026-12-11
- Objective: Confirmar áudio local/remoto e a aba Config fora dos mocks.
- Acceptance criteria:
  - [x] Piper real sintetiza WAV e chunks PCM no caminho realtime
  - [x] Edge real sintetiza MP3 e transmite chunks com monitor
  - [x] API local retorna `active_voice_config` alinhada à seleção
  - [ ] Inspeção visual da aba Config no navegador
- Target files: `backend/voice_manager/adapters.py`, `tests/voice_manager/test_adapters.py`, `frontend/js/views/config.js`
- Progress: Piper 2,15 s/39 chunks PCM; Edge MP3 e 19 chunks. Streaming Edge tenta de novo antes do primeiro chunk e cancela prontamente.
- Evidence: validação anterior registrou Piper WAV/PCM, Edge MP3/chunks e GET `/api/voice/config` HTTP 200; auditoria 2026-12-11 repetiu `tests/voice_manager/ tests/speech/` dentro de uma suíte focada de 126 testes, todos aprovados. Inspeção visual segue sem evidência.
- Blockers: Ferramenta de navegador retornou “browser access host is unavailable”; inspeção visual não concluída.
- Next action: Abrir a aba Config no navegador da máquina e conferir voz/rate exibidos e mudança sem reiniciar.

### OROS-F27 — [Etapa 2.7 · Whisper & Voz] Modularização ASR, Correção Contextual e Benchmark WER
- Status: blocked
- Created: 2026-12-02T14:20:00-03:00
- Updated: 2026-12-09
- Objective: Modularizar `backend/voice.py` em `backend/speech/`, configurar vocabulário/pós-correção/gate e validar ganho de WER sobre Whisper Base em dataset real.
- Acceptance criteria:
  - [x] 2.7.1 Modularizar `backend/speech/` preservando compatibilidade com `backend/voice.py` (`E2-10`)
  - [x] 2.7.2 Vocabulário YAML, pós-correção não-alucinatória e gate por baixa confiança
  - [ ] 2.7.3 Medir WER, termos-chave, latência e correções incorretas (`base` vs `small`) em gravações reais
- Progress:
  - Modularização `backend/speech/`, benchmark sintético Piper (18 amostras) e integração `InferenceManager` concluídos.
- Evidence:
  - [fase-2-7-validation.md](notes/fase-2-7-validation.md); `tests/speech/` (`10 passed`); Piper sintético: WER `0.2426` -> `0.1541`, recall `14/22` -> `19/22`, erros `0/18`.
  - Auditoria 2026-12-11: `tests/speech/` passou na suíte focada; `tests/benchmarks/corpus_manifest_v2.json` declara `pending_operator_recordings`, sem evidência de corpus humano autorizado.
- Blockers:
  - Aguardando corpus de gravações reais autorizadas do operador (`E2-09`/`E2-10`).
- Next action: Rodar `HF_HUB_OFFLINE=1 .venv/bin/python tests/benchmarks/benchmark_whisper_f27.py --manifest <caminho>` com gravações reais e fechar Decisão #5.

## Backlog

- OKE F0 e F1 concluídas em `docs/knowledge-ecosystem/TASKS.md`; F1 validada em PostgreSQL isolado (10 testes Core + 53 regressões), backups/restaurações SQLite verificados. F2–F7 pendentes; próximo passo OKE-KNOW-001 e OKE-LIB-001.

### OROS-LLM-00–08 — Reconciliação de aceite (auditoria 2026-12-11)
- Status: partial; os nove registros arquivados dizem `completed`, mas todos os critérios continuam desmarcados. Histórico preservado em [OROS-LLM-20261211.md](archive/OROS-LLM-20261211.md).
- OROS-LLM-00: quatro documentos existem; validação pelo operador não comprovada. Documentos contêm contagens/estado anteriores à migração.
- OROS-LLM-01: criptografia e CRUD em SQLite passam testes unitários; cadastro pela interface falha porque GET e POST compartilham a mesma rota e a view GET vence. Reinício/UI completa não comprovados.
- OROS-LLM-02/03: registry e adaptador LiteLLM existem, mas runtime só seleciona `openai`, `local`, `llama_cpp`; nenhum teste cloud real. Catálogo cloud não integrado; resposta LiteLLM omite `profile` obrigatório.
- OROS-LLM-04: health, quotas, circuit breaker e selector passam testes isolados; seleção do `DefaultModelRouter` não os chama. `QuotaManager.record_usage` chama método ausente em `ConsumptionManager`.
- OROS-LLM-05: fragmentos/contexto persistem em teste isolado; `ExecutionManager` é apenas memória e `RecoveryManager.verify_tool_result` retorna sempre `None`. Continuidade/falha real não comprovadas.
- OROS-LLM-06: routers STT/TTS e Voice Manager existem; integração com fluxo LLM e fallback STT cloud em sessão real não comprovados. Evidência de voz selecionada é local/testes; inspeção visual pendente em VOICE-VAL-01.
- OROS-LLM-07: quatro seções visuais existem; cadastro de provedor/credencial e edição de modelos não funcionam de ponta a ponta. Saúde/uso não mostram quota operacional do provedor.
- OROS-LLM-08: `backend/evolution/` tem rollback validado em 16 testes próprios; 14 critérios finais, etapas Shadow→Production e rollback específico da migração LLM sem evidência.
- Evidence: 126 testes focados (`tests/intelligence`, adaptador, voz, Spector F07) e 16 de evolução passaram nesta auditoria; são verificações locais, não aceite integrado LLM.
- Next action: revisão deste relatório antes de qualquer implementação.

## Completed

### SPECTOR-BI-13..14 — Fase V: Validação, Segurança, Observabilidade e Benchmark
- Status: completed (suíte offline verificada; benchmark conectado com internet real pendente de janela online)
- Created: 2026-12-14
- Updated: 2026-12-14
- Objective: Suíte E2E com os 15 casos obrigatórios e benchmark Catalão 50 empresas (`BI-13`), telemetria 12 métricas `/api/spector/bi/metrics`, `SourcePolicy`, proteção SSRF/prompt/AIza e docs (`BI-14`).
- Target files: `backend/spector/infrastructure/{__init__,telemetry,source_policy,rate_limiter,quota_manager}.py`, `backend/spector/{security,runtime,urls,views}.py`, `backend/spector/business/benchmark.py`, `docs/spector/BUSINESS_INTELLIGENCE.md`, `tests/spector/{test_business_e2e,test_benchmark_catalao}.py`
- Evidence: `test_business_e2e.py` + `test_benchmark_catalao.py` (`16 passed`, 50/50 Catalão offline, 0 falsos positivos), suíte Fases I–IV + `google_places/` + Frontend v2 (`63 passed`), `tests/unit/` + `test_guardian.py` + `test_context.py` (`33 passed`), `node --check`/`node --test` (`3/3`), `git diff --check` limpo.

### SPECTOR-BI-11..12 & GP-07 — Fase IV: Orquestração, Streaming SSE e Interface/Config
- Status: completed
- Created: 2026-12-14
- Updated: 2026-12-14
- Objective: Runtime progressivo com 14 eventos SSE e cancelamento (`BI-11`), cards ricos com painel de evidências/Deep Scan/exportação sem dados restritos (`BI-12`) e painel Google Places Zero-Cost + OROS Pulse (`GP-07`).
- Target files: `backend/spector/runtime.py`, `backend/spector/{urls,views}.py`, `backend/config/{schema.py,defaults/default.yaml}`, `frontend/js/automations/plugins/spector.js`, `frontend/js/views/config.js`
- Evidence: `test_bi_runtime_streaming.py` (`3 passed`), regressão Fases I–III (`45 passed`), `node --check`, `node --test tests/frontend/*.mjs` (`3/3`), `git diff --check` limpo.

### SPECTOR-BI-08..10 — Fase III: Presença Digital, Oportunidades e Lead Scoring
- Status: completed
- Created: 2026-12-14
- Updated: 2026-12-14
- Objective: Auditoria digital Quick/Deep Scan (`BI-08`), motor de oportunidades com regras de segurança semântica (`BI-09`) e ranking reproduzível separando cobertura de score (`BI-10`).
- Target files: `backend/spector/digital/{quick_scan,deep_scan,lighthouse,accessibility,technology_detection,website_discovery}.py`, `backend/spector/business/{opportunity,scoring}.py`
- Evidence: `test_digital_presence.py` + `test_opportunities.py` + `test_lead_scoring.py` (`5 passed`) + regressão Fases I–II/Frontend v2 (`45 passed` total), `git diff --check` limpo.

### SPECTOR-BI-04..07 & GP-01..12 — Fase II: Descoberta, Enriquecimento, CNPJ e Google Places Zero-Cost
- Status: completed (`GP-07` UI programado na Fase IV)
- Created: 2026-12-14
- Updated: 2026-12-14
- Objective: Discovery multifonte paralelo (`BI-04`), Web Enrichment por regras (`BI-07`), CNPJ DuckDB/SQLite+BrasilAPI (`BI-06`), Google Places isolado (`BI-05`) e Zero-Cost Controller completo (`GP-01..12`).
- Acceptance criteria:
  - [x] Discovery paralelo com sinônimos PT-BR, isolamento de falhas, paginação e cancelamento (`BI-04`)
  - [x] Web Enrichment determinístico com Schema.org, validação de domínio, SSRF e bloqueio de CAPTCHA (`BI-07`)
  - [x] CNPJ local + BrasilAPI/MinhaReceita sem inferir faturamento/funcionários nem expor CPF (`BI-06`)
  - [x] 15 SKUs, FieldMask Intelligence, reserva atômica (10k concorrentes), `America/Los_Angeles`, reconciliação e fail-closed (`BI-05`, `GP-01..12`)
- Target files: `backend/spector/business/{discovery,enrichment_engine}.py`, `backend/spector/providers/{brasilapi,cnpj_local}.py`, `backend/spector/billing/google_places/*`, `backend/spector/providers/google_places/*`, `v026_spector_google_places_quota.py`
- Evidence: `test_discovery.py` + `test_web_enrichment.py` + `test_cnpj_intelligence.py` + `tests/spector/google_places/` (`24 passed`, incluindo 10.000 reqs concorrentes) + regressão Fase I/Frontend v2 (`55 passed` total), `git diff --check` limpo.

### SPECTOR-BI-01..03 — Fase I: Auditoria, Semântica de Evidências e Entity Resolution
- Status: completed
- Created: 2026-12-14
- Updated: 2026-12-14
- Objective: Mapear arquitetura SPECTOR/causa do falso positivo Letícia Rufino (`BI-01`), implementar contrato por atributo com 7 estados e migração `v025` (`BI-02`) e Entity Resolution Engine (`BI-03`).
- Acceptance criteria:
  - [x] Auditoria documentada e causa raiz da Letícia Rufino identificada (`notes/spector-bi-audit.md`)
  - [x] Contrato `FieldAttribute`/`FieldStatus` (7 estados), confiança determinística, conflitos e filtro de persistência por licença (`v025`)
  - [x] `EntityResolver` com normalização BR, separação de homônimos/filiais e fila de ambiguidade
  - [x] Regressão Letícia Rufino validada (descoberta em fonte independente + `UNAVAILABLE` sem falso positivo `OFERTAR SITE`)
- Target files: `backend/spector/business/{schemas,evidence,normalization,entity_resolution}.py`, `backend/spector/{models,repository,enrichment,views}.py`, `backend/infrastructure/persistence/migrations/v025_spector_business_evidence.py`
- Evidence: `test_evidence_model.py` + `test_entity_resolution.py` + `test_maps_enrichment_flow.py` (`28 passed`), `test_frontend_v2_official.py` (`3 passed`), `git diff --check` limpo.

### SPECTOR-MAPS-01 — Redesign Spector Maps/CNPJ + Filtros Geo + Oferta de Site
- Status: completed
- Created: 2026-12-14
- Updated: 2026-12-14
- Objective: Busca Maps gratuita + CNPJ/Receita, filtros Regional/Estadual/Federal, verificação ativa de site + boas avaliações ("Lista para Oferecer") e novo layout Automations.
- Acceptance criteria:
  - [x] Conectores gratuitos (`google_maps_places` OSM/Overpass + `google_maps_web`) + enriquecimento BrasilAPI/CNPJa/ReceitaWS (`v023`) e site/avaliações (`v024`)
  - [x] Filtros Regional/Estadual/Federal + Modo Oferta (`min_rating`, `website_filter`, `only_offer_eligible`, `offer_list`)
  - [x] Hub Automations com cards + drawer lateral inline + tela cheia top-bar (`Busca e Execução` | `Eventos` | `Indicadores`) e pitch WhatsApp
- Evidence: `tests/spector/test_maps_enrichment_flow.py` (9/9), `tests/integration/test_frontend_v2_official.py` (3/3), `tests/spector/test_research_f07.py` (9/9), `tests/spector/test_operational_api.py -k "whatsapp or manual_discovery"` (2/2), `node --check` aprovados.
- Next action: inspeção visual no navegador e validação em execução real com internet.

- `SPECTOR-VAL-01` (F07 real, [F07_LIVE_VALIDATION.md](../docs/spector/F07_LIVE_VALIDATION.md)), `OROS-ADAPT-01–06` ([OROS-ADAPT-20261211.md](archive/OROS-ADAPT-20261211.md)), `VOICE-F01–F10` ([VOICE-A-20261211.md](archive/VOICE-A-20261211.md)), `OROS-UI-DASH-LAYOUT`, `OROS-UI-V2-01` e 51 tarefas anteriores em [TASKS-202612.md](archive/TASKS-202612.md).
