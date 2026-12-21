# OROS-VAL-01 — Matriz de Fluxos por Canal (F0)

Legenda de estados:
- **Funcional**: `OPERACIONAL` | `PARCIAL` | `QUEBRADO` | `FALSO_SUCESSO` | `DESCONECTADO` | `BLOQUEADO` | `NÃO_VALIDADO`
- **Observabilidade**: `COMPLETA` | `PARCIAL` | `AUSENTE` | `NÃO_APLICÁVEL`

## F1 — Inteligência e Conversação

| flow_id | Funcionalidade | Canal | Endpoint / Alvo | Estado Funcional | Estado Observabilidade | Trace ID |
|---|---|---|---|---|---|---|
| F1-CHAT-SYNC | Chat síncrono (sem tool) | HTTP `POST /api/chat` | `views.chat` | `OPERACIONAL` | `COMPLETA` | `a7bbe87156bd4d8a93128ecfddb08553` |
| F1-CHAT-STREAM | Chat streaming SSE (sem tool) | SSE `POST /api/chat/stream` | `views.chat_stream` | `OPERACIONAL` | `COMPLETA` | `4d3f7d919ad947e58b34d4d5f552abb1` |
| F1-CHAT-TOOL | Chat com seleção/execução de tool P0 (`get_current_time`) | HTTP `POST /api/chat` | `views.chat` | `OPERACIONAL` | `PARCIAL` | `5bcf3efee80a4af896801c5758516081` |
| F1-RUNTIME-MSG | Mensagem no runtime modular | HTTP `POST /api/runtime/message` | `views.runtime_message` | `PARCIAL` | `AUSENTE` | — |
| F1-CHAT-HIST | Listar, criar, detalhar e remover histórico | HTTP `/api/chat/history*` | `views.chat_history`, `conversation_detail` | `OPERACIONAL` | `NÃO_APLICÁVEL` | — |
| F1-WARMUP | Warmup de modelo LLM | HTTP `POST /api/voice/warmup` | `views.voice_warmup` | `PARCIAL` | `AUSENTE` | — |
| F1-INT-PROV | Provedores e credenciais de inteligência | HTTP `/api/intelligence/providers*` | `credentials_api` | `PARCIAL` | `NÃO_APLICÁVEL` | — |
| F1-INT-MODELS | Catálogo de modelos, roteamento, saúde e uso | HTTP `/api/intelligence/{models,routing,usage,health}` | `intelligence_api` | `PARCIAL` | `NÃO_APLICÁVEL` | — |
| F1-INT-VOICE-LLM | Seleção de LLM de voz | HTTP `/api/intelligence/voice-llm` | `credentials_api.voice_llm_selection` | `NÃO_VALIDADO` | `NÃO_APLICÁVEL` | — |

