# Session Snapshot

- Updated: 2026-12-09 (America/Sao_Paulo); O.R.O.S. `main`.
- Active: Spector WhatsApp Web bridge (`oros-spector-whatsapp.service`) conectado (`+556499549769`) e envio real validado para `64981102339` (`status: "read"`).
- Changes:
  - `backend/spector/views.py`: `_local_only` aceita hosts em `DJANGO_ALLOWED_HOSTS` via loopback ou Tailscale CGNAT (`100.64.0.0/10`).
  - `services/spector-whatsapp-bridge/server.mjs`: adicionada resolução canônica de JID via `sock.onWhatsApp(...)` com normalização automática de DDI `55` e variante 8/9 dígitos BR + reconexão imediata em `515 restartRequired`.
  - `tests/spector/test_operational_api.py`: cobertura de acesso Tailscale vs bloqueio RFC1918.
  - Serviço `systemd --user`: `oros-spector-whatsapp.service` instalado e ativo em `127.0.0.1:3001`.
- Verification:
  - `POST /api/spector/outreach/send` para `64981102339`: `HTTP 201`, `external_message_id=3EB0B4488C2F7C7264DC5E`, entrega confirmada (`status="read"`, `status_code=4`).
  - `node --check services/spector-whatsapp-bridge/server.mjs` e `pytest tests/spector/test_whatsapp_bridge_integration.py`: `1 passed`.
- Next: Prosseguir com `SPECTOR-VAL-01` (fontes públicas reais F07) ou retomar `OROS-F28`/`OROS-F27`.
- Read first: `PROJECT_CONTEXT.md`, `.session-manager/SESSION.md`, `backend/spector/views.py`.
