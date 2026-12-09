# Session Snapshot

- Updated: 2026-12-09 (America/Sao_Paulo)
- Branch: main
- Active task: None (compaction completed; open tasks: `OROS-F27`, `SPECTOR-VAL-01`, `OROS-UI-V2-01`)

## Changes Made
- Promoted `frontend-v2-test/` to official `frontend/` (`1cdbbf9`) wired to real Django APIs & SSE (`bd0e92d`), integrated Django Vault Bridge (`4197dee`), and added theme-synchronized Automation UI (`a019381`).
- Added Spector operational endpoints (`0adfb8a`) and local Node.js Baileys WhatsApp Web micro-bridge (`76dd94b` in `services/spector-whatsapp-bridge/`).
- Compacted Session Manager context: archived 51 completed tasks to [TASKS-202612.md](archive/TASKS-202612.md) and distilled `PROJECT_CONTEXT.md`, `TASKS.md`, and `SESSION.md`.

## Decisions
- [ADR-0004](decisions/0004-inference-concurrency-lifecycle-and-etapa2-closure.md), [ADR-0005](decisions/0005-realtime-voice-runtime-architecture.md), [ADR-0006](decisions/0006-voice-model-selection-profiles.md).

## Blockers & Open Items
- `OROS-F27`: real-mic operator WER corpus + live host PipeWire/Ollama/OpenAI voice checks ([LIMITATIONS_AND_PENDENCIES.md](../docs/voice/LIMITATIONS_AND_PENDENCIES.md)).
- `SPECTOR-VAL-01`: live public web validation + real WhatsApp QR pairing + browser visual audit ([OPERATIONS.md](../docs/spector/OPERATIONS.md)).
- `OROS-UI-V2-01`: polish Knowledge view in [knowledge.js](../frontend/js/views/knowledge.js).

## Next Actions
1. Review untracked/legacy `.md` files flagged by compaction and decide cleanup/archival.
2. Run live host audio/WhatsApp validations (`--confirm-live-mic` / `./scripts/start-spector-whatsapp.sh`) or start `OROS-UI-V2-01`.

## Read First
- [PROJECT_CONTEXT.md](../PROJECT_CONTEXT.md)
- [TASKS.md](TASKS.md)
- [FRONTEND_V2_MIGRATION.md](../docs/FRONTEND_V2_MIGRATION.md)
- [OPERATIONS.md](../docs/spector/OPERATIONS.md)