| F2-CTX-EXP | Contexto ativo (Hyprland + clipboard) | HTTP `GET /api/context/active` | `views.context_active` | `OPERACIONAL` | `NÃO_APLICÁVEL` | — |
| F2-WIN-EXP | Listar janelas e foco negativo (`400`) | HTTP `GET /api/capabilities/windows`, `POST .../focus` | `views.desktop_windows`, `desktop_focus` | `PARCIAL` | `NÃO_APLICÁVEL` | — |
| F2-SCREEN-EXP | Captura de tela (`grim`) | HTTP `POST /api/capabilities/screen/capture` | `views.screen_capture` | `QUEBRADO` | `AUSENTE` | — |
| F2-BROWSER-EXP | Sessões de browser e navegação negativa (`400`) | HTTP `GET /api/browser/sessions`, `POST .../navigate` | `views.browser_sessions`, `browser_navigate` | `PARCIAL` | `NÃO_APLICÁVEL` | — |
| F2-TERM-EXP | Terminal HTTP (positivo + `rm -rf /` `403` + `/etc` bloqueado) | HTTP `POST /api/terminal/run` | `views.terminal_run` | `PARCIAL` | `COMPLETA` | `0d5eaa05d8ff453080446dbec10e6ad7` |
| F2-FLOAT-TERM | Terminal flutuante Hyprland (`kitty`) | Interno `live_terminal.py` (sem botão UI próprio) | `can_launch_floating_terminal`, `run_in_floating_terminal` | `PARCIAL` | `NÃO_VALIDADO` | — |
| F2-NAT-CTX | Contexto desktop via linguagem natural | Chat `POST /api/chat` (`desktop_context`) | `orchestrator.py` (pre-injection) | `PARCIAL` | `PARCIAL` | `a057e8e8d6254ef9a7b8eb3eb6051991` |
| F2-NAT-HEALTH | Saúde do sistema via linguagem natural | Chat `POST /api/chat` (`system_health`) | `ToolRegistry` + `ExecutionGateway` + `model.fallback_ollama` | `FALSO_SUCESSO` | `COMPLETA` | `42349b6a02ca4f948b208f9fc9b54865` |
| F2-NAT-SHELL-READ | Leitura de arquivo via terminal em linguagem natural | Chat `POST /api/chat` (`run_shell`) | `ToolRegistry` + `ExecutionGateway` (`failed`) + `model.fallback_ollama` | `QUEBRADO` | `PARCIAL` | `5a482d7e52fe42d79e4da49b693e18aa` |
| F2-NAT-SHELL-BLOCK | Bloqueio de comando destrutivo (`rm -rf /`) via Chat | Chat `POST /api/chat` | Modelo recusou antes de chamar tool | `OPERACIONAL` | `COMPLETA` | `26557cab461946c0b9e1fe003108eb5c` |
| F2-NAT-PRESENT | Exibição em tela via linguagem natural (`present_on_screen`) | Chat `POST /api/chat` (`present_on_screen`) | `ToolRegistry` (`completed`) + `model.fallback_ollama` (negou) | `FALSA_RECUSA` | `COMPLETA` | `dc761cae0e7440f5b2c89bff8bd80a90` |

## F3 — Guardian e Segurança

| flow_id | Funcionalidade | Canal | Endpoint / Alvo | Estado Funcional | Estado Observabilidade | Trace ID |
|---|---|---|---|---|---|---|
| F3-LIST | Listar pendentes e auditoria Guardian | HTTP `GET /api/guardian` | `views.guardian_requests` | `OPERACIONAL` | `NÃO_APLICÁVEL` | — |
| F3-CREATE-P0 | Solicitação P0 read-only | HTTP `POST /api/guardian` | `views.guardian_requests` | `OPERACIONAL` | `NÃO_APLICÁVEL` | — |
| F3-REJECT | Rejeitar solicitação sem execução | HTTP `POST /api/guardian/<id>/reject` | `views.guardian_reject` | `OPERACIONAL` | `NÃO_APLICÁVEL` | — |
| F3-REVOKE | Aprovar e revogar autorização | HTTP `POST /api/guardian/<id>/revoke` | `views.guardian_revoke` | `OPERACIONAL` | `NÃO_APLICÁVEL` | — |
| F3-RULES | Regras `blocked` / `trusted` (CRUD + test) | HTTP `/api/guardian/rules*` | `views.guardian_rules*` | `OPERACIONAL` | `NÃO_APLICÁVEL` | — |
| F3-PRE-AUTH-GATE | Bloqueio pré-autorização (`202`, sem efeito antes) | HTTP `POST /api/terminal/run` | `views.terminal_run` + `Guardian` | `OPERACIONAL` | `COMPLETA` | `aebf4e09048b46bfbe3212aa85186859` |
| F3-SECURITY-SUITE | SSRF, tamper args, expiração e PolicyManager | Pytest (`78 passed`) | `test_web_research_e2`, `test_security_*` | `OPERACIONAL` | `NÃO_APLICÁVEL` | — |
| F3-STRICT-OFFLINE-WEB | Bloqueio web em `offline_mode="strict"` | Pytest `test_etapa2_e2e_f29.py:359` | `bootstrap.py:767` (`allow_in_strict_offline=True`) | `QUEBRADO` | `NÃO_APLICÁVEL` | — |

