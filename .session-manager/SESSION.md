# Session Snapshot

- Updated: 2026-12-07 (America/Sao_Paulo); O.R.O.S. `main`.
- Active: nenhuma; F17 concluída offline (Etapa 06 / Marco 2 encerrado), F18 é a próxima. `OROS-F28` continua pausada.
- Changes F17: migração 16 (`v016_spector_outreach_policies.py`), `backend/spector/policies.py`, bootstrap/lifecycle, testes F17 (`tests/spector/test_policies_f17.py`) e documentação.
- Evidence: 3 testes F17 e 81 F04–F17 passaram; regressão offline 283 passaram, 1 teste de vault externo excluído; Django check 0 issues; `git diff --check` limpo.
- Decisions: `OutreachPolicyGuard` centraliza atrasos 1–30 min, cadência 5 min, supressão global, modo `CAUTION` e auto-pausa >= 24h; pesquisa e qualificação seguem liberadas em `PAUSED`.
- Limits: `SPECTOR-SEC-01` permanece aberta (até F19). `SPECTOR-VAL-01` permanece aberta (F07 testada só com fontes simuladas). Bot WhatsApp real não conectado. F18 ainda não iniciada.
- Next: ler `docs/spector/IMPLEMENTATION_STATE.md`, `docs/spector/phases/F17_AUDIT.md`, `spector.md` §F18.
