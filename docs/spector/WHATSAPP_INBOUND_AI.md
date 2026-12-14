# Spector — Recepção WhatsApp e Resposta Automática via IA Isolada

Este documento descreve o fluxo bidirecional do WhatsApp no Spector, as correções aplicadas após o diagnóstico de recepção/resposta e o contrato de isolamento de conhecimento entre o módulo Spector e o núcleo do O.R.O.S.

## 1. Arquitetura do fluxo bidirecional

```text
WhatsApp Cliente
   │
   ▼
Baileys Bridge (services/spector-whatsapp-bridge/server.mjs, :3001)
   ├─ resolveInboundSender(): resolve @s.whatsapp.net / remoteJidAlt / @lid -> PN real
   └─ forwardInboundWebhook() [timeout 45s]
   │
   ▼ POST /api/spector/channels/whatsapp/webhook
Django View (backend/spector/views.py:channel_webhook)
   └─ dispatcher.receive_inbound("whatsapp", payload, auto_reply=True)
   │
   ▼
OutreachDispatcher (backend/spector/channels.py)
   ├─ Deduplica em spector_webhook_event (inclusive atendimento espontâneo)
   ├─ Expande variantes BR (DDI 55 + 9º dígito) via whatsapp_conversation_candidates()
   └─ Persiste mensagem inbound e aciona ConversationManager
   │
   ▼
ConversationManager (backend/spector/conversations.py)
   ├─ Bloqueia resposta se status/modo for humano, paused ou closed
   ├─ Classifica intenção; se opt-out -> registra supressão global e não responde
   ├─ Monta contexto exclusivamente com dados do Spector (_build_spector_knowledge_context)
   ├─ Invoca núcleo LLM do O.R.O.S. via SpectorInference.run("conversation_reply", tools=[])
   └─ Enfileira conversation_reply e despacha via dispatch_due(conversation_id=...)
   │
   ▼
OutreachPolicyGuard (backend/spector/policies.py) + Baileys Bridge POST /messages
```

## 2. Causas raiz corrigidas