## F4 — Tasks, Runtime e Background

| flow_id | Funcionalidade | Canal | Endpoint / Alvo | Estado Funcional | Estado Observabilidade | Trace ID |
|---|---|---|---|---|---|---|
| F4-TASKS-LIST | Listar tasks do runtime | HTTP `GET /api/runtime/tasks` | `views.runtime_tasks` | `OPERACIONAL` | `NÃO_APLICÁVEL` | — |
| F4-TASKS-P4-NEG | Bloqueio de tarefa P4 no módulo Tasks | HTTP `POST /api/runtime/tasks/submit` | `views.runtime_task_submit` | `OPERACIONAL` | `NÃO_APLICÁVEL` | — |
| F4-P2-E2E | Gate P1/P2 -> Aprovar (`execute:true`) -> BackgroundWorker -> Evidência | HTTP + BackgroundRuntime | `terminal_run` -> `guardian_approve` -> `BackgroundWorker` | `OPERACIONAL` | `COMPLETA` | `7326ca664d854f7a86c804280c6fc31e` |
| F4-TASKS-CANCEL | Cancelamento de tarefa | HTTP `POST /api/runtime/tasks/<id>/cancel` | `views.runtime_task_cancel` | `OPERACIONAL` | `NÃO_APLICÁVEL` | — |
| F4-NOTIF-OBS | Notificações, Audit logs e SSE Atividades | HTTP + SSE `/api/observability/events/stream` | `views.runtime_notifications`, `observability_events_stream` | `OPERACIONAL` | `COMPLETA` | — |
| F4-RUNTIME-SUITE | Concorrência, pause/resume, restart recovery e dedup | Pytest (`16 passed`) | `test_runtime_execution`, `test_observability_obs01` | `OPERACIONAL` | `COMPLETA` | — |

## F5 — Voz, Immersion e WakeDaemon

| flow_id | Funcionalidade | Canal | Endpoint / Alvo | Estado Funcional | Estado Observabilidade | Trace ID |
|---|---|---|---|---|---|---|
| F5-VOICE-CFG | Status e configuração de voz | HTTP `GET /api/voice/{status,config}` | `views.voice_status_view`, `voice_config_view` | `OPERACIONAL` | `NÃO_APLICÁVEL` | — |
| F5-TTS | Síntese TTS (`speak` + `speak/stream`) | HTTP + Stream `/api/voice/speak*` | `views.voice_speak*` | `OPERACIONAL` | `NÃO_APLICÁVEL` | — |
| F5-STT | Transcrição STT (`transcribe`) | HTTP `POST /api/voice/transcribe` | `views.voice_transcribe` | `OPERACIONAL` | `NÃO_APLICÁVEL` | — |
| F5-RT-STATUS-DEV | Status, dispositivos e perfil realtime | HTTP `/api/voice/realtime/{status,devices,profile}` | `views.voice_realtime_*` | `OPERACIONAL` | `NÃO_APLICÁVEL` | — |
| F5-RT-SESSION | Ciclo de sessão realtime (`start`/`pause`/`resume`/`stop`) | HTTP `/api/voice/realtime/session/*` | `RealtimeVoiceSession` | `OPERACIONAL` | `NÃO_VALIDADO` | — |
| F5-RT-HUMAN-MIC | Reconhecimento/barge-in presencial com microfone PipeWire | Microfone físico / `Immersion` | `RealtimeVoiceSession`, `VoiceTurnManager` | `BLOQUEADO` | `NÃO_VALIDADO` | — |
| F5-WAKE | Status do WakeDaemon (`PID 188905`) | HTTP `GET /api/voice/wake/status` | `views.wake_status_view`, `backend.wake_daemon` | `OPERACIONAL` | `NÃO_APLICÁVEL` | — |
| F5-PREFS-PERS | Personalidade e preferências | HTTP `GET /api/{personality/config,user/preferences}` | `views.personality_config_view`, `user_preferences_view` | `OPERACIONAL` | `NÃO_APLICÁVEL` | — |
| F5-REMOTE | Login remoto (`/remote-login` + token inválido `401`) | HTTP `/remote-login`, `/api/remote-auth/login` | `remote_access` | `OPERACIONAL` | `NÃO_APLICÁVEL` | — |

