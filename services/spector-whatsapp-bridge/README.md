# O.R.O.S. Spector — Micro-Bridge WhatsApp Web (Baileys)

Serviço local leve em Node.js usando `@whiskeysockets/baileys` (conexão multi-device direta via WebSocket, sem Chromium) no contrato HTTP esperado pelo `WhatsAppWebBotAdapter` (`backend/spector/channels.py`).

## Execução

```bash
./scripts/start-spector-whatsapp.sh
```

Ou via `systemd --user`:

```bash
./scripts/install-systemd-services.sh
```

## Variáveis de Ambiente

| Variável | Padrão | Descrição |
|---|---|---|
| `SPECTOR_WHATSAPP_HOST` | `127.0.0.1` | Host de bind (restrito a loopback). |
| `SPECTOR_WHATSAPP_PORT` | `3001` | Porta HTTP local do bridge. |
| `SPECTOR_WHATSAPP_AUTH_DIR` | `<repo>/data/spector-whatsapp-auth` | Pasta onde a sessão pareada é persistida. |
| `SPECTOR_WHATSAPP_BOT_TOKEN` | *(vazio)* | Token Bearer opcional exigido em todas as rotas exceto `/health`. |
| `SPECTOR_WEBHOOK_URL` | `http://127.0.0.1:8000/api/spector/channels/whatsapp/webhook` | Destino de mensagens recebidas. |
| `SPECTOR_WHATSAPP_WEBHOOK_SECRET` | *(vazio)* | Segredo HMAC-SHA256 (`X-Spector-Signature`) para webhooks. |

## Rotas HTTP

- `GET /health`
- `GET /session`
- `POST /session/qr` (e `GET /qr`)
- `POST /session/disconnect` (e `DELETE /session`)
- `POST /messages`
- `GET /messages/:id`
