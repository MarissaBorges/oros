# Session Snapshot

- Updated: 2026-12-04 (America/Sao_Paulo); O.R.O.S. `main`.
- Active: nenhuma; F07 concluída offline, F08 é a próxima. `OROS-F28` continua pausada.
- Changes F07: migração 8, `backend/spector/research.py`, bootstrap/lifecycle, testes F07 e documentação.
- Evidence: 9 testes F07 e 27 F04–F07 passaram; regressão offline com `OROS_CFG__RESOURCES__MAX_CPU_PERCENT=100`, 1 teste de vault externo excluído; Django check 0 issues.
- Decisions: fatos exigem trecho literal e fonte; confirmação independente, conflitos e expiração são explícitos; conteúdo web bruto é observação de fonte e contexto para agentes é isolado.
- Limits: `SPECTOR-SEC-01` permanece aberta (API F05 sem autenticação/autorização; manter local, sem exposição em rede). `SPECTOR-VAL-01` permanece aberta (F07 testada só com fontes simuladas; validação com fontes reais futura). CSRF não substitui autenticação. Interface F05 testada via Django Client, sem inspeção visual em navegador. F07 não cria hipóteses de problema.
- Next: ler `docs/spector/IMPLEMENTATION_STATE.md`, `phases/F07_AUDIT.md`, `spector.md` §F08.
