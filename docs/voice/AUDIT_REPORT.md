# Relatório de Auditoria Técnica — O.R.O.S. Realtime Voice Runtime (Fase 0)

> Data: 2026-12-07 · Branch: `main` · Commit base: `b7f1dbc`  
> Referências: [VOICE_RUNTIME_ARCHITECTURE.md](VOICE_RUNTIME_ARCHITECTURE.md), [LIMITATIONS_AND_PENDENCIES.md](LIMITATIONS_AND_PENDENCIES.md) · [ADR-0003](../../.session-manager/decisions/0003-local-model-selection-and-resource-aware-routing.md) · [ADR-0004](../../.session-manager/decisions/0004-inference-concurrency-lifecycle-and-etapa2-closure.md) · [fase-2-7-validation.md](../../.session-manager/notes/fase-2-7-validation.md) · [fase-2-8-validation.md](../../.session-manager/notes/fase-2-8-validation.md) · [fase-2-9-validation.md](../../.session-manager/notes/fase-2-9-validation.md)

---

## 1. Estado Real do Projeto

- **Linha de base verificada:** branch `main` no commit `b7f1dbc` (`feat(validation): complete Etapa 2 E2E suite, metrics consolidation, decisions and session audit`).
- **Suíte offline basal:** `300 passed, 1 deselected` (`tests/test_api.py::test_vault_notes_endpoint`, deselecionada porque acessa `/home/borges/minha-mente` fora do sandbox).
- **Django check:** `backend/manage.py check` limpo (verificado em Etapa 2 e a cada fase).
- **Status das Etapas anteriores:**
  - Etapa 1 (`OROS-F11`..`OROS-F19`) e Etapa 2 (`OROS-F21`..`OROS-F26`, `OROS-F28`, `OROS-F29`) concluídas em modo local/offline.
  - `OROS-F27` permanece `blocked` exclusivamente pela ausência de gravações reais autorizadas do operador em microfone real para fechar `E2-09` (WER comparativo real) e `E2-10` (microfone e ruído natural) e a Decisão #5 (§17, provisoriamente `small` em `cpu/int8`).
  - Módulo Spector (`F00`..`F20`) implementado offline com pendências externas (`SPECTOR-VAL-01`, pareamento WhatsApp Web real, inspeção visual em navegador).
- **Alteração pré-existente no workspace:** `spector.md` (untracked) — será preservado intacto.

---

## 2. Mapa dos Componentes Atuais (Áudio, Conversa e Inferência)

