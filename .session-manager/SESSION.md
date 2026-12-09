# Session Snapshot

- Updated: 2026-12-09 (America/Sao_Paulo); O.R.O.S. `main`.
- Active: Spector WhatsApp Web bridge (`oros-spector-whatsapp.service`) e acesso via Tailscale (`100.124.55.102`) habilitados para pareamento QR na UI (`automations/spector`) e envio de teste pendente para `5564981102339`.
- Changes:
  - `backend/spector/views.py`: `_local_only` agora aceita hosts explicitamente configurados em `DJANGO_ALLOWED_HOSTS` com IP loopback ou Tailscale CGNAT (`100.64.0.0/10`), mantendo bloqueio (403) para LAN/IPs públicos e hosts não listados.
  - `tests/spector/test_operational_api.py`: adicionado caso validando acesso Tailscale explícito (200) vs bloqueio RFC1918 (403).
  - Serviço `systemd --user`: `oros-spector-whatsapp.service` instalado e ativo em `127.0.0.1:3001`; `oros-server.service` reiniciado.
- Verification:
  - `pytest tests/spector/test_operational_api.py test_security_resilience_f19.py test_services_f05.py test_campaigns_f11.py test_dossier_f12.py`: `26 passed in 2.09s`.
  - `backend/manage.py check`: `0 issues`.
  - `POST http://100.124.55.102:8000/api/spector/whatsapp/qr`: `status: "qr_ready"` com `qr_svg` real (6721 chars) do `whatsapp_web_bot`.
- Next: Usuário deve clicar em **Gerar QR Code** em `automations/spector` e escanear no WhatsApp; após conectar, enviar mensagem de teste para `+5564981102339`.
- Read first: `PROJECT_CONTEXT.md`, `.session-manager/SESSION.md`, `backend/spector/views.py`.
