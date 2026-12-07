# Guia de Diagnóstico de Áudio (PipeWire, ALSA, AEC e Barge-In)

> Hardware validado: `sof-hda-dsp` (DMIC/HDA Analog) + `pw-record` / `pw-play` / `arecord` / `aplay`.

---

## 1. Verificando dispositivos no host
```bash
pactl info
pactl list short sources
pactl list short sinks
arecord -l && aplay -l
```
Ou via endpoint HTTP do O.R.O.S.: `GET /api/voice/realtime/devices`.

## 2. Cancelamento de Eco (AEC)
1. O runtime verifica `pactl list short modules` por `module-echo-cancel` (`pipewire_aec`).
2. Quando nenhum módulo de AEC do sistema operacional está carregado, o O.R.O.S. ativa automaticamente:
   - `SoftwareEchoCanceller` (filtro adaptativo NLMS + filtro passa-alta + detecção de double-talk usando o anel de referência de reprodução).
   - `ResidualTextEchoGuard` (bloqueia autotranscrição residual da última fala do assistente).

## 3. Limitações conhecidas de hardware e ambiente
- **Sandbox / sessões sem PipeWire ativo:** `pactl` retorna `Connection refused` quando `/run/user/$UID/pulse` não está montado; nesses casos, os testes de sessão ao vivo devem usar `--simulate` ou rodar diretamente na sessão de usuário do host.
- **Dispositivos HDMI / Bluetooth:** Alto-falantes com latência variável ou ganho elevado podem reduzir a eficácia do NLMS puro em software; recomenda-se fone de ouvido ou ativação do módulo `module-echo-cancel` no PipeWire do usuário quando houver eco acústico intenso.
- **Perda de frames (`dropped_capture_frames`):** Se aumentar rapidamente em `GET /api/voice/realtime/status`, reduza carga de CPU ou aumente `voice.audio.capture_queue_max_frames`.
