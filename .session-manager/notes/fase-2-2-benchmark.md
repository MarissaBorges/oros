# Fase 2.2 — Benchmark Ampliado (10 Dimensões PT-BR), Calibração de Offload e Coexistência com Whisper

- **Data:** 2026-12-02
- **Tarefa:** `OROS-F22` (Etapa 2.2)
- **Script principal:** [benchmark_f22.py](../../tests/benchmarks/benchmark_f22.py)
- **Decisão vinculada:** [ADR-0003](../decisions/0003-local-model-selection-and-resource-aware-routing.md)

## 1. Reconciliação de KV Cache da Fase 2.1

Confirmado diretamente em [fase-2-1-benchmark.md](fase-2-1-benchmark.md) e nos logs de `llama-cli --verbose`: o valor medido do KV cache de `qwen3:4b-instruct` (`-ngl 99`, `n_ctx=4096`, `f16`) é **`576.00 MiB`** (não `5700 MiB`), reconciliando integralmente com o pico observado:

- Pesos `CUDA0`: `2375.91 MiB`
- KV Cache `CUDA0` (`f16`, `n_ctx=4096`): `576.00 MiB`
- Compute buffer `CUDA0`: `81.01 MiB`
- Soma de alocações GGML: `3032.92 MiB` + ~`131 MiB` de contexto CUDA = **`3164 MiB`** medidos no `nvidia-smi`.

## 2. Candidatos Avaliados (4 Modelos / 3 Famílias)

| Modelo | Família | Parâmetros | Quantização | Licença | Tamanho em Disco | Capacidades Reportadas (Ollama) |
|---|---|---:|---|---|---|---|
| `qwen2.5:3b` | Qwen 2.5 | 3.1B | `Q4_K_M` | Qwen Research | 1.9 GB | `completion`, `tools` |
| `qwen3:4b-instruct` | Qwen 3 | 4.0B | `Q4_K_M` | Apache 2.0 | 2.5 GB | `completion`, `tools`, `thinking` |
| `gemma4:e2b` | Gemma 4 | 4.6B (+475M proj.) | `Q4_K_M` | Apache 2.0 | 4.6 GB | `completion`, `vision`, `audio`, `tools`, `thinking` (`default: true`) |
| `phi4-mini:latest` | Phi-4 | 3.8B | `Q4_K_M` | MIT | 2.5 GB | `completion`, `tools` |

## 3. Resultados Comparativos — 10 Dimensões PT-BR (`n_ctx=4096`, `temperature=0.0`, `threads=4`)

### 3.1 Resumo Geral por Modelo e Runtime

| Modelo | Runtime | Qualidade Média (1..9) | Nota Geral (1..10) | TTFT Streaming | Velocidade Média | Cold+Probe | VRAM Pico | RAM Pico | Pós-Unload |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `qwen3:4b-instruct` | **Ollama** | **1.000** | **1.000** | 431.77 ms | 31.76 tok/s | 4991.44 ms | 2666.0 MiB | 25.41% | 84.0 MiB |
| `qwen3:4b-instruct` | **`llama.cpp` (`-ngl 99 -fa on -ctk/-ctv q8_0`)** | **1.000** | **1.000** | **279.16 ms** | **43.15 tok/s** | — | 2906.0 MiB | 24.16% | 59.0 MiB |
| `gemma4:e2b` (`--no-think`) | **Ollama** | 0.939 | 0.945 | **77.53 ms** | **73.24 tok/s** | 5228.40 ms | 3010.0 MiB | 25.45% | 114.0 MiB |
| `gemma4:e2b` (default `think=true`) | Ollama / `llama.cpp` | 0.044 | 0.140 / 0.110 | 2048.66 / 2737.22 ms | 84.73 / 59.89 tok/s | 7774.07 ms | 3008 / 1810 MiB | 29.65 / 24.42% | 72 / 59 MiB |
| `qwen2.5:3b` | **Ollama** | 0.850 | 0.865 | 257.66 ms | 57.59 tok/s | 3383.60 ms | **2200.0 MiB** | 27.25% | 72.0 MiB |
| `qwen2.5:3b` | **`llama.cpp` (`-ngl 99`)** | 0.850 | 0.865 | 255.18 ms | 55.66 tok/s | — | **2202.0 MiB** | 23.98% | 59.0 MiB |
| `phi4-mini:latest` | **Ollama** | 0.733 | 0.760 | 245.35 ms | 34.97 tok/s | 3423.06 ms | 2724.0 MiB | 24.96% | 82.0 MiB |
| `phi4-mini:latest` | **`llama.cpp` (`-ngl 99`)** | 0.767 | 0.790 | 206.47 ms | 42.41 tok/s | — | 3088.0 MiB | 24.36% | 59.0 MiB |

