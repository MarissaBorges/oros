# Session Snapshot

- Updated: 2026-12-03 (America/Sao_Paulo); O.R.O.S. `main`.
- Active: nenhuma; F03 concluída offline, F04 é a próxima. `OROS-F28` continua pausada.
- Changes F03: `backend/spector/agents.py`, `backend/spector/inference.py`, `backend/cognition/tool_use.py`, `backend/app/bootstrap.py`, `backend/app/lifecycle.py`, `tests/spector/test_agents_f03.py`, `docs/spector/phases/F03*.md`.
- Evidence: 7 testes F03 e 12 combinados com F23 passaram; regressão offline passou com `OROS_CFG__RESOURCES__MAX_CPU_PERCENT=100`, 1 teste de vault externo excluído; Django check 0 issues.
- Decisions: capacidades por perfil, Gateway obrigatório, P0 no background, EventBus e logs para resultados; tarefas idempotentes recuperáveis.
- Limits: API OpenAI real não chamada; continuação de tool calls OpenAI usa observação como nova mensagem, sem `function_call_output`/`previous_response_id`; nenhum fluxo comercial ainda.
- Next: ler `docs/spector/IMPLEMENTATION_STATE.md`, `phases/F03_AUDIT.md`, guia F04; modelar entidades e migrações comerciais.
