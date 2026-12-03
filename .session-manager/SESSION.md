# Session Snapshot

- Updated: 2026-12-03 (America/Sao_Paulo); O.R.O.S. `main`.
- Active: nenhuma; F04 concluída offline, F05 é a próxima. `OROS-F28` continua pausada.
- Changes F04: `backend/spector/models.py`, `repository.py`, `backend/infrastructure/persistence/migrations/v006_spector_foundation.py`, bootstrap/lifecycle, testes F04 e `docs/spector/`.
- Evidence: 6 testes F04 passaram; regressão offline final passou com `OROS_CFG__RESOURCES__MAX_CPU_PERCENT=100`, 1 teste de vault externo excluído; Django check 0 issues. Uma execução intermediária teve uma falha de corrida em notificação `completed`, reproduzida como sucesso no teste isolado e na suíte repetida.
- Decisions: mesmo SQLite WAL do Core; tabelas comerciais distintas de Evidence/Conversation operacionais; documento/domínio únicos, nome/localização apenas candidatos.
- Limits: F04 não implementa cadastro UI/API, scoring F09 nem aprovação/envio F13/F14.
- Next: ler `docs/spector/IMPLEMENTATION_STATE.md`, `DATA_MODEL.md`, `phases/F04_AUDIT.md`; iniciar F05.
