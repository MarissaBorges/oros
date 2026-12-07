# Auditoria de implementação — F17

Data: 2026-12-07. Base: `main` após `f37c8c5` (F16). Estado: concluída e validada offline (encerra a Etapa 06 / Marco 2).

## O que foi feito

1. A migração 16 (`v016_spector_outreach_policies.py`) cria `spector_suppression_list`, `spector_protection_state` (`NORMAL`, `CAUTION`, `PAUSED`, `MANUAL_REVIEW`, `STOPPED`), `spector_protection_audit` (imutável por triggers) e `spector_delivery_telemetry`.
2. `OutreachPolicyGuard` (`backend/spector/policies.py`) implementa a camada central obrigatória antes de todo envio em `OutreachDispatcher` e agendamento em `ConversationManager`:
   - atraso variável configurável entre 1 e 30 minutos (`next_reply_delay`) via RNG injetável;
   - normalização de destinatário (`normalize_recipient`), supressão global entre campanhas e cancelamento imediato da fila outbox ao registrar recusa (`register_refusal`);
   - janela mínima de 5 minutos entre destinatários distintos, horário de contato, limite de envios por destinatário/24h, limite diário por campanha (reduzido à metade em `CAUTION`) e limite de follow-ups sem resposta;
   - avaliação contínua de recusas com transição para `CAUTION` e suspensão automática `PAUSED` >= 24h (cancelando envios pendentes, mantendo pesquisa e qualificação liberadas, exigindo ator humano em `resume_sending`).
3. `OutreachPolicyGuard` foi conectado em `backend/app/bootstrap.py` e `backend/app/lifecycle.py` como `OrosApplication.spector_policies` e ligado a `spector_channels.policy_guard` e `spector_conversations.policy_guard`.

## Arquivos adicionados

- `backend/infrastructure/persistence/migrations/v016_spector_outreach_policies.py`: supressão, estado global de proteção, auditoria imutável e telemetria de entregas.
- `backend/spector/policies.py`: `OutreachPolicyConfig`, `PolicyCheckResult`, `OutreachPolicyGuard`.
- `tests/spector/test_policies_f17.py`: três testes focados cobrindo atraso variável, horário de contato, cadência de 5 min, supressão global entre campanhas, pausa automática >= 24h com pesquisa liberada, retomada humana, modo `CAUTION`, imutabilidade da auditoria e bootstrap/disabled.
- `docs/spector/phases/F17.md` e `F17_AUDIT.md`.

## Arquivos alterados

- `backend/infrastructure/persistence/migrations/__init__.py`: migração 16.
- `backend/app/bootstrap.py` e `lifecycle.py`: `spector_policies` ligado a canais e conversas.
- Testes F04/F06–F16 e integração: expectativa de migrações 1–16.
- `docs/spector/IMPLEMENTATION_STATE.md`, `DATA_MODEL.md`, `DECISIONS.md`, `.session-manager/SESSION.md`, `TASKS.md`, `PROJECT_CONTEXT.md`.

## Pendências preservadas

- `SPECTOR-SEC-01` continua aberta: autenticação e autorização próprias nas rotas locais do Spector (será implementada na F19).
- `SPECTOR-VAL-01` continua aberta: validação controlada da F07 com fontes públicas reais.
- Interfaces F05, F11–F13 testadas via Django Client, ainda sem inspeção visual em navegador.
- Bot real de WhatsApp Web não conectado; testes F14–F17 validados com adaptador simulado/mock.

## Evidências

- `.venv/bin/pytest -q tests/spector/test_policies_f17.py tests/spector/test_handoff_f16.py tests/spector/test_conversations_f15.py tests/spector/test_channels_f14.py tests/spector/test_approvals_f13.py tests/spector/test_dossier_f12.py tests/spector/test_campaigns_f11.py tests/spector/test_strategy_f10.py tests/spector/test_qualification_f09.py tests/spector/test_problem_detection_f08.py tests/spector/test_research_f07.py tests/spector/test_discovery_f06.py tests/spector/test_services_f05.py tests/spector/test_data_f04.py`: 81 testes passaram (3 F17 e 78 F04–F16).
- `.venv/bin/python backend/manage.py check`: `System check identified no issues (0 silenced).`
- `.venv/bin/pytest -q --ignore=vendor --deselect=tests/test_api.py::test_vault_notes_endpoint --disable-warnings`: 283 testes passaram, 1 excluído (vault externo).
- `git diff --check`: sem erros.

## Próxima fase

F18 Observabilidade e analytics (início da Etapa 07), preservando `SPECTOR-SEC-01` (até F19) e `SPECTOR-VAL-01`.
