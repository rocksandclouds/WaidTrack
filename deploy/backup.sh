#!/usr/bin/env bash
# WaidTrack – SQLite backup (consistent while running) to /opt/waidtrack/data/backups,
# old backups are removed after WAIDTRACK_BACKUP_KEEP_DAYS (default 14).
set -euo pipefail
APP_DIR="${WAIDTRACK_DIR:-/opt/waidtrack}"
[[ -x "$APP_DIR/.venv/bin/waidtrack" ]] || { echo "Noch nicht installiert – kein Backup."; exit 0; }
[[ -f "$APP_DIR/data/waidtrack.db" ]] || { echo "Noch keine Datenbank – kein Backup."; exit 0; }
cd "$APP_DIR"
exec runuser -u waidtrack -- "$APP_DIR/.venv/bin/waidtrack" backup
