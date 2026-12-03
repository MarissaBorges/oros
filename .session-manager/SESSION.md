# Session Snapshot

- Updated: 2026-12-03 (America/Sao_Paulo); O.R.O.S. `main`.
- Active: nenhuma; F05 concluída offline, F06 é a próxima. `OROS-F28` continua pausada.
- Changes F05: `backend/spector/services.py`, `views.py`, `urls.py`, `services.html`, `repository.py`; testes F05 e documentação.
- Evidence: 5 testes F05 e 6 F04 passaram; regressão offline passou com `OROS_CFG__RESOURCES__MAX_CPU_PERCENT=100`, 1 teste de vault externo excluído; Django check 0 issues.
- Decisions: catálogo usa versões imutáveis e versão esperada para edição; arquivar preserva histórico; busca pode filtrar por campanha; API de escrita exige CSRF.
- Limits: Spector desativado por padrão; UI/API testadas com Django Client, sem inspeção visual manual; não expor em rede antes de autenticação e controle de acesso. F06 é discovery, sem envio comercial.
- Next: ler `docs/spector/IMPLEMENTATION_STATE.md`, `phases/F05_AUDIT.md`, `spector.md` §F06.
