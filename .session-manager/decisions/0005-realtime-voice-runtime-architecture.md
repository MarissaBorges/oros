# ADR-0005: Arquitetura full-duplex orientada a eventos para voz contínua

- Status: accepted
- Date: 2026-12-07
- Deciders: User, Session Manager
- Related tasks: VOICE-F01..VOICE-F10

## Context
A implementação anterior de voz (`backend/wake_daemon.py`, `backend/voice.py` e `frontend/js/app.js`) operava por turnos fechados: gravava uma frase inteira, aguardava silêncio, executava transcrição completa, esperava o LLM finalizar e só então sintetizava e reproduzia o áudio (parando o microfone durante o playback). Essa arquitetura impede conversação contínua, barge-in natural e separação limpa entre execução 100% local e híbrida com LLM remoto.

## Decision
1. Adotar protocolos independentes de captura contínua, reconhecimento incremental (`partial` vs `final`, `speech_started`, `speech_ended`), síntese por segmentos e reprodução sem bloqueio com suporte a cancelamento cooperativo.
2. Separar os dois modos de operação por configuração explícita (`local` e `hybrid`), proibindo credenciais literais e trocas implícitas, preservando o diálogo em falhas de conectividade.
3. Aplicar filas limitadas com descarte controlado e cercamento por identificador de turno e geração (`turn_id`, `generation_id`), mantendo publicações de alta taxa como efêmeras.

## Alternatives considered
- **Criar um barramento de eventos paralelo totalmente separado do `EventBus`:** Rejeitado para não duplicar infraestrutura do Core; o `VoiceEventDispatcher` reutiliza o `EventBus` para eventos persistentes e usa filas limitadas por assinatura apenas para entrega SSE não-bloqueante.
- **Implementar um segundo provider de LLM para voz:** Rejeitado para reutilizar `ModelProvider`, `InferenceRuntime`, `ConsumptionManager` e `DefaultModelRouter`.

## Consequences
- **Positive:** Desacopla lógica conversacional de Whisper/Piper/Qwen/OpenAI, evita crescimento ilimitado de filas, impede respostas atrasadas após cancelamento e torna explícito qualquer fallback de perfil.
- **Negative:** Requer que novos motores de ASR/TTS implementem os protocolos de streaming/segmentação e respeitem `VoiceCancellationToken`.

## Evidence and references
- [backend/contracts/voice.py](../../backend/contracts/voice.py)
- [backend/speech/realtime/protocols.py](../../backend/speech/realtime/protocols.py)
- [backend/speech/realtime/profile_manager.py](../../backend/speech/realtime/profile_manager.py)
- [docs/voice/CONTRACTS.md](../../docs/voice/CONTRACTS.md)
- [docs/voice/PROFILES_CONFIG.md](../../docs/voice/PROFILES_CONFIG.md)
