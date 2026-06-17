#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
AGENT_DIR="$HOME/Library/LaunchAgents"
UID_VALUE="$(id -u)"

mkdir -p "$AGENT_DIR" "$ROOT_DIR/.logs"
chmod +x "$ROOT_DIR/scripts/run_mysql_foreground.sh" \
  "$ROOT_DIR/scripts/run_backend_foreground.sh" \
  "$ROOT_DIR/scripts/run_frontend_foreground.sh"

write_plist() {
  local label="$1"
  local program="$2"
  local stdout="$3"
  local stderr="$4"
  local plist="$AGENT_DIR/$label.plist"

  cat > "$plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key>
  <string>$label</string>
  <key>ProgramArguments</key>
  <array>
    <string>$program</string>
  </array>
  <key>RunAtLoad</key>
  <true/>
  <key>KeepAlive</key>
  <true/>
  <key>StandardOutPath</key>
  <string>$stdout</string>
  <key>StandardErrorPath</key>
  <string>$stderr</string>
</dict>
</plist>
PLIST
}

write_plist "com.seungmin.etflab.mysql" "$ROOT_DIR/scripts/run_mysql_foreground.sh" "$ROOT_DIR/.logs/mysql.launch.out.log" "$ROOT_DIR/.logs/mysql.launch.err.log"
write_plist "com.seungmin.etflab.backend" "$ROOT_DIR/scripts/run_backend_foreground.sh" "$ROOT_DIR/.logs/backend.launch.out.log" "$ROOT_DIR/.logs/backend.launch.err.log"
write_plist "com.seungmin.etflab.frontend" "$ROOT_DIR/scripts/run_frontend_foreground.sh" "$ROOT_DIR/.logs/frontend.launch.out.log" "$ROOT_DIR/.logs/frontend.launch.err.log"

for label in com.seungmin.etflab.frontend com.seungmin.etflab.backend com.seungmin.etflab.mysql; do
  launchctl bootout "gui/$UID_VALUE" "$AGENT_DIR/$label.plist" >/dev/null 2>&1 || true
done

launchctl bootstrap "gui/$UID_VALUE" "$AGENT_DIR/com.seungmin.etflab.mysql.plist"
sleep 3
launchctl bootstrap "gui/$UID_VALUE" "$AGENT_DIR/com.seungmin.etflab.backend.plist"
launchctl bootstrap "gui/$UID_VALUE" "$AGENT_DIR/com.seungmin.etflab.frontend.plist"

echo "Installed ETF Lab LaunchAgents"
echo "MySQL:   127.0.0.1:3306"
echo "Backend: http://127.0.0.1:8000"
echo "Frontend: http://127.0.0.1:5173"
