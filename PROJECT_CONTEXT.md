# Project Context

> Maintained by Session Manager. Confirm facts against the repository.
> Last verified: 2026-12-09

## 1. Project overview
- Name: O.R.O.S. (Operational Reasoning and Orchestration System)
- Purpose: Local-first, modular personal operating assistant & voice deck for Arch Linux (Hyprland + PipeWire), evolved in-place in `backend/`.
- Users: Single local operator ("Senhor").
- Status: Branch `main` (`HEAD` `b7faa18`); Etapa 1 (`OROS-F11`..`F19`), Etapa 2 (`F21`..`F26`, `F28`..`F29`), Realtime Voice Runtime (`VOICE-F00`..`F10`), Spector (`F00`..`F20` offline + spontaneous WhatsApp inbound flow with operator handoff), Frontend v2 (14 modules + Vault Bridge), and Baileys WhatsApp bridge implemented; external validations (`OROS-F27`, `SPECTOR-VAL-01`) pending.

## 2. Technology stack
- Languages: Python 3.12 (`>=3.12,<3.14`), vanilla JS/HTML/CSS (13 OKLCH themes), Node.js (`@whiskeysockets/baileys`).
- Frameworks: Django (`django>=5`, 6.1.3), Pydantic v2 (`>=2.7`), vendored OpenJarvis (`vendor/OpenJarvis/src`).
- Infra: SQLite (WAL + FTS5), Ollama CUDA, `llama.cpp` (`1.1.0-dev`, CUDA `sm_75`, GTX 1650 4 GB), PipeWire, Hyprland, PyYAML; SearXNG, Redis, Qdrant (Research Runtime, via Docker).
- Tooling: `uv` (`uv.lock`), `pytest>=8`, `httpx`, `requests`, `faster-whisper`, `piper-tts`, `edge-tts`, `trafilatura`, `beautifulsoup4`, `qdrant-client`, `redis`, `crawl4ai`.

## 3. Architecture
- Entry points: `backend/manage.py` & `urls.py` (Django REST/SSE + SPA), `backend/app/{bootstrap,lifecycle}.py` (modular lifecycle), `backend/wake_daemon.py` (PipeWire wake daemon), `services/spector-whatsapp-bridge/` (Node Baileys bridge).
- Flows: Legacy (`views.py` -> `orchestrator.py` -> OpenJarvis + Ollama -> SSE) and Modular (`bootstrap.py` -> `ConfigManager` + SQLite + `EventBus` + `PolicyManager` + `CoreOrchestrator` + `InferenceManager`/`VoiceRuntimeManager`).
- Integrations: Local Ollama (`127.0.0.1:11434`), Obsidian vault (`/home/borges/minha-mente`), Antigravity CLI (`agy`), Hyprland (`hyprctl`), PipeWire, optional `edge-tts`/OpenAI/ElevenLabs.

