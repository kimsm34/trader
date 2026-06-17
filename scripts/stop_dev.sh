#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
LOG_DIR="$ROOT_DIR/.logs"

if [[ -f "$LOG_DIR/backend.dev.pid" ]] && kill -0 "$(cat "$LOG_DIR/backend.dev.pid")" 2>/dev/null; then
  kill "$(cat "$LOG_DIR/backend.dev.pid")" || true
  rm -f "$LOG_DIR/backend.dev.pid"
fi

"$ROOT_DIR/scripts/stop_local_mysql.sh" || true

echo "Dev services stopped"
