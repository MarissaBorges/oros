# OROS-VAL-01 — Inventário Funcional (F0)

Inventário completo das funcionalidades declaradas em frontend (`frontend/index.html`, `frontend/js/views/*.js`), rotas HTTP/SSE (`backend/urls.py`), `ToolRegistry` (`backend/app/bootstrap.py`, `backend/orchestrator.py`), `ExecutionGateway`, `BackgroundExecutionRuntime`, documentação (`docs/CAPABILITIES.md`, `PROJECT_CONTEXT.md`) e backlog (`.session-manager/TASKS.md`, `.session-manager/notes/obs-01-f0-backlog.md`).

> **Fora de escopo**: Spector (`api/spector/*`), Nomos e Synnet.

---

## F1 — Inteligência e Conversação

| ID | Funcionalidade | Canal / Superfície | Implementação declarada |
|---|---|---|---|
| F1.1 | Chat síncrono (`POST /api/chat`) | HTTP / Chat UI (`views/chat.js`) | `views.chat` -> `orchestrator.run_orchestrator` / `ConversationalRuntime` |
| F1.2 | Chat streaming SSE (`POST /api/chat/stream`) | SSE / Chat UI (`views/chat.js`) | `views.chat_stream` -> `run_orchestrator` com `on_event` |
| F1.3 | Runtime message (`POST /api/runtime/message`) | HTTP / Runtime modular | `views.runtime_message` -> `ConversationalRuntime` |
| F1.4 | Histórico de conversas (`GET/POST /api/chat/history`, `GET/DELETE /api/chat/history/<id>`) | HTTP / Chat UI | `views.chat_history`, `views.conversation_detail`, `data/chat-history.sqlite3` |
| F1.5 | Warmup de modelo (`POST /api/voice/warmup`) | HTTP / Boot | `views.voice_warmup` -> `warmup_llm_async` |
| F1.6 | Provedores e credenciais de inteligência (`/api/intelligence/providers*`, `/api/intelligence/credentials*`) | HTTP / Config UI (`views/config.js`) | `backend/intelligence/credentials/api.py` |
| F1.7 | Modelos, roteamento, saúde e uso (`/api/intelligence/{models,routing,usage,health}`) | HTTP / Config UI (`views/config.js`) | `backend/intelligence/api_views.py`, `DefaultModelRouter`, `ConsumptionManager` |
| F1.8 | Seleção de LLM de voz (`/api/intelligence/voice-llm`) | HTTP / Config UI | `credentials_api.voice_llm_selection` |

## F2 — Ferramentas e Sistema Operacional

| ID | Funcionalidade | Canal / Superfície | Implementação declarada |
|---|---|---|---|
| F2.1 | Ferramenta `get_current_time` | ToolRegistry (Legacy + Bootstrap) | `GetCurrentTimeTool` / `_gateway_get_current_time` |
| F2.2 | Ferramenta `desktop_context` / `GET /api/context/active` | ToolRegistry + HTTP | `DesktopContextTool` / `views.context_active` (Hyprland + clipboard) |
| F2.3 | Ferramenta `system_health` / `read_system_diagnostics` | ToolRegistry + ExecutionGateway | `SystemHealthTool` / `ResourceManager` |
| F2.4 | Ferramentas `open_or_focus` / `desktop_execute` / `/api/capabilities/{windows,windows/focus,open}` | ToolRegistry + Gateway + HTTP | `OpenOrFocusTool`, `views.desktop_*`, `Hyprland` |
| F2.5 | Captura de tela (`/api/capabilities/screen/capture`, `/api/capabilities/screen/image`) | HTTP | `views.screen_capture`, `views.screen_image` (`grim`) |
| F2.6 | Browser (`/api/browser/sessions`, `/api/browser/navigate`) | HTTP + Tool | `views.browser_sessions`, `views.browser_navigate` |
| F2.7 | Terminal (`POST /api/terminal/run`, `terminal_read`, `terminal_workspace`, `terminal_execute`, `terminal_sensitive`, `run_shell`) | HTTP + ToolRegistry + UI Terminal Flutuante? | `views.terminal_run`, `CommandExecutor`, `RunShellTool` (verificar existência real do terminal flutuante na UI) |
| F2.8 | `present_on_screen` | ToolRegistry (Legacy) | `PresentOnScreenTool` |

