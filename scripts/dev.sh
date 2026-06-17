#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
MYSQL_HOME="$ROOT_DIR/.mysql/runtime/mysql-8.4.10-macos15-arm64"
LOG_DIR="$ROOT_DIR/.logs"
mkdir -p "$LOG_DIR"

if [[ ! -x "$MYSQL_HOME/bin/mysqld" ]]; then
  echo "MySQL runtime missing. Expected: $MYSQL_HOME" >&2
  exit 1
fi

"$ROOT_DIR/scripts/start_local_mysql.sh"

cleanup() {
  if [[ -n "${BACKEND_PID:-}" ]] && kill -0 "$BACKEND_PID" 2>/dev/null; then
    kill "$BACKEND_PID" 2>/dev/null || true
  fi
}
trap cleanup EXIT INT TERM

cd "$ROOT_DIR/backend"
python3 -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --loop asyncio --http h11 \
  > "$LOG_DIR/backend.dev.log" 2>&1 &
BACKEND_PID=$!
echo "$BACKEND_PID" > "$LOG_DIR/backend.dev.pid"

for _ in {1..30}; do
  if curl -fsS http://127.0.0.1:8000/api/health >/dev/null 2>&1; then
    break
  fi
  if ! kill -0 "$BACKEND_PID" 2>/dev/null; then
    echo "Backend failed to start. Last log lines:" >&2
    tail -80 "$LOG_DIR/backend.dev.log" >&2
    exit 1
  fi
  sleep 1
done

echo "Backend ready:  http://127.0.0.1:8000"
echo "Frontend ready: http://127.0.0.1:5173"
echo

cd "$ROOT_DIR/frontend"
npm run dev -- --host 127.0.0.1
