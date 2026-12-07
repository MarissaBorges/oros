# Session Snapshot

- Updated: 2026-12-07 (America/Sao_Paulo); O.R.O.S. `main`.
- Active: nenhuma; F19 concluída offline (`SPECTOR-SEC-01` encerrada), F20 (final) é a próxima. `OROS-F28` continua pausada.
- Changes F19: migração 18 (`v018_spector_security_privacy.py`), `backend/spector/security.py`, RBAC e sessão em `views.py`/`urls.py`, login UI em `services.html`/`dashboard.html`, `bootstrap.py`/`lifecycle.py`, testes F19 (`tests/spector/test_security_resilience_f19.py`) e documentação.
- Evidence: 6 testes F19 e 89 F04–F19 passaram; regressão offline 291 passaram, 1 teste de vault externo excluído; Django check 0 issues; `git diff --check` limpo.
- Decisions: tokens de operador `spector_tok_*` gravados somente em SHA-256; RBAC (`viewer`/`operator`/`approver`/`admin`); apagamento LGPD preserva `spector_suppression_list` com trilha imutável `spector_lgpd_request`; `SPECTOR-SEC-01` fechada.
- Limits: `SPECTOR-VAL-01` permanece aberta (F07 testada só com fontes simuladas). Bot WhatsApp real e inspeção visual em navegador permanecem externos. F20 ainda não iniciada.
- Next: criar suíte E2E F20 (`tests/spector/test_e2e_release_f20.py`), `docs/spector/OPERATIONS.md` e auditoria final F20.
