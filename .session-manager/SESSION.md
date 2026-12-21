# Session Snapshot

> Budget: <= 100 lines / 6 KB. Overwrite as a concise handoff baton pass — no full logs, code dumps, or project encyclopedia.

- Updated: 2026-12-20T23:05:00-03:00
- Project: oros
- Branch: main
- Working tree: 126 uncommitted change(s)
- Navigation: codegraph (codegraph=ready)

## Active task
- ID: OROS-20261220-001 (OROS-EVT); OROS-20261218-005 remains independently open
- Goal: OROS-EVT Fase A — inventory and shared cinematic presentation lifecycle
- Status: in_progress

## Progress
- OROS-EVT Fase A: audit in `docs/OROS_EVENTS_CINEMATIC_PHASE_A.md`; references exist for M01–M12. Existing EventRunner data is local for greeting/motivation/tasks/focus/progress plus RSS for news/technology; no weather/email/calendar provider or MPRIS/PipeWire spectral bridge found. Added `EventSceneManager` and one shared Horizon-like done/current/next indicator without changing payload v1. Existing boot and EVT-03 untouched. Before: tests/events 28 passed, frontend 5 passed; after: frontend 7 passed; JS checks and diff-check passed. Visual capture/acceptance pending; M02–M12 are not implemented by this foundation. Task OROS-20261220-001 remains open.
- OROS-20261218-005 segue in_progress. EVT-03 nenhum teste físico foi rodado. Auditoria individual: baseline /tmp/oros_evt02_res_regression.txt = 742, 620 pass, 26 skip, 35 failed, 61 error (96); run completo /tmp/oros_evt03_regression_addopts_20261218.txt = 748, 609 pass, 26 skip, 52 failed, 61 error. Matriz por node ID em docs/validation/EVT-03-REGRESSION-COMPARISON.csv: 92 same outcome, 4 baseline failures passaram no reteste individual, 21 novas ocorrências no full run. Seis testes events passaram isolados na suíte focada (26 passed); não há regressão EVT-03 confirmada. Quinze novas falhas de integração/voz fora da frente seguem sem causa atribuída; sem editar esses módulos. O run sem agregado usou duas opções quiet porque pyproject.toml já contém addopts=-q; rerun com addopts vazio restaurou o footer. Monitor em presentation_window.py: Config explícita > primário reportado/OROS_PRIMARY_MONITOR > focused > primeiro; origem e identificador são logados. Servidor estático frontend iniciado em 127.0.0.1:8765/#config; a sandbox bloqueia confirmar o GET, Django/Hyprland não estão disponíveis. Botão Reproduzir abertura e transição chama renderizadores existentes sem API/LLM. Sem screenshots ou prova física. Relatórios: docs/validation/EVT-03-CONFIG-AND-IMMERSION.md e docs/validation/EVT-03-PHYSICAL-TESTS.md. Próximo passo: aceite visual e físico com operador; manter tarefa aberta. Outras frentes simultâneas OROS-VAL-01, OBS-01, voz e Spector preservadas.
- EVT-03 imersiva 2026-12-19: fonte provada do apagamento disruptivo secundário era o ciclo `hyprctl ... dpms disable/enable` em `presentation_window.py`/`presentation_guard.py`; removido. Blackout visual é janela Chrome app preta, grupo/perfil isolados, opção persistida `eventSuspendSecondary` reaproveitada; guardas limpam em falha do backend ou da janela principal. Nenhum comando físico rodado; sem `HYPRLAND_INSTANCE_SIGNATURE`/`WAYLAND_DISPLAY`. Alerta LG 10-bit e apagamento simultâneo não são atribuíveis de forma conclusiva sem logs do incidente. CSS dedicado agora ocupa viewport e esconde overflow externo. `DJANGO_SECRET_KEY=evt03-test-only python -m pytest -o addopts='' -q tests/events`: 28 passed; frontend Node 5 passed; compileall/node-check/diff-check passaram. Global atual: 750 coletados, 623/26/40/61; anterior 748, 609/26/52/61; 12 falhas antigas passaram, sem novos node IDs falhando. CSV detalhado com a coluna atualizada. Roteiro físico atualizado sem etapa DPMS em docs/validation/EVT-03-PHYSICAL-TESTS.md. Task segue aberta para fullscreen, blackout, preservação de modos/sessões e recuperação física assistidos.

