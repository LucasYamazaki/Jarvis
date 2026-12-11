#!/usr/bin/env bash
# Compila a interface (se preciso) e inicia o Jarvis em http://127.0.0.1:8765
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
if [ ! -d "$ROOT/web/dist" ] || [ "${REBUILD:-0}" = "1" ]; then
  (cd "$ROOT/web" && npm install --no-fund --no-audit && npm run build)
fi
cd "$ROOT/core"
uv sync --quiet
exec uv run jarvis serve "$@"