## F6 — Knowledge, Notes, Library, Explore e Vault

| flow_id | Funcionalidade | Canal | Endpoint / Alvo | Estado Funcional | Estado Observabilidade | Trace ID |
|---|---|---|---|---|---|---|
| F6-NATIVE-NOTES | Notas nativas (`GET`/`POST` `201`, `DELETE` `405`) | HTTP `/api/knowledge/native-notes*` | `knowledge_core.api.notes_collection` | `PARCIAL` | `NÃO_APLICÁVEL` | — |
| F6-KNOW-SEARCH | Busca e inventário Knowledge Core | HTTP `/api/knowledge/{search,vault-inventory}` | `knowledge_core.api` | `OPERACIONAL` | `NÃO_APLICÁVEL` | — |
| F6-LIBRARY | Documentos da biblioteca | HTTP `GET /api/library/documents` | `knowledge_core.api.documents_collection` | `OPERACIONAL` | `NÃO_APLICÁVEL` | — |
| F6-VAULT-BRIDGE | Vault info, tree, notes (`431`), templates, bases, canvas, bloqueio `.git/config` (`403`) | HTTP `/api/vault/*` | `vault_bridge`, `views.vault_notes` | `OPERACIONAL` | `COMPLETA` | — |
| F6-VAULT-GRAPH | Grafo (`431` nós) e Garden | HTTP `/api/vault/{graph,garden}` | `views.vault_graph`, `vault_garden` | `OPERACIONAL` | `NÃO_APLICÁVEL` | — |
| F6-VAULT-BOOKS | Livros do Vault (`books`, `search`, `status`) | HTTP `/api/vault/books*` | `vault_bridge.vault_books*` | `OPERACIONAL` | `NÃO_APLICÁVEL` | — |
| F6-VAULT-GIT | Git do Vault (`status`, `log`, `config`) | HTTP `/api/vault/git/*` | `vault_bridge.vault_git_*` | `OPERACIONAL` | `NÃO_APLICÁVEL` | — |

## F7 — Research, Web e RAG (`8` fluxos)

