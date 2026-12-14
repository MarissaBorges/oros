#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
exec .venv/bin/python -c 'from backend.remote_access import remote_token; print(remote_token())'
