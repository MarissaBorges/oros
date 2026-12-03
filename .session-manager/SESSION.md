# Session Snapshot

- Updated: 2026-12-03 (America/Sao_Paulo); project O.R.O.S., branch `main`, base `4625723`.
- Active: nenhuma fase Spector; F02 concluída offline. `OROS-F28` permanece pausada. F03 não iniciada.
- Changed: `backend/spector/`, `backend/infrastructure/models/{openai_provider,inference_runtime,consumption}.py`, `backend/core/model_router.py`, `backend/infrastructure/persistence/migrations/v005_model_usage.py`, contratos/config/bootstrap, testes e `docs/spector/`. `spector.md` é arquivo não rastreado do usuário, preservado.
- Evidence: F02 25 testes focados passaram; regressão offline passou com `OROS_CFG__RESOURCES__MAX_CPU_PERCENT=100` e 1 teste de vault externo excluído; `manage.py check` 0 issues. Regressão inicial sem override falhou em 7 testes de background porque host/probe estava em 100% CPU (limite padrão 85%).
- Decisions/limits: ledger central reserva/liquida custo por tokens e persiste por mês; preço padrão apenas `gpt-4o-mini`; API real não chamada; execução de ferramentas segue para F03.
- Next: revisar `docs/spector/phases/F02_AUDIT.md`; iniciar F03 após aceite; ler contratos Gateway/Guardian.
- Read first: `docs/spector/IMPLEMENTATION_STATE.md`, `docs/spector/phases/F02_AUDIT.md`, `.session-manager/TASKS.md`.
