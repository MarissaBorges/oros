# Tasks

<!-- Session Manager task records. Markdown is authoritative. -->

## Active


### OROS-20261222-009 — OROS Events Cinematic Phase G5.1 — Spector Opportunity Intelligence V2 (Radar Genesis)
- Status: in_progress (A CONFIRMAR)
- Created: 2026-12-22T20:16:38-03:00
- Updated: 2026-12-22T20:20:00-03:00
- Objective: Integrar `spector_prospecting` usando `OROS_DESIGN_SPEC/OROS_Spector_Opportunity_V2.html` (Radar Genesis), briefing read-only sobre SQLite do Spector e catálogo de 13 módulos cinematográficos (sem iniciar G6)
- Acceptance criteria:
  - [x] `backend/spector/briefing.py` (`build_spector_briefing`, `build_spector_narration` determinística, zero LLM, zero chamadas externas/Google Places, zero mutações)
  - [x] `event_runner.py` usa briefing read-only por padrão em `spector_prospecting` (preservando `execute_live=True` e `spector_prospecting_runner` para execuções autônomas explícitas e testes S9)
  - [x] `spector-opportunity.js` + CSS `.evt-spector*` + catálogo atualizado para 13 módulos (`CINEMATIC_MODULE_IDS`)
  - [x] `OROS_DESIGN_SPEC/` intacto; G1–G5 e G5.1 mantidos como **A CONFIRMAR**
  - [ ] Homologação visual humana em navegador (`1920x1080`)
- Evidence:
  - `node tests/frontend/test_event_presentation.mjs`: **22 passed** (incluindo fix de `toNumOrNull` para não converter `null` em `0`).
  - `git diff --check` e `git diff --name-only OROS_DESIGN_SPEC/`: exit 0.
- Target files: backend/spector/briefing.py, backend/events/event_runner.py, frontend/js/scenes/spector-opportunity.js, frontend/js/event-scene-manager.js, frontend/js/event-presentation.js, frontend/css/event-presentation.css, tests/events/test_cinematic_phase_g5_1.py, tests/frontend/test_event_presentation.mjs, docs/OROS_EVENTS_CINEMATIC_PHASE_G5_1_SPEC.md, docs/OROS_EVENTS_CINEMATIC_PHASE_G5_1.md
- Next action: Reiniciar `oros-server`, dar `Ctrl+Shift+R` e homologar G1–G5.1; não iniciar G6 automaticamente.


### OROS-20261222-008 — OROS Events Cinematic Phase G5 — Harmonic Universe V1.2 & Cortex V1.1 Living Mind
- Status: in_progress (A CONFIRMAR)
- Created: 2026-12-22T19:20:00-03:00
- Updated: 2026-12-22T19:25:00-03:00
- Objective: Integrar Harmonic Universe V1.2 (sem Orbit) e Cortex V1.1 Living Mind ao Scene Registry com transporte SSE incremental, controles autorizados via ExecutionGateway e interface Cortex somente leitura (sem iniciar G6)
- Acceptance criteria:
  - [x] `music-harmonic.js` (V1.2, `hybrid`/`resonance`/`frequency`/`spectrum`, zero `Orbit`, SSE `/api/events/music/stream`, controles via `/api/events/music/control` → `ExecutionGateway`, sem espectro falso, sem autoplay, sem parar reprodução ao fechar)
  - [x] `cortex-living-mind.js` (V1.1, 3D, 9 regiões reais do `CortexProjectionService`, SSE `/api/observability/events/stream`, deduplicação e `resync_required`, estritamente read-only)
  - [x] G1–G5 mantidos como **A CONFIRMAR**; `OROS_DESIGN_SPEC/` intacto; diagnósticos OAuth (`_SAFE_CALLBACK_ERRORS` e `standard_tier_not_confirmed`) preservados
  - [ ] Homologação física/visual humana em navegador (`1920x1080`) com PipeWire/MPRIS2 local
- Evidence:
  - `DJANGO_SECRET_KEY=phase_g5_verify timeout -k 10s -s INT 180s .venv/bin/python -m pytest tests/events/ tests/integrations/ tests/contracts/test_integrations.py -q --tb=short -o faulthandler_timeout=30`: **137 passed in 14s** (incl. `test_cinematic_phase_g5.py` e testes OAuth).
  - `node tests/frontend/test_event_presentation.mjs`: **21 passed in 54ms**.
  - `node --check` (`music-harmonic.js`, `cortex-living-mind.js`, `event-presentation.js`), `git diff --check`, `git diff --name-only OROS_DESIGN_SPEC/`: exit 0.
- Target files: backend/views.py, backend/urls.py, frontend/js/scenes/music-harmonic.js, frontend/js/scenes/cortex-living-mind.js, frontend/js/event-presentation.js, frontend/css/event-presentation.css, tests/events/test_cinematic_phase_g5.py, tests/frontend/test_event_presentation.mjs, docs/OROS_EVENTS_CINEMATIC_PHASE_G5_SPEC.md, docs/OROS_EVENTS_CINEMATIC_PHASE_G5.md
- Next action: Reiniciar `oros-server`, dar `Ctrl+Shift+R` no navegador e aguardar homologação visual/física de G1–G5; não iniciar G6 automaticamente.


### OROS-20261222-007 — OROS Events Cinematic Phase G4 — Project Intelligence & Continuity
- Status: in_progress (A CONFIRMAR)
- Created: 2026-12-22T16:12:43-03:00
- Updated: 2026-12-22T16:17:00-03:00
- Objective: Integrar Blueprint V3, Pathfinder V1.1, Pulse V1.1 e Adaptive Journey ao Scene Registry reutilizando os contratos e o snapshot compartilhado da Phase E (sem iniciar G5)
- Acceptance criteria:
  - [x] `daily-tasks-blueprint.js`, `weekly-focus-pathfinder.js`, `progress-pulse.js` e `motivation-adaptive.js` registrados no `EventSceneManager` com `SceneScope`, tema dinâmico e renderização somente leitura
  - [x] G1, G2, G3 e G4 mantidos como **A CONFIRMAR**; `OROS_DESIGN_SPEC/` intacto
  - [ ] Aprovação visual humana em navegador (`1920x1080`)
- Evidence:
  - `node tests/frontend/test_event_presentation.mjs`: **19 passed**.
  - `node --check`, `git diff --check`, `git diff --name-only OROS_DESIGN_SPEC/`: exit 0.
- Target files: frontend/js/scenes/daily-tasks-blueprint.js, frontend/js/scenes/weekly-focus-pathfinder.js, frontend/js/scenes/progress-pulse.js, frontend/js/scenes/motivation-adaptive.js, frontend/js/event-presentation.js, frontend/css/event-presentation.css, tests/frontend/test_event_presentation.mjs, docs/OROS_EVENTS_CINEMATIC_PHASE_G4_SPEC.md, docs/OROS_EVENTS_CINEMATIC_PHASE_G4.md
- Next action: Aguardar homologação visual humana de G1–G4; não iniciar G5 automaticamente.


### OROS-20261222-006 — OROS Events Cinematic Phase G3 — Relay V3 & Chronos V1.1
- Status: in_progress (A CONFIRMAR)
- Created: 2026-12-22T16:06:08-03:00
- Updated: 2026-12-22T16:09:30-03:00
- Objective: Integrar Email (Relay V3 Spatial Unfold) e Calendar (Chronos V1.1 Temporal Warp) no Scene Registry e consolidar granularidade/exclusão configurável de newsletters (sem iniciar G4)
- Acceptance criteria:
  - [x] `email-relay.js` e `calendar-chronos.js` registrados no `EventSceneManager` com `SceneScope`, tema dinâmico, sem mutações Gmail/Calendar e sem dados fictícios
  - [x] `newsletter_item_presentations` (aditiva) + `POST /api/events/newsletters/confirm` com `item_id`, `evidence`, `state`, idempotência, isolamento por usuário e reconciliação do Relay sem recoleta Gmail
  - [x] G1 e G2 mantidos como **A CONFIRMAR**; `OROS_DESIGN_SPEC/` intacto
  - [ ] Aprovação visual humana em navegador (`1920x1080`)
- Evidence:
  - `tests/events/ tests/integrations/ tests/contracts/test_integrations.py`: **134 passed in 12s**.
  - `node tests/frontend/test_event_presentation.mjs`: **15 passed**.
  - `node --check` e `git diff --check`: exit 0.
- Target files: backend/integrations/newsletters.py, backend/events/event_runner.py, backend/views.py, frontend/js/scenes/email-relay.js, frontend/js/scenes/calendar-chronos.js, frontend/js/event-presentation.js, frontend/css/event-presentation.css, tests/events/test_cinematic_phase_g3.py, tests/frontend/test_event_presentation.mjs, docs/OROS_EVENTS_CINEMATIC_PHASE_G3_SPEC.md, docs/OROS_EVENTS_CINEMATIC_PHASE_G3.md
- Next action: Aguardar homologação visual humana de G1, G2 e G3; não iniciar G4 automaticamente.


### OROS-20261222-005 — OROS Events Cinematic Phase G2 — Editorial & Radar Nexus + Quantum
- Status: in_progress (A CONFIRMAR)
- Created: 2026-12-22T15:54:00-03:00
- Updated: 2026-12-22T16:02:00-03:00
- Objective: Integrar News (Editorial) e Technology (Radar Nexus + Quantum) no Scene Registry com dados reais, mapeamento determinístico de efeitos, confirmação persistente de newsletters e CSS isolado (sem iniciar G3)
- Acceptance criteria:
  - [x] `news-editorial.js` e `technology-radar.js` registrados no `EventSceneManager` com `SceneScope`, validação segura de URLs, sem autoplay demo e sem URLs Unsplash
  - [x] `POST /api/events/newsletters/confirm` valida `execution_id` + `message_id` real e persiste `presented` de forma idempotente (zero mutações Gmail)
  - [x] Protótipos `OROS_DESIGN_SPEC/` intactos
  - [ ] Aprovação visual humana em navegador (`1920x1080`)
- Evidence:
  - `node tests/frontend/test_event_presentation.mjs`: **13 passed**.
  - `tests/events/ tests/integrations/ tests/contracts/test_integrations.py`: **130 passed**.
  - `node --check` e `git diff --check`: exit 0.
- Target files: frontend/js/scenes/news-editorial.js, frontend/js/scenes/technology-radar.js, frontend/js/event-presentation.js, frontend/css/event-presentation.css, backend/views.py, backend/urls.py, tests/frontend/test_event_presentation.mjs, tests/events/test_cinematic_phase_g2.py, docs/OROS_EVENTS_CINEMATIC_PHASE_G2_SPEC.md, docs/OROS_EVENTS_CINEMATIC_PHASE_G2.md
- Next action: Aguardar validação/aprovação visual do usuário para Editorial e Radar Nexus; não iniciar G3 automaticamente.


### OROS-20261222-004 — OROS Events Cinematic Phase G1 — Horizon V1.1 & Atmosphere V2.1
- Status: in_progress (A CONFIRMAR)
- Created: 2026-12-22T15:21:50-03:00
- Updated: 2026-12-22T15:32:00-03:00
- Objective: Integrar Welcome (Horizon V1.1) e Weather (Atmosphere V2.1) no Scene Registry com dados reais, SceneScope e CSS isolado (sem iniciar G2)
- Acceptance criteria:
  - [x] `welcome-horizon.js` e `weather-atmosphere.js` registrados no `EventSceneManager` com `SceneScope`, tema dinâmico e sem dados simulados
  - [x] Protótipos `OROS_DESIGN_SPEC/` intactos (`git diff --name-only OROS_DESIGN_SPEC/` vazio)
  - [x] Testes Node (11 passed) e Python (128 passed) aprovados
  - [ ] Aprovação visual humana em navegador (`1920x1080`)
- Evidence:
  - `node tests/frontend/test_event_presentation.mjs`: **11 passed**.
  - `tests/events/ tests/integrations/ tests/contracts/test_integrations.py`: **128 passed in 12s**; `git diff --check`: exit 0.
- Target files: frontend/js/scenes/welcome-horizon.js, frontend/js/scenes/weather-atmosphere.js, frontend/js/event-presentation.js, frontend/css/event-presentation.css, tests/frontend/test_event_presentation.mjs, docs/OROS_EVENTS_CINEMATIC_PHASE_G1_SPEC.md, docs/OROS_EVENTS_CINEMATIC_PHASE_G1.md
- Next action: Aguardar validação/aprovação visual do usuário para Horizon e Atmosphere; não iniciar G2 automaticamente.


### OROS-20261222-003 — OROS Events Cinematic Phase G0 — Presentation Shell & Cinematic Foundation
- Status: in_progress
- Created: 2026-12-22T15:12:38-03:00
- Updated: 2026-12-22T15:25:00-03:00
- Objective: Consolidar Scene Registry (12 módulos), SceneScope cleanup, NarrationSync, tema dinâmico, auditoria dos 14 protótipos OROS_DESIGN_SPEC e segurança da execução individual (sem iniciar G1)
- Acceptance criteria:
  - [x] Inventário dos 14 arquivos `OROS_DESIGN_SPEC/` documentado em `OROS_EVENTS_CINEMATIC_PHASE_G0_SPEC.md` (0 edições nos protótipos)
  - [x] `EventSceneManager` registra 12 módulos com `SceneScope` (rAF, timers, listeners, observers, subscriptions, canvas) e `updateTheme`/`refreshTheme`
  - [x] `NarrationSync` distingue coleta, exibição, narração e conclusão/interrupção; `event_module_run` bloqueia `project_repos` via HTTP
  - [ ] Inspeção visual em navegador (`playwright` ausente na `.venv`)
- Evidence:
  - `tests/events/ tests/integrations/ tests/contracts/test_integrations.py`: **128 passed in 12s**.
  - `node tests/frontend/test_event_presentation.mjs`: **9 passed**; `node --check` e `git diff --check`: exit 0.
- Target files: frontend/js/event-scene-manager.js, frontend/js/event-presentation.js, backend/views.py, tests/frontend/test_event_presentation.mjs, tests/events/test_cinematic_phase_g0.py, docs/OROS_EVENTS_CINEMATIC_PHASE_G0_SPEC.md, docs/OROS_EVENTS_CINEMATIC_PHASE_G0.md
- Next action: Aguardar aprovação do usuário para iniciar Phase G1 (não iniciar automaticamente).


