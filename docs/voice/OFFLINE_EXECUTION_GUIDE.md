# Guia de Execução Offline (Perfil A — Local)

> Hardware alvo: NVIDIA GTX 1650 (4 GB VRAM, `sm_75`), CPU i5-11320H, 15 GiB RAM.

---

## 1. Pré-requisitos locais
1. Cache Whisper em `~/.cache/huggingface/hub/` (`faster-whisper-small` e/ou `faster-whisper-base`).
2. Vozes Piper ONNX em `data/voices/` (`pt_BR-cadu-medium.onnx` padrão).
3. Runtime de LLM local ativo:
   - **Ollama (`http://127.0.0.1:11434`):** com `qwen2.5:3b` (recomendado) ou `qwen3:4b-instruct`.
   - **ou `llama-server` (`http://127.0.0.1:8080`):** via `scripts/start-llama-server.sh`.

## 2. Configuração
Em `backend/config/defaults/default.yaml` (ou override via `OROS_CFG__*`):
```yaml
system:
  operation_mode: local_first
  offline_mode: strict

voice:
  profile: local
  asr:
    provider: local
    model: auto
    language: auto
  tts:
    provider: local
    voice: piper:pt_BR-cadu-medium
  llm:
    provider: local
    model: auto
```

## 3. Execução e Verificação Offline
```bash
HF_HUB_OFFLINE=1 .venv/bin/pytest -v tests/speech/test_streaming_llm_and_turns_f04.py
```
No modo estrito offline (`system.offline_mode: strict`), nenhuma chamada externa é realizada e tentativas de alternar para o perfil híbrido são explicitamente bloqueadas.
