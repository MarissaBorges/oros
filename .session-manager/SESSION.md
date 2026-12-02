# Session Snapshot

- Updated: 2026-12-02 (America/Sao_Paulo)
- Project: oros
- Branch: main
- Working tree: `OROS-F21` and `OROS-F22` completed locally on branch `main`; two unrelated staged renames under `frontend/assets/` preserved untouched in the index; no remote push.

## Current task
- Active: none (`OROS-F22` completed).
- Next backlog item: `OROS-F23` (Etapa 2.3 · Tool Calling, Structured Output e integração ao `ExecutionGateway`).

## Progress and evidence
- Evaluated 4 candidates across 3 families (`qwen2.5:3b`, `qwen3:4b-instruct`, `gemma4:e2b`, `phi4-mini:latest`) across 10 PT-BR dimensions on Ollama and `llama.cpp` (`tests/benchmarks/benchmark_f22.py`), calibrated 4 offload/KV-cache tiers (`-ngl 99 -fa on -ctk/-ctv q8_0` saves `262 MiB` at `43.15 tok/s` with `1.000` quality), measured Ollama swap (`~2.4–3.4 s`), and validated concurrent Whisper Small `cpu/int8` + GPU LLM + background I/O.
- Evolved `ModelProfile.SPECIALIST`, `ModelCatalogEntry`, `RoutingDecision`, `DefaultModelRouter` (catalog/capability/VRAM/priority-driven), `InferenceRuntime` (multi-provider dispatch & on-demand unload), `backend/config/defaults/default.yaml`, and `tests/unit/test_model_router_f22.py`.
- Reconciled F21 KV cache measurement (`576.00 MiB`, not `5700 MiB`) and recorded [ADR-0003](decisions/0003-local-model-selection-and-resource-aware-routing.md) + [fase-2-2-benchmark.md](notes/fase-2-2-benchmark.md).
- Verified offline suite: `118 passed, 1 deselected in 10.84s` + `compileall` exit 0.

## Decisions and limitations
- **ADR-0003:** `qwen2.5:3b` (Ollama) selected as fast resident main model (`general`/`knowledge`); `qwen3:4b-instruct` (`on_demand: true`) selected for `specialist`/`deep_reasoning` (Ollama swap or `llama.cpp` Q8 KV); `gemma4:e2b` kept as alternative requiring explicit `metadata={"think": False}`; `phi4-mini` rejected for tool profiles (`0.00` tool calling).
- Whisper Small runs on `cpu/int8` (`0 MiB` VRAM) because `cublas12` is absent on CUDA `13.5`, while `ModelRouter` enforces `whisper_vram_reserve_mb: 1400` when GPU reservation is requested.
- Commits are strictly local (`NO git push`).

## Next actions
1. Review [fase-2-2-benchmark.md](notes/fase-2-2-benchmark.md) and [ADR-0003](decisions/0003-local-model-selection-and-resource-aware-routing.md), then approve starting `OROS-F23`.

## Read first next session
- `.session-manager/notes/fase-2-2-benchmark.md`
- `.session-manager/decisions/0003-local-model-selection-and-resource-aware-routing.md`
- `.session-manager/TASKS.md`
- `PROJECT_CONTEXT.md`
