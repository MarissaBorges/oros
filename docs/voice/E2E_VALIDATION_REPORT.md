# Relatório de Validação Ponta a Ponta — O.R.O.S. Voice Runtime (Fase F10)

**Data:** 2026-12-07  
**Ambiente:** Linux (`x86_64`, Python `3.12.11`), execução 100% offline dentro do sandbox (`HF_HUB_OFFLINE=1`).  
**Suíte executada:** [tests/integration/test_voice_e2e_f10.py](../../tests/integration/test_voice_e2e_f10.py)  
**Artefato de medições brutas:** [f10_e2e_results.json](benchmarks/f10_e2e_results.json)

---

## 1. Matriz de Honestidade (O que foi validado vs. o que depende de host externo)

| Dimensão | Mecanismo usado na suíte F10 | Status |
|---|---|---|
| Captura / Reprodução contínua | `SimulatedAudioCapture` + `SimulatedAudioPlayback` + fila limitada | Validado em memória (`0` frames descartados; `capture_ms` méd. `0.302 ms`) |
| Captura / Reprodução física PipeWire | `pw-record` / `pw-play` em hardware real do operador | Pendente de validação manual no host ([LIMITATIONS_AND_PENDENCIES.md](LIMITATIONS_AND_PENDENCIES.md)) |
| Streaming VAD & Tolerância a pausa | `StreamingVad` real (`short_pause_tolerance_ms`, `end_of_turn_silence_ms`) | Validado (`vad_ms` méd. `0.031 ms`, pausa intra-frase preservada) |
| ASR Incremental Real | `WindowedStreamingAsrEngine` + `FasterWhisperEngine` (`small`, `cpu/int8`) | Validado com áudio PT-BR Piper limpo e ruidoso (`16 dB SNR`) |
| ASR com voz humana real (`OROS-F27`) | Gravações reais do operador (`E2-09`/`E2-10`) | Pendente (`blocked` aguardando corpus autorizado) |
| TTS Incremental Real | `PiperIncrementalTtsEngine` (`pt_BR-cadu-medium`, ONNX) + `IncrementalTextChunker` | Validado (`tts_segment_ms` méd. `157.458 ms`; overlap antes do fim do LLM confirmado) |
| LLM Local / Remoto SSE | Stub instrumentado offline (`LocalModelProvider` NDJSON / `OpenAIModelProvider` SSE via `httpx.MockTransport`) | Validado (streaming, cancelamento, 3 triggers de fallback explícito, 0 lease GPU no modo remoto) |
| LLM Live (Ollama CUDA / OpenAI API) | Serviços externos com rede e credenciais reais | Pendente no host fora do sandbox |
| Cancelamento de eco & Barge-in | `SoftwareEchoCanceller` (NLMS) + `ResidualTextEchoGuard` + `BargeInController` | Validado sinteticamente (`double-talk`, supressão residual e fence por `generation_id`) |

---

## 2. Cenário A — Perfil Local (Offline, ASR + TTS reais)

- **Resultado:** `PASS` ([test_e2e_scenario_a_local_offline_real_asr_tts_barge_in_and_stability](../../tests/integration/test_voice_e2e_f10.py))
- **Configuração:** `VoiceProfile.LOCAL`, `FasterWhisperEngine` (`small`, `cpu/int8`), `PiperIncrementalTtsEngine` (`piper:pt_BR-cadu-medium`), LLM local simulado em streaming (`chunk_delay_s=0.32` no turno de overlap).
- **Verificações comprovadas:**
  1. Emissão de eventos `VOICE_ASR_PARTIAL` e `VOICE_ASR_FINAL` reais durante fala contínua sintetizada em PT-BR.
  2. Sobreposição LLM → TTS confirmada: o primeiro chunk de áudio reproduzido chegou ao `SimulatedAudioPlayback` antes do término da geração do LLM (`first_tts_play_ts[0] <= llm_done_timestamps[0]`).
  3. **Barge-in** disparado durante estado `SPEAKING` no Turno 2 (`barge_in_count: 1`, `playback.flushed_count >= 1`, `cancellations: 1`), incrementando `generation_id`, impedindo vazamento de chunks antigos e recuperando para `LISTENING` no Turno 3 (`"Pare agora."` decodificado pelo Whisper real como `"Pai agora."`).
  4. **Estabilidade prolongada (15 turnos):** `15` turnos executados continuamente com `queue_depths` em `{"capture": 0, "tts_segments": 0}` ao final, `dropped_frames: 0` e zero deadlocks.

---

## 3. Cenário B — Perfil Híbrido (LLM API SSE simulada + Fallback explícito)

