#!/usr/bin/env bash
# Inicializa o O.R.O.S. Research Runtime: SearXNG + Redis + Qdrant.
set -euo pipefail

cd "$(dirname "$0")/.."

echo "[oros] Iniciando Research Runtime (SearXNG, Redis, Qdrant)..."

if ! command -v docker >/dev/null 2>&1; then
  echo "[ERRO] Docker não encontrado. Instale o Docker para subir o Research Runtime." >&2
  exit 1
fi

docker compose up -d

echo "[oros] Aguardando serviços ficarem prontos..."
for i in $(seq 1 30); do
  if curl -s http://127.0.0.1:8081/ >/dev/null 2>&1 && \
     curl -s http://127.0.0.1:6333/healthz >/dev/null 2>&1; then
    echo "[oros] Research Runtime pronto."
    exit 0
  fi
  sleep 2
done

echo "[AVISO] Alguns serviços podem ainda estar subindo. Verifique com 'docker compose ps'."
exit 0
