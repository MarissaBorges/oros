# Fase 2.1 — Compilação `llama.cpp` (CUDA `sm_75`) e Benchmark Comparativo PT-BR

- **Data:** 2026-12-02
- **Tarefa:** `OROS-F21` (Etapa 2.1)
- **Script:** [compare_runtimes_e21.py](../../tests/benchmarks/compare_runtimes_e21.py)

## 1. Ambiente, Hardware e Build Verificados

| Componente | Especificação / Medição Verificada |
|---|---|
| CPU | Intel Core i5-11320H @ 3.20GHz (4 núcleos físicos / 8 threads) |
| RAM | 15 GiB total (~11 GiB disponíveis em repouso) |
| GPU | NVIDIA GeForce GTX 1650 (Turing `sm_75`, `3731 MiB` endereçáveis / `3617 MiB` livres em repouso sob compositor Wayland; `59 MiB` usados em idle) |
| Driver / CUDA | NVIDIA `620.73.04`, CUDA Toolkit `13.5.37` (`/opt/cuda/bin/nvcc`), host GCC `16.2.1` |
| `llama.cpp` | `1.1.0-dev` (commit `18264f8`), compilado localmente em `/home/borges/.local/src/llama.cpp` com `-DGGML_CUDA=ON -DCMAKE_CUDA_ARCHITECTURES=75 -DCMAKE_BUILD_TYPE=Release`, binários em `/home/borges/.local/bin/{llama-server,llama-cli}` |
| Ollama | `/usr/bin/ollama` (API local `http://127.0.0.1:11434`) |

## 2. Parâmetros e Blobs Idênticos Testados

Ambos os runtimes executaram exatamente os mesmos blobs GGUF (`Q4_K_M`) com `num_ctx=4096`, `temperature=0.0`, `max_tokens=128` e `threads=4` em 6 casos operacionais PT-BR (`ptbr_conversa`, `ptbr_instrucao`, `ptbr_decomposicao`, `ptbr_estruturado`, `ptbr_tool_calling`, `ptbr_contexto`):

- **`qwen2.5:3b` (`Q4_K_M`, 3.1B, 1.8 GiB / 1.93 GB):** `/home/ollama-models/blobs/sha256-5ee4f07cdb9beadbbb293e85803c569b01bd37ed059d2715faa7bb405f31caa6`
- **`qwen3:4b-instruct` (`Q4_K_M`, 4.0B, 2.4 GiB):** `/home/ollama-models/blobs/sha256-85e4a5b7b8ef0e48af0e8658f5aaab9c2324c76c1641493f4d1e25fce54b18b9`

## 3. Resultados Comparativos (Ollama vs `llama.cpp`)

| Modelo | Runtime / Config | Casos | Latência Média | P95 / Máx | Velocidade Média | Startup / Load | VRAM Pico | RAM Pico | Pós-Unload / Stop |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `qwen2.5:3b` | **Ollama** | 6/6 | 955.66 ms | 1222.04 / 2423.14 ms | 64.47 tok/s | 2371.88 ms (cold+probe) | 2198.0 MiB | 28.60% | 82.0 MiB (`unload=True`) |
| `qwen2.5:3b` | **`llama.cpp`** (`-ngl 99`) | 6/6 | 991.88 ms | 1376.41 / 2435.07 ms | 57.30 tok/s | 1284 ms server + 278.93 ms probe | 2198.0 MiB | 28.31% | 59.0 MiB (stop server) |
| `qwen3:4b-instruct` | **Ollama** | 6/6 | 1510.03 ms | 2178.77 / 2919.00 ms | 35.93 tok/s | 2989.87 ms (cold+probe) | 2662.0 MiB | 29.79% | 114.0 MiB (`unload=True`) |
| `qwen3:4b-instruct` | **`llama.cpp`** (`-ngl 99`) | 6/6 | 1132.99 ms | 1788.49 / 2087.65 ms | **44.73 tok/s** | 1538 ms server + 199.87 ms probe | **3164.0 MiB** | 29.07% | 59.0 MiB (stop server) |
| `qwen3:4b-instruct` | **`llama.cpp`** (`-ngl 24`) | 6/6 | 1801.95 ms | 2661.60 / 3540.92 ms | 26.03 tok/s | 1289 ms server + 301.29 ms probe | **2220.0 MiB** | 30.11% | 59.0 MiB (stop server) |

> Nota sobre P95: em uma amostra de 6 casos ordenados, o índice `int(0.95 * 5) = 4` corresponde ao 5º maior valor; por isso a tabela informa tanto o P95 reportado pelo script quanto o máximo observado.

## 4. Decomposição Real de VRAM (Pesos + KV Cache + Compute, `n_ctx=4096`)

Medições obtidas via `llama-cli --verbose`:

| Configuração | Camadas GPU | Pesos (`CUDA0`) | KV Cache GPU | KV Cache CPU | Compute (`CUDA0`) | Pico `nvidia-smi` | Margem Livre Aprox. (em 3731 MiB) |
|---|---:|---:|---:|---:|---:|---:|---:|
| `qwen2.5:3b` (`-ngl 99`) | 37/37 | 1834.83 MiB | 144.00 MiB | 0.00 MiB | 84.51 MiB | 2198 MiB | ~1533 MiB |
| `qwen3:4b-instruct` (`-ngl 99`) | 37/37 | 2375.91 MiB | **576.00 MiB** | 0.00 MiB | 81.01 MiB | **3164 MiB** | **~567 MiB** (apertado) |
| `qwen3:4b-instruct` (`-ngl 24`) | 24/37 | 1630.57 MiB | 368.00 MiB | 208.00 MiB | 90.36 MiB | **2220 MiB** | **~1511 MiB** |

## 5. Achados de Engenharia para `OROS-F22` e `OROS-F27`/`OROS-F28`

1. **A arquitetura real de 4 GB na GTX 1650 sob compositor gráfico expõe ~3617 MiB livres em repouso** (`3731 MiB` reportados pelo runtime CUDA), não 4096 MiB livres.
2. **O impacto do KV cache é decisivo em 4 GB:** com `n_ctx=4096`, `qwen3:4b-instruct` consome `576 MiB` apenas de KV cache (4× os `144 MiB` de `qwen2.5:3b`). Com offload total (`-ngl 99`), `llama.cpp` atingiu `44.73 tok/s` (+24,5% sobre os `35.93 tok/s` do Ollama), mas consumiu `3164 MiB` (emissão de aviso `common_fit_params` ao forçar `-ngl 99`), deixando apenas ~567 MiB livres — insuficiente para coexistir com Whisper na GPU.
3. **Offload parcial controlado funciona com margem segura:** em `-ngl 24`, `qwen3:4b-instruct` caiu para `2220 MiB` (~1.5 GiB livres), mantendo 6/6 em tool calling e saída estruturada a `26.03 tok/s`.
4. **Paridade de contratos:** ambos `LocalModelProvider` (Ollama) e `LlamaCppModelProvider` (`llama-server --jinja`) entregaram 6/6 em saída estruturada JSON e `tool_calls` tipados em PT-BR sem alterar o Core.