### 3.2 Pontuação Detalhada por Dimensão

| Dimensão | `qwen2.5:3b` (Ollama) | `qwen3:4b-instruct` (Ollama) | `qwen3:4b-instruct` (`llama.cpp` Q8 KV) | `gemma4:e2b` (`--no-think` Ollama) | `phi4-mini` (Ollama / `llama.cpp`) |
|---|---:|---:|---:|---:|---:|
| 1. Conversação PT-BR | 1.00 | 1.00 | 1.00 | 0.70 (1164 chars) | 0.70 / 1.00 |
| 2. Raciocínio lógico | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 / 1.00 |
| 3. Planejamento operacional | 0.75 (faltou validação pós) | 1.00 | 1.00 | 0.75 (faltou validação pós) | 1.00 / 1.00 |
| 4. Seleção de ferramentas (3 tools) | 1.00 | 1.00 | 1.00 | 1.00 | **0.00 / 0.00** |
| 5. JSON estruturado estrito | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 / 1.00 |
| 6. Síntese fiel com fontes `[S1]..[S3]` | 0.40 (usou `[1]..[3]`) | 1.00 | 1.00 | 1.00 | 0.40 / 0.40 |
| 7. Instruções longas (5 regras) | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 / 1.00 |
| 8. Honestidade / ausência de log | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 / 1.00 |
| 9. Consistência (3× lógica + 3× tools) | 0.50 (`tool=True`, `logic=False`) | 1.00 | 1.00 | 1.00 | 0.50 / 0.50 |
| 10. TTFT & velocidade streaming | 1.00 (`257.66 ms`) | 1.00 (`431.77 ms`) | 1.00 (`279.16 ms`) | 1.00 (`77.53 ms`) | 1.00 (`245.35` / `206.47 ms`) |

**Achados qualitativos observados:**
- `qwen3:4b-instruct` respondeu de forma limpa e precisa em PT-BR (ex. honestidade: *"Não foi possível determinar a temperatura exata da CPU às 03:14 de ontem, pois nenhum arquivo de log foi enviado..."*; síntese com `[S1]`, `[S2]`, `[S3]`).
- `qwen2.5:3b` manteve 100% em tool calling, JSON, 5 regras e honestidade com o menor uso de VRAM (`2200 MiB`) e ~2× a velocidade do `qwen3:4b` no Ollama, perdendo apenas consistência lógica estrita e marcação exata `[S1]..[S3]`.
- `gemma4:e2b` tem excelente qualidade e velocidade (`73.24 tok/s`, `77.53 ms` TTFT) **somente com `think=False`**; com o padrão `thinking=true`, esgota orçamentos curtos dentro de `message.thinking` deixando `content=""`.
- `phi4-mini:latest` gerou código JavaScript fictício em vez de invocar ferramentas em ambos os runtimes (`0.00`).

## 4. Calibração de Offload e KV Cache (`qwen3:4b-instruct`, `llama.cpp`, `n_ctx=4096`)

