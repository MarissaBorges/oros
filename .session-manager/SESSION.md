# Session Snapshot

- Updated: 2026-12-07 (America/Sao_Paulo); O.R.O.S. `main`.
- Active: nenhuma; F13 concluída offline (Etapa 05 / MVP Funcional encerrada), F14 é a próxima. `OROS-F28` continua pausada.
- Changes F13: migração 13 (`v013_spector_send_approvals.py`), `backend/spector/approvals.py`, revogação em `dossier.py`, rotas/UI em `views.py`/`urls.py`/`dashboard.html`, bootstrap/lifecycle, testes F13 e documentação.
- Evidence: 5 testes F13 e 67 F04–F13 passaram; regressão offline 269 passaram, 1 teste de vault externo excluído; Django check 0 issues; `git diff --check` limpo.
- Decisions: token único (SHA-256) vinculado a conteúdo/versão/canal/destinatário; falhas de expiração/divergência gravam revogação/auditoria antes de falhar; edição revoga aprovação ativa.
- Limits: `SPECTOR-SEC-01` permanece aberta (rotas F05/F11–F13 sem autenticação/autorização; manter local, sem exposição em rede). `SPECTOR-VAL-01` permanece aberta (F07 testada só com fontes simuladas). Interfaces F05/F11–F13 sem inspeção visual em navegador. F14 ainda não iniciada.
- Next: ler `docs/spector/IMPLEMENTATION_STATE.md`, `docs/spector/phases/F13_AUDIT.md`, `spector.md` §F14.
