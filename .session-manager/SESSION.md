# Session Snapshot

- Updated: 2026-12-07 (America/Sao_Paulo); O.R.O.S. `main`.
- Active: nenhuma; F12 concluída offline, F13 é a próxima (conclusão da Etapa 05). `OROS-F28` continua pausada.
- Changes F12: `backend/spector/dossier.py`, rotas e UI em `views.py`/`urls.py`/`dashboard.html`, bootstrap/lifecycle, testes F12 (`tests/spector/test_dossier_f12.py`) e documentação.
- Evidence: 5 testes F12 e 62 F04–F12 passaram; regressão offline 264 passaram, 1 teste de vault externo excluído; Django check 0 issues; `git diff --check` limpo.
- Decisions: abertura da ficha é somente leitura e nunca envia; `approve_opportunity` apenas encaminha para revisão final (`awaiting_approval`); links externos sanitizados e renderização via `textContent`.
- Limits: `SPECTOR-SEC-01` permanece aberta (rotas F05/F11/F12 sem autenticação/autorização; manter local, sem exposição em rede). `SPECTOR-VAL-01` permanece aberta (F07 testada só com fontes simuladas). Interfaces F05/F11/F12 sem inspeção visual em navegador. F13 ainda não iniciada.
- Next: ler `docs/spector/IMPLEMENTATION_STATE.md`, `docs/spector/phases/F12_AUDIT.md`, `spector.md` §F13.
