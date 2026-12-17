#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

# Load .env if present (DJANGO_SECRET_KEY / provider env vars).
# shellcheck disable=SC1091
[ -f "$ROOT_DIR/.env" ] && set -a && . "$ROOT_DIR/.env" && set +a

export OROS_NUM_CTX="${OROS_NUM_CTX:-4096}"
export JARVIS_NUM_CTX="${JARVIS_NUM_CTX:-$OROS_NUM_CTX}"
export OROS_OLLAMA_URL="${OROS_OLLAMA_URL:-http://127.0.0.1:11434}"
export OROS_TTS_VOICE="${OROS_TTS_VOICE:-en-AU-WilliamMultilingualNeural}"

echo "OROS Wake Daemon iniciando (escuta global contínua via PipeWire)..."
exec "$ROOT_DIR/.venv/bin/python" -m backend.wake_daemon
