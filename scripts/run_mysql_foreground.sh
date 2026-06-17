#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
MYSQL_HOME="$ROOT_DIR/.mysql/runtime/mysql-8.4.10-macos15-arm64"
DATA_DIR="$ROOT_DIR/.mysql/data"
LOG_DIR="$ROOT_DIR/.mysql/logs"

mkdir -p "$DATA_DIR" "$LOG_DIR"

if [[ ! -x "$MYSQL_HOME/bin/mysqld" ]]; then
  echo "MySQL runtime is missing: $MYSQL_HOME" >&2
  exit 1
fi

if [[ ! -d "$DATA_DIR/mysql" ]]; then
  "$MYSQL_HOME/bin/mysqld" \
    --initialize-insecure \
    --basedir="$MYSQL_HOME" \
    --datadir="$DATA_DIR" \
    --log-error="$LOG_DIR/init.log"
fi

exec "$MYSQL_HOME/bin/mysqld" \
  --basedir="$MYSQL_HOME" \
  --datadir="$DATA_DIR" \
  --port=3306 \
  --bind-address=127.0.0.1 \
  --socket=/tmp/etf_lab_mysql.sock \
  --pid-file=/tmp/etf_lab_mysql.pid \
  --log-error="$LOG_DIR/server.log"