## Files changed
-  M .session-manager/SESSION.md
-  M .session-manager/TASKS.md
-  M PROJECT_CONTEXT.md
-  M backend/app/bootstrap.py
-  M backend/app/lifecycle.py
-  M backend/cognition/context_engine.py
-  M backend/cognition/engine.py
-  M backend/core/model_router.py
-  M backend/desktop.py
-  M backend/infrastructure/models/consumption.py
-  M backend/infrastructure/models/inference_runtime.py
-  M backend/infrastructure/persistence/migrations/__init__.py
-  M backend/intelligence/gateway/litellm_client.py
-  M backend/intelligence/orchestrator/quotas.py
-  M backend/knowledge_core/api.py
- (+111 more; run git status --short)

## Verification
- Regressão global com resumo: 748 testes (609 passed, 26 skipped, 52 failed, 61 errors); comparação individual em docs/validation/EVT-03-REGRESSION-COMPARISON.csv
- tests/events: 28 passed; frontend apresentação: 5 passed; four baseline-only failures passed individually
- node --check, compileall e git diff --check passaram. Preview de navegador/Hyprland indisponível; sem testes físicos. Recuperação independente em docs/validation/EVT-03-PHYSICAL-TESTS.md
- docs/validation/EVT-03-REGRESSION-COMPARISON.csv; docs/validation/EVT-03-CONFIG-AND-IMMERSION.md; docs/validation/EVT-03-PHYSICAL-TESTS.md; log /tmp/oros_evt03_regression_addopts_20261218.txt; 4 baseline-only tests passed individually; tests/events 26 passed; test_presentation_window+visual_prefs 5 passed; node frontend 1 passed

## Decisions / assumptions
- ADR-0006: Escolha de sintetizadores e vozes [accepted] (.session-manager/decisions/0006-voice-model-selection-profiles.md)
- ADR-0007: O.R.O.S. Research Runtime — Motor de Respostas (Answer Engine) [] (.session-manager/decisions/0007-research-runtime-answer-engine.md)
- ADR-0008: EVT-01 reuses the OROS EventBus and task runtime [accepted] (.session-manager/decisions/0008-evt-01-reuses-the-oros-eventbus-and-task-runtime.md)

## Blockers
- OROS-20261218-001: Regressão global tem 96 falhas/erros fora da suíte EVT-01; concorrência entre processos não foi comprovada (serialização atual é no processo singleton).
- VOICE-VAL-01: Ferramenta de navegador retornou “browser access host is unavailable”; inspeção visual não concluída.
- OROS-F27: Aguardando corpus de gravações reais autorizadas do operador (`E2-09`/`E2-10`).
- OROS-LEAN-02: Aceite pendente do operador (não declarar aceite sem revisão do diff).
- OROS-LEAN-02: 3 testes de `test_orchestrator_adapter.py` seguem vermelhos por contrato `tools_used` (pré-existente, HEAD) — corrigir exige atualizar as asserções para o shape atual `{name, ok, status, error}`; fora do escopo A+B, não mascarado.

## Next actions
1. OROS-20261218-005: Continue visual/physical EVT-03 acceptance with operator present; no disruptive monitor operations without authorization

## Read first next session
- `PROJECT_CONTEXT.md`
- `.session-manager/TASKS.md`
- `.session-manager/SESSION.md`
- `backend/app/bootstrap.py`
- `backend/app/lifecycle.py`

### OROS-20261221-001 — callback e envio autorizado
Implementados callback OAuth local com state de sessão/TTL/consumo atômico e gmail_send registrado no ExecutionGateway com aprovação obrigatória vinculada a MIME e conta. Evidência: 49 testes de integrações/contratos/eventos/segurança passaram; 5 testes focais repetidos após ajuste final. Nenhuma conta conectada. INT-01 geral segue aberta; Config completa, consumo Workspace e EventRunner Google ainda pendentes.

INT-01D: Google config diagnostic/disconnect endpoint and read-only EventRunner consumers added. Persistent usage controls and Config frontend remain pending; no accounts connected.

OROS-20261221-001: Config Google frontend e quotas persistentes implementados; Calendar paginação/availability e Gmail EventRunner readonly testados. Suíte combinada 58 passed. INT-01 integral ainda aberta para demais ações Gmail e sync/cache Calendar; sem conexão real.

OROS-20261221-001: Contas tab created; existing Google UI moved exclusively into it. INT-01–03 full batch remains incomplete; no external blocker demonstrated.
