# Relatório da Fase F08 — Substituição dos Testes Baseados em Gravação e Tratamento de F27

## Resultado
- **Concluída** (validação em 3 níveis implementada: CI determinístico Nível 1, benchmark automatizado Nível 2 com corpus versionado e relatório real, sessão interativa Nível 3 com consentimento explícito e CLI, matriz de migração e manutenção honesta da pendência externa de `OROS-F27`).

## Inspeção
- Revisados todos os testes dependentes de gravação/áudio inventariados na F00 ([test_vad_e2.py](../../../tests/speech/test_vad_e2.py), [test_whisper_pipeline_e2.py](../../../tests/speech/test_whisper_pipeline_e2.py), [benchmark_whisper_f27.py](../../../tests/benchmarks/benchmark_whisper_f27.py), [test_orchestrator_voice_coder.py](../../../tests/test_orchestrator_voice_coder.py)).

## Implementação
- **Arquivos criados:**
  - [tests/speech/test_voice_ci_level1_f08.py](../../../tests/speech/test_voice_ci_level1_f08.py) (Nível 1)
  - [tests/benchmarks/corpus_manifest_v2.json](../../../tests/benchmarks/corpus_manifest_v2.json) + [tests/benchmarks/benchmark_voice_level2.py](../../../tests/benchmarks/benchmark_voice_level2.py) (Nível 2)
  - [docs/voice/benchmarks/level2_benchmark_results.json](../benchmarks/level2_benchmark_results.json)
  - [backend/speech/realtime/interactive_session.py](../../../backend/speech/realtime/interactive_session.py) + [scripts/voice-interactive-test.py](../../../scripts/voice-interactive-test.py) + [tests/speech/test_interactive_session_f08.py](../../../tests/speech/test_interactive_session_f08.py) (Nível 3)
  - [docs/voice/BENCHMARK_GUIDE.md](../BENCHMARK_GUIDE.md)
  - [docs/voice/INTERACTIVE_SESSION_GUIDE.md](../INTERACTIVE_SESSION_GUIDE.md)
  - [docs/voice/RECORDING_TEST_MIGRATION_REPORT.md](../RECORDING_TEST_MIGRATION_REPORT.md)
  - [docs/voice/phases/F08_REPORT.md](F08_REPORT.md)
- **Arquivos alterados:**
  - [backend/speech/realtime/__init__.py](../../../backend/speech/realtime/__init__.py)
  - [.session-manager/TASKS.md](../../../.session-manager/TASKS.md) (`VOICE-F08` concluída; `OROS-F27` preservada como `blocked`)
- **Arquivos removidos:** nenhum (testes legados de Etapa 2 preservados como cobertura determinística de regressão).

## Testes
- **Benchmark Nível 2:** `HF_HUB_OFFLINE=1 .venv/bin/python tests/benchmarks/benchmark_voice_level2.py --json-out docs/voice/benchmarks/level2_benchmark_results.json` → exit code `0`.
- **Focados F08 + regressão completa:** executados abaixo.

## Desempenho
- **Nível 2 (`faster-whisper-small`, `cpu/int8`, 5 amostras):** WER PT-BR `0.1939` (`CER 0.0667`), WER ruído 16 dB `0.4000`, latência parcial média `1381.03 ms`, latência final média `1367.0 ms`, RSS `67.44 -> 897.33 MiB`.

## Pendências
- `OROS-F27` (`E2-09` e `E2-10` em gravações humanas reais e microfone físico no host) permanece **`blocked`** até execução fora do sandbox com o operador.

## Próxima fase
- Critérios da Fase F08 atendidos.
- Avançar para **Fase F09 — Interface de conversação por voz**.
