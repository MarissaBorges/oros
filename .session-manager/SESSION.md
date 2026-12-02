# Session Snapshot

- Updated: 2026-12-02 (America/Sao_Paulo)
- Project: oros
- Branch: main
- Working tree: `OROS-F21` completed locally on top of Etapa 1 (`852b7f0`), planning commit (`a7b6efe`), and provider implementation commit (`e5ec847`); two unrelated staged renames under `frontend/assets/` preserved untouched in the index; no remote push.

## Current task
- Active: none (`OROS-F21` completed).
- Next backlog item: `OROS-F22` (Etapa 2.2 · Modelo Principal, Benchmark Real e Perfis do Model Router).

## Progress and evidence
- Evolved `ModelProvider` (`generate_structured`, `generate_with_tools`, `health_check`, `unload`) and contracts (`ProviderHealth`, `CloudBudgetStatus`, `tokens_per_second`, `actual_cost_usd`); implemented `LlamaCppModelProvider`, `OpenAIModelProvider` (disabled in Etapa 2 + US$ 10/month cap), `create_model_provider` factory, and `tests/unit/test_model_providers_e21.py`.
- Compiled `llama.cpp` (`1.1.0-dev`, commit `18264f8`) locally with CUDA `sm_75` (`CUDA 13.5.37`, GCC `16.2.1`) for `NVIDIA GeForce GTX 1650` (`3731 MiB` total / `3617 MiB` free), linked in `/home/borges/.local/bin/{llama-server,llama-cli}`, added `scripts/start-llama-server.sh` and `data/models/`.
- Ran controlled Ollama vs `llama.cpp` PT-BR benchmark (`tests/benchmarks/compare_runtimes_e21.py`) on identical `Q4_K_M` GGUF blobs (`n_ctx=4096`): all runs passed `6/6`; recorded full results and KV-cache VRAM breakdown in `.session-manager/notes/fase-2-1-benchmark.md`.

## Decisions and limitations
- Continuing ADR-0001 (in-place modular evolution inside `backend/`).
- GTX 1650 under Wayland exposes ~`3617 MiB` free VRAM (`59 MiB` idle); `qwen3:4b-instruct` with `-ngl 99` + `n_ctx=4096` consumes `3164 MiB` (`576 MiB` KV cache), leaving insufficient headroom for GPU Whisper, whereas `-ngl 24` drops peak VRAM to `2220 MiB` (`26.03 tok/s`) and `qwen2.5:3b` (`-ngl 99`) uses `2198 MiB` (`57.30 tok/s`).
- Commits are strictly local (`NO git push`).

## Next actions
1. Review `.session-manager/notes/fase-2-1-benchmark.md` and approve starting `OROS-F22` (Etapa 2.2 model selection & router calibration).

## Read first next session
- `.session-manager/notes/fase-2-1-benchmark.md`
- `.session-manager/notes/etapa-2-wbs.md`
- `.session-manager/TASKS.md`
- `PROJECT_CONTEXT.md`