1. **Resolução de `@lid` no Baileys v7** ([server.mjs:76-133](file:///home/borges/dev/oros/services/spector-whatsapp-bridge/server.mjs#L76-L133), [server.mjs:364-383](file:///home/borges/dev/oros/services/spector-whatsapp-bridge/server.mjs#L364-L383)):
   - `normalizePhoneFromJid` agora aceita apenas JIDs telefônicos (`@s.whatsapp.net` / `@c.us`) e retorna `null` para `@lid`, evitando números inválidos como `+114001400836282`.
   - `resolveInboundSender` resolve `remoteJidAlt`, `sock.signalRepository.lidMapping.getPNForLID()` e fallback em disco `lid-mapping-<lid>_reverse.json`.
   - `forwardInboundWebhook` ampliou o timeout para `45000 ms` e registra respostas HTTP não-2xx ([server.mjs:188-212](file:///home/borges/dev/oros/services/spector-whatsapp-bridge/server.mjs#L188-L212)).
2. **Normalização de telefones brasileiros** ([channels.py:27-48](file:///home/borges/dev/oros/backend/spector/channels.py#L27-L48), [channels.py:841-857](file:///home/borges/dev/oros/backend/spector/channels.py#L841-L857)):
   - `whatsapp_conversation_candidates()` expande automaticamente variantes com/sem DDI `55`, com/sem 9º dígito, `+` e `@s.whatsapp.net`, preservando `@lid` intactos.
   - Ordenação da busca prioriza `COALESCE(last_interaction_at, created_at) DESC`.
3. **Deduplicação de webhook no fluxo espontâneo** ([channels.py:869-888](file:///home/borges/dev/oros/backend/spector/channels.py#L869-L888)):
   - O registro em `spector_webhook_event` passou a ocorrer antes do desvio para `handle_spontaneous_inbound`, garantindo idempotência para todas as mensagens de entrada.
4. **Disparo automático no webhook + políticas de resposta direta** ([views.py:759-760](file:///home/borges/dev/oros/backend/spector/views.py#L759-L760), [policies.py:34-56](file:///home/borges/dev/oros/backend/spector/policies.py#L34-L56), [policies.py:392-486](file:///home/borges/dev/oros/backend/spector/policies.py#L392-L486)):
   - `channel_webhook` chama `receive_inbound(..., auto_reply=True)`.
   - `dispatch_due(..., conversation_id=...)` limita o flush imediato à conversa alvo.
   - `OutreachPolicyGuard.check_send_allowed` converte a janela comercial de prospecção fria para o fuso local configurado (`America/Sao_Paulo`) e isenta respostas diretas (`message_kind="conversation_reply"`) da cadência entre destinatários e do bloqueio de horário frio, mantendo proteção global (`PAUSED`/`STOPPED`), supressão LGPD/opt-out (com variantes BR) e teto anti-loop de 24h.
5. **Resposta via IA do núcleo O.R.O.S. isolada ao Spector** ([conversations.py:710-965](file:///home/borges/dev/oros/backend/spector/conversations.py#L710-L965), [bootstrap.py:761-768](file:///home/borges/dev/oros/backend/app/bootstrap.py#L761-L768)):
   - `ConversationManager` recebe `SpectorInference` (mesmo `InferenceRuntime` / `ModelRouter` do núcleo O.R.O.S.) e responde via `respond_to_inbound_webhook()`.

## 3. Contrato de isolamento de conhecimento

- **Permitido no prompt (`SPECTOR_KNOWLEDGE` embutido em `system`):**
  - Identidade comercial da **Synnet** e regras de **qualificação consultiva específica** (proibidas perguntas vagas/genéricas; exige 1–2 perguntas técnicas/comerciais objetivas ancoradas no pedido do cliente, sem repetir perguntas já respondidas);
  - Metadados da campanha (`name`, `description`, `objective`) e da empresa/contato da conversa atual (`name`, `industry`, `city`, `state`);
  - Serviços ativos do catálogo Spector (`spector_service`: descrições, benefícios, entregáveis, requisitos, limitações, preços cadastrados, argumentos e objeções);
  - Histórico recente **somente desta conversa** (`spector_conversation_message`), com mensagens do cliente envolvidas por `isolate_external("spector.whatsapp.inbound", ...)`.
- **Proibido / inacessível:**
  - Vault do Obsidian, memória aprendida (`learned-memory.sqlite3`), histórico pessoal do chat O.R.O.S. (`chat-history.sqlite3`), dados do usuário local ("Senhor"), outras empresas/conversas e ferramentas (`tools=[]`).
- **Fallback:** se o runtime LLM estiver indisponível ou retornar vazio, aplica resposta determinística segura baseada no catálogo/regras comerciais sem quebrar o webhook.

## 4. Lote de mensagens, presença e "digitando…"

Implementado em [batcher.mjs](file:///home/borges/dev/oros/services/spector-whatsapp-bridge/batcher.mjs) e ligado em [server.mjs](file:///home/borges/dev/oros/services/spector-whatsapp-bridge/server.mjs):

- **Debounce por chat:** mensagens seguidas do mesmo contato são agrupadas e geram **um** webhook (`body` com as mensagens separadas por `\n`, `message_id = <primeiro>+<n-1>`, `batched_message_ids`). A IA responde uma vez, ao final.
- **Presença do contato:** o bridge assina `presence.update` (`presenceSubscribe`) no primeiro contato. `composing`/`recording` adiam o envio; `paused`/`unavailable` encurtam a espera. Se a presença não chegar (privacidade do contato), vale o tempo fixo.
- **Teto:** `maxWaitMs` desde a primeira mensagem do lote impede espera infinita.
- **Serialização:** lotes do mesmo chat não se sobrepõem (o seguinte espera o webhook anterior terminar).
- **Ao fechar o lote:** `readMessages` (✓✓ azul) → `sendPresenceUpdate('composing')` (renovado a cada 8 s) enquanto o Django/LLM gera → `paused` ao terminar.
- **Variáveis de ambiente:** `SPECTOR_WHATSAPP_DEBOUNCE_MS` (5000), `SPECTOR_WHATSAPP_TYPING_EXTEND_MS` (7000), `SPECTOR_WHATSAPP_PAUSED_FLUSH_MS` (1500), `SPECTOR_WHATSAPP_MAX_WAIT_MS` (20000).
- **Eventos Baileys escutados:** `creds.update`, `connection.update`, `messages.update`, `messages.upsert`, `presence.update`.

## 5. Verificação

```bash
node --check services/spector-whatsapp-bridge/server.mjs
.venv/bin/pytest tests/spector/test_whatsapp_inbound_ai.py tests/spector/test_whatsapp_bridge_integration.py tests/spector/test_inference_f02.py -o addopts="" -v
.venv/bin/python backend/manage.py check
```
