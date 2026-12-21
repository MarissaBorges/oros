# Tasks

<!-- Session Manager task records. Markdown is authoritative. -->

## Active

### OROS-20261221-003 — SPECTOR Refactor Fase 2: Refatoração Backend (S1–S7, S9)
- Status: pending
- Created: 2026-12-21T11:05:00-03:00
- Updated: 2026-12-21T11:05:00-03:00
- Objective: Refatorar o backend do SPECTOR para Business Opportunity Intelligence com Google Places API (New) free-tier + controlador Zero-Cost, coleta 100% determinística (sem IA) via `browser-use==0.13.14` (versão fixada, sem upgrade), 4 dimensões de inteligência, Pain Intelligence, Opportunity Score, Service Catalog, Pricing Engine e Commercial Strategy.
- Acceptance criteria:
  - [ ] S1: Extrair helpers de `enrichment.py` (CNPJ/UF/URL), remover buscadores redundantes e camada legada de outreach/WhatsApp/campanhas (~10k LOC), limpar `bootstrap.py`/`lifecycle.py`/`urls.py`/`views.py`/`config` e criar migração progressiva `v030_spector_opportunity_intelligence.py` sem alterar `v006`–`v026` nem `backend/research_runtime/*`
  - [ ] S2: Estender Google Places Zero-Cost (`place_details`, `search_nearby`, `enterprise_atmosphere` reviews), corrigir `sku_catalog.yaml:207`, `reconciliation.py`, `rate_limiter.py`, fallback defaults e política de persistência ToS-safe em `business/evidence.py`
  - [ ] S3: Integrar `browser-use==0.13.14` determinístico (sem IA, Chromium local via `BrowserSession` + `BrowserProfile` + Playwright/CDP) para fallback do Google Maps e coleta multi-fonte com orçamento rígido de passos/tempo/páginas
  - [ ] S4: Unificar as 4 dimensões (Digital, Customer, Economic via BrasilAPI/CNPJ local, Competitive) no `ResearchController` + `OpportunitySufficiencyGate` determinístico
  - [ ] S5: Implementar Pain Intelligence e `EvidenceValidator` determinístico (deduplicação multi-fonte, viés de plataforma, 8 critérios e problemas fora do portfólio)
  - [ ] S6: Implementar `OpportunityEngine` (LLM via `SpectorInference`) integrado ao `ServiceCatalog` versionado + `Opportunity Score` determinístico (pesos 20/20/10/20/20/10)
  - [ ] S7: Implementar `PricingEngine` determinístico (implantação, mensalidade, potencial 1º ano) + `CommercialStrategy` (LLM via `SpectorInference`, anti-promessa) + contrato REST/SSE do Dossiê Comercial
  - [ ] S9: Suite de testes unitários/integração/e2e e benchmark de precisão, latência, tokens e garantia zero-cost
- Target files: backend/spector/**, backend/app/bootstrap.py, backend/app/lifecycle.py, backend/urls.py, backend/config/schema.py, backend/config/defaults/default.yaml, backend/infrastructure/persistence/migrations/v030_spector_opportunity_intelligence.py, backend/infrastructure/persistence/migrations/__init__.py, pyproject.toml, tests/spector/**
- Next action: Aguardar confirmação do usuário para iniciar S1 + S2 (ver `docs/spector/REFACTOR_PHASE1_AUDIT.md`).

### OROS-20261221-004 — SPECTOR Refactor Fase 3: Reestruturação Frontend (S8 — Dossiê Comercial + Pain Intelligence)
- Status: pending
- Created: 2026-12-21T11:05:00-03:00
- Updated: 2026-12-21T11:05:00-03:00
- Objective: Reestruturar ambas as superfícies de frontend (`frontend/js/automations/plugins/spector.js` e templates standalone `backend/spector/dashboard.html` + `backend/spector/services.html`) e limpar `frontend/js/views/config.js`, destacando Seção 7 (Dossiê Comercial) e Seção 4 (Pain Intelligence).
- Acceptance criteria:
  - [ ] Remover toda a UI legada de WhatsApp/QR/outreach/campanhas de `spector.js`, `dashboard.html` e `config.js` (`auto_outreach`)
  - [ ] Seção 7 (Dossiê Comercial) completa: Oportunidade (0–100 + breakdown ponderado Seção 6), Maturidade Digital (0–100), Evidências, Perfil Econômico ("Não confirmado" quando ausente), Principais Dores com contagem, Diagnóstico com ressalva operacional, Solução Recomendada, Implantação / Mensalidade / Potencial 1º Ano e Estratégia de Abordagem
  - [ ] Seção 4 (Pain Intelligence) completa: resumos (analisados, negativos, dores), distribuição de problemas, origem das evidências por fonte, tabela dos 8 critérios, deduplicação/corroboração e marcação de problemas fora do portfólio
  - [ ] Complementos: matriz de Benchmark Competitivo (Seção 5) com estados `Verificado` / `Ausente` / `Desconhecido` e badge vivo da cota Google Places Zero-Cost / fallback `browser-use 0.13.14`
- Target files: frontend/js/automations/plugins/spector.js, frontend/js/views/config.js, frontend/css/automations.css, backend/spector/dashboard.html, backend/spector/services.html
- Next action: Aguardar conclusão da Fase 2 (`OROS-20261221-003`).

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
