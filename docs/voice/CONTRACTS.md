# Contratos de Voz em Tempo Real (ASR, TTS, Captura, Eventos)

> Módulo: [backend/contracts/voice.py](../../backend/contracts/voice.py), [backend/contracts/events.py](../../backend/contracts/events.py), [backend/speech/realtime/protocols.py](../../backend/speech/realtime/protocols.py)

---

## 1. Contrato de ASR (`StreamingAsrProtocol` & `AsrEvent`)

Todo motor de reconhecimento de fala implementa `StreamingAsrProtocol`:
- `capabilities() -> VoiceProviderCapabilities` (informa `StreamingMode`: `native_streaming`, `windowed_incremental` ou `batch_only`).
- `start_turn(session_id, turn_id, language="auto", cancel_token=None)`
- `push_frame(frame: AudioFrame) -> list[AsrEvent]`
- `end_turn(reason="speech_ended") -> list[AsrEvent]`
- `cancel(reason="cancelled") -> None`
- `unload() -> bool`

### Eventos de transcrição (`AsrEventType`)
| Evento | `is_final` | Significado |
|---|---|---|
| `speech_started` | `false` | Início de fala detectado pelo VAD/ASR |
| `partial` | `false` | Hipótese provisória incremental (pode ser corrigida; **não** deve disparar resposta prematura do LLM) |
| `final` | `true` | Transcrição consolidada após pós-correção e gate de confiança |
| `speech_ended` | `true/false` | Encerramento do segmento de fala |
| `recognition_error` | `false` | Falha isolada de reconhecimento com campo `error` |

Cada `AsrEvent` carrega `turn_id`, `language`, `language_probability`, `confidence`, `requires_confirmation`, `segments: list[AsrSegment]` e `latency_ms`.

---

## 2. Contrato de TTS (`IncrementalTtsProtocol` & `TtsSegmentRequest` / `TtsAudioChunk`)

Todo motor de síntese incremental implementa `IncrementalTtsProtocol`:
- `capabilities() -> VoiceProviderCapabilities`
- `synthesize_segment(request: TtsSegmentRequest, cancel_token=None) -> Iterator[TtsAudioChunk]`
- `unload() -> bool`

Não exige a resposta completa do LLM: recebe segmentos incrementais identificados por `(turn_id, generation_id, sequence)` e produz chunks PCM (`TtsAudioChunk`) com `chunk_index`, `sample_rate`, `duration_ms` e `synthesis_ms`, verificando `VoiceCancellationToken` entre chunks.

---

## 3. Contratos de Captura e Reprodução (`AudioCaptureProtocol` & `AudioPlaybackProtocol`)

- **`AudioCaptureProtocol`**: `start(device_id=None)`, `stop()`, `read_frame(timeout=0.1) -> AudioFrame | None`, `list_devices()`, `is_running`, `dropped_frames`. Nunca bloqueia a thread principal e permanece ativa durante a reprodução.
- **`AudioPlaybackProtocol`**: `start(device_id=None, sample_rate=22050)`, `stop()`, `enqueue_chunk(chunk: TtsAudioChunk) -> bool`, `cancel_and_flush(new_generation_id: int) -> int`, `get_reference_frame(num_samples, sample_rate=16000) -> bytes`, `list_devices()`, `is_playing`.

---

## 4. Eventos, Filas Limitadas e Cancelamento

- **`VoiceCancellationToken`:** Token thread-safe e hierárquico (`child()`) associado a `(turn_id, generation_id)`. Suporta callbacks imediatos e propagação em cascata no barge-in.
- **`BoundedEventQueue`:** Fila com tamanho máximo obrigatório e `QueueDropPolicy` (`drop_oldest`, `drop_newest`, `block_timeout`), registrando `dropped`, `enqueued` e `high_watermark`.
- **`VoiceEventDispatcher`:** Publica no `EventBus` do Core:
  - **Persistentes (`persistent=True`):** `voice.session_started`, `voice.session_stopped`, `voice.state_changed`, `voice.profile_changed`, `voice.provider_fallback`, `voice.speech_started`, `voice.speech_ended`, `voice.asr_final`, `voice.barge_in`, `voice.error`.
  - **Efêmeros (`persistent=False`):** `voice.asr_partial`, `voice.llm_chunk`, `voice.tts_chunk` (evita explosão de escrita no SQLite mantendo entrega SSE em tempo real).
