#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR/frontend"

exec /Users/seungmin/.nvm/versions/node/v24.14.0/bin/npm run dev -- --host 127.0.0.1
