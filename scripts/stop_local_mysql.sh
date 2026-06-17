#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
MYSQL_HOME="$ROOT_DIR/.mysql/runtime/mysql-8.4.10-macos15-arm64"
PID_FILE="/tmp/etf_lab_mysql.pid"

if [[ -x "$MYSQL_HOME/bin/mysqladmin" ]]; then
  "$MYSQL_HOME/bin/mysqladmin" --protocol=tcp -h127.0.0.1 -P3306 -uroot shutdown >/dev/null 2>&1 || true
fi

if [[ -f "$PID_FILE" ]] && kill -0 "$(cat "$PID_FILE")" 2>/dev/null; then
  kill "$(cat "$PID_FILE")" || true
fi

echo "MySQL stopped"
