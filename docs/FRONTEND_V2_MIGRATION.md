# Migração Oficial do Frontend v2, Vault Bridge e Interface do Spector

Data da conclusão: **2026-12-08**

## 1. Resumo da Mudança

O antigo `frontend-v2-test/` foi integrado às APIs reais do Django, validado e promovido oficialmente para `frontend/`, substituindo o frontend legado anterior.

### Principais entregas
1. **Obsidian Vault Bridge no Django (`backend/vault_bridge.py`)**:
   - Portado de `vault_server.py` diretamente para o servidor Django oficial (`backend/urls.py`).
   - Expõe `/api/vault/{info,tree,note,asset,templates,from-template,books,books/status,books/search,bases,canvas,git/*}` com proteção de path traversal, exclusão segura para `.trash/` e aprovação Guardian em deleções não confirmadas.
2. **Backend Operacional do Spector (`backend/spector/`)**:
   - `channels.py` e `bootstrap.py`: suporte a sessão WhatsApp, geração/consulta de QR Code e desconexão tanto no `WhatsAppWebBotAdapter` (`SPECTOR_WHATSAPP_BOT_URL`) quanto no `SimulatedChannelAdapter` (modo simulação explícita).
   - Novos endpoints locais (com loopback obrigatório e suporte a RBAC quando tokens estiverem provisionados):
     - `GET /api/spector/overview` — status ativo/inativo, sessão WhatsApp, timestamps (`last_run_at`, `last_search_at`, `last_message_sent_at`), fontes configuradas, contagens, campanhas, oportunidades e últimas buscas.
     - `POST /api/spector/toggle` — ativa/desativa o Spector persistindo em `ConfigManager`.
     - `GET /api/spector/whatsapp/status`, `POST /api/spector/whatsapp/qr`, `POST /api/spector/whatsapp/disconnect`.
     - `GET /api/spector/discovery/sources`, `POST /api/spector/discovery/run`.
     - `POST /api/spector/outreach/send` — cria `OutreachDraft`, emite aprovação single-use explícita via `OutreachApprovalService` e envia pelo canal configurado via `OutreachDispatcher`.
3. **Padrão de Interface de Automações Integrado a Temas (`docs/AUTOMATION_UI_STANDARD.md`)**:
   - `frontend/css/automations.css` (100% baseado em tokens CSS de `tokens.css`, sem cores hex hardcoded).
   - `frontend/js/automations/contract.js` (`validateAutomationPlugin`, `createThemeBridge` com `MutationObserver`, helpers `.oros-auto-*`).
   - `frontend/js/automations/qr-encoder.js` (gerador SVG QR Code ISO/IEC 18004 puro sem dependências externas).
   - `frontend/js/automations/plugins/spector.js` (painel completo do Spector).
   - `frontend/js/automations/plugins/builtin-oros.js` (módulos nativos: Wake Word PipeWire, Arch Sentinel, Vault Gardener & Git, Guardian P0–P4, Background Runtime).
4. **Conexão dos 14 Módulos às APIs Reais**:
   - Centralizada via `frontend/js/api-client.js`, `frontend/js/realtime-voice.js` (`#rt-voice-hud` + SSE `/api/voice/realtime/events`), hidratação de `/api/user/preferences` em `store.js`, e integração com fallback gracioso em todas as 14 views.

---

## 2. Mapa dos 14 Módulos e Endpoints

| Módulo | Rota SPA | Endpoints Principais |
|---|---|---|
| Dashboard | `#dashboard` | `/api/dashboard/summary`, `/api/spector/overview`, `/api/chat` |
| Immersion | `#immersion` | `/api/voice/realtime/*`, `/api/chat` |
| Projects | `#projects` | `/api/projects`, `/api/code/agy`, `/api/code/task`, `/api/war-room` |
| Knowledge | `#knowledge` | `/api/vault/{info,tree,note,asset,templates,from-template,books,bases,canvas,git/*}` |
| Research | `#research` | `/api/research`, `/api/vault/note` |
| Focus | `#focus` | `/api/context/active`, `/api/runtime/message` |
| Tasks | `#tasks` | `/api/runtime/tasks`, `/api/guardian`, `/api/guardian/<id>/approve` |
| Pulse | `#pulse` | `/api/foundation/health`, `/api/runtime/notifications` |
| Memory | `#memory` | `/api/status`, `/api/vault/notes`, `/api/chat/history`, `/api/vault/note` |
| Command | `#command` | `/api/terminal/run`, `/api/capabilities/windows`, `/api/sentinel/status` |
| Automations | `#automations` | `/api/spector/*`, `/api/voice/wake/*`, `/api/sentinel/status`, `/api/vault/git/*`, `/api/guardian`, `/api/runtime/tasks` |
| Chat | `#chat` | `/api/chat/history`, `/api/chat/stream`, `/api/chat`, `/api/voice/speak` |
| System | `#system` | `/api/sentinel/status`, `/api/status`, `/api/foundation/health`, `/api/voice/status`, `/api/google/status` |
| Config | `#config` | `/api/user/preferences`, `/api/voice/config`, `/api/voice/wake/toggle` |

---

## 3. Como Parear o WhatsApp do Spector com o Celular

O O.R.O.S. já inclui o micro-bridge local em Node.js com `@whiskeysockets/baileys` (`services/spector-whatsapp-bridge/`):

1. Suba o micro-bridge do WhatsApp e o servidor Django (ou instale ambos via `./scripts/install-systemd-services.sh`):
   ```bash
   ./scripts/start-spector-whatsapp.sh
   # em outro terminal:
   ./scripts/start-oros.sh
   ```
   (`scripts/start-oros.sh` já define `SPECTOR_WHATSAPP_BOT_URL=http://127.0.0.1:3001` por padrão).
2. Acesse `http://127.0.0.1:8000/#automations` e selecione **Spector**.
3. Clique em **Ativar Spector** (se estiver desativado) e depois em **Gerar QR Code**.
4. No celular: **WhatsApp → Aparelhos conectados → Conectar um aparelho** e escaneie o QR Code exibido no painel.
5. Assim que o Baileys confirmar a conexão, o status muda automaticamente para **Conectado** (a sessão fica persistida em `data/spector-whatsapp-auth/`). Você pode selecionar as fontes, rodar uma busca manual e aprovar o envio de mensagem diretamente para o cliente escolhido.