| Componente | Caminho | Estado Atual | Lacuna para Tempo Real / Full Duplex |
|---|---|---|---|
| **Captura de áudio (Daemon)** | [backend/wake_daemon.py](../../backend/wake_daemon.py) | `WakeDaemon._start_recorder()` inicia `pw-record --raw --rate=16000 --channels=1 --format=s16 -` (ou `parecord`). Acumula frames de `100 ms` até detectar silêncio de `0.7 s`, **para o gravador durante `_speak()`** (`_stop_recorder()` + `sleep(0.45)` + cooldown `0.85 s`). | Modelo batch/half-duplex por turno; interrompe a captura durante o TTS; sem `turn_id`/`generation_id`; sem AEC. |
| **Captura de áudio (Web UI)** | [frontend/js/app.js](../../frontend/js/app.js) | `startListeningTurn()` grava turno completo no navegador até `SILENCE_MS = 650`, envia `POST /api/voice/transcribe`, aguarda resposta do LLM e reproduz áudio. | Fluxo sequencial turno-a-turno; sem streaming ASR incremental nem barge-in em tempo real. |
| **VAD** | [backend/speech/asr/vad/detector.py](../../backend/speech/asr/vad/detector.py) | `VoiceActivityDetector` analisa buffer WAV completo por RMS + ZCR em janelas de `20 ms` e exporta `silero_parameters()` para o `faster-whisper`. | Não opera em streaming contínuo frame a frame; não gerencia pre-roll ou pausas curtas vs fim de turno incremental. |
| **ASR / Whisper** | [backend/speech/asr/whisper/engine.py](../../backend/speech/asr/whisper/engine.py), [backend/speech/pipeline/speech_pipeline.py](../../backend/speech/pipeline/speech_pipeline.py) | `FasterWhisperEngine` + `SpeechVramCoordinator` + `SpeechPipeline` (`VAD -> Faster-Whisper -> Normalization -> ConservativePostCorrector -> ConfidenceGate`). | `transcribe_buffer(audio_bytes)` decodifica arquivo/buffer fechado; não emite eventos `partial`/`final` nem suporta cancelamento cooperativo. |
| **Fachada legada de voz** | [backend/voice.py](../../backend/voice.py) | `transcribe_audio()` delega para `SpeechPipeline`. TTS tem `synthesize_speech_detailed()` e `stream_speech_chunks()` (Edge TTS em chunked MP3 via WebSocket IPv4; **Piper local e ElevenLabs sintetizam áudio completo antes de retornar**). | Sem contrato agnóstico de TTS incremental por segmentos textuais; Piper não faz streaming por chunk de PCM; sem fila contínua de reprodução com cancelamento imediato. |
| **Conversation Runtime** | [backend/runtime/conversation/conversation_manager.py](../../backend/runtime/conversation/conversation_manager.py) | `ConversationManager` (`ConversationalRuntime`) persiste histórico, captura compromissos (`FocusGuardian`), dispara tarefas background não-bloqueantes e usa `direct_responder` síncrono. | Não consome parciais do ASR, não gerencia fim de turno incremental, não consome streaming de tokens do LLM nem cancelamento por barge-in. |
| **Providers de LLM & Router** | [backend/infrastructure/models/provider.py](../../backend/infrastructure/models/provider.py), [local_provider.py](../../backend/infrastructure/models/local_provider.py), [llama_cpp_provider.py](../../backend/infrastructure/models/llama_cpp_provider.py), [openai_provider.py](../../backend/infrastructure/models/openai_provider.py), [inference_runtime.py](../../backend/infrastructure/models/inference_runtime.py), [backend/core/model_router.py](../../backend/core/model_router.py) | `ModelProvider` tem apenas `infer()`, `generate_structured()`, `generate_with_tools()`, `health_check()`, `unload()` (`stream: False`). `ConsumptionManager` controla orçamento US$ 10/mês para `openai`. `DefaultModelRouter` faz roteamento adaptativo ciente de VRAM. | Sem `stream_infer()` nos 3 providers; `InferenceRuntime._execute` sempre adquire `InferenceManager.lease()` (inclusive quando o alvo fosse remoto); sem fallback explícito `hybrid -> local` para sessões de voz. |
| **Concorrência & Ciclo de Vida** | [backend/infrastructure/models/inference_manager.py](../../backend/infrastructure/models/inference_manager.py), [model_lifecycle.py](../../backend/infrastructure/models/model_lifecycle.py), [backend/runtime/background/resource_manager.py](../../backend/runtime/background/resource_manager.py) | `InferenceManager` serializa inferência local com prioridades (`0..2`) e reentrância por thread. `ModelLifecycle` descarrega LLM/Whisper ociosos. | Sem prioridade dedicada para voz em tempo real (`voice_asr`/`voice_llm`/`voice_tts`), sem cancelamento de espera em `lease()`, sem proteção anti-starvation. |
| **Eventos & Métricas** | [backend/core/event_bus.py](../../backend/core/event_bus.py), [backend/observability/metrics/collector.py](../../backend/observability/metrics/collector.py) | `EventBus` persistente em SQLite (quando `persistent=True`) + replay. `MetricsCollector` expõe `baseline_snapshot()` (11 chaves) e `inference_metrics_snapshot()`. | `StandardEventType` não possui eventos de voz; falta telemetria granular das 15 métricas de voz (parcial, final, TTFA, barge-in, dropped frames, queue depth, etc.). |
| **API & Interface** | [backend/views.py](../../backend/views.py), [backend/urls.py](../../backend/urls.py), [frontend/index.html](../../frontend/index.html), [frontend/js/app.js](../../frontend/js/app.js) | Rotas REST `/api/voice/*` (`status`, `config`, `warmup`, `ui-state`, `transcribe`, `speak`, `speak/stream`, `wake/*`). Câmara Neural SVG e controles de voz. | Sem endpoints/SSE para sessão de voz em tempo real, seleção de perfil Local/Híbrido, dispositivos de E/S, legenda parcial/final ou estado de barge-in. |