## F3 — Guardian e Segurança

| ID | Funcionalidade | Canal / Superfície | Implementação declarada |
|---|---|---|---|
| F3.1 | Listagem e criação de solicitações Guardian (`GET/POST /api/guardian`) | HTTP / Tasks UI (`views/tasks.js`) | `views.guardian_requests` |
| F3.2 | Aprovação, rejeição e revogação (`POST /api/guardian/<id>/{approve,reject,revoke}`) | HTTP / Tasks UI + Chat inline | `views.guardian_approve`, `guardian_reject`, `guardian_revoke` |
| F3.3 | Regras Guardian (`GET/POST /api/guardian/rules`, `test`, `<id>`) | HTTP / Tasks ou Config UI | `views.guardian_rules`, `guardian_rules_test`, `guardian_rule_detail` |
| F3.4 | `ExecutionGateway` & `ApprovalManager` & `PermissionManager` (`P0`–`P3`) | Interno / Gateway | `backend/security/execution_gateway.py` |
| F3.5 | Isolamento SSRF / `blocked_web` / `blocked_shell_patterns` | Interno / Web & Shell | `backend/tools/web/`, `CommandExecutor`, `RunShellTool` |

## F4 — Tasks, Runtime e Background

| ID | Funcionalidade | Canal / Superfície | Implementação declarada |
|---|---|---|---|
| F4.1 | Listagem e detalhe de tasks (`GET /api/runtime/tasks`, `GET /api/runtime/tasks/<id>`) | HTTP / Tasks UI (`views/tasks.js`) | `views.runtime_tasks`, `views.runtime_task_detail` |
| F4.2 | Submissão e ciclo de vida (`submit`, `cancel`, `pause`, `resume`) | HTTP / Tasks UI | `views.runtime_task_{submit,cancel,pause,resume}` -> `BackgroundExecutionRuntime` |
| F4.3 | Handlers de background (`system_diagnostics`, `knowledge_research`, `terminal_command`, `antigravity_task`, `vault_operation`, `desktop_action`, `sentinel_maintenance`) | BackgroundRuntime | `backend/app/bootstrap.py` |
| F4.4 | Notificações (`GET /api/runtime/notifications`) | HTTP / Shell UI | `views.runtime_notifications` -> `NotificationManager` |
| F4.5 | Observabilidade e Atividades (`GET /api/observability/traces`, `<id>`, `events/stream`, `GET /api/audit/logs`) | HTTP + SSE / Activity UI (`views/activity.js`) | `views.observability_*`, `ExecutionTracer` (`v027`) |

## F5 — Voz, Immersion e WakeDaemon

| ID | Funcionalidade | Canal / Superfície | Implementação declarada |
|---|---|---|---|
| F5.1 | Pipeline voz clássico (`/api/voice/status`, `config`, `transcribe`, `speak`, `speak/stream`, `ui-state`) | HTTP / Immersion (`views/immersion.js`) & Config | `views.voice_*`, `SpeechPipeline`, `VoiceManager` |
| F5.2 | Voz Realtime (`status`, `session/{start,pause,resume,stop,interrupt}`, `profile`, `devices`, `events`, `frame`) | HTTP + SSE / `#rt-voice-hud` (`realtime-voice.js`) | `views.voice_realtime_*`, `RealtimeVoiceSession`, `VoiceTurnManager` |
| F5.3 | Voz Remota (`/api/voice/remote/{session,turn,speak}` + `/remote-login`, `/api/remote-auth/*`) | HTTP / `remote-voice.js` | `backend/remote_voice.py`, `backend/remote_access.py` |
| F5.4 | WakeDaemon (`/api/voice/wake/status`, `wake/toggle`, `backend.wake_daemon`) | HTTP + Daemon PipeWire / `global-wake.js` | `views.wake_*`, `backend/wake_daemon.py` |
| F5.5 | Personalidade & Preferências (`/api/personality/config`, `/api/user/preferences`) | HTTP / Config UI | `views.personality_config_view`, `views.user_preferences_view` |

