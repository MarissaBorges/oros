# ADR-0006: Escolha de sintetizadores e vozes

- Status: accepted
- Date: 2026-12-07
- Deciders: User, Session Manager
- Related tasks: VOICE-F02

## Context
A máquina alvo dispõe de NVIDIA GTX 1650 (4096 MiB VRAM, 3673 MiB livres, `sm_75`), CPU i5-11320H (8 threads) e 15 GiB RAM. No ambiente verificado na F02, `libcublas.so.12`, `torch`, `qwen-asr`, `kokoro` e vozes Piper `en_US` não estão instalados, enquanto `faster-whisper-small`, `faster-whisper-base` e três vozes Piper ONNX PT-BR (`cadu`, `faber`, `jeff`) estão presentes e foram medidos em subprocessos isolados (`docs/voice/benchmarks/f02_benchmark_results.json`).

## Decision
1. Selecionar `pt_BR-cadu-medium` em ONNX CPU como sintetizador principal (`TTFA 105.37 ms`, `RTF 0.0415`), tendo `pt_BR-faber-medium` e `pt_BR-jeff-medium` como variantes imediatas.
2. Utilizar o reconhecedor de 244M em CPU como padrão pela exatidão em português (`WER 0.2895`) e reservar `base` (`425.95 ms` por janela de 1s) como alternativa ágil de menor demora.
3. Combinar esse conjunto de áudio em CPU com o repertório embarcado definido anteriormente (folga de `1473 MiB` na GPU) ou com processamento remoto em nuvem no arranjo conectado.

## Alternatives considered
- **Executar Whisper na GPU junto com o LLM no Perfil Local:** Rejeitado para evitar contenção e risco de estouro de VRAM nos 3673 MiB livres da GTX 1650 (além de `libcublas.so.12` estar ausente no ambiente atual).
- **Adotar `Qwen3-ASR` ou `Kokoro` imediatamente:** Descartado nesta etapa porque os pacotes e pesos não estão instalados nem medidos neste hardware; permanece documentado como candidato futuro caso provisionado.

## Consequences
- **Positive:** O Perfil Local opera com `2200 MiB` de VRAM (`1473 MiB` livres) e `~1.35 GiB` de delta de RAM para ASR+TTS, enquanto o Perfil Híbrido usa `0 MiB` de VRAM local quando conectado à API.
- **Negative:** Sem `libcublas.so.12`, as parciais do `faster-whisper-small` em CPU levam ~1.22s em janelas de 1s (acima da meta experimental de 200–500 ms, atingida apenas pelo `base` em CPU); ainda falta voz Piper nativa `en_US`.

## Evidence and references
- [docs/voice/benchmarks/f02_benchmark_results.json](../../docs/voice/benchmarks/f02_benchmark_results.json)
- [docs/voice/MODEL_BENCHMARK_F02.md](../../docs/voice/MODEL_BENCHMARK_F02.md)
- [docs/voice/MODEL_INSTALLATION_GUIDE.md](../../docs/voice/MODEL_INSTALLATION_GUIDE.md)
- [ADR-0003](0003-local-model-selection-and-resource-aware-routing.md)