---

## 3. Revisão de F27 (`E2-09` e `E2-10`)

- **O que já existe e passa:**
  - `backend/speech/` modular (`VoiceActivityDetector`, `FasterWhisperEngine`, `SpeechVramCoordinator`, `SpeechVocabulary`, `ConservativePostCorrector`, `ConfidenceGate`, `SpeechPipeline`, `metrics.py`).
  - `tests/speech/test_vad_e2.py` e `tests/speech/test_whisper_pipeline_e2.py` aprovados.
  - Harness [tests/benchmarks/benchmark_whisper_f27.py](../../tests/benchmarks/benchmark_whisper_f27.py) avaliou 18 frases PT-BR sintetizadas pelo Piper (`base` WER `0.2426` → `small` WER `0.1541`; recall `14/22` → `19/22`; `0/18` correções incorretas).
- **Por que F27 continua bloqueada (honestidade):**
  - `E2-09` (ganho real de WER do `small` sobre `base` na voz real do operador) e `E2-10` (validação em microfone real com ruído ambiente natural) não foram executados com gravações reais autorizadas do operador.
  - A implementação de sessões ao vivo em tempo real **não fecha F27 automaticamente**; ela cria o modo interativo real (Nível 3) e benchmarks versionados (Nível 2) para substituir a dependência exclusiva de gravações estáticas, preservando a pendência real de corpus/microfone até execução no host com operador.

---

## 4. Inventário de Testes Dependentes de Gravações / Áudio

| Arquivo | Ocorrências | Finalidade (§4.5) | Tipo de Áudio / Fixture |
|---|---|---|---|
| [tests/speech/test_vad_e2.py](../../tests/speech/test_vad_e2.py) | 3 testes | Detecção de silêncio, ruído sintético, pausas e fala PT-BR | PCM sintético (`_silence_samples`, `_tone_samples`) + síntese Piper ao vivo (`pt_BR-cadu-medium`) |
| [tests/speech/test_whisper_pipeline_e2.py](../../tests/speech/test_whisper_pipeline_e2.py) | 6 testes | Vocabulário YAML, pós-correção sem alucinação, gate de confiança, coordenação VRAM, concorrência, modo offline, legado `voice.py` e `wake_daemon.py` | `_tone_wav()` + `_FakeWhisperModel` + `b"\x01\x02" * 16000` |
| [tests/benchmarks/benchmark_whisper_f27.py](../../tests/benchmarks/benchmark_whisper_f27.py) | Harness CLI | Precisão ASR (WER, CER, termos-chave), PT-BR, pausas, ruído SNR 16 dB, latência | 18 WAVs sintéticos Piper + suporte opcional `--manifest` de gravações reais |
| [tests/test_orchestrator_voice_coder.py](../../tests/test_orchestrator_voice_coder.py) | ~12 testes totais (~5 com voz/áudio) | `clean_for_speech`, `synthesize_speech_with_mime`, `/api/voice/*`, `WakeDaemon` echo/yield, `transcribe_audio` real com Piper->Whisper (`test_stt_spelling_dotfiles_and_model_switch`), contratos HTML/JS | Piper WAV ao vivo (`pt_BR-cadu-medium`, `pt_BR-jeff-medium`) + mocks Edge TTS |
| [tests/performance/test_concurrency_e2.py](../../tests/performance/test_concurrency_e2.py) | 1 de 3 testes (`test_e2_13`) | Concorrência LLM/Whisper (`InferenceManager`), `allow_llm_unload=True`, `ModelLifecycle` | `_tone_wav()` + `_FakeWhisperModel` |
| [tests/integration/test_etapa2_e2e_f29.py](../../tests/integration/test_etapa2_e2e_f29.py) | 1 teste E2E | Integração E2E `SpeechPipeline` + `OrosApplication` | `_tone_wav()` / `_silence_wav()` + `_ScriptedWhisperModel` |

