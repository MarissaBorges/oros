# Session Snapshot

- Updated: 2026-12-04 (America/Sao_Paulo); O.R.O.S. `main`.
- Active: nenhuma; F08 concluída offline, F09 é a próxima. `OROS-F28` continua pausada.
- Changes F08: migração 9, `backend/spector/problem_detection.py`, bootstrap/lifecycle, testes F08 e documentação. `SPECTOR-VAL-01` foi registrada em commit separado `b03ab2a` antes da F08.
- Evidence: 10 testes F08 e 37 F04–F08 passaram; regressão offline com `OROS_CFG__RESOURCES__MAX_CPU_PERCENT=100`, 1 teste de vault externo excluído; Django check 0 issues.
- Decisions: sem evidência suficiente não há hipótese; duas fontes independentes sustentam regras específicas; confiança é determinística, impacto depende de suporte próprio, texto externo isolado.
- Limits: `SPECTOR-SEC-01` permanece aberta (API F05 sem autenticação/autorização; manter local, sem exposição em rede). `SPECTOR-VAL-01` permanece aberta (F07 testada só com fontes simuladas; validação com fontes reais futura). CSRF não substitui autenticação. Interface F05 sem inspeção visual em navegador. F09 ainda não iniciada.
- Next: ler `docs/spector/IMPLEMENTATION_STATE.md`, `phases/F08_AUDIT.md`, `spector.md` §F09.
