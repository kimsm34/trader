#!/usr/bin/env bash
set -euo pipefail

AGENT_DIR="$HOME/Library/LaunchAgents"
UID_VALUE="$(id -u)"

for label in com.seungmin.etflab.frontend com.seungmin.etflab.backend com.seungmin.etflab.mysql; do
  launchctl bootout "gui/$UID_VALUE" "$AGENT_DIR/$label.plist" >/dev/null 2>&1 || true
  rm -f "$AGENT_DIR/$label.plist"
done

echo "Removed ETF Lab LaunchAgents"