> **Observação:** Nenhuma gravação de usuário real está versionada no repositório; os testes existentes usam ondas PCM sintéticas, mocks ou áudio gerado em memória pelo Piper local.

---

## 5. Matriz de Substituição dos Testes

| Categoria Atual | Estratégia de Migração (3 Níveis) | O que Preservar / Não Excluir |
|---|---|---|
| **Contrato ASR & Pós-correção** | **Nível 1 (CI determinístico):** testar `StreamingAsrProtocol`, `partial`/`final`/`speech_started`/`speech_ended`, `IncrementalTextMerger`, `ConfidenceGate` e `ConservativePostCorrector` com mocks e buffers determinísticos. | Manter `test_whisper_pipeline_e2.py` como regressão da fachada legada e vocabulário. |
| **VAD & Pausas / Fim de Turno** | **Nível 1 + Nível 3:** `StreamingVad` testado com frames PCM sintéticos (silêncio, ruído, pausa curta vs longa, pre-roll) + sessão interativa real no host. | Manter `test_vad_e2.py` para `VoiceActivityDetector`. |
| **Precisão WER / PT-BR / EN / Ruído** | **Nível 2 (Benchmark automatizado):** corpus versionado e identificado (`corpus_manifest_v2.json`) cobrindo PT-BR, EN, alternância e ruído controlado + harness reproduzível. | Manter `benchmark_whisper_f27.py` e `OROS-F27` aberta até gravação real autorizada. |
| **Integração ASR / TTS Local** | **Nível 1 + Nível 2:** áudio gerado em memória via Piper + streaming real no `FasterWhisperEngine` em janelas e `PiperIncrementalTtsEngine`. | Preservar `test_orchestrator_voice_coder.py`. |
| **Turnos, Streaming LLM & Fallback** | **Nível 1 (CI determinístico):** streaming simulado SSE/NDJSON, cancelamento mid-stream, bloqueio de resposta prematura em `partial`, fallback `hybrid -> local` com preservação de contexto. | — |
| **TTS Incremental & Reprodução** | **Nível 1 + Nível 3:** chunker linguístico, ordem `(generation_id, sequence)`, reprodução contínua simulada e Piper real em memória + reprodução PipeWire real no host. | — |
| **Full Duplex, Barge-in & AEC** | **Nível 1 + Nível 3 obrigatório:** simulação acústica com eco linear + fala simultânea para validar NLMS AEC e barge-in determinístico, **mais** validação obrigatória em microfone/alto-falante reais no host. | — |
| **Concorrência & Recursos Core** | **Nível 1:** testes de deadlock, priority lease com cancelamento, anti-starvation, bypass de GPU para LLM remoto e 15 métricas no `MetricsCollector`. | Manter `test_concurrency_e2.py` e `test_etapa2_e2e_f29.py`. |

---

## 6. Hardware Real, Runtimes e Modelos Instalados (Verificado em 2026-12-07)

