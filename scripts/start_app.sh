#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
LOG_DIR="$ROOT_DIR/.logs"
mkdir -p "$LOG_DIR"

"$ROOT_DIR/scripts/start_local_mysql.sh"

cd "$ROOT_DIR/backend"
nohup python3 -m uvicorn app.main:app --host 127.0.0.1 --port 8000 \
  > "$LOG_DIR/backend.log" 2>&1 &
echo "$!" > "$LOG_DIR/backend.pid"

cd "$ROOT_DIR/frontend"
nohup npm run dev -- --host 127.0.0.1 \
  > "$LOG_DIR/frontend.log" 2>&1 &
echo "$!" > "$LOG_DIR/frontend.pid"

echo "Backend:  http://127.0.0.1:8000"
echo "Frontend: http://127.0.0.1:5173"
