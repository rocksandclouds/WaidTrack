#!/usr/bin/env bash
# WaidTrack – update: backup, fetch code, build frontend, install, migrate, restart.
#   bash /opt/waidtrack/deploy/update.sh            # newest commit (git checkout or GitHub archive)
#   WAIDTRACK_REF=v0.2.0 bash /opt/waidtrack/deploy/update.sh
#   WAIDTRACK_SKIP_FETCH=1 …   code was already replaced (deploy/pve/waidtrack-lxc.sh update)
set -Eeuo pipefail
export LANG=C.UTF-8 LC_ALL=C.UTF-8 LANGUAGE=
cd /
APP_DIR="${WAIDTRACK_DIR:-/opt/waidtrack}"

info() { echo -e "\e[1;34m[WaidTrack]\e[0m $*"; }
trap 'echo -e "\e[1;31m[FEHLER]\e[0m Abbruch in Zeile $LINENO: $BASH_COMMAND" >&2' ERR
[[ $EUID -eq 0 ]] || { echo "Bitte als root ausführen." >&2; exit 1; }

info "Backup vor dem Update …"
bash "$APP_DIR/deploy/backup.sh"

if [[ "${WAIDTRACK_SKIP_FETCH:-0}" == "1" ]]; then
  info "Verwende bereits eingespielten Code ($(cat "$APP_DIR/.waidtrack-version" 2>/dev/null || echo unbekannt))"
elif [[ -d "$APP_DIR/.git" ]]; then
  REF="${WAIDTRACK_REF:-$(git -C "$APP_DIR" rev-parse --abbrev-ref HEAD)}"
  OLD="$(git -C "$APP_DIR" rev-parse --short HEAD)"
  info "Hole Code ($REF) …"
  git -C "$APP_DIR" fetch -q --tags origin "$REF"
  git -C "$APP_DIR" checkout -q -B "$REF" FETCH_HEAD 2>/dev/null || git -C "$APP_DIR" checkout -q "$REF"
  info "Version $OLD → $(git -C "$APP_DIR" rev-parse --short HEAD)"
else
  # Installation aus einem GitHub-Archiv (deploy/pve/waidtrack-lxc.sh): Archiv neu laden
  REF="${WAIDTRACK_REF:-main}"
  GH_REPO="${WAIDTRACK_GH_REPO:-rocksandclouds/WaidTrack}"
  TOKEN="${WAIDTRACK_GITHUB_TOKEN:-${GITHUB_TOKEN:-}}"
  info "Lade ${GH_REPO}@${REF} (vorher: $(cat "$APP_DIR/.waidtrack-version" 2>/dev/null || echo unbekannt)) …"
  TMP="$(mktemp -d)"
  headers=(-H "Accept: application/vnd.github+json")
  [[ -n "$TOKEN" ]] && headers+=(-H "Authorization: Bearer ${TOKEN}")
  curl -fsSL "${headers[@]}" -o "$TMP/src.tar.gz" "https://api.github.com/repos/${GH_REPO}/tarball/${REF}"
  mkdir "$TMP/src"
  tar -xzf "$TMP/src.tar.gz" -C "$TMP/src" --strip-components=1
  TOP="$(tar -tzf "$TMP/src.tar.gz" | sed -n '1{s|/.*||;p}')"
  [[ -f "$TMP/src/pyproject.toml" && -f "$TMP/src/deploy/install.sh" ]] || { echo "Archiv unvollständig" >&2; exit 1; }
  # Code ersetzen, .env/.venv/.node/data behalten
  find "$APP_DIR" -mindepth 1 -maxdepth 1 ! -name .env ! -name .venv ! -name .node ! -name data -exec rm -rf {} +
  cp -a "$TMP/src/." "$APP_DIR/"
  echo "${REF}@${TOP##*-}" >"$APP_DIR/.waidtrack-version"
  chown -R root:root "$APP_DIR/deploy" "$APP_DIR/waidtrack" "$APP_DIR/frontend"
  rm -rf "$TMP"
  info "Version $(cat "$APP_DIR/.waidtrack-version")"
fi

# install.sh ist idempotent und erledigt den Rest
WAIDTRACK_SKIP_FETCH=1 bash "$APP_DIR/deploy/install.sh"
