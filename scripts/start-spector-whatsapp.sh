#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

export SPECTOR_WHATSAPP_HOST="${SPECTOR_WHATSAPP_HOST:-127.0.0.1}"
export SPECTOR_WHATSAPP_PORT="${SPECTOR_WHATSAPP_PORT:-3001}"
export SPECTOR_WHATSAPP_AUTH_DIR="${SPECTOR_WHATSAPP_AUTH_DIR:-$ROOT_DIR/data/spector-whatsapp-auth}"
export SPECTOR_WEBHOOK_URL="${SPECTOR_WEBHOOK_URL:-http://127.0.0.1:8000/api/spector/channels/whatsapp/webhook}"

echo "Spector WhatsApp Bridge (Baileys) iniciando em http://${SPECTOR_WHATSAPP_HOST}:${SPECTOR_WHATSAPP_PORT}"
echo "  - Auth dir: ${SPECTOR_WHATSAPP_AUTH_DIR}"

exec node "$ROOT_DIR/services/spector-whatsapp-bridge/server.mjs"