## 4. Repository map
| Path | Responsibility |
|---|---|
| `backend/app/` | Bootstrap, lifecycle (`START`/`STOP`), health check |
| `backend/contracts/` | Pydantic v2 contracts (`Task`, `Event`, `Evidence`, `ModelRequest`, `ExecutionPolicy`, voice, tools) |
| `backend/config/` | `ConfigManager`, `OrosConfig` schema, `defaults/default.yaml` |
| `backend/core/` | Decoupled Core (`EventBus`, `PolicyManager`, `ModelRouter`, `PlanningEngine`, `CoreOrchestrator`) |
| `backend/runtime/` | `ConversationalRuntime` & `BackgroundExecutionRuntime` (`JobQueue`, scheduler, cancellation) |
| `backend/cognition/`, `backend/prompts/` | Context engine, reasoning strategies, gated tool use, versioned prompts |
| `backend/autonomy/`, `backend/security/` | Initiatives, domain permissions, single-use approvals, `ExecutionGateway`, SSRF/input isolation |
| `backend/evolution/` | Supervised self-evolution (`ChangePlanner`, `PatchGenerator`, `TestRunner`, `RollbackManager`) |
| `backend/knowledge/` | `ResearchMode`, SHA-256 `research_session/*.md` checkpoints, retrieval, `VaultManager` |
| `backend/tools/` | Gateway tools: `web/` (search/extract), `terminal/` (`CommandExecutor`), `antigravity/` (`AntigravityAdapter`) |
| `backend/infrastructure/` | SQLite WAL + 18 migrations + repos; `ModelProvider`s (Ollama, `llama.cpp`, OpenAI stub + budget cap) |
| `backend/spector/` | Commercial prospecting: catalog, Discovery/Research, matching, strategy, dossier, approvals, channels, RBAC/LGPD |
| `backend/speech/` | Full-duplex voice runtime (`realtime/` VAD, ASR, NLMS AEC, barge-in, Piper TTS) + modular ASR |
| `backend/observability/` | Secret-redacting JSONL logger, span tracer, §14.3 + voice metrics, `EvidenceAuditor` |
| `backend/{views,vault_bridge,urls}.py` | Django REST/SSE, Obsidian Vault Bridge (`/api/vault/*`), `/api/foundation/health`, `/api/{runtime,voice/realtime,spector}/*` |
| `services/spector-whatsapp-bridge/` | Local Node.js `@whiskeysockets/baileys` WhatsApp Web micro-bridge (`127.0.0.1:3001`) |
| `frontend/` | Official v2 SPA (14 views, 13 OKLCH themes, `#rt-voice-hud`, `js/automations/` + Spector UI) |
| `docs/`, `tests/` | Voice (`docs/voice/`), Spector (`docs/spector/`), Automation/v2 docs, test suites (`tests/`) |

## 5. Domain model
- Entities (`backend/contracts/`): `Event`, `Task` (11 states: `created`..`completed`/`cancelled`), `Evidence`, `ModelRequest`/`Response`, `InitiativeProposal`, `FocusObjective`, `EvolutionProposal`, `ExecutionPolicy` (`P0`–`P4`, `Observer`/`Collaborator`/`Autonomous`).
- Invariants:
  - A `Task` MUST NOT become `completed` without supporting `Evidence`.
  - `ExecutionPolicy` forbids model self-granting (`allow_model_self_grant=False`, `max_auto_permission < P3`).
  - `backend/core/` MUST NOT import `sqlite3` or `backend.infrastructure.*` directly (Protocol DI only).

## 6. Development workflow
- Setup: `uv sync --extra dev` (and `npm install` in `services/spector-whatsapp-bridge/` for WhatsApp bridge).
- Run: `./scripts/start-oros.sh` (or `.venv/bin/python backend/manage.py runserver`); WhatsApp bridge via `./scripts/start-spector-whatsapp.sh`.
- Test: `.venv/bin/pytest --ignore=vendor --deselect=tests/test_api.py::test_vault_notes_endpoint` (external vault path).
- Lint/typecheck: Not configured in `pyproject.toml`.

## 7. Environment and configuration
- Env var names only (never commit values): `DJANGO_SECRET_KEY`, `DJANGO_DEBUG`, `DJANGO_ALLOWED_HOSTS`, `OROS_NUM_CTX`, `OROS_WHISPER_MODEL`, `OROS_CFG__*`, `SPECTOR_WHATSAPP_BOT_URL`, `SPECTOR_WHATSAPP_WEBHOOK_SECRET`, `SPECTOR_WHATSAPP_BOT_TOKEN`.
- Local services: `ollama.service`, `oros-server.service`, `oros-wake.service`, Baileys bridge (`services/spector-whatsapp-bridge/`).