| Item | Medição Real Observada |
|---|---|
| **GPU** | `NVIDIA GeForce GTX 1650`, `4096 MiB` totais, `3673 MiB` livres antes de carregar modelos, driver `620.73.04`, compute capability `7.5` (`sm_75`). `nvcc` não está no PATH padrão do sandbox. |
| **CPU & RAM** | `11th Gen Intel(R) Core(TM) i5-11320H @ 3.20GHz`, 8 CPUs lógicas (4 núcleos / 2 threads por núcleo), `15 GiB` RAM (`~10 GiB` disponíveis), `7.7 GiB` swap. |
| **Áudio ALSA / PipeWire** | Hardware ALSA presente: `card 0: sofhdadsp [sof-hda-dsp]` — Captura: `dev 0` (HDA Analog), `dev 6` (DMIC), `dev 7` (DMIC16kHz); Reprodução: `dev 0` (HDA Analog), `dev 3..5` (HDMI). Binários: `pw-record`, `pw-play`, `parecord`, `paplay`, `arecord`, `aplay`, `ffmpeg`. Socket PipeWire do usuário (`/run/user/1000`) não acessível dentro do sandbox (`pactl` retorna `Connection refused`). |
| **Ambiente Python (`.venv`)** | Python `3.12.11`; `faster-whisper 1.2.1`, `ctranslate2 4.9.0` (`cuda_device_count() == 1`), `onnxruntime 1.32.0` (`['AzureExecutionProvider', 'CPUExecutionProvider']`), `piper-tts 1.8.0`, `httpx 0.28.1`, `numpy 2.5.5`, `pydantic 2.14.4`, `pyyaml 6.0.3`, `pytest 9.2.0`, Django `6.1.3`. |
| **Bibliotecas CUDA/Voz ausentes** | `libcublas.so.12` ausente (logo `default_cuda_ready()` retorna `False` e Whisper usa `cpu/int8`); `torch`, `onnxruntime-gpu`, `kokoro`, `kokoro-onnx`, `sounddevice`, `pyaudio`, `webrtcvad`, `silero-vad`, `openai`, `scipy`, `soundfile` **não instalados**. |
| **Modelos ASR em cache** | `~/.cache/huggingface/hub/`: `models--Systran--faster-whisper-base` e `models--Systran--faster-whisper-small`. |
| **Modelos TTS em disco** | `data/voices/`: `pt_BR-cadu-medium.onnx`, `pt_BR-faber-medium.onnx`, `pt_BR-jeff-medium.onnx`. Nenhuma voz `en_US` instalada localmente ainda. |
| **Runtimes LLM locais** | `llama-server` compilado com CUDA `sm_75` em `~/.local/bin/llama-server`; `/usr/bin/ollama` instalado (serviço systemd/socket não acessível no sandbox; ADR-0003 já mediu `qwen2.5:3b` `2200 MiB` / `57.59 tok/s` e `qwen3:4b-instruct` `2666–2906 MiB` / `31.76–43.15 tok/s`). |

---

## 7. Modelos Candidatos e Riscos Técnicos

### Candidatos a avaliar na Fase 2
- **ASR:** `faster-whisper-base` (`cpu/int8`, já em cache), `faster-whisper-small` (`cpu/int8`, já em cache), e sondagem honesta de `Qwen3-ASR` / GPU CUDA (`libcublas.so.12`). Nota crítica: `faster-whisper` é **reconhecimento incremental por janelas** (`windowed_incremental`), não streaming nativo token-a-token.
- **TTS:** `piper-tts` (`pt_BR-cadu-medium`, `pt_BR-faber-medium`, `pt_BR-jeff-medium` em ONNX CPU) + sondagem honesta de `Kokoro` / voz `en_US` Piper.
- **LLM Local (Perfil A):** `qwen2.5:3b` (menor VRAM `~2200 MiB`, `57.59 tok/s` medidos na ADR-0003) e `qwen3:4b-instruct` (`~2666–2906 MiB`, melhor qualidade). **Orçamento conjunto em 4 GB VRAM (`3673 MiB` livres):** com `qwen2.5:3b` na GPU (`~2200 MiB`), sobram `~1473 MiB` totais — manter ASR (`cpu/int8`) e TTS Piper (`CPU ONNX`) fora da VRAM evita estouro de VRAM e contenção de CUDA no Perfil A; no Perfil B (Híbrido), a GPU fica totalmente livre para ASR se `libcublas.so.12` estiver instalada no host.

