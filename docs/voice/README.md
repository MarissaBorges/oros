# Documentação Técnica — O.R.O.S. Realtime Voice Runtime

Índice consolidado da arquitetura, decisões técnicas, contratos, guias operacionais, benchmarks e relatórios de fases (`F00`–`F10`) do Voice Runtime contínuo do O.R.O.S.

---

## 1. Documentos Obrigatórios (§15)

| # | Documento obrigatório | Arquivo | Escopo principal |
|---|---|---|---|
| 1 | ADR de arquitetura de voz | [0005-realtime-voice-runtime-architecture.md](../../.session-manager/decisions/0005-realtime-voice-runtime-architecture.md) · [AUDIT_REPORT.md](AUDIT_REPORT.md) | Decisão arquitetural full duplex, diagnóstico F00 e matriz de migração |
| 2 | ADR de escolha dos modelos | [0006-voice-model-selection-profiles.md](../../.session-manager/decisions/0006-voice-model-selection-profiles.md) · [MODEL_BENCHMARK_F02.md](MODEL_BENCHMARK_F02.md) | Seleção de modelos nos perfis Local (`4 GB sm_75`) e Híbrido com medições reais |
| 3 | Contratos de ASR e TTS | [CONTRACTS.md](CONTRACTS.md) | Contratos Pydantic v2, protocolos, tokens de cancelamento e filas limitadas |
| 4 | Arquitetura do Voice Runtime | [VOICE_RUNTIME_ARCHITECTURE.md](VOICE_RUNTIME_ARCHITECTURE.md) | Pipeline captura → AEC → VAD → ASR → TurnManager → LLM → TTS → playback e barge-in |
| 5 | Guia de configuração dos dois perfis | [PROFILES_CONFIG.md](PROFILES_CONFIG.md) | Schema `voice` no YAML, seleção `local`/`hybrid`, credenciais e fallback explícito |
| 6 | Guia de instalação e preparação de modelos | [MODEL_INSTALLATION_GUIDE.md](MODEL_INSTALLATION_GUIDE.md) | Faster-Whisper, Piper ONNX, modelos opcionais (`en_US`, `Kokoro`, CUDA 12) e `HF_HUB_OFFLINE` |
| 7 | Guia de execução 100% offline (Perfil Local) | [OFFLINE_EXECUTION_GUIDE.md](OFFLINE_EXECUTION_GUIDE.md) | Operação sem internet com Ollama / `llama.cpp`, Whisper e Piper |
| 8 | Guia de configuração da API (Perfil Híbrido) | [API_CONFIGURATION_GUIDE.md](API_CONFIGURATION_GUIDE.md) | `OPENAI_API_KEY`, variáveis de ambiente, limites de custo e fallback local |
| 9 | Guia de diagnóstico de áudio e microfone | [AUDIO_DIAGNOSTICS_GUIDE.md](AUDIO_DIAGNOSTICS_GUIDE.md) | PipeWire/ALSA, dispositivos, detecção de AEC, overrun/underrun e métricas |
| 10 | Guia de execução dos benchmarks | [BENCHMARK_GUIDE.md](BENCHMARK_GUIDE.md) | Nível 1 CI, Nível 2 corpus v2 (`WER`/`CER`/latência/memória) e interpretação |
| 11 | Guia de sessões de teste interativas | [INTERACTIVE_SESSION_GUIDE.md](INTERACTIVE_SESSION_GUIDE.md) | CLI interativa em tempo real (`scripts/voice-interactive-test.py`) e consentimento de hardware |
| 12 | Relatório de substituição dos testes de gravação | [RECORDING_TEST_MIGRATION_REPORT.md](RECORDING_TEST_MIGRATION_REPORT.md) | Matriz de substituição de testes legados e preservação honesta de `OROS-F27` |
| 13 | Relatório de validação ponta a ponta | [E2E_VALIDATION_REPORT.md](E2E_VALIDATION_REPORT.md) | Cenário A (Local), Cenário B (Híbrido), matriz §14 e latências por estágio |
| 14 | Registro de limitações e pendências | [LIMITATIONS_AND_PENDENCIES.md](LIMITATIONS_AND_PENDENCIES.md) | `OROS-F27` (`E2-09`/`E2-10` real), hardware PipeWire live, `libcublas.so.12`, modelos opcionais |

---

## 2. Relatórios Individuais de Fase (`F00`–`F10`)

- [F00_REPORT.md](phases/F00_REPORT.md) — Auditoria técnica e planejamento da migração
- [F01_REPORT.md](phases/F01_REPORT.md) — Contratos, perfis e primitivas de eventos
- [F02_REPORT.md](phases/F02_REPORT.md) — Benchmark real em hardware e escolha de modelos
- [F03_REPORT.md](phases/F03_REPORT.md) — Streaming ASR, VAD contínua e captura
- [F04_REPORT.md](phases/F04_REPORT.md) — Streaming LLM, turnos e fallback Híbrido → Local
- [F05_REPORT.md](phases/F05_REPORT.md) — Chunking incremental, TTS Piper e reprodução contínua
- [F06_REPORT.md](phases/F06_REPORT.md) — Sessão Full Duplex, AEC NLMS e Barge-in
- [F07_REPORT.md](phases/F07_REPORT.md) — Prioridades no `InferenceManager`, 15 métricas e ciclo de vida
- [F08_REPORT.md](phases/F08_REPORT.md) — Suíte em 3 níveis, modo interativo e migração de F27
- [F09_REPORT.md](phases/F09_REPORT.md) — Endpoints `/api/voice/realtime/*`, SSE e UI em tempo real
- [F10_REPORT.md](phases/F10_REPORT.md) — Validação ponta a ponta, documentação final e encerramento

---

## 3. Benchmarks e Artefatos JSON Observados

- [f02_benchmark_results.json](benchmarks/f02_benchmark_results.json) — Benchmark isolado F02 (`faster-whisper` `base`/`small` + Piper PT-BR)
- [level2_benchmark_results.json](benchmarks/level2_benchmark_results.json) — Benchmark Nível 2 F08 (`WER`/`CER` limpo, misto e ruído 16 dB)
- [f10_e2e_results.json](benchmarks/f10_e2e_results.json) — Resultados E2E F10 (Cenário A, Cenário B, §14 e métricas por estágio)
