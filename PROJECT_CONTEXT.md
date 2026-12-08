# Project Context

> Maintained by Session Manager. Confirm facts against the repository.
> Last verified: 2026-12-08

## 1. Project overview
- Name: O.R.O.S. (Operational Reasoning and Orchestration System)
- Purpose: Local-first, modular, event-driven personal operating assistant and voice command deck for Arch Linux (Hyprland + PipeWire), evolving from the existing Django + OpenJarvis assistant into the full Etapa 1 architecture (`etapa_1_oros.md` v2.0).
- Users: Single local operator ("Senhor").
- Current status: Active codebase on branch `main`; Etapa 1 (`OROS-F11`..`OROS-F19`), Etapa 2 (`OROS-F21`..`OROS-F26`, `OROS-F28`..`OROS-F29`), and Realtime Voice Runtime (`VOICE-F00`..`VOICE-F10`) implemented and validated locally/offline (`OROS-F27` modular speech pipeline implemented with real-microphone corpus validation pending); Spector (`F00`..`F20`) implemented offline with external validation pendencies.

## 2. Technology stack
- Languages: Python 3.12 (`>=3.12,<3.14`), JavaScript/HTML/CSS (vanilla frontend).
- Frameworks: Django (`django>=5`, 6.1.3 installed), Pydantic v2 (`pydantic>=2.7`), vendored OpenJarvis (`vendor/OpenJarvis/src`).
- Infrastructure: SQLite (WAL mode, FTS5 for learned memory, local persistence), Ollama local CUDA inference, locally compiled `llama.cpp` (`1.1.0-dev`, CUDA `sm_75` for GTX 1650), PipeWire audio, Hyprland Wayland desktop, PyYAML (`pyyaml>=6.0`).
- Tooling: `uv` (`uv.lock`), `pytest>=8` (`tests/`), `httpx`, `requests`, `faster-whisper`, `edge-tts`, `piper-tts`.

## 3. Architecture
- Entry points:
  - `backend/manage.py` & `backend/urls.py` (Django REST + SSE + static frontend)
  - `backend/app/bootstrap.py` & `backend/app/lifecycle.py` (Etapa 1 modular application lifecycle)
  - `backend/wake_daemon.py` (PipeWire always-on wake-word daemon)
- Main components:
  - Existing operational stack: `backend/orchestrator.py` (OpenJarvis `OrchestratorAgent` + `OllamaEngine`), `backend/voice.py`, `backend/vault.py`, `backend/rag.py`, `backend/guardian.py`, `backend/sentinel.py`, `backend/shell.py`, `backend/desktop.py`, `backend/coder.py`, `backend/memory.py`, `frontend/`.
  - Etapa 1/2 layers in `backend/`: `contracts/` (Pydantic v2), `config/` (layered YAML/JSON/DB/env), `infrastructure/persistence/` (SQLite WAL + migrations + repositories), `infrastructure/models/` (`LocalModelProvider` Ollama, `LlamaCppModelProvider`, `OpenAIModelProvider` Etapa 2 stub + US$ 10/month budget guard), `core/` (EventBus, PolicyManager, ModelRouter), `runtime/` (conversation and background), `cognition/` (prompts, context, strategies, gated tool use), `autonomy/proactivity/` (discoveries, initiatives, evidence), `autonomy/permissions/` (persistent approvals), `security/` (external data isolation and ExecutionGateway), `personality/` (contextual expression), `focus/` (objective tracking), `evolution/` (supervised feedback planning, isolated testing, approval barriers, versioned activation and rollback), `knowledge/` (research mode, checkpoints, selective retrieval, context economy and verifiable vault manager), `observability/` (`logging/`, `tracing/`, `metrics/`, `evidence/`), `app/` (bootstrap & lifecycle).
- Data flow:
  - Existing: Web UI / Wake Daemon -> Django `backend/views.py` -> `backend/orchestrator.py` -> OpenJarvis + Ollama + tools -> SSE stream.
  - Etapa 1 Foundation: `backend/app/bootstrap.py` wires `ConfigManager` -> `SQLiteDatabase` + `MigrationRunner` -> SQLite repositories -> `EventBus` + `PolicyManager` + `CoreOrchestrator` -> `OrosApplication`.
