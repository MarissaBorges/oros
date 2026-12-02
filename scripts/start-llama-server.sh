#!/usr/bin/env bash
set -euo pipefail

MODEL_PATH="${LLAMA_MODEL_PATH:-}"
if [[ -z "$MODEL_PATH" ]]; then
  echo "Erro: defina LLAMA_MODEL_PATH=/caminho/para/modelo.gguf" >&2
  exit 1
fi

LLAMA_SERVER_BIN="${LLAMA_SERVER_BIN:-$HOME/.local/bin/llama-server}"
HOST="${LLAMA_HOST:-127.0.0.1}"
PORT="${LLAMA_PORT:-8080}"
CTX_SIZE="${LLAMA_CTX_SIZE:-4096}"
GPU_LAYERS="${LLAMA_GPU_LAYERS:-99}"
THREADS="${LLAMA_THREADS:-4}"
PARALLEL="${LLAMA_PARALLEL:-1}"

exec "$LLAMA_SERVER_BIN" \
  -m "$MODEL_PATH" \
  --host "$HOST" \
  --port "$PORT" \
  -c "$CTX_SIZE" \
  -ngl "$GPU_LAYERS" \
  -t "$THREADS" \
  -np "$PARALLEL" \
  --jinja
