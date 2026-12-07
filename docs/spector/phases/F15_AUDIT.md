# Auditoria de implementação — F15

Data: 2026-12-07. Base: `main` após `7354d5c` (F14). Estado: concluída e validada offline.

## O que foi feito

1. A migração 15 (`v015_spector_conversations.py`) cria `spector_conversation_control` para registrar o modo de atendimento (`auto_authorized`, `approve_each`, `human_only`), pausa de automação, motivo e última intenção identificada por conversa.
2. `classify_intent` e `ConversationManager` (`backend/spector/conversations.py`) classificam respostas recebidas contra recusas explícitas/ambíguas, pedido humano, negociação/sensível, interesse comercial, objeções cadastradas (`service.objections`/`responses_to_objections`), perguntas cobertas pelo serviço e perguntas fora da base.
3. Perguntas cobertas e objeções conhecidas geram respostas ancoradas exclusivamente nos campos cadastrados do serviço F05 e validadas por `validate_message_grounding`. No modo `approve_each`, a resposta fica retida em `pending_reply` até aprovação humana (`approve_pending_reply`); no modo `auto_authorized`, é enfileirada com atraso agendado.
4. Perguntas fora da base, interesse comercial, negociação ou ambiguidades pausam a automação e encaminham para revisão humana (`requires_human` ou `handoff_service.trigger_handoff` na F16). Recusas explícitas cancelam envios pendentes, encerram a conversa e acionam o registro de supressão quando `policy_guard` estiver conectado (F17).
5. `takeover_human`, `send_human_message` e `resume_automation` garantem bloqueio total do agente sob atendimento humano e exigem ator humano explícito para retomar a automação.
6. `ConversationManager` foi conectado em `backend/app/bootstrap.py` e `backend/app/lifecycle.py` como `OrosApplication.spector_conversations`.

## Arquivos adicionados

- `backend/infrastructure/persistence/migrations/v015_spector_conversations.py`: controle de modo de atendimento e pausa por conversa.
- `backend/spector/conversations.py`: `classify_intent` e `ConversationManager`.
- `tests/spector/test_conversations_f15.py`: três testes focados cobrindo respostas da base no modo `approve_each`/`auto_authorized`, objeções, perguntas fora da base, interesse comercial, assunção humana, envio humano, retomada após reinício, opt-out e bootstrap/disabled.
- `docs/spector/phases/F15.md` e `F15_AUDIT.md`.

## Arquivos alterados

- `backend/infrastructure/persistence/migrations/__init__.py`: migração 15.
- `backend/app/bootstrap.py` e `lifecycle.py`: `spector_conversations`.
- Testes F04/F06–F14 e integração: expectativa de migrações 1–15.
- `docs/spector/IMPLEMENTATION_STATE.md`, `DATA_MODEL.md`, `DECISIONS.md`, `.session-manager/SESSION.md`, `TASKS.md`, `PROJECT_CONTEXT.md`.

## Pendências preservadas

- `SPECTOR-SEC-01` continua aberta: autenticação e autorização próprias nas rotas locais do Spector antes de qualquer exposição em rede.
- `SPECTOR-VAL-01` continua aberta: validação controlada da F07 com fontes públicas reais.
- Interfaces F05, F11–F13 testadas via Django Client, ainda sem inspeção visual em navegador.
- Bot real de WhatsApp Web não conectado; testes F14–F15 validados com adaptador simulado/mock.

## Evidências

- `.venv/bin/pytest -q tests/spector/test_conversations_f15.py tests/spector/test_channels_f14.py tests/spector/test_approvals_f13.py tests/spector/test_dossier_f12.py tests/spector/test_campaigns_f11.py tests/spector/test_strategy_f10.py tests/spector/test_qualification_f09.py tests/spector/test_problem_detection_f08.py tests/spector/test_research_f07.py tests/spector/test_discovery_f06.py tests/spector/test_services_f05.py tests/spector/test_data_f04.py`: 75 testes passaram (3 F15 e 72 F04–F14).
- `.venv/bin/python backend/manage.py check`: `System check identified no issues (0 silenced).`
- `.venv/bin/pytest -q --ignore=vendor --deselect=tests/test_api.py::test_vault_notes_endpoint --disable-warnings`: 277 testes passaram, 1 excluído (vault externo).
- `git diff --check`: sem erros.

## Próxima fase

F16 Human Handoff, preservando `SPECTOR-SEC-01` e `SPECTOR-VAL-01`.
