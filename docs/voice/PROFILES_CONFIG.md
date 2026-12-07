# Configuração dos Perfis Operacionais de Voz (Local vs Híbrido)

> Schema: [backend/config/schema.py](../../backend/config/schema.py) (`VoiceConfig`) · Padrões: [backend/config/defaults/default.yaml](../../backend/config/defaults/default.yaml) · Gerenciador: [backend/speech/realtime/profile_manager.py](../../backend/speech/realtime/profile_manager.py)

---

## 1. Estrutura em `default.yaml`

```yaml
voice:
  profile: local            # local | hybrid
  asr:
    provider: local
    model: auto
    language: auto          # auto | pt | en
    partial_interval_ms: 320
    window_overlap_ms: 400
    max_window_seconds: 12.0
  tts:
    provider: local
    model: auto
    voice: piper:pt_BR-cadu-medium
    rate: "+2%"
    min_chunk_chars: 28
    max_chunk_chars: 180
  llm:
    provider: local         # local | llama_cpp (Perfil A) ou api (Perfil B)
    model: auto
    fallback: local         # local | llama_cpp | none
    api_model: gpt-4o-mini
    api_key_env: OPENAI_API_KEY
    timeout_seconds: 25.0
  audio:
    input_device: default
    output_device: default
    sample_rate: 16000
    frame_ms: 20
    capture_queue_max_frames: 150
    playback_queue_max_chunks: 64
    aec_enabled: true
  realtime:
    enabled: true
    barge_in: true
    continuous_capture: true
    barge_in_min_speech_ms: 140
    end_of_turn_silence_ms: 650
    short_pause_tolerance_ms: 320
    max_turn_seconds: 20.0
    allow_silent_profile_switch: false
```

## 2. Regras de Validação e Segurança

1. **Zero segredos na configuração:** `VoiceConfig` rejeita padrões de chave (`sk-...`, `AIza...`, `Bearer ...`). `llm.api_key_env` aceita apenas o nome de variável de ambiente (`^[A-Z][A-Z0-9_]{2,63}$`).
2. **Consistência de perfil:**
   - `profile: local` exige `llm.provider` em `local` ou `llama_cpp`.
   - `profile: hybrid` exige `llm.provider: api`.
   - Em ambos os perfis, `asr.provider` e `tts.provider` são sempre `local`.
3. **Proibição de troca silenciosa:** `allow_silent_profile_switch` é fixado em `false`. Quando o perfil `hybrid` perde conectividade, chave ou orçamento (`CloudBudgetExceededError`), o `VoiceProfileManager`:
   - Se `llm.fallback != "none"`: alterna explicitamente para o perfil local, emite `voice.provider_fallback` e `voice.profile_changed`, registra log de aviso e preserva o histórico da conversa.
   - Se `llm.fallback == "none"`: falha explicitamente (`VoiceProfileError`).
4. **Sobrescrita via ambiente:** Como todo `OrosConfig`, campos podem ser ajustados via `OROS_CFG__VOICE__PROFILE=hybrid`, `OROS_CFG__VOICE__LLM__PROVIDER=api`, etc., sem versionar credenciais.
