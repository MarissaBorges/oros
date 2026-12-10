# Session Snapshot

- Updated: 2026-12-09 (America/Sao_Paulo); O.R.O.S. `main` (`HEAD` `b7faa18`).
- Active: Spector WhatsApp Web bridge (`oros-spector-whatsapp.service`) conectado (`+556499549769`) e envio real validado para `64981102339` (`status: "read"`).
- Changes (just applied):
  - `backend/spector/channels.py`: `receive_inbound` normaliza o JID do WhatsApp (ex. `556499549769@s.whatsapp.net`) para dígitos antes de buscar a conversa. Mensagens sem conversa prévia (inbound espontâneo) são desviadas para `handle_spontaneous_inbound` (fluxo de boas-vindas + coleta + handoff ao operador).
  - `backend/spector/discovery.py`: `WebSearchConnector.search` retorna `[]` em vez de levantar `RuntimeError` quando a busca web governada está indisponível, de modo que um run de descoberta degrada para 0 hits em vez de falhar com status `partial`.
  - `backend/spector/conversations.py`: novo fluxo de atendimento espontâneo: (1) primeira mensagem envia boas-vindas da Synnet e pede nome/empresa/necessidade; (2) mensagens seguintes coletam informações faltantes via extração de texto livre; (3) quando completo ou o cliente pede humano, envia resumo para `64981102339` (nome na primeira linha, empresa, necessidade, última mensagem, contato), pausa automação e marca conversa como `human` / `operador`.
  - `backend/app/bootstrap.py`: wiring `conversation_manager` no dispatcher WhatsApp.
- Verification:
  - `pytest tests/spector/`: 79 passed (inclui novo `test_spontaneous_inbound_welcome_and_handoff_to_operator`).
  - `node --check services/spector-whatsapp-bridge/server.mjs`: OK.
  - Commit `b7faa18` pushado em `main`.
- Next: Prosseguir com `SPECTOR-VAL-01` (fontes públicas reais F07) ou retomar `OROS-F28`/`OROS-F27`.
- Read first: `PROJECT_CONTEXT.md`, `.session-manager/SESSION.md`, `backend/spector/views.py`, `backend/spector/conversations.py`.
