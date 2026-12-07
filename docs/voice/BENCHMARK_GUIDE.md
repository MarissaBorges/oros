# Guia de Benchmarks do Voice Runtime (Níveis 1 e 2)

> Scripts: [benchmark_voice_models_f02.py](../../tests/benchmarks/benchmark_voice_models_f02.py) · [benchmark_voice_level2.py](../../tests/benchmarks/benchmark_voice_level2.py) · Manifesto: [corpus_manifest_v2.json](../../tests/benchmarks/corpus_manifest_v2.json)

---

## 1. Benchmark Comparativo de Modelos (F02)
Mede cada motor ASR (`base`, `small`) e voz Piper ONNX em subprocessos isolados para isolar RSS e VRAM:
```bash
HF_HUB_OFFLINE=1 .venv/bin/python tests/benchmarks/benchmark_voice_models_f02.py \
  --json-out docs/voice/benchmarks/f02_benchmark_results.json
```

## 2. Benchmark Automatizado Nível 2 (Por Idioma e Condição Acústica)
Executa `WindowedStreamingAsrEngine` sobre o corpus versionado `corpus_manifest_v2.json` (PT-BR limpo, PT-BR ruído SNR 16 dB, alternância PT-BR/EN e proxy EN):
```bash
HF_HUB_OFFLINE=1 .venv/bin/python tests/benchmarks/benchmark_voice_level2.py \
  --model small \
  --json-out docs/voice/benchmarks/level2_benchmark_results.json
```

## 3. Avaliação com Corpus Humano Autorizado (`OROS-F27`)
Quando gravações reais autorizadas do operador estiverem disponíveis fora do Git:
```bash
HF_HUB_OFFLINE=1 .venv/bin/python tests/benchmarks/benchmark_voice_level2.py \
  --human-manifest /caminho/privado/manifest.json \
  --model small \
  --json-out /tmp/level2-human.json
```
Nunca substituir ausência de gravações reais por resultados sintéticos nos relatórios de qualidade acústica.
