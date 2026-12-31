#!/usr/bin/env bash
# WaidTrack – installation in a fresh Debian 12/13 LXC container (SQLite + app).
#
# Run as root inside the container:
#   bash -c "$(curl -fsSL https://raw.githubusercontent.com/rocksandclouds/WaidTrack/main/deploy/install.sh)"
# or from a checkout:
#   bash deploy/install.sh
#
# Running it again updates the installation (code, venv, frontend, migrations, systemd).
#
# Optional environment variables:
#   WAIDTRACK_REPO         git URL            (default: https://github.com/rocksandclouds/WaidTrack.git)
#   WAIDTRACK_REF          branch/tag         (default: main)
#   WAIDTRACK_DIR          install directory  (default: /opt/waidtrack)
#   WAIDTRACK_PORT         HTTP port          (default: 8080)
#   WAIDTRACK_PUBLIC_URL      public address behind the reverse proxy, e.g. https://revier.example.de
#   WAIDTRACK_TRUSTED_PROXIES IP/CIDR of the reverse proxy (comma separated); only used for a new .env
#   WAIDTRACK_SKIP_FETCH=1 use the code already in WAIDTRACK_DIR (no git clone/fetch),
#                          e.g. when it was copied in by deploy/pve/waidtrack-lxc.sh
set -Eeuo pipefail

REPO="${WAIDTRACK_REPO:-https://github.com/rocksandclouds/WaidTrack.git}"
REF="${WAIDTRACK_REF:-main}"
APP_DIR="${WAIDTRACK_DIR:-/opt/waidtrack}"
PORT="${WAIDTRACK_PORT:-8080}"
APP_USER="waidtrack"
PUBLIC_URL="${WAIDTRACK_PUBLIC_URL:-}"
TRUSTED_PROXIES="${WAIDTRACK_TRUSTED_PROXIES:-127.0.0.1}"

info() { echo -e "\e[1;34m[WaidTrack]\e[0m $*"; }
ok() { echo -e "\e[1;32m[ OK ]\e[0m $*"; }
die() {
  echo -e "\e[1;31m[FEHLER]\e[0m $*" >&2
  exit 1
}
trap 'die "Abbruch in Zeile $LINENO: $BASH_COMMAND"' ERR