## F6 — Knowledge, Notes, Library, Explore e Vault

| ID | Funcionalidade | Canal / Superfície | Implementação declarada |
|---|---|---|---|
| F6.1 | Knowledge Core Native Notes (`/api/knowledge/native-notes`, `<id>`) | HTTP / `views/native-notes.js` | `backend/knowledge_core/api.py` |
| F6.2 | Knowledge Search, Entities & Vault Inventory (`/api/knowledge/search`, `entities/<id>`, `vault-inventory`) | HTTP / `views/knowledge-explorer.js` (`#explore`) | `backend/knowledge_core/api.py` |
| F6.3 | Library Documents (`/api/library/documents`, `<id>`) | HTTP / `views/library.js` (`#library`) | `backend/knowledge_core/api.py` |
| F6.4 | Vault Bridge Notas & Assets (`/api/vault/{info,tree,notes,note,asset,templates,from-template}`) | HTTP / `views/knowledge.js` (`#knowledge`) | `backend/vault_bridge.py`, `views.vault_notes` |
| F6.5 | Vault Graph, Garden & Frontmatter (`/api/vault/{graph,garden,frontmatter}`) | HTTP / `views/knowledge.js` | `views.vault_graph`, `vault_garden`, `vault_frontmatter` |
| F6.6 | Vault Books & Bases & Canvas (`/api/vault/books*`, `bases`, `canvas`) | HTTP / `views/knowledge.js` | `backend/vault_bridge.py` |
| F6.7 | Vault Git (`/api/vault/git/{status,log,diff,commit,sync,config}`) | HTTP / `views/knowledge.js` | `backend/vault_bridge.py` |
| F6.8 | Ferramentas Vault no Chat (`vault_read_or_search`, `vault_write_note`) | ToolRegistry (Legacy) | `VaultReadOrSearchTool`, `VaultWriteTool` |

## F7 — Research, Web e RAG

| ID | Funcionalidade | Canal / Superfície | Implementação declarada |
|---|---|---|---|
| F7.1 | Research padrão & attach (`POST /api/research`, `POST /api/research/attach`) | HTTP / `views/research.js` (`#research`) | `views.research`, `views.research_attach` |
| F7.2 | Research Streaming SSE (`POST /api/research/stream`) | SSE / `views/research.js` | `views.research_stream`, `backend/research_runtime/` |
| F7.3 | Ferramentas Web (`web_search`, `web_extract`) | ToolRegistry + Gateway | `backend/tools/web/web_tools.py`, `WebSearchTool` |
| F7.4 | Ingestão e RAG (`POST /api/ingest/docs`, `POST /api/ingest/repo`, `research_documents`) | HTTP + ToolRegistry | `views.ingest_docs`, `views.ingest_repo`, `ResearchDocumentsTool` |

## F8 — Memória e Contexto

| ID | Funcionalidade | Canal / Superfície | Implementação declarada |
|---|---|---|---|
| F8.1 | Aba Memória (`#memory` / `views/memory.js`) | Frontend SPA | Verificar quais endpoints consome (não há rota `/api/memory/*` em `urls.py`) |
| F8.2 | Ferramentas de Memória (`memory_search`, `save_learning`) | ToolRegistry (Legacy) | `MemorySearchTool`, `SaveLearningTool`, `data/learned-memory.sqlite3` |
| F8.3 | ContextEngine & ContextStore | Interno / Cognition | `backend/cognition/` |

