# Etapa 2.7 — validação parcial e pendência externa (`OROS-F27`)

> Atualizado em: 2026-12-07 · Workspace: `/home/borges/dev/oros` · Branch: `main`
> Referências: [etapa_2_oros.md](../../etapa_2_oros.md) §8, [etapa-2-wbs.md](etapa-2-wbs.md), [TASKS.md](../TASKS.md)

## 1. O que já está implementado e validado offline

- `backend/speech/` implementa VAD PCM e parâmetros Silero (`asr/vad/`), Faster-Whisper com coordenação de VRAM (`asr/whisper/`), vocabulário YAML configurável e pós-correção conservadora anti-alucinação (`asr/correction/`), gate de confirmação por confiança (`pipeline/speech_pipeline.py`) e helpers de métricas (`metrics.py`: WER, CER, recall de termos-chave e taxa de correção incorreta).
- `backend/voice.py::transcribe_audio` utiliza o pipeline modular `SpeechPipeline`. A interface web solicita confirmação antes de enviar transcrições incertas; `backend/wake_daemon.py` solicita repetição sem executar comandos incertos.
- **Integração F28 confirmada (2026-12-07):** `SpeechPipeline` conectado ao `InferenceManager` (`lease("whisper")`, reentrante em `allow_llm_unload=True` sem deadlock), `ModelLifecycle.check_idle_once()` (`unload_if_idle`) e `MetricsCollector.record_whisper()`.
- **Testes automatizados pós-F28 (2026-12-07):**
  - `.venv/bin/pytest -v tests/speech/test_vad_e2.py tests/speech/test_whisper_pipeline_e2.py`: **`10 passed in 1.37s`**.
- **Benchmark sintético offline (2026-12-03):**
  - `HF_HUB_OFFLINE=1 .venv/bin/python tests/benchmarks/benchmark_whisper_f27.py --json-out /tmp/oros-f27-benchmark.json`: 18 frases PT-BR sintetizadas por Piper em 9 categorias (§8.6), `base` e `small` em `cpu/int8`:
    - WER corrigido médio: **`0.2426` (`base`) → `0.1541` (`small`)** (redução relativa de `36.5%`).
    - Recall de termos-chave: **`14/22` (`base`) → `19/22` (`small`)**.
    - Latência média por frase: **`461 ms` (`base`) → `1277 ms` (`small`)**.
    - Correções incorretas que pioraram WER: **`0/18`** em ambos.

## 2. Pendência externa aberta (Bloqueio de encerramento total)

- **Escopo pendente (`2.7.3` / `E2-09` real / `E2-10` microfone real / Decisão #5 §17):**
  - Corpus sintético Piper não substitui gravações reais da voz do operador em microfone real com ruído ambiente natural.
  - `E2-09` (ganho de WER em gravações reais do operador) e a validação de `E2-10` com microfone/ruído real permanecem **parciais** até execução controlada com áudio real autorizado.
  - A medição de RAM no benchmark sintético foi sequencial no mesmo processo (não representa pico isolado por modelo).

## 3. Runbook para fechamento pelo operador

1. Preparar um diretório privado (fora do Git) com WAVs 16 kHz mono autorizados cobrindo as 9 categorias de `etapa_2_oros.md` §8.6 e criar um manifesto JSON no formato esperado por `tests/benchmarks/benchmark_whisper_f27.py`:
   ```json
   [
     {"id": "mic_01", "category": "nomes_proprios", "audio_path": "/caminho/privado/mic_01.wav", "reference": "OROS, conecte os projetos NOMOS e SPECTOR."}
   ]
   ```
2. Executar em modo offline comparando `base`, `small` e (se desejado em CPU) `medium`:
   ```bash
   HF_HUB_OFFLINE=1 .venv/bin/python tests/benchmarks/benchmark_whisper_f27.py --manifest /caminho/privado/manifest.json --models base small --json-out /tmp/oros-f27-real.json
   ```
3. Registrar os números reais (WER, termos-chave, latência, taxa de correção incorreta e pico isolado de RSS/VRAM), calibrar `speech.confidence_min_score` se necessário e fechar definitivamente a Decisão #5 (§17) em `etapa-2-wbs.md` e `TASKS.md`.
