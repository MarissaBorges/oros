# Session Snapshot

- Updated: 2026-12-07 (America/Sao_Paulo); O.R.O.S. `main`.
- Active: nenhuma; F15 concluída offline, F16 é a próxima. `OROS-F28` continua pausada.
- Changes F15: migração 15 (`v015_spector_conversations.py`), `backend/spector/conversations.py`, bootstrap/lifecycle, testes F15 (`tests/spector/test_conversations_f15.py`) e documentação.
- Evidence: 3 testes F15 e 75 F04–F15 passaram; regressão offline 277 passaram, 1 teste de vault externo excluído; Django check 0 issues; `git diff --check` limpo.
- Decisions: modo inicial `approve_each`, respostas validadas contra catálogo F05; perguntas fora da base, interesse, negociação ou opt-out pausam automação; `human_only` bloqueia agente.
- Limits: `SPECTOR-SEC-01` permanece aberta (rotas locais sem autenticação/autorização própria). `SPECTOR-VAL-01` permanece aberta (F07 testada só com fontes simuladas). Bot WhatsApp real não conectado. F16 ainda não iniciada.
- Next: ler `docs/spector/IMPLEMENTATION_STATE.md`, `docs/spector/phases/F15_AUDIT.md`, `spector.md` §F16.
