#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

# Load .env if present (settings.py requires DJANGO_SECRET_KEY, AUD-04).
# shellcheck disable=SC1091
[ -f "$ROOT_DIR/.env" ] && set -a && . "$ROOT_DIR/.env" && set +a
: "${DJANGO_SECRET_KEY:?DJANGO_SECRET_KEY is required — define it in .env (see .env.sample)}"

export OROS_NUM_CTX="${OROS_NUM_CTX:-4096}"
export JARVIS_NUM_CTX="${JARVIS_NUM_CTX:-$OROS_NUM_CTX}"
export OROS_OLLAMA_URL="${OROS_OLLAMA_URL:-http://127.0.0.1:11434}"
export OROS_TTS_VOICE="${OROS_TTS_VOICE:-en-AU-WilliamMultilingualNeural}"
export SPECTOR_WHATSAPP_BOT_URL="${SPECTOR_WHATSAPP_BOT_URL:-http://127.0.0.1:3001}"

HOST="${OROS_HOST:-127.0.0.1}"
PORT="${OROS_PORT:-8000}"

echo "OROS iniciando em http://${HOST}:${PORT}"
echo "  - Runtime: OpenJarvis + Ollama (${OROS_OLLAMA_MODEL:-auto})"
echo "  - STT local: Faster-Whisper (${OROS_WHISPER_MODEL:-auto/small})"
echo "  - TTS neural: edge-tts (${OROS_TTS_VOICE})"

exec "$ROOT_DIR/.venv/bin/python" "$ROOT_DIR/backend/manage.py" runserver "${HOST}:${PORT}" --noreload