### OROS-20261222-002 — OROS Events Cinematic Phase F — Real-time Intelligence & Operational Awareness
- Status: in_progress
- Created: 2026-12-22T14:53:12-03:00
- Updated: 2026-12-22T15:05:00-03:00
- Objective: Implementar botão flutuante Eventos por módulo (sem blackout de 2º monitor), Music (MPRIS + PipeWire 6-band FFT), Cortex (projeção operacional read-only) e consolidação residual F5 da Phase E
- Acceptance criteria:
  - [x] Botão flutuante Eventos permite executar cada módulo individualmente via `POST /api/events/modules/<id>/run` sem `PresentationWindow`/blackout
  - [x] F1–F4: `MprisMediaBridge`, `register_music_controls` (`ExecutionGateway`), `MusicStreamSession` (PipeWire + `numpy` FFT 6 bandas, buffer limitado, lifecycle sob demanda) e `CortexProjectionService` (9 regiões, estados normalizados, sanitização, `revision`/`resync_required`)
  - [x] F5: Classificação de checkpoints (`valid`, `age_exceeded`, `state_divergent`, `unverified`, `absent`)
  - [ ] Validação física em sessão D-Bus/PipeWire local (pendente acesso local fora do Tailscale/sandbox)
- Evidence:
  - `tests/events/ tests/integrations/ tests/contracts/test_integrations.py`: **126 passed in 12s** (`timeout 180`, `faulthandler_timeout=30`).
  - `node tests/frontend/test_event_presentation.mjs`: **7 passed**; `node --check frontend/js/event-presentation.js` e `git diff --check`: exit 0.
- Target files: backend/integrations/music_mpris.py, backend/observability/cortex_projection.py, backend/events/event_runner.py, backend/events/project_intelligence.py, backend/app/bootstrap.py, backend/views.py, backend/urls.py, frontend/js/event-presentation.js, frontend/css/event-presentation.css, tests/events/test_cinematic_phase_f.py, docs/OROS_EVENTS_CINEMATIC_PHASE_F_SPEC.md, docs/OROS_EVENTS_CINEMATIC_PHASE_F.md
- Next action: Validar player MPRIS e stream PipeWire em sessão física local quando disponível; não iniciar Phase G automaticamente.


### OROS-20261222-001 — OROS Events Cinematic Phase E — Project Intelligence & Continuity
- Status: in_progress
- Created: 2026-12-22T14:01:36-03:00
- Updated: 2026-12-22T14:50:00-03:00
- Objective: Implementar inteligência de projetos determinística e continuidade compartilhada para Daily Tasks, Weekly Focus, Progress e Motivation (E0–E6)
- Acceptance criteria:
  - [x] E0–E5: Snapshot compartilhado sem deadlock, Blueprint (arquitetura vs dependências + ciclos), Pathfinder (marcos + progresso honesto), Pulse (Git read-only + timezone + deduplicação), Adaptive Journey (checkpoints + bloqueios + próxima ação determinística)
  - [x] E6: Persistência SQLite de estados de newsletter (`collected`, `selected`, `presented`, `interrupted`) com exclusão do Relay apenas quando `presented`
  - [x] Testes focados Phase E + regressão Phases B/C/D + Presentation Controller sem chamadas LLM (`tokens_used == 0`)
- Evidence:
  - `tests/events/`: **46 passed in 7.47s** (`timeout 180`, `faulthandler_timeout=30`).
  - `tests/events/ tests/integrations/ tests/contracts/test_integrations.py`: **121 passed in 11s**.
  - `node tests/frontend/test_event_presentation.mjs`: **7 passed**; `git diff --check`: exit 0.
- Target files: backend/events/project_intelligence.py, backend/events/event_runner.py, backend/integrations/newsletters.py, backend/integrations/google_flows.py, tests/events/test_cinematic_phase_e.py, docs/OROS_EVENTS_CINEMATIC_PHASE_E_SPEC.md, docs/OROS_EVENTS_CINEMATIC_PHASE_E.md
- Next action: Manter Phases C/D abertas para aceitação visual e OAuth/Open-Meteo ao vivo; não iniciar Phase F automaticamente.


### OROS-20261221-007 — OROS Events Cinematic Phase D — Weather, Gmail e Calendar providers
- Status: blocked
- Created: 2026-12-21T18:23:39-03:00
- Updated: 2026-12-22T14:00:00-03:00
- Objective: OROS Events Cinematic Phase D — Weather, Gmail e Calendar providers (D-HOTFIX-01 aplicado)
- Acceptance criteria:
  - [ ] D1 weather/locality contract, provider config, caching and WMO normalization
  - [ ] D2 least-privilege granular Google auth, endpoint status and setup guide
  - [ ] D3 shared Gmail collection distributes safely to News, Technology and Relay
  - [ ] D4 normalized Calendar reading, availability and authorized write tools
  - [ ] D5 quotas, cache, timeout, observability and focused regression evidence
- Progress:
  - D1–D5 initial implementation report/spec written; Weather city/coordinates/timezone/units, granular OAuth, shared per-event Gmail, normalized Calendar and approved gateway writes added. Phase D stays open for real provider consent/acceptance.
  - Config → Contas now accepts Google OAuth Client ID/Client Secret and account; OAuth client values are stored through existing encrypted CredentialManager and are never returned. Blank credential fields preserve prior values; DB values take precedence over env fallback.
  - Fixed Google Workspace styling in Config → Contas by applying existing panel/field/button classes and scoped responsive styles; root cause was bare markup with no OROS control classes.
  - Fixed both Config → Contas surfaces: Google Workspace and integration/provider settings now use design-system fields/buttons, scoped layouts and responsive status cards. Save action gives visible saving/success/error feedback.
  - Fixed reported invalid_integration_settings workflow: Config PATCH now sends only changed fields; backend returns safe failing-field key; UI maps it to label. Save feedback remains visible, OAuth secret omitted from errors.
  - D-HOTFIX-01: Fixed `google_oauth_client_settings` 2-tuple unpacking in `google_flows.service`, wired resolved `client_id` into `WorkspaceUsage`, fixed `connect()` 4-service selection limit, added `gmail_write` status in `configuration()`, returned `not_configured` when client credentials are absent, added `trash`/`untrash` to `register_gmail_writes` (approval-gated, no permanent delete), and isolated `USER_PREFS_FILE` in `test_event_runner.py`.
- Evidence:
  - Final evidence: 74 passed, 1 deselected; Python compile, JS syntax, Node presentation test, and diff check pass. External request count 0; LLM calls 0.
  - Account/OAuth focused tests: 31 passed, 1 deselected; Python compile, JS syntax and git diff --check passed. Browser smoke attempted but Chromium launch blocked by sandbox crashpad permission.
  - node --check frontend/js/google-config.js and git diff --check pass; browser visual check remains unavailable because Chromium launch is denied by sandbox crashpad permissions.
  - 11 focused account/Phase D tests passed; node --check and git diff --check passed. Computer-use/browser host unavailable, so no live visual capture.
  - Account/Phase D tests 11 passed; JS syntax, backend compile, diff check pass.
  - D-HOTFIX-01: `.venv/bin/python -m pytest tests/events/ tests/integrations/ tests/contracts/test_integrations.py -q` -> 115 passed (including 5 new hotfix tests + trash/untrash parametrization); `node tests/frontend/test_event_presentation.mjs` -> 7 passed; `node --check frontend/js/google-config.js` -> OK; `git diff --check` -> OK.
- Blockers:
  - Google Cloud client and human consent absent; no real Gmail/Calendar provider validation. Phase C presented-message persistence remains absent. curl_cffi still prevents OAuth view test collection.
  - No Google Cloud setup/consent or real Open-Meteo location/provider validation. Persistent presented newsletter IDs absent. curl_cffi declared but absent from interpreter; belongs to concurrent Spector dependency set.
- Target files: backend/integrations/weather.py, backend/integrations/google_workspace.py, backend/integrations/google_flows.py, backend/integrations/calendar_sync.py, backend/events/event_runner.py, backend/contracts/integrations.py, backend/user_prefs.py, frontend/js/store.js, backend/integrations/accounts.py, frontend/js/google-config.js, tests/integrations/test_phase_d_contracts.py, docs/OROS_EVENTS_CINEMATIC_PHASE_D.md, docs/OROS_EVENTS_CINEMATIC_PHASE_D_SPEC.md, docs/OROS_GOOGLE_OAUTH_SETUP.md, tests/integrations/test_accounts.py, frontend/css/modules.css
- Next action: Synchronize project dependency environment, then rerun excluded OAuth view and continue with human-authorized Google/Weather acceptance; do not start Phase E.
### OROS-20261221-006 — OROS Events Cinematic Phase C — implementar C1–C6 consolidados
- Status: in_progress
- Created: 2026-12-21T17:55:11-03:00
- Updated: 2026-12-21T18:20:06-03:00
- Objective: OROS Events Cinematic Phase C — implementar C1–C6 consolidados
- Acceptance criteria:
  - [ ] C1–C6 implementados sem Gmail real, preservando Phase B e sequência
  - [x] testes focados e documentação/spec atualizados; Phase D não iniciada
- Progress:
  - C1–C6 implementados e reportados; C6 permanece sem coleta real, conforme escopo, e Phase D não iniciada.
  - Focused implementation and tests complete; acceptance remains open for unavailable project/checkpoint context and Phase D Gmail functionality.
  - C1–C6 changes plus contract fixtures and reports recorded. Acceptance stays open for the documented context/Phase D gaps; no Phase D work.
- Evidence:
  - 45 Python passed, 1 excluded; 2 Node passed; git diff --check pending final
  - DJANGO_SECRET_KEY=evt_phase_c_final python -m pytest ...: 45 passed, 1 deselected; node --test ...: 2 passed; git diff --check passed
  - Final focused: 45 Python passed/1 deselected (curl_cffi blocker); 2 Node test files passed; 10 Phase C fixture tests passed; git diff --check passed
- Blockers:
  - Reliable checkpoint/project-resumption evidence is unavailable from current backend fields; shared real Gmail collection, persisted presented-message tracking and Relay filtering are Phase D.
- Target files: backend/events/event_runner.py, backend/integrations/newsletters.py, backend/events/rss_source.py, backend/contracts/integrations.py, backend/user_prefs.py, tests/events/test_event_runner.py, tests/integrations/test_newsletters.py, tests/events/test_event_contracts.py, docs/OROS_EVENTS_CINEMATIC_PHASE_B.md
- Next action: Review C1–C6 report and decide if Phase C should remain open pending richer context fields.
### OROS-20261221-005 — OROS-EVT Phase B — consolidar contratos e fontes reais dos 12 módulos
- Status: in_progress
- Created: 2026-12-21T17:12:52-03:00
- Updated: 2026-12-21T17:20:17-03:00
- Objective: OROS-EVT Phase B — consolidar contratos e fontes reais dos 12 módulos
- Acceptance criteria:
  - [ ] Contratos extensivos preservam PresentationPayload v1 e estados específicos
  - [ ] Todos os 12 módulos e Cortex têm matriz de fonte, campos, estados e interface JS documentada
  - [ ] Testes de contratos, serialização e EventRunner passam sem provider simulado
- Progress:
  - Planejamento: contract v1 additive, provider-state normalization, frontend fallback, docs/Phase A correction and focused tests. Baseline focused suite: 34 passed, 1 failed during Django URL import because  is missing from the current Python environment; the failure entered Spector, outside this task.
- Evidence:
  - DJANGO_SECRET_KEY=evt_phase_b_baseline python -m pytest -o addopts='' -q tests/events/test_event_runner.py tests/integrations/test_google_flows.py tests/integrations/test_weather.py tests/integrations/test_technology_sources.py: 34 passed, 1 failed (missing curl_cffi while importing Spector URLs).
- Target files: backend/contracts/event_execution.py:79-110, backend/contracts/event_execution.py, backend/events/event_runner.py, backend/integrations/google_flows.py, frontend/js/event-presentation.js, tests/events/test_event_contracts.py, tests/events/test_event_runner.py, tests/integrations/test_google_flows.py, tests/frontend/test_event_presentation.mjs, docs/OROS_EVENTS_CINEMATIC_PHASE_A.md, docs/OROS_EVENTS_CINEMATIC_PHASE_B.md, .session-manager/TASKS.md, .session-manager/SESSION.md
- Next action: Implement additive status/completeness metadata and source normalization, correct Phase A inventory, then run focused contract and EventRunner regression.
### OROS-20261221-003 — SPECTOR Refactor Fase 2: Refatoração Backend (S1–S7, S9)
- Status: in_progress
- Created: 2026-12-21T11:05:00-03:00
- Updated: 2026-12-22T11:19:00-03:00
- Objective: Refatorar o backend de coleta e Business Opportunity Intelligence do SPECTOR com Google Places API (New) free-tier + controlador Zero-Cost, coleta 100% determinística (sem IA) via `browser-use==0.13.11` (versão fixada, sem upgrade), 4 dimensões de inteligência, Pain Intelligence, Opportunity Score, Service Catalog, Pricing Engine e Commercial Strategy — preservando a stack WhatsApp intacta para integração futura.
- Acceptance criteria:
  - [x] S1: Extrair helpers compartilhados de `enrichment.py` (CNPJ/UF/URL) para `business/normalization.py`, desacoplar buscadores redundantes do pipeline BI preservando stack WhatsApp intacta e criar migração puramente aditiva `v030_spector_opportunity_intelligence.py` sem alterar `v006`–`v029` nem `backend/research_runtime/*`
  - [x] S2: Estender Google Places Zero-Cost (`place_details`, `search_nearby`, `enterprise_atmosphere` reviews), atualizar fallback/enabled_sources defaults, `reconciliation.py` (`block_on_discrepancy`), `sku_catalog.yaml`, confiabilidades de novas fontes em `business/evidence.py` (mantendo persistência ToS-safe) e religar `_bi_runtime()` ao `GooglePlacesDiscoveryProvider`
  - [x] S3: Integrar `browser-use==0.13.11` determinístico (sem IA, Chromium local via `BrowserSession` + `BrowserProfile` sem extensões) + `httpx + bs4` em modo híbrido (`httpx_first`), conectado como fallback preguiçoso do `GooglePlacesProvider`, com benchmark comparativo documentado em `docs/spector/S3_COLLECTOR_BENCHMARK.md`
  - [x] S4: Unificar as 4 dimensões (Digital, Customer, Economic via BrasilAPI/CNPJ local, Competitive) no `ResearchController` + `OpportunitySufficiencyGate` determinístico
  - [x] S5: Implementar Pain Intelligence e `EvidenceValidator` determinístico (deduplicação multi-fonte, viés de plataforma, 8 critérios e problemas fora do portfólio)
  - [x] S6: Implementar `ServiceCatalogRegistry` declarativo (12 domínios) + `QualifiedOpportunityEngine` determinístico (0 tokens LLM, separação fato/hipótese, exclusão fora do portfólio, consolidação de sobreposições) + `Opportunity Score` configurável com cap de baixa confiança
  - [x] S7: Implementar `PricingEngine` determinístico em `Decimal` (`cost / (1 - margin - tax)`, `pending_configuration` sem valores padrão inventados, validação de domínio) + persistência `v030` (`spector_opportunity_dossier`) + contrato SSE (`pricing.updated`) e campos aditivos do dossiê *(Estratégia Comercial LLM opcional / homologação live Google Places permanecem fora desta rodada determinística)*
  - [x] S9: Suite de testes unitários/integração/e2e (`136/136`) + benchmark exploratório offline 15 empresas Catalão–GO + consolidação residual gap-driven + **importação real BigQuery Catalão–GO (`5205109`)** + **homologação real independente Browser Use `0.13.11`** + **homologação real Google Places API (New) `HTTP 200` (`spb_c8b26209293742bc`, `status="consumed"`, `1,21s` primeiro resultado, `948/950` disponíveis)** + **inspeção visual real Django+Chromium (`127.0.0.1:8794`)** concluídos (`0` tokens LLM, `0` vazamentos)