- External integrations: Local Ollama (`http://127.0.0.1:11434`), Obsidian vault (`/home/borges/minha-mente`), Antigravity CLI (`agy`), Hyprland (`hyprctl`), PipeWire, optional `edge-tts` / ElevenLabs.

## 4. Repository map
| Path | Responsibility |
|---|---|
| `backend/app/` | Application bootstrap, lifecycle (`START`/`STOP`), health check |
| `backend/contracts/` | Pydantic v2 typed data contracts (`Task`, `Event`, `Evidence`, `ModelRequest`, `ExecutionPolicy`, etc.) |
| `backend/config/` | `ConfigManager`, `OrosConfig` schema, `defaults/default.yaml` |
| `backend/core/` | Decoupled Application Core (`EventBus`, `PolicyManager`, `ModelRouter`, `PlanningEngine`, `ApplicationContext`, `CoreOrchestrator`) |
| `backend/runtime/` | Dual-stream `ConversationalRuntime` (`ConversationManager`, `ResponseHandler`, `NotificationManager`) & `BackgroundExecutionRuntime` (`JobQueue`, `TaskScheduler`, `TaskSupervisor`, `BackgroundWorker`, `ProgressReporter`, `ResourceManager`, `CancellationManager`) |
| `backend/autonomy/`, `backend/security/` | Evidence-backed initiatives, domain permissions, persistent single-use approvals and registered-action gateway |
| `backend/evolution/` | Supervised self-evolution (`FeedbackInterpreter`, `BehaviorAnalyzer`, `ComponentMapper`, `ChangePlanner`, `PatchGenerator`, `TestRunner`, `VersionManager`, `RollbackManager`) |
| `backend/knowledge/` | Knowledge Mode (`ResearchMode`, `ResearchSessionFiles`, `KnowledgeContextManager`, `KnowledgeRetriever`, `VaultManager`) |
| `backend/tools/` | Gateway-controlled tools (`web/`: `web_search`, `web_extract`; `terminal/`: `CommandExecutor`, `TerminalSpecialist`; `antigravity/`: `AntigravityAdapter`, P0–P2 tools) |
| `backend/infrastructure/persistence/` | SQLite WAL database, versioned migrations, repository protocols and SQLite implementations; migrations 6–18 add commercial Spector tables |
| `backend/spector/` | Spector module: governed agents and inference, 12 typed commercial records, service catalog, bounded Discovery/Research, problem assessments, matching/qualification, sales strategy, campaign panel, interactive dossier, send approvals, channel adapter/outbox, conversation manager, human handoff, outreach policies, analytics/tracing, and operator RBAC/SSRF/LGPD security |
| `backend/observability/` | Structured JSONL logger with secret redaction, execution span tracer, 11 baseline §14.3 metrics, 15+ realtime voice telemetry metrics, and `EvidenceAuditor` |
| `backend/speech/` | Realtime Full-Duplex Voice Runtime (`speech/realtime/`: `VoiceRuntimeManager`, `RealtimeVoiceSession`, `ContinuousAudioCapture`, `StreamingVad`, `WindowedStreamingAsrEngine`, `VoiceTurnManager`, `IncrementalTextChunker`, `PiperIncrementalTtsEngine`, `ContinuousAudioPlayback`, `SoftwareEchoCanceller`, `BargeInController`, `VoiceProfileManager`, `InteractiveVoiceRunner`) + modular ASR/VAD/correction |
| `backend/views.py`, `backend/vault_bridge.py`, `backend/urls.py` | Existing Django API/SSE routes, integrated Obsidian Vault Bridge (`/api/vault/{info,tree,note,asset,templates,books,bases,canvas,git/*}`), `/api/foundation/health`, `/api/runtime/*`, `/api/voice/realtime/*`, and `/api/spector/*` |
| `frontend/` | Official modular v2 SPA command deck (14 views, 13 OKLCH themes, `#rt-voice-hud` SSE controls, `js/automations/` theme-synchronized plugin hub with Spector custom UI) |
| `docs/voice/` | Complete 14-doc (§15) Voice Runtime technical documentation, phase reports `F00`–`F10`, and benchmark JSON reports (`docs/voice/README.md`) |
| `tests/` | Unit & integration tests (`tests/unit/`, `tests/integration/`, `tests/test_*.py`) |
| `etapa_1_oros.md` | Authoritative Engineering Specification for Etapa 1 (v2.0) |
| `etapa_2_oros.md` | Authoritative Engineering Specification for Etapa 2 (v2.0) |

