#!/usr/bin/env bash
# Wrapper installed as /usr/local/bin/waidtrack: runs the CLI as service user.
set -euo pipefail
APP_DIR="${WAIDTRACK_DIR:-/opt/waidtrack}"
cd "$APP_DIR"
if [[ $EUID -eq 0 ]]; then
  exec runuser -u waidtrack -- "$APP_DIR/.venv/bin/waidtrack" "$@"
fi
exec "$APP_DIR/.venv/bin/waidtrack" "$@"
