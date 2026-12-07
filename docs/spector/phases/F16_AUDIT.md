# Auditoria de implementação — F16

Data: 2026-12-07. Base: `main` após `5177e4e` (F15). Estado: concluída e validada offline.

## O que foi feito

1. `HandoffService` (`backend/spector/handoff.py`) reutiliza a tabela `spector_handoff` da migração 6 para registrar transferências humanas disparadas pela F15 (interesse comercial, negociação/sensível, dúvida fora da base, pedido humano ou ambiguidade).
2. Ao disparar (`trigger_handoff`), o serviço pausa a automação da conversa, cancela mensagens pendentes na fila outbox, grava resumo objetivo no padrão §9.4 (`SPECTOR — INTERVENÇÃO NECESSÁRIA`, `AUTOMAÇÃO PAUSADA`) e sugestão cautelosa de resposta, atualiza a oportunidade para `requires_human` e emite evento único `spector.human_handoff_required` (evitando duplicação entre `CampaignManager.record_event` e `EventBus`).
3. `accept_handoff` transfere a conversa para atendimento humano (`takeover_human`), mantendo respostas automáticas bloqueadas; `resolve_handoff` encerra a pendência e só retoma automação quando informado `resume_mode` explícito por ator humano.
4. Adicionadas as rotas locais `/api/spector/handoffs`, `/handoffs/<id>/accept` e `/handoffs/<id>/resolve` em `views.py` e `urls.py` sob loopback, flag e CSRF.
5. `HandoffService` foi conectado em `backend/app/bootstrap.py` e `backend/app/lifecycle.py` como `OrosApplication.spector_handoff` e ligado a `spector_conversations.handoff_service`.

## Arquivos adicionados

- `backend/spector/handoff.py`: `HandoffService` e `HandoffNotFound`.
- `tests/spector/test_handoff_f16.py`: três testes focados cobrindo interesse comercial, negociação urgente, cancelamento de outbox, bloqueio sob controle humano, rotas HTTP/CSRF, retomada autorizada e bootstrap/disabled.
- `docs/spector/phases/F16.md` e `F16_AUDIT.md`.

## Arquivos alterados

- `backend/spector/views.py` e `urls.py`: rotas de listagem, aceite e resolução de handoff.
- `backend/app/bootstrap.py` e `lifecycle.py`: `spector_handoff` e vínculo em `spector_conversations`.
- `docs/spector/IMPLEMENTATION_STATE.md`, `DATA_MODEL.md`, `DECISIONS.md`, `.session-manager/SESSION.md`, `TASKS.md`, `PROJECT_CONTEXT.md`.

## Pendências preservadas

- `SPECTOR-SEC-01` continua aberta: autenticação e autorização próprias nas rotas locais do Spector antes de qualquer exposição em rede.
- `SPECTOR-VAL-01` continua aberta: validação controlada da F07 com fontes públicas reais.
- Interfaces F05, F11–F13 testadas via Django Client, ainda sem inspeção visual em navegador.
- Bot real de WhatsApp Web não conectado; testes F14–F16 validados com adaptador simulado/mock.

## Evidências

- `.venv/bin/pytest -q tests/spector/test_handoff_f16.py tests/spector/test_conversations_f15.py tests/spector/test_channels_f14.py tests/spector/test_approvals_f13.py tests/spector/test_dossier_f12.py tests/spector/test_campaigns_f11.py tests/spector/test_strategy_f10.py tests/spector/test_qualification_f09.py tests/spector/test_problem_detection_f08.py tests/spector/test_research_f07.py tests/spector/test_discovery_f06.py tests/spector/test_services_f05.py tests/spector/test_data_f04.py`: 78 testes passaram (3 F16 e 75 F04–F15).
- `.venv/bin/python backend/manage.py check`: `System check identified no issues (0 silenced).`
- `.venv/bin/pytest -q --ignore=vendor --deselect=tests/test_api.py::test_vault_notes_endpoint --disable-warnings`: 280 testes passaram, 1 excluído (vault externo).
- `git diff --check`: sem erros.

## Próxima fase

F17 Políticas de atendimento e Camada Central de Proteção (conclusão da Etapa 06 / Marco 2), preservando `SPECTOR-SEC-01` e `SPECTOR-VAL-01`.
