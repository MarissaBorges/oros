# Session Snapshot

- Updated: 2026-12-07 (America/Sao_Paulo); O.R.O.S. `main`.
- Active: nenhuma; F00–F20 concluídas offline (`SPECTOR-SEC-01` encerrada na F19). `OROS-F28` continua pausada.
- Changes F20: `tests/spector/test_e2e_release_f20.py`, `docs/spector/OPERATIONS.md` e documentação final (`F20.md`, `F20_AUDIT.md`, `IMPLEMENTATION_STATE.md`, `DECISIONS.md`, `TASKS.md`, `SESSION.md`, `PROJECT_CONTEXT.md`).
- Evidence: 110 passaram em `tests/spector/`; regressão offline 292 passaram, 1 excluído (`tests/test_api.py::test_vault_notes_endpoint`); Django check 0 issues; `git diff --check` limpo.
- Decisions: suíte E2E de 16 etapas comprova reinício completo com persistência, supressão global pós-opt-out/LGPD, métricas/traces e RBAC HTTP; guia operacional em `docs/spector/OPERATIONS.md`.
- Limits: `SPECTOR-VAL-01` permanece aberta (F07 testada só com fontes simuladas). Pareamento real do bot WhatsApp Web e inspeção visual em navegador real permanecem externos.
- Next: executar validações externas (`SPECTOR-VAL-01`, bot WhatsApp Web, inspeção visual) conforme `docs/spector/OPERATIONS.md` quando autorizado pelo usuário.