## 5. Domain model
- Core entities (`backend/contracts/`): `Event`, `Task`, `TaskState` (11 states: `created`, `queued`, `planning`, `awaiting_approval`, `running`, `paused`, `completed`, `partially_completed`, `failed`, `blocked`, `cancelled`), `Evidence`, `ModelRequest`, `ModelResponse`, `InitiativeProposal`, `FocusObjective`, `EvolutionProposal`, `ExecutionPolicy` (`P0`–`P4`, `Observer`/`Collaborator`/`Autonomous`).
- Important rules:
  - A `Task` MUST NOT transition to `completed` without at least one supporting `Evidence` record.
  - `ExecutionPolicy` forbids model self-granting permissions (`allow_model_self_grant=False` and `max_auto_permission < P3`).
  - `backend/core/` MUST NOT import `sqlite3` or `backend.infrastructure.*` directly (Protocol-based dependency injection only).

## 6. Development workflow
- Setup: `uv sync --extra dev`
- Run: `.venv/bin/python backend/manage.py runserver`
- Test: `.venv/bin/pytest` (Note: `tests/test_api.py::test_vault_notes_endpoint` accesses `/home/borges/minha-mente` outside workspace)
- Lint/typecheck: Not yet configured in `pyproject.toml`.

## 7. Environment and configuration
- Required environment variables (names only; never values): `DJANGO_SECRET_KEY`, `DJANGO_DEBUG`, `DJANGO_ALLOWED_HOSTS`, `OROS_NUM_CTX`, `OROS_WHISPER_MODEL`, `OROS_CFG__*` (typed config overrides).
- Local services: `ollama.service` (CUDA inference), `oros-server.service` (Django UI/API), `oros-wake.service` (PipeWire wake daemon).