- **Resultado:** `PASS` ([test_e2e_scenario_b_hybrid_streaming_barge_in_fallbacks_and_stability](../../tests/integration/test_voice_e2e_f10.py))
- **Verificações comprovadas:**
  1. Streaming remoto OpenAI Responses API (`response.output_text.delta` / `response.completed` via `httpx.MockTransport`) executado sem adquirir lease da GPU local (`InferenceManager.status()["busy"] == False`).
  2. Cancelamento mid-stream por `VoiceCancellationToken` aborta imediatamente o stream remoto sem emitir chunks órfãos.
  3. **Três gatilhos de fallback não silencioso validados** (todos emitindo `VOICE_PROVIDER_FALLBACK` + `VOICE_PROFILE_CHANGED`, alternando para `VoiceProfile.LOCAL` e preservando o histórico anterior em SQLite):
     - Erro de rede (`httpx.ConnectError`),
     - Timeout remoto (`httpx.ReadTimeout`),
     - Limite de orçamento (`CloudBudgetExceededError`).
  4. **Estabilidade prolongada (15 turnos):** `15` turnos contínuos executados com sucesso em modo Híbrido simulado sem vazamento de fila.

---

## 4. Matriz de Cenários de Experiência (§14)

Executados em [test_e2e_experience_scenarios_s14_and_metrics_export](../../tests/integration/test_voice_e2e_f10.py):

| Cenário §14 | Critério verificado | Resultado |
|---|---|---|
| Fala curta | Detecção VAD + transcrição final + resposta completa | `PASS` |
| Fala longa e autocorreção | Janela deslizante mantém turno contínuo e confirma enunciado final | `PASS` |
| Pausa curta no meio da frase | Silêncio de `160 ms` (< `end_of_turn_silence_ms=320 ms`) mantém o mesmo `turn_id` aberto até continuação | `PASS` |
| Continuidade entre turnos | Histórico do turno anterior preservado no prompt do turno encadeado em SQLite | `PASS` |
| Alternância PT-BR / EN | Detecção de idioma atualizada para `"en"` no turno em inglês | `PASS` |
| Barge-in durante fala do assistente | Interrupção em estado `SPEAKING` e retomada limpa do turno seguinte | `PASS` |
| Fala com ruído (`16 dB SNR`) | `FasterWhisperEngine` (`small`) transcreveu áudio ruidoso como `"Verificar status do sistema local"` | `PASS` |
| Fala simultânea (double-talk AEC + eco) | `SoftwareEchoCanceller` NLMS preservou fala próxima (`double_talk=True`, `is_echo_cleaned=True`) e `ResidualTextEchoGuard` bloqueou eco residual | `PASS` |

---

## 5. Latências Medidas por Estágio (Dados Observados de `f10_e2e_results.json`)

| Métrica | Execução | Amostras | Média (ms) | Mediana (ms) | p95 (ms) | Máx (ms) | Observação |
|---|---|---|---|---|---|---|---|
| `capture_ms` | Cenário A | 766 | 0.302 | 0.003 | 0.008 | 41.622 | Captura simulada em memória |
| `vad_ms` | Cenário A | 681 | 0.031 | 0.026 | 0.050 | 0.280 | `StreamingVad` real |
| `asr_partial_ms` | Cenário A | 13 | 1054.846 | 1054.000 | 1157.000 | 1157.000 | `faster-whisper-small` CPU int8 |
| `asr_final_ms` | Cenário A | 3 | 1180.333 | 1172.000 | 1263.000 | 1263.000 | `faster-whisper-small` CPU int8 |
| `asr_partial_ms` | §14 Ruído 16 dB | 5 | 1039.800 | 1050.000 | 1069.000 | 1069.000 | `faster-whisper-small` CPU int8 |
| `asr_final_ms` | §14 Ruído 16 dB | 1 | 1236.000 | 1236.000 | 1236.000 | 1236.000 | `faster-whisper-small` CPU int8 |
| `llm_ttft_ms` | Cenário A | 18 | 0.001 | 0.001 | 0.002 | 0.002 | Stub LLM in-memory |
| `tts_first_audio_ms` | Cenário A | 17 | 13.164 | 0.313 | 116.994 | 116.994 | Piper ONNX pré-aquecido + fila TTS |
| `tts_segment_ms` | Cenário A | 4 | 157.458 | 158.385 | 210.920 | 210.920 | Piper `pt_BR-cadu-medium` ONNX real |
| `barge_in_ms` | Cenário A | 1 | 0.093 | 0.093 | 0.093 | 0.093 | Cancelamento + flush síncrono |

**Comando exato de execução:**

```bash
OROS_WRITE_F10_REPORT=1 HF_HUB_OFFLINE=1 .venv/bin/pytest -v -s tests/integration/test_voice_e2e_f10.py
# Resultado observado: 3 passed in 37.80s
```
