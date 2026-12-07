# Session Snapshot

- Updated: 2026-12-07 (America/Sao_Paulo); O.R.O.S. `main`.
- Active: nenhuma; F10 concluída offline (Etapa 04 encerrada), F11 é a próxima. `OROS-F28` continua pausada.
- Changes F10: migração 11 (`v011_spector_sales_strategy.py`), `backend/spector/strategy.py`, bootstrap/lifecycle, testes F10 (`tests/spector/test_strategy_f10.py`) e documentação.
- Evidence: 8 testes F10 e 53 F04–F10 passaram; regressão offline 255 passaram, 1 teste de vault externo excluído; Django check 0 issues; `git diff --check` limpo.
- Decisions: estratégia exige F09 `current_snapshot` com serviço compatível; `validate_message_grounding` bloqueia promessas fora do catálogo e afirmação de hipótese como fato; rascunhos permanecem em `draft` até F13.
- Limits: `SPECTOR-SEC-01` permanece aberta (API F05 sem autenticação/autorização; manter local, sem exposição em rede). `SPECTOR-VAL-01` permanece aberta (F07 testada só com fontes simuladas; validação com fontes reais futura). Interface F05 sem inspeção visual em navegador. F11 ainda não iniciada.
- Next: ler `docs/spector/IMPLEMENTATION_STATE.md`, `docs/spector/phases/F10_AUDIT.md`, `spector.md` §F11.