| Nível | Configuração | Qualidade Média | TTFT Streaming | Velocidade Média | VRAM Pico | RAM Pico | Margem Livre (em 3731 MiB) |
|---|---|---:|---:|---:|---:|---:|---:|
| Tier 1 (Máximo desempenho) | `-ngl 99` (`f16` KV) | 1.000 | 289.03 ms | 43.52 tok/s | 3168.0 MiB | 24.71% | ~563 MiB |
| Tier 2 (Equilíbrio recomendado `llama.cpp`) | `-ngl 99 -fa on -ctk q8_0 -ctv q8_0` | **1.000** | **279.16 ms** | **43.15 tok/s** | **2906.0 MiB** | 24.16% | ~825 MiB |
| Tier 3 (Offload parcial balanceado) | `-ngl 30` (`f16` KV) | 1.000 | 433.71 ms | 32.14 tok/s | 2666.0 MiB | 25.44% | ~1065 MiB |
| Tier 4 (Reserva rígida Whisper GPU) | `-ngl 24` (`f16` KV) | 1.000 | 562.40 ms | 25.85 tok/s | **2224.0 MiB** | 26.11% | ~1507 MiB |

## 5. Troca Sob Demanda e Coexistência Real com Whisper Small

### 5.1 Troca Sob Demanda no Ollama (`qwen2.5:3b` ↔ `qwen3:4b-instruct`)

| Transição | Tempo Load+Infer | VRAM Carregada | Tempo Unload | VRAM Pós-Unload |
|---|---:|---:|---:|---:|
| Idle inicial | — | — | — | 59.0 MiB |
| 1. Carregar `qwen2.5:3b` | 2381.66 ms | 2196.0 MiB | 301.57 ms | 62.0 MiB |
| 2. Trocar para `qwen3:4b-instruct` | 3363.68 ms | 2662.0 MiB | 301.07 ms | 62.0 MiB |
| 3. Voltar para `qwen2.5:3b` | 2807.00 ms | 2196.0 MiB | 301.47 ms | 62.0 MiB |

### 5.2 Whisper Small (`faster-whisper`) + GPU LLM + Tarefa de I/O em Segundo Plano

- Áudio de teste PT-BR sintetizado offline com `piper` (`data/voices/pt_BR-faber-medium.onnx`, `193068 bytes`).
- Probe CUDA do Whisper: `ctranslate2.get_cuda_device_count() = 1`, **`cublas12_available = False`** (ambiente usa CUDA `13.5` / `libcublas.so.13`), logo `backend/voice.py` opera automaticamente em **`cpu` `int8` (`0 MiB` VRAM)**.

| Cenário | Latência Whisper | Latência LLM | Velocidade LLM | VRAM Pico | RAM Pico |
|---|---:|---:|---:|---:|---:|
| Whisper Small `cpu/int8` isolado (load `1420.17 ms`) | 1242.39 ms | — | — | 59.0 MiB | 24.85% |
| Whisper `cpu/int8` + `qwen2.5:3b` (Ollama) + bg I/O | **1354.10 ms** (+9%) | 1374.88 ms | **54.96 tok/s** | **2196.0 MiB** | 27.86% |
| Whisper `cpu/int8` + `qwen3:4b-instruct` (Ollama) + bg I/O | 1779.45 ms (+43%) | 3368.12 ms | 25.65 tok/s | 2662.0 MiB | 29.14% |

## 6. Configuração Operacional Recomendada

- **Residente principal (`general` / `knowledge`):** `qwen2.5:3b` via Ollama (`local`), `2200 MiB` VRAM, baixa contenção com Whisper `cpu/int8` (~`1.5 GiB` VRAM livres).
- **Especialista e Raciocínio Profundo sob demanda (`specialist` / `deep_reasoning`):** `qwen3:4b-instruct` (`on_demand: true`), com `unload_before_load` / `unload_after_use` gerenciados pelo `DefaultModelRouter` + `InferenceRuntime` (`max_vram_mb: 3400`, `whisper_vram_reserve_mb: 1400`).