[[ $EUID -eq 0 ]] || die "Bitte als root ausführen."
[[ -z "$PUBLIC_URL" || "$PUBLIC_URL" =~ ^https://[A-Za-z0-9.-]+(:[0-9]+)?/?$ ]] || die "WAIDTRACK_PUBLIC_URL muss wie https://revier.example.de aussehen."
[[ "$TRUSTED_PROXIES" =~ ^[0-9A-Fa-f.:/,]+$ ]] || die "WAIDTRACK_TRUSTED_PROXIES: nur IP-Adressen/Netze, mit Komma getrennt."
# shellcheck source=/dev/null
. /etc/os-release
[[ "${ID:-}" == "debian" ]] || info "Achtung: getestet für Debian 12/13, gefunden: ${PRETTY_NAME:-unbekannt}"

export LANG=C.UTF-8 LC_ALL=C.UTF-8
cd /

info "Installiere Systempakete …"
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y -qq python3 python3-venv git curl xz-utils ca-certificates sqlite3 >/dev/null
ok "Systempakete installiert"

if ! id "$APP_USER" >/dev/null 2>&1; then
  useradd --system --home-dir "$APP_DIR" --shell /usr/sbin/nologin "$APP_USER"
fi

if [[ "${WAIDTRACK_SKIP_FETCH:-0}" == "1" ]]; then
  [[ -f "$APP_DIR/pyproject.toml" ]] || die "WAIDTRACK_SKIP_FETCH=1, aber kein Code in $APP_DIR"
  info "Verwende vorhandenen Code in $APP_DIR"
elif [[ -d "$APP_DIR/.git" ]]; then
  info "Lade WaidTrack ($REF) …"
  git -C "$APP_DIR" fetch -q origin "$REF"
  git -C "$APP_DIR" checkout -q -B "$REF" FETCH_HEAD
else
  info "Lade WaidTrack ($REF) …"
  mkdir -p "$APP_DIR"
  git clone -q --branch "$REF" "$REPO" "$APP_DIR"
fi
[[ -d "$APP_DIR/.git" ]] && git config --system --add safe.directory "$APP_DIR" 2>/dev/null || true
chmod 755 "$APP_DIR"
ok "Quellcode in $APP_DIR"

if [[ ! -f "$APP_DIR/.env" ]]; then
  info "Schreibe $APP_DIR/.env …"
  cat >"$APP_DIR/.env" <<ENV
WAIDTRACK_DATA_DIR=${APP_DIR}/data
WAIDTRACK_HOST=0.0.0.0
WAIDTRACK_PORT=${PORT}
WAIDTRACK_BACKUP_KEEP_DAYS=14
# Öffentliche Adresse; gesetzt = Anfragen mit anderem Host werden abgelehnt
WAIDTRACK_PUBLIC_URL=${PUBLIC_URL}
# IP/Netz des Reverse Proxys (Komma getrennt). Nur ihm wird X-Forwarded-For geglaubt, nie "*".
WAIDTRACK_TRUSTED_PROXIES=${TRUSTED_PROXIES}
ENV
fi
chown root:"$APP_USER" "$APP_DIR/.env"
chmod 640 "$APP_DIR/.env"
mkdir -p "$APP_DIR/data"
chown -R "$APP_USER:$APP_USER" "$APP_DIR/data"
chmod 700 "$APP_DIR/data"

bash "$APP_DIR/deploy/build-frontend.sh"

info "Installiere Python-Abhängigkeiten (venv) …"
[[ -x "$APP_DIR/.venv/bin/python" ]] || python3 -m venv "$APP_DIR/.venv"
"$APP_DIR/.venv/bin/pip" install -q --upgrade pip
# Nicht editierbar: das gebaute Frontend (waidtrack/web/dist) wird mit ins Paket kopiert
"$APP_DIR/.venv/bin/pip" install -q --force-reinstall --no-deps "$APP_DIR"
"$APP_DIR/.venv/bin/pip" install -q "$APP_DIR"
ok "Python-Umgebung bereit"

info "Datenbank (Migrationen + Startdaten) …"
(cd "$APP_DIR" && runuser -u "$APP_USER" -- "$APP_DIR/.venv/bin/waidtrack" init)
ok "Datenbank aktuell"

info "Richte Dienste ein …"
install -m 644 "$APP_DIR"/deploy/systemd/waidtrack*.service "$APP_DIR"/deploy/systemd/waidtrack*.timer /etc/systemd/system/
install -m 755 "$APP_DIR/deploy/waidtrack-cli.sh" /usr/local/bin/waidtrack
systemctl daemon-reload
systemctl enable -q waidtrack.service waidtrack-backup.timer
systemctl restart waidtrack.service
systemctl start waidtrack-backup.timer
sleep 2
systemctl is-active --quiet waidtrack.service || die "Dienst startet nicht: journalctl -u waidtrack -n 50"
ok "Dienst waidtrack und tägliches Backup aktiv"

IP="$(hostname -I 2>/dev/null | awk '{print $1}')"
ok "Fertig! WaidTrack läuft auf http://${IP:-<container-ip>}:${PORT}"
echo "   Wichtig: Die Anmeldung geht nur über HTTPS (Reverse Proxy), siehe docs/INSTALL.md."
echo "   Update:        bash $APP_DIR/deploy/update.sh"
echo "   Backup sofort: systemctl start waidtrack-backup.service"
echo
if grep -q '^WAIDTRACK_TRUSTED_PROXIES=127.0.0.1$' "$APP_DIR/.env"; then
  info "Achtung: Läuft der Reverse Proxy auf einem anderen Host, dessen IP in $APP_DIR/.env bei"
  info "WAIDTRACK_TRUSTED_PROXIES eintragen – sonst teilen sich alle Besucher eine Login-Sperre."
fi
# Nur solange es noch keinen Administrator mit Passwort gibt
/usr/local/bin/waidtrack admin-link --first
