# OROS Events Cinematic — Phase G3 Specification: Relay V3 (Spatial Unfold) & Chronos V1.1 (Temporal Warp)

Status: **Approved for Phase G3 Implementation**  
G1 & G2 Status: **A CONFIRMAR** (aguardando homologação visual humana em navegador `1920x1080`).  
Scope: G3.1–G3.11 (integração fiel de `OROS_Email_Relay_V3.html` e `OROS_Calendar_Chronos_V11.html`, consolidação de granularidade/exclusão de newsletters, reconciliação do Relay sem recoleta Gmail, sincronização `NarrationSync`, `SceneScope` e testes focados).  
Out of scope: Modificar `OROS_DESIGN_SPEC/*`, alterar sequências `Cheguei`/`Bom dia`, adicionar mutações Gmail/Calendar na apresentação, criar novo fluxo OAuth ou iniciar G4 automaticamente.

## Referências oficiais

- `OROS_DESIGN_SPEC/OROS_Email_Relay_V3.html` → `frontend/js/scenes/email-relay.js`
- `OROS_DESIGN_SPEC/OROS_Calendar_Chronos_V11.html` → `frontend/js/scenes/calendar-chronos.js`

## Matriz de compatibilidade e adaptação

### G3.1–G3.2 — Email / Relay V3

| Campo do protótipo | Campo real do payload (`email`) | Comportamento quando ausente |
| --- | --- | --- |
| `id` | `msg.id` | Ignorar item inválido |
| `sender` | `msg.from` (nome extraído com segurança) | `"Remetente não informado"` |
| `meta` | `msg.date` (formatado no fuso configurado) | Omitido |
| `title` | `msg.subject` | `"Sem assunto"` |
| `summary` | `msg.snippet` (texto puro, sem HTML ativo) | `""` |
| `priority` | `msg.priority` (`"important"` → `"IMPORTANTE"`) | `""` (nunca inventar urgência) |
| `action` | `msg.possible_action` | Omitido / `"Nenhuma ação identificada"` |
| `received` / `count` | `data.selected_count` / `messages.length` | Contador reflete apenas selecionadas, nunca total não lidas |

- Semântica: `collected` → `selected` → `displayed` → `narrated` → `completed` | `interrupted`.
- O retorno visual ao envelope / animação verde `#34d399` **não** executa arquivamento, marcação como lida, exclusão ou alteração de labels no Gmail.
- Nunca duplicar mensagens para preencher cards satélites.
- Zero imagens privadas, pixels de rastreamento, scripts ou HTML externo.

### G3.3 — Consolidação de Newsletters

- Persistência aditiva no mesmo SQLite (`newsletter_item_presentations`): chave `(user_id, execution_id, message_id, item_id)`, preservando `newsletter_presentations` legada sem inventar granularidade retroativa.
- Confirmação via `POST /api/events/newsletters/confirm` e `EventRunner.confirm_newsletter_presented` aceita `execution_id`, `message_id`, `item_id` opcional, `state` (`presented`/`interrupted`) e `evidence`.
- Limite honesto: evidência reportada pelo cliente (`tts_ended`, `explicit_confirmation`) confirma o ciclo da interface, mas o backend não comprova atenção humana.
- Exclusão configurável do Relay (`excludePresentedNewslettersFromRelay` ou regra `exclude_from_relay: true`): ocorre apenas quando a mensagem inteira (ou todos os itens selecionados dela) está confirmada como `presented` para o usuário autorizado.
- Reconciliação antes da exibição do Relay: se `news`/`technology` confirmaram mensagens durante a mesma execução, `event_runner` filtra `messages` do `email` usando o histórico atualizado sem segunda coleta Gmail.

### G3.4–G3.6 — Calendar / Chronos V1.1

| Campo do protótipo | Campo real do payload (`calendar`) | Comportamento |
| --- | --- | --- |
| `id` / `calendar_id` | `ev.id`, `ev.calendar_id` | Preserva identificador da ocorrência (`recurrence_id`) |
| `title` | `ev.title` | `"Sem título"` |
| `start` / `end` | `ev.start`, `ev.end` (ISO UTC, convertidos para fuso do usuário) | Eventos que atravessam meia-noite são recortados à janela do dia com indicação |
| `all_day` | `ev.all_day` | Exibido como dia inteiro sem inflar faixa horária fictícia |
| `free_intervals` | `data.free_intervals` (`CalendarSync.summarize`) | Exibido apenas quando cobertura disponível (nunca em `unavailable`/`partial` sem cobertura) |
| `conflicts` | `data.conflicts` (`CalendarSync.summarize`) | Exibe sobreposições reais já mescladas pelo backend |

- Somente leitura: zero mutações no Google Calendar durante renderização, animação ou validação.
- Ocorrências canceladas permanecem excluídas pelo `CalendarSync.summarize`.
- O marcador `AGORA` usa o horário real no fuso do usuário.

### G3.7–G3.11 — Estados, Sync, Shell e Eficiência

- Estados: `not_configured`, `unauthorized`, `unavailable`, `empty`, `partial`, `stale`, `available`.
- `NarrationSync` controla avanço por segmento real; timers demo de autoplay permanecem desativados em produção.
- `SceneScope` rastreia e limpa `rAF`, timers, listeners, `ResizeObserver`, canvas e animações WAAPI (`animation.cancel()`).
- Execução individual via botão flutuante **Eventos** abre diretamente Relay/Chronos sem boot completo, sem `PresentationWindow` e sem blackout do 2º monitor.
