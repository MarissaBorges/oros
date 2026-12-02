# ADR-0003: Local Model Selection, Offload Calibration, and Resource-Aware Routing

- Status: accepted
- Date: 2026-12-02
- Deciders: User, Session Manager
- Related tasks: OROS-F21, OROS-F22

## Context
The O.R.O.S. hardware baseline (`Intel Core i5-11320H`, `15 GiB RAM`, `NVIDIA GeForce GTX 1650` with `3731 MiB` CUDA-addressable / `3617 MiB` free VRAM under Wayland) cannot host multiple resident LLMs simultaneously or allocate all GPU memory exclusively to a single heavy model without degrading Whisper voice processing or background responsiveness. During `OROS-F22`, four candidates across three families (`qwen2.5:3b`, `qwen3:4b-instruct`, `gemma4:e2b`, `phi4-mini:latest`) were evaluated across 10 PT-BR operational dimensions on both Ollama and locally compiled `llama.cpp` (`sm_75`), alongside 4 offload/KV-cache calibration tiers, on-demand swap timings, and concurrent Whisper Small execution.

## Decision
1. **Main resident LLM (`general` / `knowledge`):** Use **`qwen2.5:3b`** (`Q4_K_M`, Ollama `local` runtime) as the resident fast assistant (`2200 MiB` peak VRAM, `257.66 ms` TTFT, `57.59 tok/s`, `0.850` PT-BR quality, `100%` 3-tool selection and structured output), leaving ~`1530 MiB` VRAM headroom and causing minimal (`+9%`) CPU contention with Whisper Small `int8`.
2. **On-demand specialist & deep-reasoning LLM (`specialist` / `deep_reasoning`):** Use **`qwen3:4b-instruct`** (`Q4_K_M`, `1.000` quality across all 9 quality/consistency dimensions, `100%` tool selection, `[S1]..[S3]` source-cited synthesis, and uncertainty honesty), loaded on demand (`on_demand: true`) and unloaded after use:
   - Via **Ollama (`local`)** (`2666 MiB` peak VRAM, `31.76 tok/s`, `431.77 ms` TTFT, ~`3.36 s` load+infer swap and `~301 ms` unload to `62 MiB`) for seamless single-daemon swapping with `qwen2.5:3b`.
   - Via **`llama.cpp`** (`-ngl 99 -fa on -ctk q8_0 -ctv q8_0`, `2906 MiB` peak VRAM, `43.15 tok/s`, `279.16 ms` TTFT) when `llama-server` is active for higher-throughput single-task deep reasoning; or `-ngl 24` (`2224 MiB`, `25.85 tok/s`) when an explicit `~1.4 GiB` VRAM reserve is required.
3. **Catalog-driven, resource-aware `DefaultModelRouter`:** Replace static profile-only routing with `ModelCatalogEntry`-driven selection evaluating capabilities (`supports_tools`, `supports_structured_output`), complexity, latency/priority, VRAM budget (`max_vram_mb: 3400` minus `whisper_vram_reserve_mb: 1400` when Whisper GPU reservation is requested), `unload_before_load`, and `unload_after_use`.
4. **Whisper coexistence strategy:** Keep `faster-whisper` Small on **`cpu` (`int8`)** (`0 MiB` VRAM, `1242 ms` standalone / `1354 ms` concurrent with `qwen2.5:3b`, and `cublas12` is absent on CUDA `13.5`) while enforcing `whisper_vram_reserve_mb: 1400` in `DefaultModelRouter` whenever GPU reservation for Whisper is explicitly requested.

## Alternatives considered
- **`gemma4:e2b` (`4.6B`, Apache 2.0, `Q4_K_M`):** Achieved `0.939` PT-BR quality, `73.24 tok/s`, and `77.53 ms` TTFT *only* when Ollama's `think=False` flag was explicitly passed; under default configuration (`thinking: true`), it exhausted short token budgets in `message.thinking`, returning empty `content` (`0.044` quality) and used `3010 MiB` VRAM with `5.2–7.8 s` cold loads. Retained in the catalog as an `on_demand` multimodal/alternative candidate rather than primary.
- **`phi4-mini:latest` (`3.8B`, MIT, `Q4_K_M`):** Scored `0.733` (Ollama) / `0.767` (`llama.cpp`), but scored `0.0` on native tool calling in both runtimes (emitting inline JavaScript instead of tool calls) and used `2724–3088 MiB` VRAM. Rejected for O.R.O.S. tool-using operational profiles.

## Consequences
- **Positive:** Combines fast conversational responsiveness (`qwen2.5:3b`) with `1.000` operational quality on complex/specialist tasks (`qwen3:4b-instruct`) within 4 GB VRAM without keeping multiple LLMs resident simultaneously.
- **Negative:** Switching between `qwen2.5:3b` and `qwen3:4b-instruct` incurs ~`2.4–3.4 s` cold reload overhead; non-thinking fast queries on `gemma4:e2b` require explicit `metadata={"think": False}`.
- **Follow-up:** Validate strict tool-calling schema enforcement in `OROS-F23` and Whisper contextual prompting/WER benchmarks in `OROS-F27`.

## Evidence and references
- [fase-2-2-benchmark.md](../notes/fase-2-2-benchmark.md)
- [fase-2-1-benchmark.md](../notes/fase-2-1-benchmark.md)
- [backend/core/model_router.py](../../backend/core/model_router.py)
- [backend/config/defaults/default.yaml](../../backend/config/defaults/default.yaml)
