# Benchmark e Seleção de Modelos de Voz — Fase F02

> Data: 2026-12-07 · Hardware medido: NVIDIA GeForce GTX 1650 (`4096 MiB` total, `3673 MiB` livres, driver `620.73.04`, `sm_75`), Intel i5-11320H (8 threads), 15 GiB RAM.  
> Artefato bruto: [f02_benchmark_results.json](benchmarks/f02_benchmark_results.json) · Script: [benchmark_voice_models_f02.py](../../tests/benchmarks/benchmark_voice_models_f02.py)

---

## 1. Disponibilidade Real no Ambiente (Sondagem F02)

- **Disponíveis e medidos offline:** `faster-whisper 1.2.1` (`base` e `small`), `ctranslate2 4.9.0`, `piper-tts 1.8.0` (`pt_BR-cadu-medium`, `pt_BR-faber-medium`, `pt_BR-jeff-medium`), `onnxruntime 1.32.0` (`CPUExecutionProvider`).
- **Indisponíveis no ambiente atual (não inventados):** `libcublas.so.12` (`cuda_ctranslate2_ready: false`), `torch`, `qwen-asr` (`Qwen3-ASR`), `kokoro`, `kokoro-onnx`, `onnxruntime-gpu`, e vozes Piper `en_US`.
- **LLM local (referência medida na mesma GTX 1650 pela ADR-0003):** `qwen2.5:3b` (`2200 MiB` VRAM, `57.59 tok/s`, qualidade `0.85`), `qwen3:4b-instruct` (`2666 MiB` Ollama / `2906 MiB` `llama.cpp` Q8_0 KV, `31.76 / 43.15 tok/s`, qualidade `1.0`).

---

## 2. Tabela Comparativa (§6.4)

### ASR (`cpu/int8`, 4 threads, subprocesso isolado, `streaming_mode = windowed_incremental`)

| Modelo | Load (ms) | RSS Delta (MiB) | VRAM (MiB) | Parcial 1s (ms) | Final Médio / p95 (ms) | WER PT-BR | WER Geral | CER Geral | Recall Termos | `sm_75` / Offline |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| `faster-whisper-base` | 395.60 | 524.95 | 0 | **425.95** | 572.80 / 717.29 | 0.4019 | 0.2846 | 0.1050 | 0.6364 | CPU (`libcublas.so.12` ausente) / Sim |
| `faster-whisper-small` | 614.15 | 1182.52 | 0 | 1224.83 | 1553.00 / 2046.73 | **0.2895** | **0.2374** | **0.0753** | 0.6364 | CPU (`libcublas.so.12` ausente) / Sim |
| `Qwen3-ASR` | — | — | — | — | — | — | — | — | — | **Não instalado** (`qwen-asr`/`torch` ausentes) |

> **Nota sobre streaming ASR:** `faster-whisper` realiza reconhecimento **incremental por janelas** (`windowed_incremental`), não streaming nativo token-a-token. A amostra `en_01` usou proxy de voz Piper PT-BR por ausência de voz `en_US` instalada.

### TTS (`piper-onnx`, CPU, subprocesso isolado, `streaming_mode = windowed_incremental`)

| Voz / Motor | Tamanho (MiB) | Load (ms) | RSS Delta (MiB) | VRAM (MiB) | TTFA 1º Chunk (ms) | Segmento Médio (ms) | RTF | Cancelamento (ms) | Offline |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| `pt_BR-cadu-medium` | 60.29 | 221.52 | 165.42 | 0 | 105.37 | 98.49 | 0.0415 | 83.94 | Sim |
| `pt_BR-faber-medium` | 60.29 | 214.89 | 167.66 | 0 | **72.62** | **64.98** | **0.0294** | **48.95** | Sim |
| `pt_BR-jeff-medium` | 60.29 | 213.72 | 171.12 | 0 | 83.31 | 68.08 | 0.0309 | 50.54 | Sim |
| `Kokoro` | — | — | — | — | — | — | — | — | **Não instalado** |

### LLM (Referência verificada na GTX 1650 — ADR-0003)

| Modelo | Runtime | VRAM (MiB) | Velocidade (tok/s) | Qualidade | Streaming | `sm_75` |
|---|---|---:|---:|---:|---|---|
| `qwen2.5:3b` (Recomendado Perfil A) | Ollama local | 2200 | 57.59 | 0.85 | Token streaming | Sim |
| `qwen3:4b-instruct` (Alternativo Perfil A) | Ollama / `llama.cpp` Q8_0 | 2666 / 2906 | 31.76 / 43.15 | 1.00 | Token streaming | Sim |
| `gpt-4o-mini` (Recomendado Perfil B) | OpenAI Responses API | 0 local | Nuvem | Alta | SSE token streaming | N/A |

---

## 3. Orçamento Conjunto de Memória e Escolha Final

| Perfil | ASR | TTS | LLM | VRAM Conjunta | Margem Livre (3673 MiB) | Delta RAM Voz |
|---|---|---|---|---:|---:|---:|
| **Perfil A — Local** | `faster-whisper-small` (`cpu/int8`) | `piper:pt_BR-cadu-medium` (CPU) | `qwen2.5:3b` (GPU) | **2200 MiB** (alt. 2666 MiB) | **1473 MiB** | 1347.94 MiB |
| **Perfil B — Híbrido** | `faster-whisper-small` (`cpu/int8`; GPU opcional c/ cuBLAS 12) | `piper:pt_BR-cadu-medium` (CPU) | `api` (`gpt-4o-mini`, fallback `qwen2.5:3b`) | **0 MiB** (LLM remoto) | **3673 MiB** | 1347.94 MiB |

### Alternativas e Limitações Conhecidas
1. **Alternativa de baixa latência ASR:** configurar `speech.default_model: base` quando prioridade for atualização parcial < 500 ms (`425.95 ms` medidos vs `1224.83 ms` do `small` em CPU `int8`), aceitando maior WER em PT-BR (`0.4019` vs `0.2895`).
2. **Alternativa TTS mais rápida:** `pt_BR-faber-medium` atingiu o menor TTFA (`72.62 ms`) e menor tempo de cancelamento (`48.95 ms`).
3. **Limitação de idioma inglês no TTS local:** nenhuma voz `en_US` do Piper está instalada em `data/voices/` (ver [MODEL_INSTALLATION_GUIDE.md](MODEL_INSTALLATION_GUIDE.md)).
4. **Limitação de GPU para Whisper:** sem `libcublas.so.12`, CTranslate2 executa em `cpu/int8`.
