# Session Snapshot

- Updated: 2026-12-07 (America/Sao_Paulo); O.R.O.S. `main`.
- Active: nenhuma; F11 concluída offline, F12 é a próxima. `OROS-F28` continua pausada.
- Changes F11: migração 12 (`v012_spector_opportunity_workflow.py`), `backend/spector/campaigns.py`, `backend/spector/dashboard.html`, rotas em `views.py`/`urls.py`, bootstrap/lifecycle, testes F11 e documentação.
- Evidence: 4 testes F11 e 57 F04–F11 passaram; regressão offline 259 passaram, 1 teste de vault externo excluído; Django check 0 issues; `git diff --check` limpo.
- Decisions: estados de oportunidade e eventos persistidos no SQLite com SSE local; painel protegido por loopback/CSRF enquanto `SPECTOR-SEC-01` segue aberta.
- Limits: `SPECTOR-SEC-01` permanece aberta (rotas F05/F11 sem autenticação/autorização; manter local, sem exposição em rede). `SPECTOR-VAL-01` permanece aberta (F07 testada só com fontes simuladas). Interfaces F05/F11 sem inspeção visual em navegador. F12 ainda não iniciada.
- Next: ler `docs/spector/IMPLEMENTATION_STATE.md`, `docs/spector/phases/F11_AUDIT.md`, `spector.md` §F12.
