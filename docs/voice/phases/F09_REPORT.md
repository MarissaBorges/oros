# Relatório da Fase F09 — Interface de Conversação por Voz (API, SSE e Frontend)

## Resultado
- **Concluída (API REST, SSE e controles UI implementados e testados com simulação offline; validação manual em navegador real + PipeWire físico registrada como pendência de host).**

## Inspeção
- [backend/urls.py](../../../backend/urls.py): Verificada a presença da rota catch-all `path("<path:asset>", views.frontend_asset)` na linha final — todas as 10 rotas `/api/voice/realtime/*` foram inseridas antes dela e dos endpoints legados `/api/voice/*` preservados.
- [backend/views.py](../../../backend/views.py): Reutilizado o padrão `@csrf_exempt`, `_json(request)` e `StreamingHttpResponse(..., content_type="text/event-stream")` via `get_application().voice_runtime`.
- [frontend/index.html](../../../frontend/index.html), [frontend/css/style.css](../../../frontend/css/style.css), [frontend/js/app.js](../../../frontend/js/app.js) e [tests/test_orchestrator_voice_coder.py](../../../tests/test_orchestrator_voice_coder.py): Verificados os seletores e tokens legados exigidos para compatibilidade retroativa.
- [backend/contracts/events.py](../../../backend/contracts/events.py) e [backend/contracts/voice.py](../../../backend/contracts/voice.py): Conferidos nomes exatos dos eventos (`voice.asr_partial`, `voice.asr_final`, `voice.state_changed`, `voice.profile_changed`, `voice.provider_fallback`, `voice.barge_in`, `voice.error`) e campo `direction` (`"input"`/`"output"`) de `AudioDeviceInfo`.

## Implementação
- **Arquivos alterados:**
  - [backend/urls.py](../../../backend/urls.py): Rotas `/api/voice/realtime/{status,session/start,session/pause,session/resume,session/stop,session/interrupt,profile,devices,events,frame}`.
  - [backend/views.py](../../../backend/views.py): Views Django correspondentes, incluindo streaming SSE com snapshot inicial (`voice.snapshot`), publicação contínua via `VoiceEventDispatcher` (com limpeza garantida em `finally: unsubscribe`), decodificação base64 `pcm_s16le` em `AudioFrame` e tratamento `400` para `VoiceProfileError`/entradas inválidas.
  - [frontend/index.html](../../../frontend/index.html): HUD de voz em tempo real (`#rt-voice-hud`, `#rt-voice-mic-badge`, `#rt-voice-state-pill`, `#rt-voice-profile-btn`, `#rt-voice-fallback-badge`, `#rt-voice-start-btn`, `#rt-voice-pause-btn`, `#rt-voice-interrupt-btn`, `#rt-voice-caption-bar`) e seletores em Configurações (`#voice-profile-select`, `#voice-language-select`, `#voice-input-device`, `#voice-output-device`).
  - [frontend/css/style.css](../../../frontend/css/style.css): Estilos `.rt-voice-*` para estados, indicador de microfone ativo, banner de erro/fallback e legenda parcial vs final.
  - [frontend/js/app.js](../../../frontend/js/app.js): Controlador `initRealtimeVoiceController()` conectado ao SSE `/api/voice/realtime/events` e endpoints REST sem cliques por frase.
  - [.session-manager/TASKS.md](../../../.session-manager/TASKS.md): `VOICE-F09` marcada como `completed`.
- **Arquivos criados:**
  - [tests/speech/test_voice_ui_api_f09.py](../../../tests/speech/test_voice_ui_api_f09.py)
  - [docs/voice/phases/F09_REPORT.md](F09_REPORT.md)

## Testes
- `node --check frontend/js/app.js` → exit code `0`.
- `.venv/bin/pytest -v tests/speech/test_voice_ui_api_f09.py tests/test_orchestrator_voice_coder.py` → **`26 passed in 7.32s`** (`3` novos testes F09 + `23` testes legados de voz/UI/orquestrador sem regressão).
- Regressão offline completa, `backend/manage.py check` e `session_manager.py audit` executados na sequência de encerramento da fase.

## Desempenho
- SSE `/api/voice/realtime/events` entrega `voice.snapshot` inicial e eventos incrementais via `BoundedEventQueue` sem polling e fecha assinaturas limpamente (`subscriber_count() == 0`).

## Pendências
- Interação visual direta em navegador Chromium/Firefox com servidor Django live + microfone/alto-falante PipeWire físico permanece dependente de validação no host pelo operador (testes automatizados validam endpoints HTTP, SSE, parsing de frames e presença estrutural no DOM/JS/CSS com stubs e captura/reprodução simuladas).

## Próxima fase
- Critérios da Fase F09 atendidos.
- Avançar para **Fase F10 — Validação ponta a ponta e encerramento**.
