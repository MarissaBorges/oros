# Auditoria de implementação — F18

Data: 2026-12-07. Base: `main` após `0aa37a3` (F17). Estado: concluída e validada offline (início da Etapa 07).

## O que foi feito

1. A migração 17 (`v017_spector_observability.py`) cria `spector_trace_span` com triggers de imutabilidade para correlacionar `trace_id` entre campanha, tarefa, empresa, etapa, agente, provider/modelo, ferramenta, fonte e duração.
2. `SpectorAnalytics` (`backend/spector/analytics.py`) calcula métricas comerciais diretamente das tabelas SQLite operacionais (descobertas, qualificadas, descartadas, convertidas, envios, falhas, respostas, interesses comerciais, handoffs, recusas, tempos de execução) e consulta o ledger compartilhado `model_usage` para tokens e custos por provider.
3. Adicionadas as rotas locais `/api/spector/campaigns/<campaign_id>/metrics` e `/api/spector/traces/<trace_id>` em `views.py` e `urls.py`.
4. `SpectorAnalytics` foi conectado em `backend/app/bootstrap.py` e `backend/app/lifecycle.py` como `OrosApplication.spector_analytics`.

## Arquivos adicionados

- `backend/infrastructure/persistence/migrations/v017_spector_observability.py`: spans imutáveis de execução.
- `backend/spector/analytics.py`: `SpectorAnalytics`.
- `tests/spector/test_analytics_f18.py`: dois testes focados cobrindo funil completo por campanha, `model_usage`, timeline de `trace_id`, imutabilidade, rotas HTTP e bootstrap/disabled.
- `docs/spector/phases/F18.md` e `F18_AUDIT.md`.

## Arquivos alterados

- `backend/infrastructure/persistence/migrations/__init__.py`: migração 17.
- `backend/spector/views.py` e `urls.py`: rotas de métricas e trace.
- `backend/app/bootstrap.py` e `lifecycle.py`: `spector_analytics`.
- Testes F04/F06–F17 e integração: expectativa de migrações 1–17.
- `docs/spector/IMPLEMENTATION_STATE.md`, `DATA_MODEL.md`, `DECISIONS.md`, `.session-manager/SESSION.md`, `TASKS.md`, `PROJECT_CONTEXT.md`.

## Pendências preservadas

- `SPECTOR-SEC-01` continua aberta: autenticação e autorização próprias nas rotas locais do Spector (será implementada e fechada na próxima fase, F19).
- `SPECTOR-VAL-01` continua aberta: validação controlada da F07 com fontes públicas reais.
- Interfaces F05, F11–F13 testadas via Django Client, ainda sem inspeção visual em navegador.
- Bot real de WhatsApp Web não conectado.

## Evidências

- `.venv/bin/pytest -q tests/spector/test_analytics_f18.py tests/spector/test_policies_f17.py tests/spector/test_handoff_f16.py tests/spector/test_conversations_f15.py tests/spector/test_channels_f14.py tests/spector/test_approvals_f13.py tests/spector/test_dossier_f12.py tests/spector/test_campaigns_f11.py tests/spector/test_strategy_f10.py tests/spector/test_qualification_f09.py tests/spector/test_problem_detection_f08.py tests/spector/test_research_f07.py tests/spector/test_discovery_f06.py tests/spector/test_services_f05.py tests/spector/test_data_f04.py`: 83 testes passaram (2 F18 e 81 F04–F17).
- `.venv/bin/python backend/manage.py check`: `System check identified no issues (0 silenced).`
- `.venv/bin/pytest -q --ignore=vendor --deselect=tests/test_api.py::test_vault_notes_endpoint --disable-warnings`: 285 testes passaram, 1 excluído (vault externo).
- `git diff --check`: sem erros.

## Próxima fase

F19 Segurança, RBAC (fechamento de `SPECTOR-SEC-01`), SSRF, LGPD e resiliência, preservando `SPECTOR-VAL-01`.