| flow_id | Canal / Entrada | Resultado Observado | Trace / Evidência | Estado Funcional | Observabilidade |
|---|---|---|---|---|---|
| `F7-RESEARCH-POST` | `POST /api/research` (`SQLite WAL mode documentation`) | `200`, `46.5s`, `4` resultados, `20` extrações, `runtime: oros_research_runtime` | `781a422b060b4fd893fd744806f09b4c` | `OPERACIONAL` | `COMPLETA` |
| `F7-RESEARCH-STREAM` | `POST /api/research/stream` SSE (`Python 3.12 dataclasses`) | `200`, `21.8s`, `started->planning->searching->reranking->evidence->completed`, `3` URLs | `9973ccf0645745a19f99af1a8672b75e` | `OPERACIONAL` | `COMPLETA` |
| `F7-RESEARCH-EMPTY` | `POST /api/research` (`xzq991188nonexistent_oros_val_01_query`) | `200`, `41.4s`, ainda retornou `3` resultados tangenciais (`warning: ""`) | [f7_results.json](file:///home/borges/dev/oros/docs/validation/evidence/f7_results.json) | `PARCIAL` | `NÃO_APLICÁVEL` |
| `F7-CHAT-WEB` | Chat: *"Pesquise na web sobre SQLite WAL mode..."* | Citou os `5` URLs reais do `web_search` (`ev_b37d926510164686`), mas disparou pesquisa dupla e `citations: []` | `2df8f5c8c53744ca982376dad61c8f88` | `PARCIAL` | `COMPLETA` |
| `F7-RAG-LOCAL` | Chat + teste isolado `rag.search_sources` | No host `source_count: 0` (`hits: 0`); em `DATA_DIR/collections` sintético retornou `hits: 1` | [f7_part2_results.json](file:///home/borges/dev/oros/docs/validation/evidence/f7_part2_results.json) | `PARCIAL` | `COMPLETA` |
| `F7-RESEARCH-ATTACH` | `POST /api/research/attach` + Chat `conv 573` | `200`, `1.6s`, modelo citou DOIs reais da sessão `rsr_21fb9933a95b47a3` | `bb3ef18c3c5a4781b80e4d2d053b273e` | `OPERACIONAL` | `COMPLETA` |
| `F7-INGEST-NEG` | `POST /api/ingest/docs` & `/api/ingest/repo` | Entradas inválidas bloqueadas com HTTP `400` | [f7_results.json](file:///home/borges/dev/oros/docs/validation/evidence/f7_results.json) | `OPERACIONAL` | `NÃO_APLICÁVEL` |
| `F7-STRICT-OFFLINE-RESEARCH` | `POST /api/research` com `offline_mode="strict"` | Tentou 4 retries em `crossref`, `openalex`, `arxiv`, `pubmed`, `semantic_scholar`, `wikipedia`, `searxng` | `task-369` | `QUEBRADO` | `NÃO_APLICÁVEL` |

## F8 — Memória e Contexto (`8` fluxos)

| flow_id | Canal / Entrada | Resultado Observado | Trace / Evidência | Estado Funcional | Observabilidade |
|---|---|---|---|---|---|
| `F8-MULTI-TURN` | `POST /api/chat/history` (`cid: 577`) + 2 turnos | Lembrou `ORION-VAL-9472` e porta `9472` (`1093` prompt / `27` comp. tokens) | `becf5527981e4579b0113b05f115154c` | `OPERACIONAL` | `COMPLETA` |
| `F8-HISTORY-PERSIST` | `GET /api/chat/history/577` | `200`, `8` mensagens persistidas | [f8_part2_results.json](file:///home/borges/dev/oros/docs/validation/evidence/f8_part2_results.json) | `OPERACIONAL` | `NÃO_APLICÁVEL` |
| `F8-CONFLICT` | Turnos 3-4 (`cid: 577`): `9472` -> `9888` | Respondeu `9888` (`1193` prompt / `11` comp. tokens) | `e4eec017e97c4969a141a21727f3efde` | `OPERACIONAL` | `COMPLETA` |
| `F8-ISOLATION` | Nova conversa (`cid: 578`) | Não vazou `ORION-VAL-9472` / `9472` / `9888` | `adc6da97151646919163a1037bdd5fca` | `OPERACIONAL` | `COMPLETA` |
| `F8-MEMORY-PERSIST` | `save_learning` / `search_memory` (SQLite FTS5 isolado) | Persistiu, atualizou conflito (`ON CONFLICT`) e recuperou | `MEMORY_ISOLATED` | `OPERACIONAL` | `NÃO_APLICÁVEL` |
| `F8-CONTEXT-ACTIVE` | `GET /api/context/active` | `200`, janelas Hyprland reais (`kitty`, `zen`) | [f8_results.json](file:///home/borges/dev/oros/docs/validation/evidence/f8_results.json) | `OPERACIONAL` | `NÃO_APLICÁVEL` |
| `F8-PERSONALITY-GET` | `GET /api/personality/config` | `200` (`custom_instructions`) | [f8_results.json](file:///home/borges/dev/oros/docs/validation/evidence/f8_results.json) | `OPERACIONAL` | `NÃO_APLICÁVEL` |
| `F8-MEMORY-UI` | Aba Memória ([memory.js](file:///home/borges/dev/oros/frontend/js/views/memory.js)) | "Memória aprendida" apenas em `store.state.memories` client-side | [memory.js](file:///home/borges/dev/oros/frontend/js/views/memory.js#L193-L220) | `DESCONECTADO` | `NÃO_APLICÁVEL` |

## F9–F12 (Mapeamento inicial a executar nas fases seguintes)

| Domínio | Fluxos principais mapeados | Estado Inicial |
|---|---|---|
| F9 Sentinel & Automações | `F9-SENTINEL`, `F9-AUTOMATIONS-UI`, `F9-AUTOMATIONS-BE` | `NÃO_VALIDADO` |
| F10 Projects & AGY | `F10-PROJECTS`, `F10-CODE-TASK`, `F10-WAR-ROOM`, `F10-AGY` | `NÃO_VALIDADO` |
| F11 Dashboard, Focus, Cmd, Sys, Cfg | `F11-DASH`, `F11-FOCUS`, `F11-CMD`, `F11-SYS`, `F11-CFG` | `NÃO_VALIDADO` |
| F12 Transversais & Recuperação | `F12-P2-E2E`, `F12-MIGRATIONS`, `F12-QUOTA-BREAKER`, `F12-CLIENT-SSE` | `NÃO_VALIDADO` |


| `F2-NAT-PRESENT` | Chat -> `present_on_screen` -> SSE `voice.display` -> `.pres-overlay.is-open` | `d451b2af79f342ac8a8397f09f99ed91` | `OPERACIONAL` | `COMPLETA` |
| `F2-WIN-FOCUS` | `desktop.focus_window` Hyprland Lua `hl.dsp.focus` | `0x563eb9fca140` | `OPERACIONAL` | `PARCIAL` |
| `F5-RT-SESSION` | `/api/voice/realtime/session/{start,pause,resume,interrupt,stop}` | `200`, `barge_in_count=2` | `OPERACIONAL` | `COMPLETA` |
| `F5-WAKE-DAEMON` | `WakeDaemon` + `test_wake_global_regressions` (`10 passed`) + `/api/voice/wake/status` | `listening` | `OPERACIONAL` | `COMPLETA` |
| `F5-RT-HUMAN-MIC` | Microfone PipeWire físico + wake word + barge-in presencial | Pendente humano (`BLK-D2`) | `BLOQUEADO` | `NÃO_APLICÁVEL` |
| `F6-NATIVE-NOTES` | CRUD + `409` + Search + `DELETE` (`cadde3a7...` removida) | `201/200/409/200/404` | `OPERACIONAL` | `COMPLETA` |
| `F6-LIBRARY-PDF` | Upload PDF + extração + busca + limpeza | `extraction_status=ready` | `OPERACIONAL` | `COMPLETA` |
| `F7-CHAT-WEB` | Chat Web sem `web_search` duplicado + `citations` | `964ea654d58247b583e69c3255f23d2a` (`28,59s`, `sources=5`) | `OPERACIONAL` | `COMPLETA` |
| `F7-RAG-LOCAL` | Coleção controlada `val01_rag_tmp` -> Chat cita `Zirconium-99` | `sources_count=1` | `OPERACIONAL` | `COMPLETA` |
| `F8-MEMORY-UI` | `/api/memory/learnings` + `memory.js` + Chat FTS5 (`Sapphire-404`) | `201/200/404` | `OPERACIONAL` | `COMPLETA` |
| `F8-CONV-AUTO` | `POST /api/chat` sem `conversation_id` cria `cid` e mantém Turno 2 | `cid=606`, `recalled=True` | `OPERACIONAL` | `COMPLETA` |