## 8. Current capabilities
- Implemented: Existing Django/OpenJarvis orchestrator, STT/TTS/wake voice pipeline, Obsidian vault CRUD/graph, Arch Sentinel, Guardian approval table, Antigravity `agy` delegation, RAG/learned memory FTS5, Frontend Studio; full Etapa 1 foundation (`OROS-F11`..`OROS-F19`); Etapa 2 `OROS-F21` (`ModelProvider` evolution, `LlamaCppModelProvider`, `OpenAIModelProvider` stub + US$ 10 budget cap, local `llama.cpp` CUDA `sm_75` build), `OROS-F22` (10-dimension PT-BR benchmark across 4 candidates, offload/KV calibration, Whisper coexistence evaluation, catalog/resource-aware `DefaultModelRouter` + `SPECIALIST` profile), `OROS-F23` (`backend/contracts/tools.py` strict schemas, JSON Schema validation in providers, unified `ToolRegistry`/`CognitiveEngine` -> `ExecutionGateway` integration), `OROS-F24` (`backend/tools/web/` via `ExecutionGateway`, atomic SHA-256 `research_session/*.md` checkpoints + tamper detection/recovery, `VaultManager` index/staleness, and non-blocking `knowledge_research` background worker), `OROS-F25` (`backend/tools/terminal/`: `CommandExecutor` `shell=False`/allowlist/symlink-safe/bounded-output/killpg/cancellable + `TerminalSpecialist` + P0–P3 Gateway tools + `terminal_command` background handler), `OROS-F26` (`backend/tools/antigravity/`: real `agy 1.5.17` capability probing, replaceable `ExternalAgentAdapter`/`AntigravityAdapter`, persistent `--conversation` sessions, `ExecutionGateway` tools + `antigravity_task` background worker), `OROS-F27` (modular `backend/speech/` with Silero/PCM VAD, YAML vocabulary, conservative post-correction, confidence gate, and synthetic Piper WER harness), `OROS-F28` (same-thread re-entrant priority `InferenceManager`, `ModelLifecycle` idle unload, deadlock-free LLM/Whisper coordination, separated `ack_latency_ms` vs `inference_ttft_ms`/`inference_total_ms` telemetry, and restart task recovery), and `OROS-F29` (offline Etapa 2 E2E validation `E2-01`..`E2-17` and §13.1/§17 closure); plus Spector (`F00`..`F20` offline).
- Pending: `OROS-F27` real-microphone operator voice corpus benchmark (`E2-09`/`E2-10` real mic & §17 Decision #5 final confirmation), live PipeWire/Ollama/OpenAI physical host validation for Voice Runtime (`docs/voice/LIMITATIONS_AND_PENDENCIES.md`), Spector external validations (`SPECTOR-VAL-01`, real WhatsApp Web bot pairing, live browser inspection), and legacy Django/OpenJarvis path unification.
- Planned: Cloud enhancement, advanced semantic memory, broad MCP ecosystem (out of Etapa 1 core scope per §19).

## 9. Constraints and non-goals
- Enforce all 10 non-negotiable O.R.O.S. principles (`etapa_1_oros.md` §22): no execution claims without evidence, no model self-permission, never block user autonomy, never sacrifice honesty for personality, model-agnostic core, non-blocking conversation vs background tasks, validated-only evolution with rollback, purposeful modularity, distinguish planned vs implemented capabilities, keep user goals central.
- Keep policy decisions outside the model; context isolation alone cannot guarantee prompt injection resistance.

## 10. Important decisions
- [ADR-0001](.session-manager/decisions/0001-in-place-backend-evolution.md): In-place modular evolution inside `backend/` package.
- [ADR-0002](.session-manager/decisions/0002-pydantic-v2-contracts-and-yaml-config.md): Strict Pydantic v2 schemas and layered YAML settings.
- [ADR-0003](.session-manager/decisions/0003-local-model-selection-and-resource-aware-routing.md): Local model selection (`qwen2.5:3b` resident + `qwen3:4b-instruct` on-demand), Q8_0 KV calibration, and resource-aware routing.
- [ADR-0004](.session-manager/decisions/0004-inference-concurrency-lifecycle-and-etapa2-closure.md): Re-entrant priority `InferenceManager`, `ModelLifecycle` idle unload, and separated latency telemetry.
- [ADR-0005](.session-manager/decisions/0005-realtime-voice-runtime-architecture.md): Model-agnostic full-duplex realtime voice runtime architecture (`backend/contracts/voice.py` + `backend/speech/realtime/`).
- [ADR-0006](.session-manager/decisions/0006-voice-model-selection-profiles.md): Local (`4 GB` `sm_75`) vs Hybrid voice model profiles and non-silent fallback policy.

## 11. Known issues and risks
- `tests/test_api.py::test_vault_notes_endpoint` fails inside isolated filesystem sandboxes when `/home/borges/minha-mente` is unreachable (returns HTTP 400).
- The new ExecutionGateway governs registered actions on the Etapa 1 path. Legacy Django/OpenJarvis tool paths still use their existing Guardian flow; migration of those paths remains an integration item.
- Etapa 1 conversations capture explicit time-bound commitments and show advisory focus prompts; the legacy Django/OpenJarvis conversation path does not yet invoke them. Sensitive commitments are withheld from objective storage and conversation history, and sensitive profile data is held in memory only after explicit consent.

## 12. Context maintenance
- Update this file when stable architecture, stack, domain rules, or workflows change.
- Keep transient task progress in `.session-manager/SESSION.md`.