## F9 — Sentinel e Automações

| ID | Funcionalidade | Canal / Superfície | Implementação declarada |
|---|---|---|---|
| F9.1 | Arch Sentinel (`GET /api/sentinel/status`, `sentinel_maintenance`) | HTTP + BackgroundRuntime | `views.sentinel_status`, `ExecutionGateway` |
| F9.2 | Aba Automações (`#automations` / `views/automations.js` + `frontend/js/automations/`) | Frontend SPA | Verificar integração frontend/backend (não há rota `/api/automations/*` em `urls.py`) |

## F10 — Projects e AGY

| ID | Funcionalidade | Canal / Superfície | Implementação declarada |
|---|---|---|---|
| F10.1 | Snapshot de Projetos (`GET /api/projects`, `list_projects`) | HTTP + ToolRegistry / `views/projects.js` (`#projects`) | `views.project_snapshot`, `ListProjectsTool`, `scan_projects` |
| F10.2 | Code Task & War Room (`POST /api/code/task`, `POST /api/war-room`) | HTTP / Projects UI | `views.code_task`, `views.war_room` |
| F10.3 | Antigravity CLI (`POST /api/code/agy`, `GET /api/code/jobs`, `GET /api/code/jobs/<id>`, `antigravity_{inspect,plan,execute}`, `antigravity_coder`) | HTTP + ToolRegistry + BackgroundRuntime | `views.code_agy`, `views.code_jobs`, `AntigravityAdapter` |

## F11 — Dashboard, Focus, Command, System e Config

| ID | Funcionalidade | Canal / Superfície | Implementação declarada |
|---|---|---|---|
| F11.1 | Dashboard (`#dashboard` / `views/dashboard.js`, `GET /api/dashboard/summary`, `GET /api/status`) | HTTP / Frontend SPA | `views.dashboard_summary`, `views.status` |
| F11.2 | Focus (`#focus` / `views/focus.js`) | Frontend SPA | `ObjectiveManager` / `FocusGuardian` (verificar rota HTTP dedicada) |
| F11.3 | Command (`#command` / `views/command.js`) | Frontend SPA | Command palette / execução rápida |
| F11.4 | System (`#system` / `views/system.js`, `GET /api/system/telemetry`, `GET /api/capabilities/status`, `GET /api/google/status`) | HTTP / Frontend SPA | `views.system_telemetry`, `views.capabilities_status`, `views.google_status` |
| F11.5 | Config (`#config` / `views/config.js`) | Frontend SPA | Configs de voz, inteligência, personalidade, preferências |

## F12 — Fluxos Transversais e Recuperação

| ID | Funcionalidade | Canal / Superfície | Implementação declarada |
|---|---|---|---|
| F12.1 | Aprovação P2/P3 ponta a ponta (Chat/Tool -> Guardian/Tasks -> BackgroundWorker -> Retorno/Evidência) | Chat + Tasks + Background | `ExecutionGateway`, `ApprovalManager`, `BackgroundExecutionRuntime` |
| F12.2 | Migrações SQLite (`v001`..`v027`) e PostgreSQL (`knowledge_core`) | Infraestrutura / Testes | `backend/infrastructure/persistence/migrations/`, `tests/knowledge_core/` |
| F12.3 | Recuperação, `RecoveryManager`, `ExecutionManager`, `HealthMonitor`, `CircuitBreaker`, `QuotaManager` | Interno / Resiliência | Backlog F0 OBS-01 + OROS-LLM-04/05 |
| F12.4 | Eventos client-side e streaming SSE (`observability/events/stream`, `chat/stream`, `research/stream`, `voice/realtime/events`) | Frontend <-> Backend SSE | `shell.js`, `activity.js`, `chat.js`, `research.js`, `realtime-voice.js` |
