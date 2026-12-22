# OROS Events Cinematic — Phase G3 Report: Relay V3 & Chronos V1.1

Status: **Implementada (aguardando homologação visual em navegador `1920x1080`)**  
G1 & G2 Status: **A CONFIRMAR**  
Data: 2026-12-22

## Resumo

- **Email — Relay V3 (`Spatial Unfold`):** criado `frontend/js/scenes/email-relay.js` preservando Canvas `#signals` (22 ondas + 110 partículas), envelope 3D (`.mail-flap`, `.letter` fan-out), `unfold()` via Web Animations API (`.evt-relay-flight`), `.evt-relay-primary` + até 2 `.evt-relay-satellite` + `.evt-relay-rail`, retorno visual ao envelope e estado verde `#34d399` somente na confirmação. Contador exibe exclusivamente `selected_count`. Nenhuma duplicação de mensagens; nenhuma mutação Gmail; `textContent` / `createElement` apenas.
- **Calendar — Chronos V1.1 (`Temporal Warp`):** criado `frontend/js/scenes/calendar-chronos.js` preservando Canvas `#space` (glow, 160 streaks de warp, 4 anéis morphing, 60 ticks, ponteiros no fuso do usuário, parallax), cards `.evt-chronos-event`, linha temporal com `AGORA`, intervalos livres (`CalendarSync.summarize`) suprimidos em cobertura parcial/indisponível, conflitos reais, eventos de dia inteiro, recorrências e travessia de meia-noite. Somente leitura.
- **Consolidação de newsletters (G3.3):**
  - `backend/integrations/newsletters.py`: tabela aditiva `newsletter_item_presentations` no mesmo SQLite (mantendo `newsletter_presentations` legada intacta) + `record_item_state`, `get_item_states`, `is_message_fully_presented` e `reconcile_relay_messages`.
  - `backend/events/event_runner.py`: gravação granular `selected` em `news`/`technology`, reconciliação do `email` (Relay) antes da exibição sem segunda coleta Gmail, e `confirm_newsletter_presented` retornando `message_fully_presented`.
  - `backend/views.py`: `POST /api/events/newsletters/confirm` valida `(execution_id, message_id, item_id)` + `user_id`, `state` (`presented`/`interrupted`) e `evidence`, garantindo idempotência e que apresentação parcial não exclua a newsletter do Relay.
- **Limite honesto:** evidência enviada pelo cliente (`tts_ended`/`explicit_confirmation`) confirma o ciclo da interface, mas o backend não comprova atenção humana.
- **Protótipos originais:** `OROS_DESIGN_SPEC/` permanece intacto.

## Arquivos modificados/criados

- `docs/OROS_EVENTS_CINEMATIC_PHASE_G3_SPEC.md`
- `docs/OROS_EVENTS_CINEMATIC_PHASE_G3.md`
- `backend/integrations/newsletters.py`
- `backend/events/event_runner.py`
- `backend/views.py`
- `frontend/js/scenes/email-relay.js`
- `frontend/js/scenes/calendar-chronos.js`
- `frontend/js/event-presentation.js`
- `frontend/css/event-presentation.css`
- `tests/events/test_cinematic_phase_g3.py`
- `tests/frontend/test_event_presentation.mjs`
- `.session-manager/TASKS.md`, `.session-manager/SESSION.md`

## Pendências mantidas

- Homologação visual humana em `1920x1080` para G1, G2 e G3 (`playwright` ausente na `.venv`).
- Consentimento real Google OAuth (usuário via Tailscale) e validação live Open-Meteo / MPRIS / PipeWire.
- Phase G4 não iniciada; aguardando aprovação do usuário.