- Target files: backend/spector/**, backend/app/bootstrap.py, backend/app/lifecycle.py, backend/urls.py, backend/config/schema.py, backend/config/defaults/default.yaml, backend/infrastructure/persistence/migrations/v030_spector_opportunity_intelligence.py, backend/infrastructure/persistence/migrations/__init__.py, pyproject.toml, scripts/benchmark_spector_s9.py, scripts/import_receita_cnpj.py, docs/spector/S9_BENCHMARK_REPORT.md, frontend/js/automations/plugins/spector.js, frontend/css/automations.css, frontend/js/views/config.js, tests/spector/**, tests/frontend/test_spector_ui_s8.mjs
- Evidence:
  - Checkpoint commit `6bb2d56` criado antes das edições da Fase 2.
  - S1 + S2: **57 passed** (47s). S3: **62 passed** (50s). S4 + S5: **72 passed** (49s). S6 + S7: **82 passed** (50s). S8 + S9: **86 passed** (51s). S9 gap-driven: **92 passed** (50s). S9 BigQuery: **113 passed**. **Ativação Google Places + `GooglePlacesHTTPError` sanitizado: `136/136 passed` (`RC: 0`, `1m1s`)**.
  - **Homologação real Google Places API (New) APROVADA (`2026-12-21T20:48Z`, `spb_c8b26209293742bc`, `107,57s`, `first_result_latency_ms=1208,39`, `0` BigQuery bytes delta, `0` tokens LLM, `no_aiza_leak=true`):**
    - `gpr_38985f14c6564762` (`E967-44BC-B44D`, `text_search_enterprise`): **`status="consumed"`, `HTTP 200`**. Saldo `2026-12`: `consumed=1`, `uncertain=1` (403 anterior), `committed=2`, **`available=948/950`**, circuito fechado, `blocked_requests_count=0`.
    - `text_search_ids_only` (`GP-ESS-TEXT-IDS`): `consumed=0`, `uncertain=1` (sonda 403 anterior, ilimitado/$0,00).
    - Top 3 clínicas reais retornadas diretamente por `["google_places"]` (20 descobertas, 41 eventos SSE):
      1. `Novva odonto Catalão` (`(64) 99916-4541`, `Av. João XXIII, 561 - São João, Catalão - GO, 75701-485`) — `web_development`, score `72.3`, `partial_economic_unknown`, `pending_configuration`.
      2. `Vitória Clínica Odontológica - Dentista em Catalão` (`(64) 99307-0747`, `Av. Vinte de Agosto, 2110 - Centro, Catalão - GO, 75701-010`) — `web_development`, score `72.3`, `partial_economic_unknown`, `pending_configuration`.
      3. `Clínica União Odontologia` (`(64) 3442-7005`, `Av. Vinte de Agosto, 1820 - 2° andar - St. Central, Catalão - GO, 75701-010`) — `insufficient_evidence`, `pending_configuration`.
    - Screenshots reais atualizados (`spector_gp_live_discovery.png`, `spector_gp_live_config.png`): `Text Search Enterprise 2 / 950`, `Text Search — IDs Only 1 / ∞`, `Credencial presente`, `operator_declared_exclusive`, `pending_configuration`, sem vazamento.
  - **Correção de qualidade pós-homologação S9 (Frentes A/B/C/D, `0` chamadas Google Places, `0` tokens LLM):**
    - **A — Geo + CNPJ:** `parse_city_state_from_address`, `extract_location_from_address_components`, `resolve_verified_location` (IBGE local `5205109`, sem sobrescrever conflitos), normalização de número por extenso em ruas (`20 de agosto`), `GooglePlacesProvider._item_to_candidate` preenchendo `city`/`state` (FieldMasks intactos), `cnpj_local.py` priorizando `address_number` + `multi-token` antes de `ATIVA` e preferindo `ATIVA` sobre `BAIXADA` apenas com `address_match` (preservando `ambiguous=True` sem endereço).
    - **B — Presença digital (8 categorias):** `classify_digital_url` em `normalization.py` separa `official_website`, `social_network`, `business_directory` (incl. `assistenciamedica.com.br`), `marketplace`, `link_aggregator`, `booking_platform`, `commercial_profile` e `unknown_url`; URLs de terceiros preservadas em `third_party_presence`/`social_profiles`, nunca `professional_site=verified` nem falso `ABSENCE_CONFIRMED`; validação de identidade de domínio em `ResearchController`.
    - **C — Orçamento e cache:** `login_wall_required` fail-closed em `classify_page_access`, cache URL em `HybridMultiSourceCollector`, cache de busca + `entity_budget_seconds=12.0` em `WebEnrichmentEngine`, `SearchConnector(timeout=6.0)` em `views.py`, `entity_budget_seconds=35.0` + `social_source_timeout_seconds=10.0` + `ThreadPoolExecutor(max_workers=2)` + `latency_ms` em `ResearchController` (preservando `page_ready_timeout_seconds=15.0` do Browser Use).
    - **D — Replay real 3 clínicas Catalão–GO (`ledger 3→3`, `0,422s` offline, `0` Google Places, `0` LLM):**
      - `Novva odonto Catalão`: `null/null` → `Catalão/GO (5205109)`, `NOT_FOUND` → `26.698.453/0001-27` (`INAPTA`, capital `R$ 88.800,00`), `assistenciamedica.com.br` → `business_directory`, maturidade `65.8 → 2.0`, `web_development` → **`blocked_registration`**.
      - `Vitória Clínica Odontológica`: `null/null` → `Catalão/GO (5205109)`, `NOT_FOUND` → `55.116.442/0001-90` (`ATIVA`, capital `R$ 200.000,00`), `instagram.com/...` → `social_network`, maturidade `58.5 → 2.0`, `web_development` → `insufficient_evidence`.
      - `Clínica União Odontologia`: `null/null` → `Catalão/GO (5205109)`, `NOT_FOUND` → `39.432.071/0001-07` (`ATIVA`, capital `R$ 10.000,00`), maturidade `6.0 → 0.0`, `insufficient_evidence`.
    - Regressões adicionadas em `tests/spector/test_s9_post_homologation_quality.py` (suíte consolidada: **141 testes**).
  - **Tentativa anterior (histórico, `2026-12-21T20:11Z`, `spb_f6abc70265a44e27`):** havia retornado `HTTP 403 (ACCESS_DENIED)` (sonda `gpr_6cd18492c5f44bec`), caindo em fallback automático `browser_use_maps` (3 clínicas descobertas, 34 SSE). Resolvido pelo operador no GCP antes da rodada `spb_c8b26209293742bc`.
  - **Preflight Google Places (read-only, gates intactos):** credencial nativa `cred-12ab3978-e6be-4267-bcd4-e7675a0e30fc` ativa e reconhecida (`active_key_present=True`, nunca exposta); `enabled=True`, `licensing_authorized=False`, `billing_account_ref="default-zero-cost"` (placeholder não vinculado a Billing Account ID real), `mode="zero_cost"`, `allow_paid_overage=False`, `auto_fetch_photos=False`, `auto_fetch_reviews=False`, 15 SKUs verificados em `2026-12-14` com consumo `0/0/0`, 5 serviços adjacentes desabilitados. Teste de bloqueio confirmou `used_google_places=False`, `blocked_reason="google_places_disabled_or_unlicensed"`, **0 chamadas externas**.
  - **Homologação real independente Browser Use `0.13.11` (`/usr/bin/chromium`, 0 tokens LLM, 0 queries BigQuery):**
    - `ILUMINARE MATERIAIS ELETRICOS LTDA` (`https://iluminarecatalao.com.br`): HTTP `200` (`4,119s`), 1 email, 1 telefone, 5 links WhatsApp, `professional_site=verified`, `business_whatsapp=verified`, `cnpj_status=CONFLICTING` (rejeitado por ambiguidade), `digital_maturity_score=69,2`, `pricing_status=pending_configuration`.
    - `APICE ICAMENTOS E TRANSPORTES LTDA` (`https://apiceguindastes.com.br`): HTTP `200` (`12,76s`), 1 email, 3 telefones, `instagram`/`facebook` consultados, `digital_maturity_score=68,8`, 2 oportunidades (`seo_performance`, `web_development`), `commercial_readiness=partial_economic_unknown`, `pricing_status=pending_configuration`.
    - `PLATAFORMAS SUDESTE LTDA` (`https://plataformassudeste.com.br`): HTTP `200` (`3,421s`), 1 email, 2 telefones, 1 WhatsApp, `cnpj_matched=30.709.395/0001-67` (`VERIFIED` via `LocalCNPJIndex`), `share_capital_brl=300000.0`, `annual_revenue_status=unknown`, `automated_support=verified`, `digital_maturity_score=74,8`, 1 oportunidade (`seo_performance`), `commercial_readiness=ready`, `pricing_status=pending_configuration`.
    - Anti-bot fail-closed real (`https://www.reclameaqui.com.br/`): `status="blocked"`, `latency_seconds=3,375s` (sem polling de 15s), `challenge_timeout_seconds=0.0`, `notes="captcha_or_anti_bot_detected"`, `0` tokens LLM.
  - **Suíte completa `tests/spector`:** `271` coletados → **`190` passed, `20` failed, `61` errors** (todos os 61 erros são migration count drift `f04..f20` esperando 18 migrations; falhas em `test_operational_api.py`, `test_foundation.py`, `test_spector_free_providers.py`, etc. são pré-existentes; `0` regressões no escopo S1–S9 + BigQuery).
  - **P1 — `curl_cffi`, falsos positivos anti-bot e Pain Intelligence (validado ao vivo):**
    - `curl_cffi==0.17.1` confirmado ativo e preservado em `http_collector.py` (`CurlSession(impersonate=...)`, sem novas bibliotecas).
    - **Causa raiz do falso positivo:** `_is_captcha_or_block` em `enrichment_engine.py` buscava `"captcha"` no HTML bruto (`html[:20_000]`), bloqueando páginas HTTP `200` reais do Reclame Aqui (`502 KB`) por causa de `"PUBLIC_RECAPTCHA_KEY_INVISIBLE"` dentro de `<script>` JSON. Corrigido com `classify_page_access(html, status_code=...)` que analisa `<title>` + texto visível (sem `<script>`/`<style>`) e diferencia `ok`, `access_denied`, `captcha_interactive` e `anti_bot_challenge` (shadowing da antiga `_is_captcha_or_block` também removido).
    - **Browser Use `0.13.11`:** `page_ready_timeout_seconds=15.0` restaurado para carregamento condicional normal de JS/SPA (encerra imediatamente quando hidratado), enquanto `challenge_timeout_seconds=0.0` permanece **fail-closed imediato** diante de bloqueios Cloudflare/CAPTCHA confirmados (sem evasão de restrições). Timeout distinguido como `status="unavailable", notes="timeout"`.
    - **Extração semântica Reclame Aqui + ciclos:** `_extract_reports()` extrai `<article>` com `[id^="complaint-title-"]` / `[id^="complaint-desc-"]` (sem PII/author_hash). `collectors/__init__.py` (PEP 562 lazy `__getattr__`), `hybrid_collector.py` e `research_controller.py` (`TYPE_CHECKING`) eliminaram ciclos standalone.
    - **Homologação real (`0` tokens LLM):**
      - `curl_cffi` (`HybridMultiSourceCollector`): `reclameaqui.com.br/empresa/mercado-livre/` → **`ok` (`200`, `0,615s`, `5` reclamações reais)**; `lista-reclamacoes/` → **`ok` (`200`, `0,44s`, `5` reclamações reais)**; `consumidor.gov.br` → **`ok` (`200`, `0,987s`)**; `iluminarecatalao.com.br` → **`ok` (`200`, `0,434s`)**.
      - `DeterministicBrowserUseCollector` (Chromium): `reclameaqui.com.br/` → **`blocked` (`anti_bot_challenge`, `3,905s`, `challenge_timeout_seconds=0.0`)** (desafio Cloudflare real, fail-closed imediato).
      - Observação de qualidade `PainIntelligenceEngine` *(corrigida no refinamento determinístico abaixo)*: na rodada P1 inicial, 1 reclamação de entrega/reembolso caía em `no_online_booking` (`36,9`).
  - **Refinamento determinístico do `PainIntelligenceEngine` (0 tokens LLM, 0 novas deps):**
    - `backend/spector/business/pain_intelligence.py`: `_PainTaxonomyEntry` evoluído com matching por fronteira de palavra (`_has_phrase`), `strong_phrases`, `context_groups` (`domínio × sinal`), `exclude_terms`, `override_phrases` e `segment_boost_terms` (mantendo `keywords` opcional por compatibilidade).
    - **Domínios separados:** `order_delivery_tracking` (`logistics_orders`), `billing_payment_friction` (`payments_billing`), `refund_reimbursement_dispute` (`refunds`, `solvable=False`), `post_sales_returns_cancellation` (`post_sales`, `solvable=False`), `no_online_booking` (`scheduling`, exclui termos de entrega/pedido/reembolso salvo override explícito), `slow_response_support` (`customer_support`), `poor_communication_followup` (`communication`), `broken_digital_experience` (`digital_experience`) + fora do portfólio preservados.
    - **Desconhecido explícito:** `PainIntelligenceReport` ganhou `unclassified_reports_count` e `unclassified_evidence_ids` (campos aditivos); `classify_pain_text()` exportado; `research_controller.py` passou `business_segment=segment_profile`.
    - **Comparação real Reclame Aqui (6 trechos já coletados, 0 novas chamadas HTTP):** `no_online_booking` caiu de **1 falso positivo → 0**; agora detecta `order_delivery_tracking` (`3` relatos, `55.0` cap), `post_sales_returns_cancellation` (`2` relatos, `47.4`, `solvable=False`), `slow_response_support` (`1` relato, `36.9`) e `refund_reimbursement_dispute` (`1` relato, `36.9`, `solvable=False`).
    - **Limitação observada:** `"entregou para um vizinho"` classificou em `order_delivery_tracking`, mas sem rating/flag `is_negative=True` não disparou o regex `_is_negative`, ficando fora dos clusters.
  - **Verificação visual real Django (`127.0.0.1:8793`) + Chromium:** 6 endpoints HTTP `200` (`status`, `config`, `gp_quota`, `bq_status`, `bi_metrics`, `whatsapp_status`); 13/13 checks DOM aprovados; screenshots salvas em `spector_live_ui_discovery.png` e `spector_live_ui_config.png` (sem vazamento de chave; `pending_configuration`, `40890 reg. · 2026-06-01`, `Credencial presente`, `zero_cost`, `licensing_authorized` desmarcado). Observação UI: badge `Sandbox: unknown` na aba `Configuração` é deliberado no GET offline (evita chamar Cloud Billing API em cada polling), e o card `Spector` na grade `Automações` aparece inicialmente `DESATIVADO` antes de `refreshAll()`.
  - S9 Residual (BigQuery Final Consolidation — **importação real homologada em `oros-data`**):
    - **Ciclo de importação corrigido:** `backend/spector/providers/__init__.py` (PEP 562 lazy `__getattr__`) e `research_controller.py` (`TYPE_CHECKING` + auto-attach de `LocalCNPJIndex` após `regional_feeder`). Todos os 4 imports standalone saem com exit 0.
    - **Resolver oficial IBGE local:** `backend/spector/providers/ibge_municipality.py` + `backend/spector/providers/data/ibge_municipios.json` (**5.571 municípios** oficiais; `"Catalao"/"GO"` → `5205109 / Catalão`), sem adivinhação.
    - **Concorrência & runtime:** `cnpj_local.py` (`_REGION_WRITE_LOCK` + `fcntl.flock` em `<db>.lock`); `bigquery_cnpj.py` (guard `_INFLIGHT_IMPORTS` contra importações duplicadas simultâneas, `X-Goog-User-Project` em chamadas BQ, `cloudbilling.googleapis.com` **sem** `X-Goog-User-Project`, partições `YYYYMM`/`YYYYMMDD`, dry-run via `POST /projects/{p}/jobs`, polling assíncrono `jobComplete` + `location`, `jobs.get` stats, `list_recent_project_jobs` e descoberta RLS de competência livre); `views.py` (`_make_regional_cnpj_feeder()` conectado ao `_bi_runtime()`, tornando `auto_prepare_region` funcional, + resolução IBGE em `estimate`/`import`).
    - **Configuração persistida (`data/database/oros.sqlite3`):** `spector.bigquery.{enabled=true, project_id="oros-data", credentials_path="", sandbox_only=true, allow_paid_queries=false}`; `spector.google_places.licensing_authorized=false` intacto.
    - **Auditoria real Zero-Cost & Importação real Catalão–GO (`5205109`):**
      - Autenticação: `adc_available` (`project_id="oros-data"`).
      - Financeiro via ADC (`cloudbilling.googleapis.com`): `billingEnabled: false` → **`billing_state="sandbox"`**.
      - `maximumBytesBilled=0` real: HTTP `400` (`10485760 or higher required`); `10485760` (10 MiB): HTTP `200` (`10485760` B).
      - Competência comum livre mais recente (RLS BD Pro ativo): **`2026-06-01`** (`lag_note`: `newest_restricted_bd_pro:2026-12-01->using_free:2026-06-01`).
      - Tamanho lógico da partição `202606`: `empresas=5.747.638.769` B, `estabelecimentos=15.674.954.728` B.
      - Importação real (`job_9vk4ae_c-m6_TEbq5Ek3Kh1tD9Eb`, `US`, `41,677s`): **`40.890` estabelecimentos**, **`0` rejeitados**, **`40.890` `cnpj14` distintos (100% unicidade)**, SQLite **`45.809.664` bytes (~43,7 MiB)**, **`0` tokens LLM**.
      - Consumo / incerteza honestos: sob RLS, o BigQuery omitiu `totalBytesProcessed`/`totalBytesBilled` mesmo em `jobs.get` e `jobs.list`; o controlador manteve **`15.556.673.536` B (~14,5 GiB)** em `uncertain_bytes` (probes + import), saldo conservador restante **`974.003.791.462` B (~907,1 GiB)**, `billed_bytes=0`.
      - Resolução real local: `ORAL PRIME ODONTOLOGIA` (`Catalão/GO`, sem CNPJ prévio) → **`matched=True`, `cnpj=67.183.733/0001-80`, `source=bigquery_basedosdados`, `0` tokens LLM**; `FAGUNDES MINERACAO` → **`ambiguous=True` (rejeitado corretamente)**.
      - Reutilização local: 2ª chamada retornou `status="reused_local"` em **`0,0005s`**, **`0` bytes**, **`0` queries BQ**.
      - API Django real: `GET /api/spector/bigquery/status` HTTP `200` com `records_count=40890`, `competencia="2026-06-01"`, `ibge_count=5571`, sem vazamento de credenciais (`secret_leak_check=false`).
    - **Testes:** `test_s9_bigquery_integration.py` (**17/17 passed**), suíte consolidada S1–S9 + BigQuery (**113 passed** após fix de mock cap `524288` em `INFORMATION_SCHEMA.PARTITIONS`), `node --check` + `test_spector_ui_s8.mjs` (**OK**), `git diff --check` (**exit 0**).
    - **Causas comprovadas das 3 falhas pré-existentes em `test_operational_api.py`:** (1) `default.yaml:252` define `spector.enabled: true` (teste espera `False`); (2) idem em `overview` (`enabled: True` vs `False`); (3) `backend/remote_access.py:70-89` (`RemoteAccessMiddleware`) retorna `401` para `REMOTE_ADDR="192.168.1.99"` antes de `_local_only()` retornar `403`. Expectativas de segurança preservadas.
  - S9 Residual (Deterministic Gap-Driven Research):
    - Matriz declarativa de 11 lacunas (`GAP_SOURCE_MATRIX`, `SourceExecutionLog`) integrada em `research_controller.py`, com `cnpj_local` primeiro, `web_enrichment` pulado quando `website`/`contacts`/`cnpj` já resolvidos, `cnpj_remote_api` bloqueada sem CNPJ válido, `lighthouse_local` degradando honestamente para `quick_scanner` e `investigation_trace` emitido no SSE `intelligence.updated` e `dossier["intelligence"]`.
    - Proveniência unificada (`PROVENANCE_FAMILIES`, `provenance_family_for`, `summarize_evidence_provenance`) em `evidence.py`/`schemas.py`: `cnpj_local`, `bigquery_basedosdados`, `brasilapi`, `minha_receita`, `cnpja`, `cnpj_ws` e `receitaws` compartilham `receita_federal` (sem inflar confiança nem satisfazer `ABSENCE_CONFIRMED` sozinhos).
    - `LocalCNPJIndex`: `create_if_missing`, `open_existing`, `inspect_health` (read-only: `missing|empty|corrupt|available`) ligados a `_bi_runtime()` e `spector_config_payload()` via `spector.cnpj_local_path` (default `data/spector-cnpj-local.sqlite3`; atualmente `missing` em `data/`).
    - Importador streaming RFB (`receita_importer.py` + `scripts/import_receita_cnpj.py`) com swap atômico e tabela oficial de municípios (código RFB, não IBGE), validado em fixture (zero download automático).
    - `browser_use_collector.py`: removido polling de 15s em desafio Cloudflare (`challenge_timeout_seconds=0.0`, fail-closed imediato; `wait_settle_seconds=1.2` preservado).
    - Bug real capturado pela suíte: `WebEnrichmentEngine.enrich_entity` ignorava `existing_attributes` para `ResolvedEntity` (descartando campos resolvidos por `cnpj_local`); corrigido em `enrichment_engine.py:470-484`.
    - Benchmark offline S9 (`docs/spector/S9_BENCHMARK_REPORT.md`): `170,23 ms` → `155,17 ms` (fixture offline, não representa rede real), `sources_consulted=66`, `sources_skipped=4`, `fallbacks_executed=13`, `ambiguous_cnpj_count=0`, `early_stop_count=8/15`, `create_website_false_positives=0`, `duplicate_opportunities=0`, `llm_tokens=0`.
    - Preflight live (`--mode live`): **exit 2 (fail-closed, 0 chamadas externas)**. Gates financeiros e de licenciamento intactos.
- Next action: Configurar ADC/Service Account do projeto `OROS DATA` (`gcloud auth application-default login` ou `GOOGLE_APPLICATION_CREDENTIALS`), executar importação real controlada de Catalão–GO (`5205109`) fora do sandbox, revisar `licensing_authorized` e `billing_account_ref` do Google Places e executar homologação ao vivo.

### OROS-20261221-004 — SPECTOR Refactor Fase 3: Experiência Comercial Frontend (S8)
- Status: in_progress
- Created: 2026-12-21T11:05:00-03:00
- Updated: 2026-12-21T14:26:00-03:00
- Objective: Reestruturar a experiência comercial do SPECTOR no SPA OROS (`spector.js`, `automations.css`, `config.js`) com 4 áreas (Descoberta, Oportunidades, Dossiê Comercial, Configuração), preservando WhatsApp conforme emenda da ADR-0009.
- Acceptance criteria:
  - [x] 4 áreas funcionais em `spector.js` (`discovery`, `opportunities`, `dossier`, `config`) com SSE real/reconexão idempotente (`after_seq`), estados honestos e preservação do pareamento WhatsApp QR
  - [x] Dossiê Comercial completo: Identificação, Qualificação Econômica (sem estimativa por capital social), Diagnóstico & Pain Intelligence (8 critérios + matrix competitiva), Opportunity Intelligence (fatos vs hipóteses + fora do portfólio), Pricing (`pending_configuration` quando ausente, zero valores inventados)
  - [x] Badges epistêmicos distintos (7 estados: `verified`, `hypothesis`, `estimated`, `not_detected`, `unknown`, `conflicting`, `absent`) e nota explícita de não calibração estatística dos scores
  - [x] `config.js` atualizado com fontes reais (`google_places`, `browser_use_maps_fallback`, `cnpj_local`), status Browser Use `0.13.11` e inputs de precificação (`hourly_cost_brl`, `target_margin_rate`, `proportional_tax_rate`)
  - [x] Verificação JS/ESM (`test_spector_ui_s8.mjs`) e captura visual headless Chromium do Dossiê Comercial
  - [ ] Alinhamento opcional dos templates standalone legados (`backend/spector/dashboard.html`, `services.html`) e inspeção interativa no navegador conectado ao Django real
- Target files: frontend/js/automations/plugins/spector.js, frontend/js/views/config.js, frontend/css/automations.css, tests/frontend/test_spector_ui_s8.mjs
- Next action: Inspeção interativa no navegador real conectado ao servidor Django após homologação Google Places.

### OROS-20261221-001 — OROS integrations INT-00 shared foundation and incremental provider integrations
- Status: in_progress
- Created: 2026-12-21T07:56:19-03:00
- Updated: 2026-12-21T09:18:54-03:00
- Objective: OROS integrations INT-00 shared foundation and incremental provider integrations
- Acceptance criteria:
  - [ ] Audit existing shared services and implement the smallest verified integration slice with explicit provider states and progress evidence
- Progress:
  - INT-01B–D ainda não completas. Implementados PKCE e scope check no exchange, bloqueio do send boolean e helper MIME seguro com validação de destinatários/anexos. gmail_send não registrado, callback Django/session state e Config/EventRunner Workspace não integrados; suíte específica passou 31 testes.
  - Implementados os dois fluxos centrais: gmail_send registrado no bootstrap com aprovação obrigatória no ExecutionGateway vinculada à conta/MIME/anexos; callback Django com cookie de sessão HttpOnly, TTL 600s e consumo SQLite atômico de uso único. Rotas locais protegidas por CSRF no início, PKCE, scopes e armazenamento INT-01A preservados. Timeout de envio retorna indeterminate sem retry. INT-01 geral permanece aberta.
  - INT-01D parcial: config GET/DELETE local com diagnóstico sem tokens e revoke; EventRunner email/calendar somente leitura e falha sanitizada. Controles persistentes Workspace e frontend Config pendentes; nenhuma conta conectada.
  - Implementados controles persistentes Workspace com reserva concorrente, limites conservadores, bloqueio sem Standard Tier confirmado e Retry-After; Config frontend Google integrada; coleta Gmail normalizada readonly; Calendar pagination/availability. INT-01 integral ainda aberta: demais ações Gmail e sincronização Calendar incremental/cache não completas.
  - Criada aba Contas na Config e movida UI Google exclusivamente para ela, preservando credenciais salvas. Recuperação session-manager e exploração CodeGraph executadas. Lote INT-01–03 permanece incompleto; sem bloqueio externo demonstrado.
- Evidence:
  - DJANGO_SECRET_KEY=integration-test-only pytest -q tests/integrations/test_google_workspace.py tests/contracts/test_integrations.py tests/events/test_event_runner.py tests/events/test_event_triggers.py: 31 passed
  - 49 passed: tests/integrations/test_google_flows.py tests/integrations/test_google_workspace.py tests/contracts/test_integrations.py tests/events tests/integration/test_autonomy_phase15.py; teste focal repetido após validação MIME final
  - Executada suíte integrations Google e tests/events nesta continuação
  - 58 passed: Google flows/workspace/usage + contracts + events + autonomy_phase15 + credentials. node --check google-config.js e git diff --check passaram. Nenhuma conta conectada.
  - node --check frontend/js/views/config.js passou; suíte Google/usage/contracts/events/autonomy/credentials executada
- Target files: backend/events/event_runner.py, backend/user_prefs.py, pyproject.toml
- Next action: Inspect relevant project context and begin work
### OROS-20261220-001 — OROS-EVT Fase A — inventariar referências e consolidar infraestrutura compartilhada da experiência
- Status: in_progress
- Created: 2026-12-20T22:35:14-03:00
- Updated: 2026-12-20T22:42:07-03:00
- Objective: OROS-EVT Fase A — inventariar referências e consolidar infraestrutura compartilhada da experiência
- Acceptance criteria:
  - [x] Fase A documentada com fontes de verdade, módulos existentes, referências e pendências
  - [x] Contrato compartilhado pode ser integrado sem alterar payloads nem dados de eventos
  - [x] Regressão focada registrada e sem regressão introduzida
  - [ ] Inspeção visual conectada e aprovação do usuário da base compartilhada
- Progress:
  - Inventário e fundação compartilhada implementados; revisão visual continua pendente.
  - Inventário e fundação compartilhada implementados; revisão visual continua pendente. dashboardConfig.operatorName existe no store frontend, mas o payload EVT ainda não o transporta.
- Evidence:
  - tests/events before change: 28 passed; node tests/frontend/test_event_presentation.mjs after change: 7 passed; node --check for both changed JS modules and git diff --check passed.
- Target files: frontend/js/event-presentation.js, frontend/js/event-scene-manager.js, frontend/css/event-presentation.css, tests/frontend/test_event_presentation.mjs, docs/OROS_EVENTS_CINEMATIC_PHASE_A.md
- Next action: Fase B: implementar Welcome usando dashboardConfig.operatorName existente; depois M04/M05 contra payloads reais, mantendo módulos sem provider como indisponíveis.
### OROS-20261218-005 — Validar abertura imersiva, reorganizar Config e previews OROS
- Status: in_progress
- Created: 2026-12-18T17:32:49-03:00
- Updated: 2026-12-18T18:07:38-03:00
- Objective: Validar abertura imersiva, reorganizar Config e previews OROS
- Acceptance criteria:
  - [ ] Config agrupa boot e boas-vindas sem duplicar opções e preserva valores salvos
  - [ ] Ajustes finos ficam em Avançado e atualizam previews correspondentes
  - [ ] Comparativo visual inclui todos layouts sem removê-los, com conteúdo igual
  - [ ] Fidelidade das animações, transição, tema e fullscreen verificadas ou pendências registradas
  - [x] Recuperação independente preparada; testes físicos permanecem pendentes sem confirmação
  - [x] TASKS.md e SESSION.md atualizados com implementação, evidências, divergências e riscos
- Progress:
  - Config reorganizada; monitor segue a ordem Config > primário reportado/OROS_PRIMARY_MONITOR > focado > primeiro, registrando origem e saída no log. Previews atuais de abertura usam renderizadores reais, cores dinâmicas e pausa por visibilidade; playback local não chama coleta/LLM. Roteiro de recuperação preparado. Servidor estático frontend está ativo em 127.0.0.1:8765; acesso não pôde ser verificado pela sandbox e API Django/Hyprland seguem indisponíveis.
  - Regressão por node ID registrada: 92 outcomes repetidos do baseline; quatro antigas passaram isoladamente; 21 novas ocorrências no full run. Seis falhas events passaram na suíte focada (26 passed); 15 de integração/voz permanecem inconclusivas fora do escopo. Causa do footer ausente: quiet duplicado (-qq); rerun com addopts vazio produziu agregado 748/609/26/52/61.
  - Comparativo de layouts ainda é miniatura representativa, não renderizador fiel. Sem screenshot, Hyprland e testes físicos; previews antigos e fidelidade visual seguem pendentes. Tarefa permanece aberta.
  - EVT-03 imersiva (2026-12-19): investigação confirmou `DPMS disable/enable` em saídas secundárias no caminho antigo do launcher/guard; esse ciclo foi removido. `eventSuspendSecondary` continua persistido, mas a Config agora o apresenta como blackout visual por janela Chrome isolada. Guardas independentes limpam as janelas em falha do backend/Chrome; CSS dedicado ocupa viewport e oculta overflow externo. Testes focados atualizados; nenhum comando físico executado. O aviso LG de 10 bits e o apagamento simultâneo não têm logs do incidente para causa conclusiva; risco fica documentado. EVT-03 continua aberta para teste assistido.
  - Regressão global após correção: 750 coletados, 623 passed, 26 skipped, 40 failed, 61 errors. Versus full run anterior (748; 609/26/52/61): 12 falhas anteriores passaram, sem novos node IDs falhando; baseline original tinha 742 (620/26/35/61). Comparação individual atualizada na coluna nova do CSV; falhas/errors residuais são alheias à suíte EVT-03.
- Evidence:
- Evidence:
  - `docs/validation/EVT-03-REGRESSION-COMPARISON.csv`; full log `/tmp/oros_evt03_regression_addopts_20261218.txt`; baseline `/tmp/oros_evt02_res_regression.txt`.
  - `tests/events`: 26 passed; window/preferences 5 passed; frontend Node 1 passed; four baseline-only failures passed individually; node checks, compileall and diff-check passed.
  - `docs/validation/EVT-03-CONFIG-AND-IMMERSION.md` and `docs/validation/EVT-03-PHYSICAL-TESTS.md`; browser host and Hyprland unavailable, no visual capture or physical test.
  - `docs/OROS_EVENTS_EVT03_AUDIT.md`: diagnóstico e evidências da substituição DPMS→blackout visual; roteiro atualizado em `docs/validation/EVT-03-PHYSICAL-TESTS.md`. `tests/events`: 28 passed; frontend de apresentação: 5 passed. Browser/Hyprland físico não disponível nesta sessão.
- Target files: `frontend/js/views/config.js`, `frontend/js/event-motion-reference.js`, `backend/events/presentation_window.py`, `tests/events/test_presentation_window.py`, `docs/validation/EVT-03-*`, `.session-manager/{TASKS,SESSION}.md`.
- Next action: visual acceptance and physical monitor tests with operator present; keep task open.
### OROS-20261218-004 — Abertura visual e janela imersiva EVT-03
- Status: in_progress
- Created: 2026-12-18
- Updated: 2026-12-18
- Objective: Integrar o pacote OROS_DESIGN_SPEC à abertura de eventos e à Config, sem redesenhar cenas informativas.
- Acceptance criteria:
  - [x] Sequência de formação/ignição e quatro variantes horizontais do pacote conectadas ao Presentation Controller e a previews na Config.
  - [x] Transição Dissolve + Expansion com tokens do tema e remoção do núcleo ao concluir; inspecionada em Chromium headless.
  - [x] Launcher Chrome/Hyprland com perfil isolado, seleção manual/automática e restauração por processo de guarda implementados; precedência do monitor corrigida em OROS-20261218-005.
  - [ ] Validar fullscreen visual, blackout visual, recuperação de falhas e preservação das sessões Chrome existentes na sessão gráfica. O ciclo DPMS foi removido no launcher em 2026-12-19.
  - [ ] Completar previews para opções antigas das abas Boot, Animações e Dashboard; propostas de simplificação aguardam aprovação.
- Evidence: `docs/OROS_EVENTS_EVT03_DESIGN_AUDIT.md`; capturas `/tmp/oros_evt03_visual_probe.png` e `/tmp/oros_evt03_reveal_probe.png`; suítes focadas e checks listados no relatório.
- Blockers: validação gráfica física pendente; regressão global atual 748/609/26/52/61, comparada individualmente na task OROS-20261218-005; EVT-01-VAL-SYSTEM e EVT-01-VAL-VOICE permanecem pendentes.
- Target files: `frontend/js/{event-motion-reference,event-intro,event-presentation,store}.js`, `frontend/js/views/config.js`, `frontend/css/event-presentation.css`, `backend/events/{presentation_window,presentation_guard,event_runner}.py`, `backend/{user_prefs,views,urls}.py`, `tests/events/test_{presentation_window,event_visual_prefs}.py`.
- Next action: validar ciclo real de Chrome e monitores com operador presente; completar previews antigos e deliberar propostas de simplificação.

### OROS-20261218-003 — OROS-EVENTS EVT-03.0/03.1 contrato e Presentation Controller
- Status: in_progress
- Created: 2026-12-18
- Updated: 2026-12-18
- Objective: Validar a integração residual EVT-02 e construir a fundação visual da EVT-03 sem iniciar a EVT-03.2.
- Acceptance criteria:
  - [x] Seis cruzamentos Cheguei/Bom dia × manual/texto/EventBus em SQLite isolado, com RSS real, IDs, idempotência, ordem e snapshots progressivos.
  - [x] Controller compatível com PresentationPayload v1, navegação, pausa, encerramento, reconexão, deduplicação e cancelamento da coleta.
  - [x] Welcome/News/Technology/Generic e superfície inicial escura com renderização segura e movimento reduzido.
  - [ ] Validar visualmente no navegador conectado e medir reprodução audiovisual quando implementada em subetapa posterior.
- Evidence: `docs/OROS_EVENTS_EVT03_AUDIT.md`; matriz seis caminhos em `/tmp/pytest-of-borges/pytest-44/test_six_event_activation_path0/six-paths.sqlite3` (descartável); `tests/frontend/event_payload_real.json` capturado de RSS BBC/OpenAI real; suíte focada 24 passed e frontend 4 passed.
- Blockers: regressão global atual 748/609/26/52/61 permanece não verde; tentativa isolada com rede ficou 20 s pendente na fila e passou na repetição; `EVT-01-VAL-SYSTEM` e `EVT-01-VAL-VOICE` seguem pendentes. EVT-01/02 sem aceite integral.
- Target files: backend/infrastructure/persistence/repositories/event_execution.py, frontend/js/event-presentation.js, frontend/css/event-presentation.css, frontend/js/main.js, frontend/index.html, tests/events/test_event_runner.py, tests/frontend/test_event_presentation.mjs, tests/frontend/event_payload_real.json, docs/OROS_EVENTS_EVT03_AUDIT.md
- Next action: aguardar autorização para EVT-03.2; preservar pendências anteriores.
- Validação residual: Chromium headless capturou boot e launcher, mas não a apresentação conectada; 24 testes backend/EventBus e 4 frontend passaram. Fila `pending` por 20 s não reproduzida nas repetições; causa não comprovada. Inventário e limites em `docs/OROS_EVENTS_EVT03_RESIDUAL.md`. EVT-03.2 suspensa até `OROS_DESIGN_SPEC`.

### OROS-20261218-002 — Implementar OROS-EVENTS EVT-02 backend idempotente de execução e payload
- Status: blocked
- Created: 2026-12-18T10:37:10-03:00
- Updated: 2026-12-18T11:31:23-03:00
- Objective: Implementar OROS-EVENTS EVT-02 backend idempotente de execução e payload
- Acceptance criteria:
  - [x] activation_id é reivindicado atomicamente entre processos e retomado com segurança
  - [x] eventos/módulos configuráveis persistem e executam por EventBus
  - [x] payload progressivo validado, API autenticada e relatório com pendências físicas EVT-01
  - [ ] Validar fontes externas reais ou registrar indisponibilidade e concluir os critérios restantes da EVT-02
- Progress:
  - EVT-02.0–02.4 fundação implementada: outbox/reserva SQLite transacional, consumo por activation_id, runtime persistente, contratos/API, módulos locais e externos com indisponibilidade honesta e payload progressivo. Pendem fontes externas sem provedor e aceite final.
  - EVT-02-RES: RSS público BBC/OpenAI validado ao vivo e integrado por identificadores configuráveis; dados externos atuais chegaram a Cheguei/Bom dia. Estados semânticos de disponibilidade acrescentados sem mudar os estados de execução. Integrações pessoais opcionais seguem sem configuração/autorização.
  - EVT-03.0 residual: seis caminhos completos em banco isolado; snapshots por módulo corrigidos na persistência (`updated_at`), Cheguei 9 updates e Bom dia 4; módulos externos reais/cache e 0 tokens. Aceite integral da EVT-02 continua pendente.
- Evidence:
  - Teste interprocesso de reserva de activation_id e claim de execução passou; recuperação da outbox/EventBus e módulo incerto sem retry testadas.
  - `tests/events`: 20 passed; suíte focada EVT-01/EventBus/runtime/observabilidade/voz: 42 passed.
  - Regressão completa: 742 testes — 620 passed, 26 skipped, 35 failed e 61 errors; baseline documentado tinha 733 testes e 96 falhas/erros. Nenhuma falha nova em `tests/events`.
  - `manage.py check`, `compileall`, `git diff --check` e `node --check frontend/js/views/activity.js` passaram; busca real sem fontes verificáveis ficou `unavailable`.
  - EVT-02-RES: Cheguei manual `exe_a71db87d57984f02` parcial com notícias/tecnologia reais; Bom dia textual `exe_1e35d3512ecd4f0a` completo; URLs BBC/OpenAI e métricas no relatório. Suíte focada com rede: 39 passed; `tests/events` depois dos ajustes: 20 passed.
  - EVT-02-RES regressão completa: 742 coletados, 620 passed, 26 skipped, 35 failed, 61 errors; erro dominante de fixtures Spector exigindo migrações 1–18, falhas adicionais em roteamento/adapters/voz/ferramentas; identificadores atuais em `/tmp/oros_evt02_res_regression.txt`. Baseline anterior não guardou lista exata para comparação um a um.
- Blockers:
  - E-mail, calendário e clima sem provedor autorizado/configurado. Não foi criado conteúdo substituto. Cobertura RSS ainda limitada a BBC/OpenAI; mais fontes aguardam validação real.
  - Regressão completa permanece não verde com 96 falhas/erros, o mesmo total do baseline, distribuídas fora de `tests/events`.
  - EVT-01-VAL-SYSTEM e EVT-01-VAL-VOICE permanecem pendentes; EVT-01 não está concluída.
- Target files: backend/events/event_runner.py
- Next action: Integrar/validar fontes autorizadas restantes, tratar limitações de regressão pré-existente e encerrar aceite EVT-02; EVT-03.0/03.1 foram autorizadas condicionalmente, EVT-03.2 aguarda autorização.
### OROS-20261218-001 — Implementar OROS-EVENTS EVT-01 trigger registry and deterministic dispatch
- Status: in_progress
- Created: 2026-12-18T09:17:16-03:00
- Updated: 2026-12-18
- Objective: Implementar OROS-EVENTS EVT-01 trigger registry and deterministic dispatch
- Acceptance criteria:
  - [ ] CRUD autenticado, persistência, adapters e condições deterministicamente validados
  - [ ] Text, voice, schedule, OS and internal signals reuse existing runtime/event infrastructure
  - [x] API rejects unauthorized mutations and does not alter unmatched conversational flow
  - [x] Document diagnosis, decisions, evidence, blockers and pending acceptance criteria
- Progress:
  - Implementados contrato, migração SQLite v028, API, dispatch determinístico, adapters, condições (incluindo estado de sessão para gatilhos manuais), logind e Activities. Regressão focada: 33 passed em 37.38s; contrato manual/textual lido do EventBus persistido e ausência de chamada ao orquestrador comprovadas.
  - Regressão completa: 733 coletados, 96 falhas/erros fora de `tests/events`; grupo predominante ligado a expectativas de migração 1–18 que já divergiam do baseline v027. Detalhes e demais categorias no relatório. EVT-01 tecnicamente apta para integração manual/textual, mas não integralmente concluída.
- Evidence:
  - `DJANGO_SECRET_KEY=evt01-test-only-key ./.venv/bin/python -m pytest -o addopts='' -q tests/events/test_event_triggers.py tests/unit/test_fnd_event_bus.py tests/integration/test_runtime_execution.py tests/speech/test_streaming_llm_and_turns_f04.py tests/integration/test_observability_obs01.py`: 33 passed in 37.38s
  - `DJANGO_SECRET_KEY=evt01-test-only-key ./.venv/bin/python -m pytest -o addopts='' -q`: 733 coletados; 96 falhas/erros, nenhum em `tests/events`; execução completa não verde.
  - `node --check frontend/js/views/activity.js` e `git diff --check`: passaram. Contrato manual/textual persistido relido pelo EventBus; teste garante que match textual não chama `run_orchestrator`.
  - `docs/OROS_EVENTS_EVT01_AUDIT.md`; `.session-manager/SESSION.md`; decisão ADR-0008.
- Blockers:
  - `EVT-01-VAL-SYSTEM`: captura física de `system.session_locked/session_unlocked` pendente; D-Bus conectou e confirmou sessão ativa, sem troca real de estado nesta sessão.
  - `EVT-01-VAL-VOICE`: reconhecimento ao vivo por microfone pendente.
  - Regressão global tem 96 falhas/erros fora da suíte EVT-01; concorrência entre processos não foi comprovada (serialização atual é no processo singleton).
- Decisions: ADR-0008
- Target files: backend/contracts/events.py, backend/app/bootstrap.py, backend/views.py, docs/OROS_EVENTS_EVT01_AUDIT.md, backend/contracts/event_triggers.py, backend/events/trigger_service.py, backend/events/linux_adapter.py, backend/infrastructure/persistence/migrations/v028_event_triggers.py, backend/infrastructure/persistence/migrations/__init__.py, backend/infrastructure/persistence/repositories/event_triggers.py, backend/runtime/background/task_scheduler.py, backend/runtime/conversation/conversation_manager.py, backend/speech/realtime/turn_manager.py, backend/app/lifecycle.py, backend/urls.py, backend/user_prefs.py, backend/desktop.py, frontend/js/views/activity.js, tests/events/test_event_triggers.py
- Next action: Aguardar autorização explícita para iniciar EVT-02, usando somente ativações manuais/textuais/EventBus; manter EVT-01 aberta até `EVT-01-VAL-SYSTEM` e `EVT-01-VAL-VOICE`. A EVT-02 não depende desses adaptadores físicos.
### OROS-VAL-01 — Auditoria Funcional Integral orientada por observabilidade
- Status: in_progress (F0 e F1 concluídos; F2–F12 pendentes)
- Created: 2026-12-17
- Updated: 2026-12-17
- Objective: Validar individualmente todas as funcionalidades do núcleo do OROS (F0–F12) usando a infraestrutura `ExecutionTracer` (`v027`) e a aba Atividades.
- Acceptance criteria:
  - [x] F0 baseline (`HEAD 95d649f`, `v027`, reinício autorizado da porta `8000`) e inventário completo (`FUNCTIONAL_INVENTORY.md`, `FLOW_MATRIX.md`)
  - [x] F1–F4 auditados (`34` fluxos: `19` operacionais, `9` parciais, `3` quebrados, `1` falso sucesso, `1` falsa recusa, `1` não validado)
  - [x] **OROS-VAL-HOTFIX-01**: corrigido `FUNC-F2-01` (`engine.py` + `orchestrator.py`) e `REG-02` (`bootstrap.py:767` `allow_in_strict_offline=False`); `+64 LOC`, `13 passed` (`test_hotfix_val01.py`, `test_etapa2_e2e_f29.py`, `test_observability_obs01.py`) + F2 ao vivo revalidado (`f3ce68ff...`, `b3b5c031...`, `df850b4d...`)
  - [x] F5 Voz, Immersion e WakeDaemon (`8/9` operacionais, `1` bloqueado presencial)
  - [x] F6 Knowledge, Notes, Library, Explore e Vault (`6/7` operacionais, `1` parcial `F6-NATIVE-NOTES` DELETE `405`)
  - [x] F7 Research, Web e RAG (`4/8` operacionais, `3` parciais, `1` quebrado `FUNC-F7-01` `POST /api/research` em strict offline)
  - [x] F8 Memória, Contexto e Eficiência (`7/8` operacionais, `1` desconectado `F8-MEMORY-UI`)
  - [x] **Bloco A (Segurança, políticas e consumo)**: `BLK-A1..A5` + fechamento residual validados (`strict` offline Research/Ingest `403`, `/api/intelligence/usage` real, `ConsumptionManager.release`/`mark_uncertain`, concorrência de orçamento, `QuotaManager`, `HealthMonitor` e `CircuitBreaker` com recuperação half-open, e `terminal_run` `403` em `/etc`)
  - [x] **Bloco B (Inteligência e inferência + tokens + B6)**: `BLK-B1..B6` + `REG-01` validados (dedup `system_health` reduziu `F2-NAT-HEALTH` de `9148` -> **`4092` input tokens (-55%)**; `ask_huggingface` com bloqueio `strict` offline; `ask_ollama` com contagem de tokens no span; `QuotaManager` por provedor reconstruído do SQLite; warmup `ready` comprovado).
  - [x] **Bloco C (Ferramentas e operações)**: `BLK-C1..C3` validados (`F2-SCREEN-EXP` `200` PNG `4224x1296`; `F2-NAT-SHELL-READ` `501d1c81...` leu `OROS-VAL-01-SHELL-READ-OK`; `F2-FLOAT-TERM` janela Kitty real `OROS_VAL01_KITTY_OK`; fast paths `tool.get_current_time` e `tool.desktop_context` rastreados; `ExecutionGateway` + `tool_span` com erro detalhado; `F2-NAT-PRESENT` validado em Chromium headless via CDP `d451b2af...` com 1 única chamada após dedup genérica e `connectRealtimeEvents()` ativo para origens remotas; `desktop.focus_window` corrigido para Hyprland Lua `hl.dsp.focus`).
  - [x] **Bloco D (Voz, Immersion e WakeDaemon — critérios automatizados e ao vivo)**: `BLK-D1` validado (`200 passed, 0 failed, 0 skipped` na suíte consolidada sem exclusões, incluindo `test_stt_spelling_dotfiles_and_model_switch`, `tests/speech/` e `test_voice_e2e_f10.py`; PipeWire, `/api/voice/speak`, `/api/voice/transcribe`, `/api/voice/realtime/session/{start,pause,resume,interrupt,stop}` e `wake/status` operacionais). `BLK-D2` (`F5-RT-HUMAN-MIC`) permanece `BLOQUEADO` aguardando teste presencial com microfone/alto-falante.
  - [x] **Bloco E (Knowledge e Vault)**: `BLK-E1..E2` validados (`NoteService.delete()` + `DELETE /api/knowledge/native-notes/<uuid>`; nota `cadde3a7...` removida; CRUD+`409`+search+`DELETE`+`404`; Library PDF sintético `extraction_status=ready`; Vault `{info,tree,graph,garden,books,git}` validados; `26` skips PostgreSQL explicados por `pg_isready` offline).
  - [x] **Bloco F (Research, Web e RAG)**: `BLK-F1..F2` validados (dedup de `web_search` quando `research_sources` já presente reduziu `F7-CHAT-WEB` de `106s` para **`28,59s`** com `sources_count=5`, `964ea654...`; RAG local validado com `Zirconium-99`).
  - [x] **Bloco G (Memória e Contexto)**: `BLK-G1..G2` validados (`/api/memory/learnings` + `memory.js` persistindo em `learned-memory.sqlite3` FTS5 e recuperado no Chat `Sapphire-404`; `_persist_chat_turn` cria e retorna `conversation_id` quando omitido, validado `cid=606` com continuidade `VAL01_CONV_4412`).
  - [ ] Aceite presencial pendente: `BLK-D2` (`F5-RT-HUMAN-MIC`) — retorno obrigatório antes de encerrar integralmente F0–F8 e avançar para F9–F12.
- Target files: `docs/validation/{BASELINE,FUNCTIONAL_INVENTORY,FLOW_MATRIX,RESULTS,REGRESSIONS,RESOLUTION_QUEUE}.md`, `backend/cognition/{engine,context_engine}.py`, `backend/orchestrator.py`, `backend/app/bootstrap.py`, `backend/infrastructure/models/{consumption,inference_runtime}.py`, `backend/intelligence/orchestrator/quotas.py`, `backend/core/model_router.py`, `backend/{desktop,live_terminal,rag}.py`, `backend/security/execution_gateway.py`, `backend/research_runtime/runtime.py`, `backend/runtime/conversation/conversation_manager.py`, `backend/views.py`, `frontend/js/views/focus.js`, `tests/test_hotfix_val01.py`, `tests/knowledge/test_web_research_e2.py`, `tests/test_orchestrator_voice_coder.py`
- Evidence: `bloco_b_reaudit.json`, `bloco_c_reaudit.json`, `501d1c81...`, `0c9331d8...`, `75d25262...`, `fbe09b98...`, `task-784`.
- Next action: Iniciar **Bloco D (Voz, Immersion e WakeDaemon)** — corrigir `raw_text`/`confidence`/`segments` STT, correlação no `WakeDaemon`, `test_stt_spelling_dotfiles_and_model_switch` e preparar roteiro presencial.

### OROS-OBS-01 — Full Runtime Observability (F0–F4)
- Status: in_progress (infraestrutura F1–F4 concluída; aceite presencial de voz pendente)
- Created: 2026-12-16
- Updated: 2026-12-17
- Objective: Rastreamento unificado ponta a ponta (`traces` / `trace_spans`, `v027`), correção de falsos sucessos, herança automática no `ExecutionGateway`, cobertura transversal e evolução da aba Atividades (`activity.js`).
- Acceptance criteria:
  - [x] F0 auditoria e backlog de 11 achados (`notes/obs-01-f0-backlog.md`)
  - [x] F1 contexto unificado (`TraceContext`), persistência SQLite (`v027`), redação de segredos e guarda contra reuso de PID
  - [x] F2 fluxos verticais (Chat, Browser Hyprland com `before_windows`, Aprovação posterior em Tasks) + correção de falsos sucessos (`UNVERIFIED`, `EvidenceTracker`, `orchestrator.py`)
  - [x] F3/F4 cobertura transversal (`ExecutionGateway`, `BackgroundRuntime`, `VoiceTurnManager`, `RealtimeVoiceSession`, `WakeDaemon`, `Research` + `research_stream`, `VaultBridge`, `KnowledgeCore`, `Sentinel`, `Terminal`, `Code/Agy`, `RAG`, `Memory`) e fidelidade semântica (`derive_trace_semantics` com `indeterminate`)
  - [x] Validação visual em Chromium real (`val_f4_activity.png`) e instalação principal na porta `8000` (`v027`, `/api/observability/traces`, export JSON, SSE)
  - [ ] Validação presencial humana de voz (microfone PipeWire, `WakeDaemon`, `Immersion`, TTS físico e barge-in)
- Target files: `backend/observability/tracing/tracer.py`, `backend/infrastructure/persistence/migrations/v027_observability_traces.py`, `backend/security/execution_gateway.py`, `backend/cognition/{engine,tool_use}.py`, `backend/orchestrator.py`, `backend/views.py`, `backend/speech/realtime/{session,turn_manager}.py`, `backend/wake_daemon.py`, `frontend/js/views/{activity,vault-client}.js`
- Evidence: `test_observability_obs01.py` (`9 passed`), suíte consolidada (`84 passed, 3 skipped`), benchmark pós-F4 (`overhead_p50=11.65ms`, `p95=12.33ms`, `~5KB/trace`), porta `8000` (`154` traces, `302` spans).
- Next action: Reiniciar porta `8000` para carregar o ajuste final `indeterminate`/`research_stream` e executar **OROS-VAL-01** + rodada presencial de voz.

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

### OROS-LEAN-02 — Redução efetiva de complexidade (Etapas 1–5)
- Status: completed (2026-12-16; commits `3ce8d3e`, `69c6a0f`, `cd8e82b`)
- Created: 2025-12-15
- Updated: 2026-12-16
- Objective: reduzir complexidade estrutural e duplicação semântica no núcleo cognitivo, runtime conversacional, bootstrap e views preservando segurança, contratos públicos e alterações concorrentes.
- Objective: reduzir código/responsabilidades duplicadas de `backend/orchestrator.py` (1749 LOC) preservando funcionalidades e proteções AUD-01..10. Sem OROS 3.0, sem novas camadas/registry/DI, sem redução artificial de LOC.
- Baseline (2026-12-15): orchestrator.py 1749 LOC; diff pré-existente não commitado +28/-4 (vault P2, V-03 SystemHealthTool, AUD-03 RunShellTool, httpx warmup) — preservar.
- Target files: `backend/orchestrator.py` (principal); possivelmente `tests/test_orchestrator_voice_coder.py`, `tests/test_security_aud.py`, `tests/test_security_repair02.py`

#### OROS-LEAN-02-A — Baseline e código morto (Fase A) ✓ executada 2026-12-15
- Status: completed (baseline + remoções comprovadas aplicadas; ver Evidence)
- Evidence (Fase A):
  - Baseline: orchestrator.py 1749 LOC; módulos envolvidos 6327 LOC (cognition 721, core 1171, bootstrap 935, rag 257, guardian 303, shell 144, sentinel 701, gateway 320). Diff pré-existente preservado (+28/-4: vault P2, V-03, AUD-03, httpx).
  - Testes baseline (63 diretos, DJANGO_SECRET_KEY de teste): 60 passed, 3 failed pré-existentes (`test_orchestrator_adapter.py:...multiple_tool_calls/reports_tool_failure/returns_pending_guardian_approval` — `tools_used` ganhou `status`/`error`, testes esperam só `name`/`ok`; reproduz no HEAD limpo), 0 skipped. `test_stt_spelling_dotfiles_and_model_switch` é flaky de infra (Whisper real) — passa isolado.
  - Vereditos: `_guardian_gate` DEAD (só definição+docs); `build_instant_ack` stub sempre-None (só testes); `_OrosTool.to_openai_function` sem chamador de produção (só 1 teste); `ToolSpec` campos `cost_estimate/latency_estimate/requires_confirmation/timeout_seconds/required_capabilities/metadata` nunca lidos; `_Legacy*` INTERNAL-ONLY; `warmup_llm_async`/`get_current_system_prompt`/`select_tools_for_query`/`scan_projects` consumers externos legítimos (preservados); `ack` é contrato (`payload["ack"]=""` assertido + frontend lê evento SSE `ack`).
- Subtasks:
  - A1: consumidores de `_guardian_gate`, `build_instant_ack`, `_OrosTool.to_openai_function`, adaptadores `_Legacy*`, `ToolSpec` (campos não lidos), globais `_components_lock` etc. — agent Explore read-only.
  - A2: LOC baseline dos módulos envolvidos + inventário/resultado de testes do orchestrator + chaves do payload consumidas por frontend/testes — agent Explore read-only.
- Acceptance: tabela símbolo→referências→DEAD/INTERNAL/EXTERNAL com path:line; LOC antes registrado; testes baseline com contagem passed/failed/skipped.
- Next action: aplicar remoções comprovadas; registrar bloqueios sem declarar aceite.

#### OROS-LEAN-02-B — Simplificação local ✓ executada 2026-12-15 (aguardando aceite)
- Status: completed_pending_acceptance (2026-12-15)
- Evidence (Fase B):
  - `_payload()` interno em `run_orchestrator` consolida os 4 dicts de retorno (Dunst, Ollama-off ação, Ollama-off runtime/HF, caminho principal); chaves e valores idênticos, incluindo `ack=""`; comportamento de eventos preservado (HF continua sem emitir "done", como no original).
  - Removidos: `_guardian_gate` morto + `guardian = Guardian()` órfão, `ack_text` (sempre None), `build_instant_ack`, `_OrosTool.to_openai_function`, 6 campos mortos de `ToolSpec` + `timeout_seconds=310.0` em `AntigravityCoderTool`. Testes ajustados só nos contratos removidos (`tests/test_orchestrator_voice_coder.py`).
  - Métricas: orchestrator.py 1749 → 1704 LOC (−45 líquidas na working tree; diff total +81/−102 incluindo o +28/−4 pré-existente). Caminhos de inferência inalterados (4); sem novas camadas/registry.
  - Testes pós-A+B (128 coletados, 8 arquivos diretos+segurança): 125 passed, 3 failed = exatamente as 3 falhas pré-existentes do adapter (nenhuma regressão nova), 0 skipped. `test_stt_spelling_*` flaky de infra passa isolado.
- Blockers:
  - Aceite pendente do operador (não declarar aceite sem revisão do diff).
  - 3 testes de `test_orchestrator_adapter.py` seguem vermelhos por contrato `tools_used` (pré-existente, HEAD) — corrigir exige atualizar as asserções para o shape atual `{name, ok, status, error}`; fora do escopo A+B, não mascarado.
- Escopo: consolidar montagem de payload em `run_orchestrator` (4 dicts repetidos, early returns Dunst/Ollama-off/HF), remover variáveis/estados redundantes (ex.: `_guardian_gate` morto, `ack` sempre vazio), eliminar conversões desnecessárias. Preservar contrato SSE/payload e comportamento.
- Acceptance: diff + métricas antes/depois (LOC, caminhos de inferência, complexidade de run_orchestrator) + testes relevantes verdes por fase; suíte segurança/integração no fim da rodada.
- Next action: executar após LEAN-02-A.

#### OROS-LEAN-02-C — Registro de ferramentas ✓ executada 2026-12-15 (aceite A+B preliminar)
- Status: completed_pending_acceptance (2026-12-15)
- Evidence:
  - `_legacy_tool_factories(ctx)` = única fonte de instanciação das 14 ferramentas; `build_oros_tools` (13 públicas, sem `research_documents`) e `_register_legacy_tools` derivam dela. Removidos: `temp_tools` + mapa paralelo de 14 lambdas em `_register_legacy_tools` e lista manual duplicada em `build_oros_tools`. `_make_tool_handler(tool_name)` reinstancia via factory+ctx atual a cada execução (on_event/callbacks corretos). Nomes/parâmetros/permissões/domínios/`specialist`, `ToolResult` estruturado e eventos inalterados; nenhum registry/manager novo.
  - Verificação: `build_oros_tools()` = 13 nomes únicos na ordem original; `research_documents` continua 14ª registrada e só entra no turno com callback (contrato de `test_orchestrator_adapter.py:53`).

#### OROS-LEAN-02-D — Seleção e grounding ✓ executada 2026-12-15
- Status: completed_pending_acceptance (2026-12-15)
- Evidence:
  - `_TOOL_KEYWORDS`/`_TOOL_COMPANIONS`/`_FALLBACK_ALL_KEYWORDS` + `_matches_any`: critérios únicos reusados por `select_tools_for_query`, `_gather_live_grounding` e pelo filtro do turno (removida a refiltragem duplicada de `get_current_time`). Conjuntos por ferramenta idênticos aos anteriores (incl. sobreposições `memória`→system_health+memory_search preservadas).
  - Grounding somente leitura: removidas a chamada a `run_proactive_maintenance`, o evento SSE "Manutenção Proativa" e o bloco `<acoes_proativas_executadas>` do `_gather_live_grounding`. Manutenção ativa preservada em `SystemHealthTool.execute` → `run_proactive_maintenance(approval_id/aprovals)` (V-03, sem tocar `sentinel.py`/gates). Prompt atualizado (regras 2–3) para apontar à ferramenta. `system_health` permanece em `enabled_tools` quando selecionada (não removida pelo filtro grounded).
  - Verificação executada: grounding de "saúde+projetos" → `run_proactive_maintenance` 0 chamadas, 0 eventos de manutenção, `auto_tools=[system_health, list_projects]`, `<dados_reais_ao_vivo>` presente. Seleção: greeting→`[]`, coding→`[agy, list_projects, run_shell]`, projects→`[list_projects, run_shell]`, health→`[system_health]`, vault→`[vault_read, vault_write]`, fallback→13.
  - Métricas: orchestrator.py 1704 → 1709 LOC (**+5 líquidas** — ganho é deduplicação, não LOC: −209/+225 no diff total da working tree vs HEAD, incluindo A+B e o +28/−4 pré-existente). Testes (128, 8 arquivos): 125 passed, 3 failed = pré-existentes do adapter (não corrigidos, conforme instrução), 0 skipped.
- Blockers:
  - Aceite pendente do operador para C+D (não declarar aceite).
  - Risco residual de qualidade contextual: sem manutenção no grounding, modelo 3B/4B precisa acionar `system_health` para executar correções — mitigado por prompt + ferramenta selecionada; confirmar em uso real.
  - Fases E–H NÃO iniciadas (conforme instrução).

#### OROS-LEAN-02-E — Bootstrap e DI ✓ executada 2026-12-15 (aceite C+D preliminar)
- Status: completed_pending_acceptance (2026-12-15)
- Evidence:
  - Bundle único `_LegacyComponents` (event_bus, inference_runtime, tool_registry, context_engine, cognitive_engine) substitui 11 globais + lock; `_components_lock` mantido (double-checked init, thread-safety real). Aliases legados (`_event_bus`, `_tool_registry`, ...) ficam sincronizados no `_ensure` e `run_orchestrator` dá precedência ao alias só quando monkeypatchado (testes) — estado canônico é o bundle.
  - Reuso oficial: `get_application()` já fornecia `approval_manager`, `evidence_tracker`, `context.execution_logs` (agora `ctx.config_manager` também para Policy/Router/Provider). NÃO consolidados `app.cognitive_engine`/`app.tool_registry`: contratos incompatíveis (sem Guardian gate, sem as 14 ferramentas, prompts versionados, providers/metrics diferentes) e a Fase G exige prova antes de remover gates.
  - Baseline E: 128 testes (8 arquivos) → 125 passed, 3 failed pré-existentes do adapter, 0 skipped. Nenhuma regressão nova.

#### OROS-LEAN-02-F — Inferência e prompts ✓ executada 2026-12-15
- Status: completed_pending_acceptance (2026-12-15)
- Evidence:
  - Adaptadores `_LegacyInferenceRuntime`/`_LegacyContextEngine` AVALIADOS e MANTIDOS: têm efeitos com contrato de teste vigente (publicação de eventos cognition.turn/tool e `model_name`/`temperature`/`max_tokens` por chamada via ContextVar). Removê-los exigiria mover efeitos para o engine genérico sem equivalência comprovada.
  - Seletor de modelo: NÃO migrado para `DefaultModelRouter.route()` (evidência: probe real retornaria `qwen2.5:3b` para os modelos instalados, enquanto o atual retorna `qwen3:4b-instruct`; o router não vê modelos instalados do Ollama nem `OROS_OLLAMA_MODEL`). Seleção legada já é única: `rag.select_best_chat_model` (orquestrador, `ask_ollama`, warmup, views).
  - Warmup corrigido reutilizando `ask_ollama` (sem POST httpx próprio nem num_ctx/endpoint duplicados); `_WARMUP_DONE` só após sucesso (retry na próxima chamada se Ollama estava fora).
  - Prompt consolidado: `_fallback_prompt` agora deriva de `_build_system_prompt` (persona/grounding/RAG/research) + histórico + pergunta; `rag.build_prompt` removido do orquestrador.
  - Fallbacks preservados: `ask_ollama` (local) e `ask_huggingface` (offline) intactos; Ollama real validado (turno simples "Que horas são?" → `qwen3:4b-instruct`, 1 turno, 14,7 s, resposta correta) e warmup real (`True` → segunda chamada `False`).
  - Dúvida de 3B/4B pós-D validação: `system_health` foi acionado pelo modelo real e executou; a resposta final do qwen3:4b veio vazia (limite `max_tokens=700` com modelo de raciocínio), não por falta da ferramenta.
  - LOC: orchestrator.py 1709 → 1731 (+22; helpers/comentários de evidência; E+F não têm redução líquida comprovada sem mudar comportamento). Testes: 125 passed / 3 failed pré-existentes / 0 skipped.

#### OROS-LEAN-02-G — Segurança (em revisão)
- Status: in_progress (2026-12-15)
- Evidence:
  - Nenhum controle removido. Papéis distintos: `Guardian` (ação/recurso legados), `ApprovalManager` (fingerprint de nome+domínio+nível+argumentos+task_id, TTL, consumo único), `ExecutionGateway` (policy/schema/evidência), `CommandExecutor` (allowlist argv, metacharacters, confinamento de paths), `validate_command` (caminho histórico) e `RunShellTool` (terminal flutuante só risco 0).
  - Sondas: `rg --pre /tmp/...` e `find -fprintf /tmp/out` são bloqueados quando o caminho está fora de `allowed_shell_dirs`, mas o classificador textual pode dar risco 0 a cabeças como `rg`, `cat` e `echo`. O terminal flutuante executa via `bash -lc`, portanto a equivalência entre gates não foi comprovada para preprocessor já dentro da allowlist ou expansão/redirecionamento do shell. Achado residual a decidir, sem simplificação nesta rodada.
- Next action: registrar como risco residual; não remover gates.

#### OROS-LEAN-02-H — Validação final e revisão crítica (em execução)
- Status: in_progress (2026-12-15)
- Evidence:
  - Testes de segurança focados passaram inline (Guardian/executor/gateway, `test_security_aud.py`, `test_security_repair02.py`).
  - Suíte completa repetida: EXIT=1, 27 FAILED e 62 ERROR, concentrados em SPECTOR/integração; as três falhas pré-existentes do adapter continuam. O executor não devolveu um total agregado confiável nesta saída.
  - Prompt: principal ~3033–3327 chars (≈758–832 tokens estimados) nos quatro cenários; fallback atual 2866 chars (≈716 tokens) contra ~500–533 chars (≈125–133 tokens) do antigo `rag.build_prompt` → a consolidação aumentou esse caminho em ~2333–2366 chars.
  - `system_health`: payload diagnóstico medido em ~5599 chars (~1400 tokens estimados). Resposta vazia real em investigação.
- Blockers:
  - Suíte completa vermelha por falhas fora do Orchestrator (SPECTOR/integração/migrations) e pelas três asserções pré-existentes do adapter; LEAN-02 NÃO concluído.
  - Risco residual de classificação de leitura no caminho `bash -lc` (LEAN-02-G).
- Next action: concluir diagnóstico da resposta vazia, atualizar asserções só se `status`/`error` forem extensão intencional, e fechar comparativo HEAD vs atual.

## Completed

### OROS-20261221-002 — SPECTOR Refactor Fase 1: Auditoria Completa do Módulo
- Status: completed
- Created: 2026-12-21T10:25:00-03:00
- Updated: 2026-12-21T11:05:00-03:00
- Objective: Auditar integralmente `backend/spector/`, persistência/migrações, acoplamentos externos, API, frontend (`spector.js`, `dashboard.html`, `services.html`, `config.js`) e baseline de testes, registrando decisões A1–A4 e plano em 3 fases sem alterar código de produção.
- Acceptance criteria:
  - [x] Matriz manter / refatorar / remover documentada com referências `[file:line]` (24.579 LOC mapeadas)
  - [x] Acoplamentos externos e arquivos sujos concorrentes mapeados (`bootstrap.py`, `lifecycle.py`, `urls.py`, `config.js`, `store.js`, `migrations/__init__.py`)
  - [x] Lacunas do Google Places Zero-Cost, pré-requisitos de remoção de `enrichment.py` e estratégia de migração `v030` registrados
  - [x] Decisões travadas A1–A4 registradas em ADR-0009 e 3 fases registradas em `TASKS.md` sem edições em código de produção
- Evidence:
  - `tests/spector/google_places/`: 15 passed (41s)
  - `docs/spector/REFACTOR_PHASE1_AUDIT.md` criado
  - `.session-manager/decisions/0009-spector-business-opportunity-intelligence-refactor.md` criado
- Target files: docs/spector/REFACTOR_PHASE1_AUDIT.md, .session-manager/decisions/0009-spector-business-opportunity-intelligence-refactor.md, .session-manager/TASKS.md
- Next action: Iniciar Fase 2 (`OROS-20261221-003`) após aprovação do usuário.

### OROS-TASK-LIFECYCLE-VAL-01 — Auditoria de Aceite e Consolidação Residual
- Status: completed (com ressalvas documentadas; 223/223 testes pós-consolidação final + Chromium real + reconciliação de bancos com backups em `data/backups/pre_val_reconcile_20261216/`)
- Created: 2026-12-16
- Updated: 2026-12-16
- Objective: Comprovar critérios da `OROS-TASK-LIFECYCLE-01` e executar consolidação residual antes dos adaptadores CLI do OROS 3.0 (Gateway único, escopo de locks multi-processo, métricas para `OROS-LEAN-02` e diagnóstico empírico das falhas residuais).
- Acceptance criteria:
  - [x] Reconciliação dos bancos (`Guardian.reconcile`, `Guardian.expire_stale` para linhas legadas NULL, `ApprovalManager.reconcile_stale`): backup consistente + ensaio isolado idempotente (`0`/`0` na 2ª execução) + reconciliação viva preservando histórico (`guardian_audit`: 141 mantidos, `pending` `20→0`, `approved` `40→0`, `expired` `56→116`, `consumed` `25`; `oros.sqlite3`: `tasks` intactas `failed:18/completed:2`, `action_approvals` `pending:18,approved:8,consumed:8 → rejected:26,consumed:8`).
  - [x] Janelas 1–6 de falha/recuperação e deduplicação concorrente cross-channel + preservação de novas solicitações idênticas comprovadas em `tests/integration/test_lifecycle_acceptance_val01.py` (`7 passed`), com `_schema_lock` + proteção SQLite `"duplicate column name"`, `_REQUEST_LOCK` e `dedup_key` sem `origin`.
  - [x] Restrição multi-processo explícita: `_REQUEST_LOCK` é `threading.Lock` (processo único `manage.py runserver --noreload`); em execução com `backend.wake_daemon` (2º processo OS), `_schema_lock` é protegido pelo tratamento `"duplicate column name"` no SQLite, enquanto deduplicação de novas pendências entre processos depende de delegação HTTP ou índice/tabela compartilhada a evoluir no OROS 3.0.
  - [x] Unificação do `ExecutionGateway`: schema de `web_search` normalizado em `backend/tools/web/web_tools.py` (`WEB_SEARCH_PARAMETERS` com `query`, `max_results`, `save_to_vault` e `_CONTEXT_SEARCH_CALLBACK`) e `get_current_time` compatível em `bootstrap.py` — eliminando a 2ª instância de `ExecutionGateway` em `orchestrator.py` (restam apenas **1** `ExecutionGateway` e **1** `PolicyManager` em `bootstrap.py`).
  - [x] Regressão `VoiceTurnManager` em `test_e2e_scenario_a` (`_VOICE_OPERATIONAL_RE` capturando `"status do sistema"`) corrigida; `tests/integration/test_voice_e2e_f10.py` passou `3/3`.
  - [x] Classificação empírica das 4 falhas: (1) `tests/frontend/test_remote_voice.mjs` preexistente/concorrente (`git diff 6e72c9c` em `frontend/js/remote-voice.js`); (2) `test_phase19_e2e_observability` preexistente (`[1..18]` vs 26 migrações em `v001..v026`); (3) `test_api::test_vault_notes_endpoint` apenas bloqueio do sandbox (`/home/borges/minha-mente`; passa `3/3` fora do sandbox); (4) `test_voice_e2e_f10::test_e2e_scenario_a` corrigida (`3/3`).
  - [x] Insumo registrado para `OROS-LEAN-02`: delta consolidado e separação entre complexidade necessária (segurança, contratos Pydantic, state machine, lifecycle) vs duplicação evitável (`views.py`, wrappers legados em `orchestrator.py`).
- Evidence:
  - Pós-consolidação final (`9c70f14`): `DJANGO_SECRET_KEY=test-secret-key .venv/bin/pytest tests/test_guard_rules.py tests/test_guardian.py tests/test_shell.py tests/test_security_aud.py tests/test_security_repair02.py tests/integration/test_tasks_audit_flow.py tests/integration/test_task_lifecycle_stage2.py tests/integration/test_task_approval_e2e.py tests/integration/test_lifecycle_acceptance_val01.py tests/integration/test_autonomy_phase15.py tests/integration/test_vault_bridge_api.py tests/integration/test_fnd_foundation.py tests/integration/test_runtime_execution.py tests/integration/test_tool_calling_f23.py tests/integration/test_frontend_v2_official.py tests/integration/test_voice_e2e_f10.py tests/unit tests/behavioral tests/test_orchestrator_adapter.py tests/tools/test_terminal_specialist_e2.py tests/speech/test_streaming_llm_and_turns_f04.py tests/speech/test_full_duplex_barge_in_f06.py tests/speech/test_interactive_session_f08.py tests/speech/test_wake_global_regressions.py -v` → `223 passed in 66.17s`.
  - Fora do sandbox: `tests/test_api.py` → `3 passed in 3.46s`.
  - Chromium headless (`browser_e2e_check.py`) contra servidor WSGI/SQLite isolado → exit `0`; `node --check` nos 6 JS editados → exit `0`.
- Caveats: (1) `tests/frontend/test_remote_voice.mjs` segue falhando por alteração concorrente alheia; (2) `test_phase19_e2e_observability` espera 18 migrações contra 26 existentes e `test_etapa2_e2e_f29:359` preexistente vê `allow_in_strict_offline=True` em `bootstrap.py:760`; (3) terminal flutuante Hyprland com `pacman`/`systemctl` vivos não foi aberto por segurança; (4) deduplicação de novas tarefas é thread-safe no processo servidor único (cross-process com `wake_daemon` depende de HTTP/índice em SQLite no OROS 3.0).

### OROS-TASK-LIFECYCLE-01 — Consolidação do Ciclo de Vida Operacional, Aprovações Persistentes e Guard Rules
- Status: completed (com ressalvas documentadas — ver `OROS-TASK-LIFECYCLE-VAL-01`)
- Created: 2026-12-16
- Updated: 2026-12-16
- Objective: Consolidar o ciclo operacional ponta a ponta do O.R.O.S. (solicitação em qualquer canal → `Task(AWAITING_APPROVAL)` persistente + `Guardian` vinculado por digest SHA-256 → aprovação no painel Tasks → revalidação e despacho via `BackgroundExecutionRuntime` + `ExecutionGateway` → evidências verificáveis → retorno ao Tasks, notificações e conversa original), incluindo regras configuráveis do Guard (Opção 1B), entrega de resultado à origem (Opção 2A) e roteamento de voz (Opção 3A aprimorada).
- Acceptance criteria:
  - [x] Correções críticas de segurança: `backend/security/command_policy.py`, remoção de `bash -lc` no `RunShellTool`, bloqueio de flags perigosas (`rg --pre`, `wc --files0-from`, `tail --pid`, `git -c...`), reclassificação de interpretadores/runners para `P2`, fix de `_ROOT_RM_RE`, e Opção 1B (`trusted` restrito à allowlist com `prefix`/`exact` sem alterar `PermissionLevel`).
  - [x] Identidade persistente pré-aprovação com vinculação `(task_id, tool_name, args_sha256, origin, conversation_id)`, deduplicação, expiração, rollback em falha de enfileiramento e reconciliação no startup (`TaskScheduler.reconcile_pending_approvals`).
  - [x] Integração aprovação→execução (`backend/runtime/background/task_approval_lifecycle.py`, handlers registrados em `bootstrap.py`, `/api/guardian/<id>/approve` com `execute`, `/api/guardian/rules*`).
  - [x] Integração dos canais (`views.py`, `vault_bridge.py`, `sentinel.py`, `remote_voice.py`, `wake_daemon.py`) e `VoiceTurnManager` (Opção 3A aprimorada + evento `voice.approval_required`).
  - [x] Interface Tasks e notificações (`tasks.js`, `chat.js`, `immersion.js`, `dashboard.js`, `realtime-voice.js`, `command.js`).
- Evidence: `DJANGO_SECRET_KEY=test-secret-key .venv/bin/pytest tests/test_guard_rules.py tests/test_guardian.py tests/test_shell.py tests/test_security_aud.py tests/test_security_repair02.py tests/integration/test_tasks_audit_flow.py tests/integration/test_task_lifecycle_stage2.py tests/integration/test_task_approval_e2e.py tests/integration/test_autonomy_phase15.py tests/integration/test_vault_bridge_api.py tests/test_orchestrator_adapter.py tests/tools/test_terminal_specialist_e2.py tests/speech/test_streaming_llm_and_turns_f04.py tests/speech/test_full_duplex_barge_in_f06.py tests/speech/test_interactive_session_f08.py tests/speech/test_wake_global_regressions.py -v` (`159 passed in 19.18s`); `node --check` em `tasks.js`, `chat.js`, `immersion.js`, `dashboard.js`, `command.js`, `realtime-voice.js` (exit 0).
- Limitations: `node --test tests/frontend/*.mjs` teve `2 passed` (`test_global_wake.mjs`, `test_toast_stack.mjs`) e `1 failed` pré-existente em `tests/frontend/test_remote_voice.mjs` (`processing !== speaking`, fora do escopo alterado); UI no navegador e execução real de `pacman`/`systemctl` em terminal flutuante não foram exercitadas ao vivo.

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

## OROS-20261221-005 — OROS Events Cinematic Phase B

- **State:** Phase B implementation and focused validation complete; Phase C not started.
- **Implemented:** Additive v1 module availability/completeness/schema fields; EventRunner state normalization and scene propagation; Google read-only provider state distinction; frontend compatibility fallback.
- **Docs:** `docs/OROS_EVENTS_CINEMATIC_PHASE_B.md` inventories all twelve modules, prototype JS interfaces, current/future sources, update strategy, states, and contract example. Phase A inventory corrected by addendum.
- **Validation:** Focused run: 37 Python passed, 1 excluded, and Node Presentation Controller test passed. The excluded CSRF callback test has an unrelated Spector URL import blocker because `curl_cffi` is unavailable; no dependency installed.
- **Limits:** Music and Cortex lack verified unified production providers; several richer fields remain future work. No prototype visuals, event ordering, providers, or EVT-03 physical behavior changed.

## OROS-20261221-006 — OROS Events Cinematic Phase C (C1–C6)

- **State:** implementation and focused validation recorded; acceptance remains open for context fields without current backend source. Phase D not started.
- **Implemented:** Dashboard operatorName preference sync and Welcome; shared multi-source NewsItem normalization/provenance/dedup; RSS metadata images/categories; deterministic Technology taxonomy; Motivation deterministic environments, eligible task/action, task dependency filter and per-execution snapshot reuse; fixture-only newsletter routing and Relay exclusion.
- **Safety:** EventRunner does not access Gmail for Email/News/Technology in Phase C. No message mutation, OAuth, provider, LLM call, sequence or prototype change.
- **Reports:** `docs/OROS_EVENTS_CINEMATIC_PHASE_C_SPEC.md`, `docs/OROS_EVENTS_CINEMATIC_PHASE_C.md`; Phase B has C6 correction.
- **Validation:** 45 Python passed, 1 excluded; 2 Node passed; `git diff --check` passed. Exclusion: `test_connect_csrf_and_denied_callback` imports Spector and lacks `curl_cffi` in this environment.
- **Open:** Reliable last-checkpoint/project-interruption evidence is unavailable; persistent presented-message tracking and real shared Gmail routing are Phase D. Visual approval remains user-owned.
