# Auditoria de implementação — F14

Data: 2026-12-07. Base: `main` após `203cc88` (F13). Estado: concluída e validada offline com adaptador simulado e transporte HTTP simulado (`httpx.MockTransport`). Nenhum serviço externo real de WhatsApp Web foi acionado nesta fase.

## O que foi feito

1. A migração 14 (`v014_spector_channels.py`) cria `spector_outbox_message` (fila persistente com `idempotency_key` único, agendamento `scheduled_for`, status e tentativas) e `spector_webhook_event` (deduplicação por `(channel, external_message_id)`).
2. `backend/spector/channels.py` define `ChannelAdapter` (`send_message`, `receive_message`, `get_delivery_status`), `SimulatedChannelAdapter` e `WhatsAppWebBotAdapter` (cliente HTTP configurável por URL, leitura de token/segredo apenas via variáveis de ambiente e validação HMAC-SHA256 de webhook).
3. `OutreachDispatcher` exige e consome atomicamente uma aprovação F13 válida (`verify_and_consume`) antes do primeiro disparo (`send_initial_outreach`), garante idempotência por `idempotency_key`, persiste `Conversation` e `ConversationMessage` imutáveis, trata falhas de entrega sem marcar `sent_at` e enfileira/despacha respostas agendadas (`queue_reply`, `dispatch_due`, `cancel_queued`, `sync_delivery_status`, `receive_inbound`).
4. Adicionada a rota `POST /api/spector/channels/<channel>/webhook` em `views.py` e `urls.py` sob loopback, flag `spector.enabled` e validação HMAC quando configurada.
5. `OutreachDispatcher` foi conectado em `backend/app/bootstrap.py` e `backend/app/lifecycle.py` como `OrosApplication.spector_channels` (com `SimulatedChannelAdapter("whatsapp")` padrão até configuração externa explícita).

## Arquivos adicionados

- `backend/infrastructure/persistence/migrations/v014_spector_channels.py`: outbox persistente e deduplicação de webhooks.
- `backend/spector/channels.py`: `ChannelAdapter`, `SimulatedChannelAdapter`, `WhatsAppWebBotAdapter`, `OutreachDispatcher`.
- `tests/spector/test_channels_f14.py`: cinco testes focados cobrindo envio autorizado, idempotência, status de entrega, bloqueio sem aprovação, falha de entrega, fila agendada/cancelamento, deduplicação de webhook, assinatura HMAC e bootstrap/disabled.
- `docs/spector/phases/F14.md` e `F14_AUDIT.md`.

## Arquivos alterados

- `backend/infrastructure/persistence/migrations/__init__.py`: migração 14.
- `backend/spector/views.py` e `urls.py`: rota de webhook de canal.
- `backend/app/bootstrap.py` e `lifecycle.py`: `spector_channels`.
- Testes F04/F06–F13 e integração: expectativa de migrações 1–14.
- `docs/spector/IMPLEMENTATION_STATE.md`, `DATA_MODEL.md`, `DECISIONS.md`, `.session-manager/SESSION.md`, `TASKS.md`, `PROJECT_CONTEXT.md`.

## Pendências preservadas

- `SPECTOR-SEC-01` continua aberta: autenticação e autorização próprias nas rotas locais do Spector (F05, F11–F14) antes de qualquer exposição em rede.
- `SPECTOR-VAL-01` continua aberta: validação controlada da F07 com fontes públicas reais.
- Interfaces F05, F11–F13 testadas via Django Client, ainda sem inspeção visual em navegador.
- Bot real de WhatsApp Web não conectado; testes F14 validados via `SimulatedChannelAdapter` e `httpx.MockTransport`.

## Evidências

- `.venv/bin/pytest -q tests/spector/test_channels_f14.py tests/spector/test_approvals_f13.py tests/spector/test_dossier_f12.py tests/spector/test_campaigns_f11.py tests/spector/test_strategy_f10.py tests/spector/test_qualification_f09.py tests/spector/test_problem_detection_f08.py tests/spector/test_research_f07.py tests/spector/test_discovery_f06.py tests/spector/test_services_f05.py tests/spector/test_data_f04.py`: 72 testes passaram (5 F14 e 67 F04–F13).
- `.venv/bin/python backend/manage.py check`: `System check identified no issues (0 silenced).`
- `.venv/bin/pytest -q --ignore=vendor --deselect=tests/test_api.py::test_vault_notes_endpoint --disable-warnings`: 274 testes passaram, 1 excluído (vault externo).
- `git diff --check`: sem erros.

## Próxima fase

F15 Conversation Manager, preservando `SPECTOR-SEC-01` e `SPECTOR-VAL-01`.
