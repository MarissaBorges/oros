# Guia de Sessões Interativas com Hardware Real (Nível 3)

> CLI: [scripts/voice-interactive-test.py](../../scripts/voice-interactive-test.py) · Runner: [interactive_session.py](../../backend/speech/realtime/interactive_session.py)

---

## 1. Execução ao vivo no host (PipeWire / ALSA)
```bash
.venv/bin/python scripts/voice-interactive-test.py \
  --profile local \
  --language auto \
  --duration 30 \
  --json-out /tmp/oros-voice-live.json
```
- Exibe eventos em tempo real (`[STATE]`, `[PARTIAL]`, `[FINAL]`, `[BARGE-IN]`, `[ERROR]`).
- Processa o áudio inteiramente em memória e descarta buffers após o turno.

## 2. Persistência explícita e consentida (opcional)
Por padrão, nenhuma fala do usuário é gravada em disco (`audio_persisted: false`). Para salvar WAV apenas para diagnóstico consentido:
```bash
.venv/bin/python scripts/voice-interactive-test.py \
  --persist-audio --consent \
  --audio-out /tmp/oros-debug.wav
```
Se `--persist-audio` for passado sem `--consent`, a execução é bloqueada imediatamente.

## 3. Modo simulado para CI / ambientes sem microfone
```bash
.venv/bin/python scripts/voice-interactive-test.py --simulate --json-out /tmp/oros-sim.json
```
