# Session Snapshot

- Updated: 2026-12-07 (America/Sao_Paulo); O.R.O.S. `main`.
- Active: nenhuma; F14 concluída offline, F15 é a próxima. `OROS-F28` continua pausada.
- Changes F14: migração 14 (`v014_spector_channels.py`), `backend/spector/channels.py`, rota webhook em `views.py`/`urls.py`, bootstrap/lifecycle, testes F14 (`tests/spector/test_channels_f14.py`) e documentação.
- Evidence: 5 testes F14 e 72 F04–F14 passaram; regressão offline 274 passaram, 1 teste de vault externo excluído; Django check 0 issues; `git diff --check` limpo.
- Decisions: `WhatsAppWebBotAdapter` isolado atrás de `ChannelAdapter` com segredos em env e HMAC; `OutreachDispatcher` consome aprovação F13 e usa outbox idempotente.
- Limits: `SPECTOR-SEC-01` permanece aberta (rotas locais sem autenticação/autorização própria). `SPECTOR-VAL-01` permanece aberta (F07 testada só com fontes simuladas). Bot WhatsApp real não conectado (testado via `MockTransport` e `SimulatedChannelAdapter`). F15 ainda não iniciada.
- Next: ler `docs/spector/IMPLEMENTATION_STATE.md`, `docs/spector/phases/F14_AUDIT.md`, `spector.md` §F15.
