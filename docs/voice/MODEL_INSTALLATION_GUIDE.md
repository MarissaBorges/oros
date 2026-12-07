# Guia de Instalação e Provisionamento de Modelos (ASR, TTS, LLM)

> Projeto: O.R.O.S. Realtime Voice Runtime · Hardware alvo: GPU NVIDIA GTX 1650 (4 GB VRAM, `sm_75`) + CPU i5-11320H + 15 GiB RAM

---

## 1. Modelos já provisionados localmente

### ASR (`faster-whisper` / CTranslate2)
Armazenados no cache local do HuggingFace (`~/.cache/huggingface/hub/`):
- `Systran/faster-whisper-base` (recomendado como alternativa rápida em CPU)
- `Systran/faster-whisper-small` (padrão recomendado para PT-BR + EN)

### TTS (`piper-tts` / ONNX CPU)
Armazenados em `data/voices/`:
- `pt_BR-cadu-medium.onnx` (+ `.onnx.json`) — voz padrão PT-BR
- `pt_BR-faber-medium.onnx` (+ `.onnx.json`)
- `pt_BR-jeff-medium.onnx` (+ `.onnx.json`)

### LLM Local (Ollama / `llama.cpp`)
- `qwen2.5:3b` (Ollama local) — padrão residente para Perfil A (Local) com folga de VRAM
- `qwen3:4b-instruct` (Ollama / GGUF para `llama-server` compilado em `~/.local/bin/llama-server` com CUDA `sm_75`)

---

## 2. Como adicionar modelos opcionais (quando conectado)

### A. Voz Piper em Inglês (`en_US`)
Atualmente não há modelo `en_US` em `data/voices/`. Para instalar uma voz inglesa nativa do Piper:
```bash
.venv/bin/python -m piper.download_voices --data-dir data/voices en_US-lessac-medium
```
Após o download, os arquivos `en_US-lessac-medium.onnx` e `.onnx.json` ficarão disponíveis automaticamente no seletor de vozes e no roteamento por idioma.

### B. Aceleração CUDA para `faster-whisper` (opcional no Perfil Híbrido)
No Perfil B (Híbrido), o LLM remoto não usa a GPU local. Para habilitar `faster-whisper` em `cuda` (`int8_float16`), é necessário prover `libcublas.so.12` e `libcudnn.so.9` no ambiente:
```bash
uv pip install nvidia-cublas-cu12 nvidia-cudnn-cu12
```
Sem essas bibliotecas, o `SpeechVramCoordinator` faz fallback automático e seguro para `cpu/int8`.

### C. Candidatos alternativos não instalados (`Kokoro` / `Qwen3-ASR`)
- **Kokoro ONNX:** pode ser avaliado futuramente instalando `kokoro-onnx` e baixando os pesos `kokoro-v1.0.onnx` + `voices-v1.0.bin`.
- **Qwen3-ASR:** requer `torch` com CUDA compatível com `sm_75` e pacote `qwen-asr`; antes de adotar em produção, validar o consumo conjunto em 4 GB VRAM para não competir com o LLM local.

---

## 3. Verificação de integridade offline
```bash
HF_HUB_OFFLINE=1 .venv/bin/python tests/benchmarks/benchmark_voice_models_f02.py
```