## 8. Current capabilities
- Implemented: Etapa 1 foundation ([etapa-1-wbs.md](.session-manager/notes/etapa-1-wbs.md)); Etapa 2 runtime, tools & `InferenceManager` ([etapa-2-wbs.md](.session-manager/notes/etapa-2-wbs.md)); Full-Duplex Voice Runtime ([docs/voice/README.md](docs/voice/README.md)); Spector F00–F20 offline + Baileys bridge ([docs/spector/OPERATIONS.md](docs/spector/OPERATIONS.md)); Frontend v2 + Vault Bridge ([docs/FRONTEND_V2_MIGRATION.md](docs/FRONTEND_V2_MIGRATION.md)); O.R.O.S. Research Runtime (Answer Engine + Search as Code + Evidence Graph + Knowledge Memory) com SearXNG/Redis/Qdrant, busca paralela, recuperação híbrida BM25+semântica, streaming SSE `/api/research/stream`, checkpoints SHA-256 no Vault ([ADR-0007](.session-manager/decisions/0007-research-runtime-answer-engine.md)).
- Pending: `OROS-F27` real-mic WER corpus & live PipeWire/Ollama/OpenAI voice checks ([LIMITATIONS_AND_PENDENCIES.md](docs/voice/LIMITATIONS_AND_PENDENCIES.md)); Spector external checks (`SPECTOR-VAL-01`, live WhatsApp QR, browser visual audit); `OROS-UI-V2-01` Knowledge polish; legacy Django/OpenJarvis unification.
- Planned: Cloud enhancements, semantic memory, broad MCP ecosystem ([docs/ROADMAP.md](docs/ROADMAP.md)).

## 9. Constraints and non-goals
- Enforce all 10 O.R.O.S. principles documented in the project context: evidence-backed completion, no self-permission, user autonomy, honesty, model-agnostic core, non-blocking runtime, rollback-safe evolution, purposeful modularity, honest status, user goals central.
- Keep policy enforcement outside the model; context isolation alone cannot guarantee prompt injection resistance.

## 10. Important decisions
- [ADR-0008: EVT-01 reuses the OROS EventBus and task runtime](.session-manager/decisions/0008-evt-01-reuses-the-oros-eventbus-and-task-runtime.md) (accepted, 2026-12-18)
- [ADR-0001](.session-manager/decisions/0001-in-place-backend-evolution.md): In-place modular evolution inside `backend/`.
- [ADR-0002](.session-manager/decisions/0002-pydantic-v2-contracts-and-yaml-config.md): Strict Pydantic v2 schemas and layered YAML settings.
- [ADR-0003](.session-manager/decisions/0003-local-model-selection-and-resource-aware-routing.md): `qwen2.5:3b` resident + `qwen3:4b-instruct` on-demand, Q8_0 KV, resource-aware routing.
- [ADR-0004](.session-manager/decisions/0004-inference-concurrency-lifecycle-and-etapa2-closure.md): Re-entrant priority `InferenceManager`, `ModelLifecycle` idle unload, separated latency telemetry.
- [ADR-0005](.session-manager/decisions/0005-realtime-voice-runtime-architecture.md): Model-agnostic full-duplex voice runtime (`backend/contracts/voice.py` + `backend/speech/realtime/`).
- [ADR-0006](.session-manager/decisions/0006-voice-model-selection-profiles.md): Local (`4 GB` `sm_75`) vs Hybrid voice profiles and non-silent fallback policy.

## 11. Known issues and risks
- `tests/test_api.py::test_vault_notes_endpoint` fails in sandboxes when `/home/borges/minha-mente` is unreachable (HTTP 400).
- `ExecutionGateway` governs Etapa 1 actions; legacy Django/OpenJarvis tool paths still use Guardian pending unification.
- Etapa 1 conversations capture explicit commitments/focus prompts; legacy Django/OpenJarvis conversation path does not invoke them yet.

## 12. Context maintenance
- Update only when stable architecture, stack, domain rules, or workflows change; keep baton-pass state in `.session-manager/SESSION.md`.
