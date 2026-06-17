#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
MYSQL_HOME="$ROOT_DIR/.mysql/runtime/mysql-8.4.10-macos15-arm64"
DATA_DIR="$ROOT_DIR/.mysql/data"
LOG_DIR="$ROOT_DIR/.mysql/logs"
PID_FILE="/tmp/etf_lab_mysql.pid"
SOCKET_FILE="/tmp/etf_lab_mysql.sock"

mkdir -p "$ROOT_DIR/.mysql/download" "$ROOT_DIR/.mysql/runtime" "$DATA_DIR" "$LOG_DIR" "$ROOT_DIR/.mysql/tmp"

if [[ ! -x "$MYSQL_HOME/bin/mysqld" ]]; then
  echo "MySQL runtime is missing: $MYSQL_HOME"
  exit 1
fi

if [[ -f "$PID_FILE" ]] && kill -0 "$(cat "$PID_FILE")" 2>/dev/null; then
  echo "MySQL already running on pid $(cat "$PID_FILE")"
  exit 0
fi

if [[ ! -d "$DATA_DIR/mysql" ]]; then
  "$MYSQL_HOME/bin/mysqld" \
    --initialize-insecure \
    --basedir="$MYSQL_HOME" \
    --datadir="$DATA_DIR" \
    --log-error="$LOG_DIR/init.log"
fi

nohup "$MYSQL_HOME/bin/mysqld" \
  --basedir="$MYSQL_HOME" \
  --datadir="$DATA_DIR" \
  --port=3306 \
  --bind-address=127.0.0.1 \
  --socket="$SOCKET_FILE" \
  --pid-file="$PID_FILE" \
  --log-error="$LOG_DIR/server.log" \
  > "$LOG_DIR/stdout.log" 2>&1 &

for _ in {1..20}; do
  if "$MYSQL_HOME/bin/mysqladmin" --protocol=tcp -h127.0.0.1 -P3306 -uroot ping >/dev/null 2>&1; then
    echo "MySQL ready on 127.0.0.1:3306"
    exit 0
  fi
  sleep 1
done

echo "MySQL failed to start. Last log lines:"
tail -80 "$LOG_DIR/server.log"
exit 1
