# Session Snapshot

- Updated: 2026-12-07 (America/Sao_Paulo); O.R.O.S. `main`.
- Active: nenhuma; F18 concluída offline, F19 é a próxima. `OROS-F28` continua pausada.
- Changes F18: migração 17 (`v017_spector_observability.py`), `backend/spector/analytics.py`, rotas em `views.py`/`urls.py`, bootstrap/lifecycle, testes F18 (`tests/spector/test_analytics_f18.py`) e documentação.
- Evidence: 2 testes F18 e 83 F04–F18 passaram; regressão offline 285 passaram, 1 teste de vault externo excluído; Django check 0 issues; `git diff --check` limpo.
- Decisions: métricas calculadas diretamente do SQLite e `model_usage`; spans imutáveis correlacionam `trace_id` entre campanha, tarefa, agente, modelo, ferramenta e fonte.
- Limits: `SPECTOR-SEC-01` permanece aberta (será fechada na F19). `SPECTOR-VAL-01` permanece aberta (F07 testada só com fontes simuladas). Bot WhatsApp real não conectado. F19 ainda não iniciada.
- Next: ler `docs/spector/IMPLEMENTATION_STATE.md`, `docs/spector/phases/F18_AUDIT.md`, `spector.md` §F19.