### Registro de Riscos e Incompatibilidades
1. **Isolamento do sandbox para áudio ao vivo e serviços externos:** PipeWire (`/run/user/1000`), Ollama (`127.0.0.1:11434`) e internet/OpenAI API não são acessíveis dentro do sandbox. Toda validação que dependa deles será testada com mocks/simulação no CI e registrada como pendência de validação no host.
2. **`libcublas.so.12` ausente para CTranslate2 CUDA:** Sem `nvidia-cublas-cu12` ou `libcublas.so.12`, Whisper roda em `cpu/int8` (~4–8 núcleos i5-11320H).
3. **Ausência de voz local `en_US` no Piper e pacotes `Kokoro`/`Qwen3-ASR`/`torch`:** Impede benchmark local desses motores sem instalação explícita pelo usuário; o fallback de pronúncia em inglês usando Piper PT-BR ou instalação opcional será documentado com transparência.
4. **Eco acústico sem AEC de hardware garantido:** `pw-record` + `pw-play` simultâneos sem módulo PipeWire `echo-cancel` podem captar a própria saída do alto-falante; será mitigado em software (NLMS AEC + double-talk detector + guarda textual residual) e validado no host.
5. **Desacoplamento do Core (`tests/integration/test_fnd_foundation.py`):** `backend/core/` não pode importar `sqlite3` nem `backend.infrastructure.*`. Contratos ficarão em `backend/contracts/` e `backend/speech/realtime/` com Protocols.

---

## 8. Proposta de Arquitetura Ajustada ao Código Existente

- **Configuração (`backend/config/schema.py`, `default.yaml`):** Seção `voice` em `OrosConfig` com `profile: local | hybrid`, `asr`, `tts`, `llm` (com `fallback`), `audio` (dispositivos, `frame_ms`, AEC) e `realtime` (`enabled`, `barge_in`, `continuous_capture`, `allow_silent_profile_switch: false`). Validação explícita rejeita chaves de API em texto claro (`sk-...`).
- **Contratos (`backend/contracts/voice.py`, `events.py`):** `AudioFrame`, `AsrEvent` (`speech_started`, `partial`, `final`, `speech_ended`, `recognition_error`), `TtsSegmentRequest`, `TtsAudioChunk`, `LlmStreamChunk`, `VoiceProfileStatus`, `VoiceSessionStatus`, mais `StandardEventType.VOICE_*`.
- **Runtime Modular (`backend/speech/realtime/`):**
  - `protocols.py`, `bus.py`, `profile_manager.py` (F01)
  - `capture.py` (`pw-record`/`parecord`/`arecord` + `SimulatedAudioCapture`), `streaming_vad.py`, `streaming_asr.py` (`WindowedStreamingAsrEngine` sobre `FasterWhisperEngine`) (F03)
  - `turn_manager.py` integrado a `ConversationManager` + `InferenceRuntime.stream_infer()` (F04)
  - `text_chunker.py`, `tts_engine.py` (`PiperIncrementalTtsEngine`), `playback.py` (`ContinuousAudioPlayback`), `tts_pipeline.py` (F05)
  - `aec.py` (NLMS AEC + probe PipeWire), `barge_in.py`, `session.py` (`RealtimeVoiceSession` com `turn_id` e `generation_id`) (F06)
  - `manager.py` (`VoiceRuntimeManager` ligado a `OrosApplication` em `bootstrap.py`/`lifecycle.py`) + prioridades `InferenceManager` + 15 métricas em `MetricsCollector` (F07)
  - `interactive_session.py` + `scripts/voice-interactive-test.py` (F08)
  - Rotas Django `/api/voice/realtime/*` + UI Câmara Neural (F09)
