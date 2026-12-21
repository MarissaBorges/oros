# Relatório de Substituição dos Testes Baseados em Gravação (F08 & F27)

> Referências: [AUDIT_REPORT.md](AUDIT_REPORT.md) · [VOICE_RUNTIME_ARCHITECTURE.md](VOICE_RUNTIME_ARCHITECTURE.md), [LIMITATIONS_AND_PENDENCIES.md](LIMITATIONS_AND_PENDENCIES.md) · [fase-2-7-validation.md](../../.session-manager/notes/fase-2-7-validation.md)

---

## 1. Matriz de Substituição (§12.1)

| Tipo de Teste Atual | Arquivos Legados / Etapa 2 | Substituto Implementado (3 Níveis) | Regra de Preservação |
|---|---|---|---|
| **Contrato ASR** | [test_whisper_pipeline_e2.py](../../tests/speech/test_whisper_pipeline_e2.py) | **Nível 1:** [test_voice_contracts_f01.py](../../tests/speech/test_voice_contracts_f01.py), [test_voice_ci_level1_f08.py](../../tests/speech/test_voice_ci_level1_f08.py) | `test_whisper_pipeline_e2.py` mantido para regressão do pipeline modular e fachada legada |
| **Integração ASR** | `test_whisper_pipeline_e2.py`, `test_orchestrator_voice_coder.py` | **Nível 1 + 2:** [test_streaming_asr_f03.py](../../tests/speech/test_streaming_asr_f03.py) (Piper → `WindowedStreamingAsrEngine`) | Nenhuma fixture removida |
| **WER / PT-BR / EN / Ruído** | [benchmark_whisper_f27.py](../../tests/benchmarks/benchmark_whisper_f27.py) | **Nível 2:** [corpus_manifest_v2.json](../../tests/benchmarks/corpus_manifest_v2.json) + [benchmark_voice_level2.py](../../tests/benchmarks/benchmark_voice_level2.py) | `benchmark_whisper_f27.py` preservado para fechar `OROS-F27` |
| **VAD & Fim de Fala** | [test_vad_e2.py](../../tests/speech/test_vad_e2.py) | **Nível 1 + 3:** `StreamingVad` em `test_streaming_asr_f03.py` / `test_voice_ci_level1_f08.py` + `voice-interactive-test.py` | `test_vad_e2.py` mantido intacto |
| **Latência** | Benchmarks pontuais | **Nível 2 + E2E:** `benchmark_voice_models_f02.py`, `benchmark_voice_level2.py`, `MetricsCollector.voice_metrics_snapshot()` | — |
| **Turnos & Fallback** | — | **Nível 1:** [test_streaming_llm_and_turns_f04.py](../../tests/speech/test_streaming_llm_and_turns_f04.py), `test_voice_ci_level1_f08.py` | — |
| **TTS Incremental** | `test_orchestrator_voice_coder.py` | **Nível 1 + 2:** [test_incremental_tts_f05.py](../../tests/speech/test_incremental_tts_f05.py) | Testes legados mantidos |
| **Barge-In & Full Duplex** | — | **Nível 1 + 3:** [test_full_duplex_barge_in_f06.py](../../tests/speech/test_full_duplex_barge_in_f06.py) + [voice-interactive-test.py](../../scripts/voice-interactive-test.py) | Validação obrigatória em microfone/alto-falante reais permanece pendente no host |
| **Microfone & Ruído Real** | Pendente em `OROS-F27` | **Nível 3:** [interactive_session.py](../../backend/speech/realtime/interactive_session.py) + `scripts/voice-interactive-test.py` | Somente modo `--simulate` validado dentro do sandbox |

---

## 2. Tratamento Honesto de `OROS-F27` (`E2-09` e `E2-10`)

- **Status mantido:** `OROS-F27` permanece **`blocked`** (NÃO foi marcada como concluída).
- **Motivo (§12.3):**
  - `E2-09` exige avaliação de WER com corpus humano autorizado e métricas reproduzíveis na voz do operador; o corpus sintético Piper (`corpus_manifest_v2.json` v2.0.0) não substitui fala humana real.
  - `E2-10` exige validação interativa em microfone físico real e ruído ambiente natural no host; dentro do sandbox o daemon PipeWire do usuário (`/run/user/1000`) não está acessível.
- **Substituição pronta para uso no host:** O modo interativo Nível 3 (`scripts/voice-interactive-test.py`) e o benchmark Nível 2 (`--human-manifest`) já estão implementados e verificados em modo simulado/sintético, restando apenas a execução assistida pelo operador no ambiente físico.
