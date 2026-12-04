# Session Snapshot

- Updated: 2026-12-04 (America/Sao_Paulo); O.R.O.S. `main`.
- Active: nenhuma; F06 concluída offline, F07 é a próxima. `OROS-F28` continua pausada.
- Changes F06: migração 7, `backend/spector/discovery.py`, bootstrap/lifecycle, testes F06 e documentação.
- Evidence: 6 testes F06 e 18 F04–F06 passaram; regressão offline com `OROS_CFG__RESOURCES__MAX_CPU_PERCENT=100`, 1 teste de vault externo excluído; Django check 0 issues.
- Decisions: web via ToolRegistry/ExecutionGateway, fontes estruturadas injetáveis; identidade forte cria/vincula Company, busca web gera candidato fraco; orçamento de tentativas e retomada persistidos.
- Limits: `SPECTOR-SEC-01` permanece aberta entre fases: API F05 sem autenticação/autorização própria; commit `66f3953` restringe a loopback. Manter O.R.O.S. local e não expor em rede. CSRF não substitui autenticação. Interface F05 testada via Django Client, sem inspeção visual em navegador. Discovery não cria evidência ou hipóteses.
- Next: ler `docs/spector/IMPLEMENTATION_STATE.md`, `phases/F06_AUDIT.md`, `spector.md` §F07.
