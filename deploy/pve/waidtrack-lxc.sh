#!/usr/bin/env bash
# WaidTrack – create a Proxmox VE LXC container and install WaidTrack in it,
# in the style of the Proxmox VE Community Scripts. Run as root on the PVE HOST:
#
#   bash -c "$(curl -fsSL https://raw.githubusercontent.com/rocksandclouds/WaidTrack/main/deploy/pve/waidtrack-lxc.sh)"
#   var_version=13 var_ram=2048 bash -c "$(curl -fsSL …/deploy/pve/waidtrack-lxc.sh)"
#
# Update: run the same command again INSIDE the container (console), or on the host:
#   bash -c "$(curl -fsSL …/deploy/pve/waidtrack-lxc.sh)" -- update <CTID>
#
# Isolation: the Proxmox firewall (outside the container) only lets the reverse proxy in and blocks
# the way to LAN, PVE hosts and other containers. Renew the rules, e.g. after an IP change:
#   var_trusted_proxies=<IP> var_ns=<DNS> bash waidtrack-lxc.sh firewall <CTID>
#
# Variables (community-scripts style; CT_* names work as well):
#   var_ctid  var_hostname (waidtrack)  var_cpu (2)  var_ram (2048)  var_swap (512)  var_disk (6)
#   var_os (debian)  var_version (12|13, default 12)  var_container_storage  var_template_storage
#   var_brg (vmbr0)  var_net (dhcp | 192.168.1.50/24)  var_gateway  var_vlan  var_ns
#   var_pw (root password)  var_ssh_key_file  var_onboot (1)  var_tags (waidtrack)
#   var_port (8080)  var_public_url (https://revier.example.de)  var_trusted_proxies (IP of the reverse proxy)
#   var_ssh_from (IP/CIDR allowed to reach SSH in the container, default: nobody)
#   var_firewall (1)  0 = no isolation by the Proxmox firewall (not recommended)
#   var_defaults=1 / WAIDTRACK_DEFAULTS=1   no questions, use defaults/variables
# Source of the code:
#   WAIDTRACK_REF (main)          branch, tag or commit to install
#   WAIDTRACK_GITHUB_TOKEN        token for a PRIVATE repository (also GITHUB_TOKEN)
#   WAIDTRACK_SOURCE=local        use the checkout this script lives in (git archive HEAD)
set -Eeuo pipefail

APP="WaidTrack"
GH_REPO="${WAIDTRACK_GH_REPO:-rocksandclouds/WaidTrack}"
WAIDTRACK_REF="${WAIDTRACK_REF:-main}"
GH_TOKEN="${WAIDTRACK_GITHUB_TOKEN:-${GITHUB_TOKEN:-}}"
APP_DIR="${WAIDTRACK_DIR:-/opt/waidtrack}"

# Directory of this script – empty when started via bash -c "$(curl …)".
SCRIPT_FILE="${BASH_SOURCE[0]:-}"
REPO_ROOT=""
if [[ -n "$SCRIPT_FILE" && -f "$SCRIPT_FILE" ]]; then
  REPO_ROOT="$(cd "$(dirname "$SCRIPT_FILE")/../.." && pwd)"
fi

RD=$'\e[1;31m'; GN=$'\e[1;32m'; YW=$'\e[1;33m'; BL=$'\e[1;34m'; CL=$'\e[0m'
msg_info() { echo -e " ${BL}➜${CL} $*"; }
msg_ok() { echo -e " ${GN}✔${CL} $*"; }
msg_warn() { echo -e " ${YW}!${CL} $*"; }
msg_error() { echo -e " ${RD}✘ $*${CL}" >&2; }
die() {
  msg_error "$*"
  exit 1
}
trap 'msg_error "Abbruch in Zeile $LINENO: $BASH_COMMAND"' ERR

header() {
  echo
  echo "  ${GN}W a i d T r a c k${CL}   LXC-Installer"
  echo
}

interactive() { [[ -t 0 && "${WAIDTRACK_DEFAULTS:-${var_defaults:-0}}" != "1" ]]; }

ask() { # ask VAR "question" default
  local var="$1" prompt="$2" def="$3" answer
  if interactive; then
    read -rp "   ${prompt} [${def}]: " answer
    printf -v "$var" '%s' "${answer:-$def}"
  else
    printf -v "$var" '%s' "$def"
  fi
}

is_pve_host() { command -v pct >/dev/null 2>&1 && command -v pveam >/dev/null 2>&1; }

first_storage() { # first active storage supporting the given content type
  pvesm status -content "$1" 2>/dev/null | awk 'NR>1 && $3=="active" {print $1; exit}'
}

# ------------------------------------------------------------------- code source

source_mode() {
  local mode="${WAIDTRACK_SOURCE:-auto}"
  if [[ "$mode" == "auto" ]]; then
    if [[ -n "$REPO_ROOT" && -f "$REPO_ROOT/pyproject.toml" && -f "$REPO_ROOT/deploy/install.sh" ]]; then
      mode="local"
    else
      mode="remote"
    fi
  fi
  [[ "$mode" == "git" ]] && mode="remote"
  [[ "$mode" =~ ^(local|remote)$ ]] || die "WAIDTRACK_SOURCE muss local oder remote sein."
  echo "$mode"
}

# Fill directory $1 with the application code and set CODE_VERSION.
prepare_code() {
  local work="$1" mode
  mode="$(source_mode)"
  if [[ "$mode" == "local" ]]; then
    [[ -n "$REPO_ROOT" ]] || die "Lokale Quelle nur möglich, wenn das Skript aus einem Checkout gestartet wird."
    if [[ -d "$REPO_ROOT/.git" ]] && command -v git >/dev/null 2>&1; then
      CODE_VERSION="$(git -C "$REPO_ROOT" describe --always --tags --dirty 2>/dev/null || echo unknown)"
      if [[ "$CODE_VERSION" == *-dirty ]]; then
        msg_warn "Nicht committete Änderungen werden NICHT übernommen (git archive HEAD)."
      fi
      git -C "$REPO_ROOT" archive --format=tar HEAD | tar -x -C "$work"
    else
      CODE_VERSION="local"
      tar -c -C "$REPO_ROOT" --exclude=./.venv --exclude=./data --exclude=./frontend/node_modules --exclude=./.node --exclude=./.env --exclude=./build \
        --exclude='*.egg-info' --exclude=__pycache__ --exclude=.pytest_cache . | tar -x -C "$work"
    fi
    msg_ok "Code aus lokalem Checkout ($CODE_VERSION)"
  else
    msg_info "Lade ${GH_REPO}@${WAIDTRACK_REF} von GitHub …"
    local url="https://api.github.com/repos/${GH_REPO}/tarball/${WAIDTRACK_REF}"
    local headers=(-H "Accept: application/vnd.github+json")
    [[ -n "$GH_TOKEN" ]] && headers+=(-H "Authorization: Bearer ${GH_TOKEN}")
    local tarball="${work}.download.tar.gz"
    if ! curl -fsSL "${headers[@]}" -o "$tarball" "$url"; then
      rm -f "$tarball"
      if [[ -z "$GH_TOKEN" ]]; then
        die "Download fehlgeschlagen. Ist das Repository privat? Dann WAIDTRACK_GITHUB_TOKEN=<token> setzen."
      fi
      die "Download fehlgeschlagen (Ref '${WAIDTRACK_REF}' und Token prüfen)."
    fi
    # Read the whole listing (no early-closing reader: with pipefail a SIGPIPE in
    # tar would trip the ERR trap).
    local top
    top="$(tar -tzf "$tarball" | sed -n '1{s|/.*||;p}')"
    tar -xzf "$tarball" -C "$work" --strip-components=1
    rm -f "$tarball"
    CODE_VERSION="${WAIDTRACK_REF}@${top##*-}"
    msg_ok "Code geladen ($CODE_VERSION)"
  fi
  [[ -f "$work/pyproject.toml" && -f "$work/deploy/install.sh" ]] || die "Code ist unvollständig."
  echo "$CODE_VERSION" >"$work/.waidtrack-version"
}

# Replace the code in a directory ($1) with an archive ($2), keeping .env, .venv, .node and data.
# shellcheck disable=SC2016  # expanded by the inner bash
REPLACE_CODE_SNIPPET='
set -e
mkdir -p "$1"
find "$1" -mindepth 1 -maxdepth 1 ! -name .env ! -name .venv ! -name .node ! -name data -exec rm -rf {} +
tar -xzf "$2" -C "$1" --no-same-owner
rm -f "$2"
# The service user must be able to read the code, whatever modes the archive had.
chown root:root "$1"
chmod 755 "$1"
find "$1" -mindepth 1 -maxdepth 1 ! -name .env ! -name .venv ! -name .node ! -name data \
  -exec chown -R root:root {} + -exec chmod -R u+rwX,go+rX,go-w {} +'

# Prepare the code and pack it; prints the archive path.
build_archive() {
  local work
  work="$(mktemp -d /tmp/waidtrack-src.XXXXXX)"
  prepare_code "$work" >&2
  chmod 755 "$work"  # mktemp -d creates 0700; tar stores that mode for "./"
  tar -czf "${work}.tar.gz" -C "$work" .
  rm -rf "$work"
  echo "${work}.tar.gz"
}

push_code_to_ct() {
  local ctid="$1" archive
  archive="$(build_archive)"
  CODE_VERSION="$(tar -xzOf "$archive" ./.waidtrack-version 2>/dev/null || echo unknown)"
  pct push "$ctid" "$archive" /root/waidtrack-src.tar.gz
  rm -f "$archive"
  pct exec "$ctid" -- bash -c "$REPLACE_CODE_SNIPPET" _ "$APP_DIR" /root/waidtrack-src.tar.gz
}

# ----------------------------------------------------------------------- settings

collect_settings() {
  [[ "${var_os:-debian}" == "debian" ]] || die "Nur var_os=debian wird unterstützt."
  CTID="${CTID:-${var_ctid:-$(pvesh get /cluster/nextid)}}"
  CT_HOSTNAME="${CT_HOSTNAME:-${var_hostname:-waidtrack}}"
  CT_CORES="${CT_CORES:-${var_cpu:-2}}"
  CT_RAM="${CT_RAM:-${var_ram:-2048}}"
  CT_SWAP="${CT_SWAP:-${var_swap:-512}}"
  CT_DISK="${CT_DISK:-${var_disk:-6}}"
  CT_OS_VERSION="${CT_OS_VERSION:-${var_version:-12}}"
  CT_STORAGE="${CT_STORAGE:-${var_container_storage:-$(first_storage rootdir)}}"
  CT_TEMPLATE_STORAGE="${CT_TEMPLATE_STORAGE:-${var_template_storage:-$(first_storage vztmpl)}}"
  CT_BRIDGE="${CT_BRIDGE:-${var_brg:-vmbr0}}"
  CT_IP="${CT_IP:-${var_net:-dhcp}}"
  CT_GW="${CT_GW:-${var_gateway:-}}"
  CT_VLAN="${CT_VLAN:-${var_vlan:-}}"
  CT_DNS="${CT_DNS:-${var_ns:-}}"
  CT_ONBOOT="${CT_ONBOOT:-${var_onboot:-1}}"
  CT_TAGS="${CT_TAGS:-${var_tags:-waidtrack}}"
  CT_ROOT_PASSWORD="${CT_ROOT_PASSWORD:-${var_pw:-}}"
  CT_SSH_KEY_FILE="${CT_SSH_KEY_FILE:-${var_ssh_key_file:-}}"
  WAIDTRACK_PORT="${WAIDTRACK_PORT:-${var_port:-8080}}"
  WAIDTRACK_PUBLIC_URL="${WAIDTRACK_PUBLIC_URL:-${var_public_url:-}}"
  WAIDTRACK_TRUSTED_PROXIES="${WAIDTRACK_TRUSTED_PROXIES:-${var_trusted_proxies:-}}"
  FIREWALL="${var_firewall:-1}"

  if interactive; then
    local mode
    echo "   Standard: CT ${CTID}, ${CT_CORES} CPU, ${CT_RAM} MB RAM, ${CT_DISK} GB auf '${CT_STORAGE}',"
    echo "             Debian ${CT_OS_VERSION}, ${CT_BRIDGE}, IP ${CT_IP}, Port ${WAIDTRACK_PORT}"
    read -rp "   Standard-Einstellungen verwenden? [J/n/e=erweitert]: " mode
    if [[ "${mode,,}" =~ ^(n|e|erweitert)$ ]]; then
      ask CTID "Container-ID" "$CTID"
      ask CT_HOSTNAME "Hostname" "$CT_HOSTNAME"
      ask CT_OS_VERSION "Debian-Version (12/13)" "$CT_OS_VERSION"
      ask CT_CORES "CPU-Kerne" "$CT_CORES"
      ask CT_RAM "RAM in MB" "$CT_RAM"
      ask CT_SWAP "Swap in MB" "$CT_SWAP"
      ask CT_DISK "Disk in GB" "$CT_DISK"
      echo "   Verfügbare Storages (rootdir): $(pvesm status -content rootdir | awk 'NR>1{printf "%s ", $1}')"
      ask CT_STORAGE "Storage für den Container" "$CT_STORAGE"
      ask CT_TEMPLATE_STORAGE "Storage für Templates" "$CT_TEMPLATE_STORAGE"
      ask CT_BRIDGE "Netzwerk-Bridge" "$CT_BRIDGE"
      ask CT_IP "IP (dhcp oder CIDR, z. B. 192.168.1.50/24)" "$CT_IP"
      [[ "$CT_IP" != "dhcp" ]] && ask CT_GW "Gateway" "$CT_GW"
      ask CT_VLAN "VLAN-Tag (leer = keiner)" "$CT_VLAN"
      ask CT_DNS "DNS-Server (leer = vom Host)" "$CT_DNS"
      ask CT_ONBOOT "Beim Booten starten (1/0)" "$CT_ONBOOT"
      ask CT_SSH_KEY_FILE "SSH-Public-Key-Datei für root (leer = keiner)" "$CT_SSH_KEY_FILE"
      ask WAIDTRACK_PORT "HTTP-Port von WaidTrack" "$WAIDTRACK_PORT"
    fi
    ask WAIDTRACK_PUBLIC_URL "Öffentliche Adresse (z. B. https://revier.example.de, leer = später in .env)" "$WAIDTRACK_PUBLIC_URL"
    ask WAIDTRACK_TRUSTED_PROXIES "IP des Reverse Proxys/Traefik (leer = später in .env)" "$WAIDTRACK_TRUSTED_PROXIES"
    if [[ "$FIREWALL" == "1" && "$CT_IP" == "dhcp" ]]; then
      msg_warn "Feste IP empfohlen: Traefik braucht sie, und nur dann sperrt Proxmox gefälschte Absenderadressen."
      ask CT_IP "IP (dhcp oder CIDR, z. B. 192.168.1.50/24)" "$CT_IP"
      [[ "$CT_IP" != "dhcp" ]] && ask CT_GW "Gateway" "$CT_GW"
    fi
    if [[ -z "$CT_ROOT_PASSWORD" ]]; then
      read -rsp "   Root-Passwort für den Container (leer = nur Konsole/pct enter): " CT_ROOT_PASSWORD
      echo
    fi
  fi

  [[ "$CTID" =~ ^[0-9]+$ ]] || die "Ungültige Container-ID: $CTID"
  if pct status "$CTID" >/dev/null 2>&1; then die "Container $CTID existiert bereits."; fi
  [[ "$CT_OS_VERSION" =~ ^(12|13)$ ]] || die "Debian-Version (var_version) muss 12 oder 13 sein."
  [[ -n "$CT_STORAGE" ]] || die "Kein Storage für Container gefunden (var_container_storage setzen)."
  [[ -n "$CT_TEMPLATE_STORAGE" ]] || die "Kein Storage für Templates gefunden (var_template_storage setzen)."
  if [[ "$FIREWALL" == "1" ]]; then
    require_firewall
    valid_addresses "$WAIDTRACK_TRUSTED_PROXIES" || die "Die IP des Reverse Proxys fehlt oder ist ungültig (var_trusted_proxies): nur sie darf auf den Container zugreifen."
    # Fester Anschluss ohne DNS-Angabe: öffentliche Server, damit gar kein Zugriff ins LAN nötig ist
    [[ "$CT_IP" != "dhcp" && -z "$CT_DNS" ]] && CT_DNS="9.9.9.9 1.1.1.1"
  fi
  [[ -z "$CT_SSH_KEY_FILE" || -f "$CT_SSH_KEY_FILE" ]] || die "SSH-Key-Datei nicht gefunden: $CT_SSH_KEY_FILE"
}

# ---------------------------------------------------------------------- template

ensure_template() {
  msg_info "Suche Debian-${CT_OS_VERSION}-Template …"
  pveam update >/dev/null 2>&1 || msg_warn "pveam update fehlgeschlagen – verwende bekannte Liste"
  TEMPLATE="$(pveam list "$CT_TEMPLATE_STORAGE" 2>/dev/null |
    awk -v v="debian-${CT_OS_VERSION}-standard" 'index($1, v) {sub(/.*\//, "", $1); print $1}' | sort -V | tail -n1)"
  if [[ -z "$TEMPLATE" ]]; then
    TEMPLATE="$(pveam available --section system 2>/dev/null |
      awk -v v="debian-${CT_OS_VERSION}-standard" 'index($2, v) {print $2}' | sort -V | tail -n1)"
    [[ -n "$TEMPLATE" ]] || die "Kein Debian-${CT_OS_VERSION}-Template verfügbar."
    msg_info "Lade Template $TEMPLATE herunter …"
    pveam download "$CT_TEMPLATE_STORAGE" "$TEMPLATE" >/dev/null
  fi
  msg_ok "Template: $TEMPLATE"
}

# --------------------------------------------------------------------- container

create_container() {
  local net="name=eth0,bridge=${CT_BRIDGE},ip=${CT_IP}"
  [[ "$CT_IP" != "dhcp" && -n "$CT_GW" ]] && net+=",gw=${CT_GW}"
  [[ -n "$CT_VLAN" ]] && net+=",tag=${CT_VLAN}"
  [[ "$FIREWALL" == "1" ]] && net+=",firewall=1"
  local args=(
    --hostname "$CT_HOSTNAME"
    --cores "$CT_CORES"
    --memory "$CT_RAM"
    --swap "$CT_SWAP"
    --rootfs "${CT_STORAGE}:${CT_DISK}"
    --net0 "$net"
    --ostype debian
    --unprivileged 1
    --features nesting=1
    --onboot "$CT_ONBOOT"
    --tags "$CT_TAGS"
    --description "WaidTrack – Revierverwaltung (Port ${WAIDTRACK_PORT})"
  )
  [[ -n "$CT_DNS" ]] && args+=(--nameserver "$CT_DNS")
  [[ -n "$CT_SSH_KEY_FILE" ]] && args+=(--ssh-public-keys "$CT_SSH_KEY_FILE")
  [[ -n "$CT_ROOT_PASSWORD" ]] && args+=(--password "$CT_ROOT_PASSWORD")

  msg_info "Erzeuge LXC-Container $CTID ($CT_HOSTNAME) …"
  pct create "$CTID" "${CT_TEMPLATE_STORAGE}:vztmpl/${TEMPLATE}" "${args[@]}" >/dev/null
  msg_ok "Container $CTID erstellt"

  msg_info "Starte Container …"
  pct start "$CTID"
  for _ in $(seq 1 60); do
    if pct exec "$CTID" -- getent hosts deb.debian.org >/dev/null 2>&1; then
      msg_ok "Container läuft, Netzwerk bereit"
      return
    fi
    sleep 2
  done
  die "Container hat nach 120 s kein Netzwerk/DNS (Bridge/VLAN/DHCP prüfen)."
}

# ---------------------------------------------------------------------- isolation

FW_MARK="# WaidTrack: vom Installer erzeugt"

valid_addresses() { # comma separated IPv4 addresses/networks, no /0
  local a o; local -a list
  [[ -n "$1" ]] || return 1
  IFS=, read -ra list <<<"$1"
  for a in "${list[@]}"; do
    [[ "$a" =~ ^([0-9]{1,3})\.([0-9]{1,3})\.([0-9]{1,3})\.([0-9]{1,3})(/([1-9]|[12][0-9]|3[0-2]))?$ ]] || return 1
    for o in "${BASH_REMATCH[@]:1:4}"; do ((10#$o <= 255)) || return 1; done
  done
}

require_firewall() {
  # Without this switch Proxmox creates no rules at all, not even for containers with firewall=1
  if ! grep -qE '^[[:space:]]*enable:[[:space:]]*1' /etc/pve/firewall/cluster.fw 2>/dev/null; then
    msg_error "Die Proxmox-Firewall ist auf Datacenter-Ebene aus – der Container wäre NICHT abgeschottet."
    echo "   Einschalten: Datacenter → Firewall → Options → Firewall = Ja" >&2
    echo "   Vorsicht: Das schützt auch alle PVE-Hosts selbst (Eingang gesperrt). Vorher prüfen, ob dein PC im" >&2
    echo "   Netz der Hosts liegt oder in der IP-Gruppe „management“ steht, und ob Hosts andere Dienste anbieten (z. B. NFS)." >&2
    die "Abgebrochen. Bewusst ohne Abschottung installieren: var_firewall=0"
  fi
}

write_firewall() { # CTID proxies "dns servers" port ipfilter(0|1)
  local ctid="$1" proxies="$2" dns="$3" port="$4" ipfilter="$5"
  local file="/etc/pve/firewall/${ctid}.fw" ns own
  valid_addresses "$proxies" || die "Ungültige Adresse des Reverse Proxys: $proxies"
  dns="$(tr -s ' \n' ',' <<<"$dns" | sed 's/^,//; s/,$//')"
  valid_addresses "$dns" || die "Kein gültiger IPv4-DNS-Server: '${dns}' (var_ns setzen)"
  [[ "$port" =~ ^[0-9]+$ ]] || die "Ungültiger Port: $port"
  [[ -z "${var_ssh_from:-}" ]] || valid_addresses "$var_ssh_from" || die "Ungültig: var_ssh_from=$var_ssh_from"
  if [[ -f "$file" ]] && ! grep -qF "$FW_MARK" "$file"; then
    die "$file enthält eigene Regeln und wird nicht überschrieben."
  fi
  # Networks attached to this host, in case the LAN does not use private addresses
  own="$(ip -4 route show scope link | awk '$1 ~ /^[0-9.]+\/[0-9]+$/ {print $1}' | sort -u | paste -sd, -)"
  {
    echo "$FW_MARK (waidtrack-lxc.sh firewall $ctid)"
    echo "[OPTIONS]"
    echo "enable: 1"
    echo "policy_in: DROP"
    echo "policy_out: DROP"
    echo "dhcp: 1"
    echo "macfilter: 1"
    echo "radv: 0"
    echo "ipfilter: $ipfilter"
    echo "log_level_out: warning"
    echo
    echo "[RULES]"
    echo "IN ACCEPT -source ${proxies} -p tcp -dport ${port}"
    [[ -n "${var_ssh_from:-}" ]] && echo "IN ACCEPT -source ${var_ssh_from} -p tcp -dport 22"
    IFS=, read -ra ns <<<"$dns"
    for d in "${ns[@]}"; do
      echo "OUT ACCEPT -dest ${d} -p udp -dport 53"
      echo "OUT ACCEPT -dest ${d} -p tcp -dport 53"
    done
    echo "OUT REJECT -dest 10.0.0.0/8,172.16.0.0/12,192.168.0.0/16,100.64.0.0/10,169.254.0.0/16,127.0.0.0/8,224.0.0.0/3 -log warning"
    [[ -n "$own" ]] && echo "OUT REJECT -dest ${own} -log warning"
    # Internet over IPv4 only: LAN devices may have public IPv6 addresses, so IPv6 stays closed (policy)
    echo "OUT ACCEPT -dest 0.0.0.0/1,128.0.0.0/1 -p tcp -dport 80"
    echo "OUT ACCEPT -dest 0.0.0.0/1,128.0.0.0/1 -p tcp -dport 443"
  } >"$file"
  msg_ok "Firewall-Regeln geschrieben: $file"
}

ct_reaches() { pct exec "$1" -- timeout 3 bash -c "exec 3<>/dev/tcp/$2/$3" >/dev/null 2>&1; }

measure_before() {
  local host
  host="$(hostname -I | awk '{print $1}')"
  REACHED_BEFORE=0
  if ct_reaches "$1" "$host" 8006 || ct_reaches "$1" "$host" 22; then REACHED_BEFORE=1; fi
}

# Try to get out of the container for real; rules on paper are not enough.
verify_isolation() { # CTID; REACHED_BEFORE = host was reachable before the rules
  local ctid="$1" ip tries open
  local -a hosts
  mapfile -t hosts < <(ip -4 -o addr show scope global | awk '{sub(/\/.*/, "", $4); print $4}')
  msg_info "Prüfe die Abschottung aus dem Container heraus …"
  for ((tries = 0; tries < 12; tries++)); do
    open=""
    for ip in "${hosts[@]}"; do
      for port in 22 8006; do ct_reaches "$ctid" "$ip" "$port" && open+=" ${ip}:${port}"; done
    done
    [[ -z "$open" ]] && break
    sleep 5  # pve-firewall applies changes every 10 s
  done
  if [[ -n "$open" ]]; then
    pct stop "$ctid" || true
    die "NICHT abgeschottet: Der Container erreicht den PVE-Host (${open# }). Container $ctid wurde gestoppt."
  fi
  if [[ "${REACHED_BEFORE:-0}" == "1" ]]; then
    msg_ok "Abgeschottet: PVE-Host vorher erreichbar, jetzt gesperrt"
  else
    msg_warn "PVE-Host nicht erreichbar, war es aber schon vorher nicht (galten die Regeln bereits?) – im Zweifel selbst prüfen, siehe docs/INSTALL.md"
  fi
  pct exec "$ctid" -- timeout 10 bash -c "exec 3<>/dev/tcp/github.com/443" >/dev/null 2>&1 ||
    die "Container erreicht das Internet nicht (DNS/Port 443) – var_ns prüfen."
  msg_ok "Internet (DNS, Ports 80/443) erreichbar"
}

isolate_container() {
  [[ "$FIREWALL" == "1" ]] || { msg_warn "Ohne Abschottung (var_firewall=0)"; return; }
  local dns
  measure_before "$CTID"
  # The container is brand new here, so its resolv.conf can be trusted
  dns="$(pct exec "$CTID" -- awk '$1 == "nameserver" && $2 !~ /:/ {print $2}' /etc/resolv.conf)"
  write_firewall "$CTID" "$WAIDTRACK_TRUSTED_PROXIES" "$dns" "$WAIDTRACK_PORT" "$([[ "$CT_IP" == dhcp ]] && echo 0 || echo 1)"
  verify_isolation "$CTID"
}

# Existing container: nothing is read from inside, it might already be compromised.
firewall_from_host() {
  local ctid="${1:-}" conf net0 dns ipfilter=1
  [[ "$ctid" =~ ^[0-9]+$ ]] || die "Aufruf: … firewall <CTID>"
  conf="$(pct config "$ctid")" || die "Container $ctid existiert nicht."
  require_firewall
  net0="$(sed -n 's/^net0: //p' <<<"$conf")"
  dns="${var_ns:-$(sed -n 's/^nameserver: //p' <<<"$conf")}"
  [[ -n "$dns" ]] || die "DNS-Server des Containers angeben: var_ns=<IP>"
  [[ "$net0" == *ip=dhcp* ]] && ipfilter=0
  measure_before "$ctid"
  write_firewall "$ctid" "${var_trusted_proxies:-}" "$dns" "${var_port:-8080}" "$ipfilter"
  if [[ "$net0" != *firewall=1* ]]; then
    pct set "$ctid" --net0 "$(sed 's/,firewall=0//' <<<"$net0"),firewall=1"
    msg_ok "Firewall an der Netzwerkkarte eingeschaltet"
  fi
  verify_isolation "$ctid"
}

run_install() {
  push_code_to_ct "$CTID"
  msg_info "Installiere WaidTrack im Container (dauert einige Minuten) …"
  pct exec "$CTID" -- env \
    "WAIDTRACK_PORT=$WAIDTRACK_PORT" \
    "WAIDTRACK_PUBLIC_URL=$WAIDTRACK_PUBLIC_URL" \
    "WAIDTRACK_TRUSTED_PROXIES=${WAIDTRACK_TRUSTED_PROXIES:-127.0.0.1}" \
    WAIDTRACK_SKIP_FETCH=1 \
    bash "$APP_DIR/deploy/install.sh" </dev/null
  msg_ok "WaidTrack installiert ($CODE_VERSION)"
}

show_result() {
  local ip
  ip="$(pct exec "$CTID" -- hostname -I 2>/dev/null | awk '{print $1}')"
  echo
  msg_ok "${APP} ist bereit:  ${GN}http://${ip:-<container-ip>}:${WAIDTRACK_PORT}${CL}"
  echo "   Container:          $CTID ($CT_HOSTNAME)   –   Konsole: pct enter $CTID"
  echo "   Anmelden:           nur über HTTPS (Reverse Proxy) mit dem Link oben"
  echo "   Neuer Admin-Link:   pct exec $CTID -- waidtrack admin-link"
  echo "   Update:             denselben Befehl in der Container-Konsole erneut ausführen"
}

# ------------------------------------------------------------------------ update

update_from_host() {
  local ctid="${1:-}"
  [[ "$ctid" =~ ^[0-9]+$ ]] || die "Aufruf: … update <CTID>"
  pct status "$ctid" >/dev/null 2>&1 || die "Container $ctid existiert nicht."
  [[ "$(pct status "$ctid")" == *running* ]] || pct start "$ctid"
  pct exec "$ctid" -- test -f "$APP_DIR/deploy/update.sh" || die "Keine ${APP}-Installation in Container $ctid."
  msg_info "Sichere Datenbank …"
  pct exec "$ctid" -- bash "$APP_DIR/deploy/backup.sh" >/dev/null
  push_code_to_ct "$ctid"
  pct exec "$ctid" -- env WAIDTRACK_SKIP_FETCH=1 bash "$APP_DIR/deploy/update.sh" </dev/null
  msg_ok "Update von Container $ctid abgeschlossen ($CODE_VERSION)"
}

# Started inside the WaidTrack container (like the community scripts' update_script).
update_in_container() {
  [[ $EUID -eq 0 ]] || die "Bitte als root ausführen."
  msg_info "${APP}-Installation in $APP_DIR gefunden – führe Update aus"
  if interactive; then
    local answer
    read -rp "   Auf ${WAIDTRACK_REF} aktualisieren (vorher Backup)? [J/n]: " answer
    [[ "${answer,,}" =~ ^(n|nein)$ ]] && exit 0
  fi
  command -v curl >/dev/null 2>&1 || die "curl fehlt (apt-get install -y curl)."
  msg_info "Sichere Datenbank …"
  bash "$APP_DIR/deploy/backup.sh" >/dev/null
  local archive
  archive="$(build_archive)"
  CODE_VERSION="$(tar -xzOf "$archive" ./.waidtrack-version 2>/dev/null || echo unknown)"
  bash -c "$REPLACE_CODE_SNIPPET" _ "$APP_DIR" "$archive"
  WAIDTRACK_SKIP_FETCH=1 bash "$APP_DIR/deploy/update.sh" </dev/null
  msg_ok "Update abgeschlossen ($CODE_VERSION)"
}

# -------------------------------------------------------------------------- main

main() {
  local cmd="${1:-install}"
  CODE_VERSION="unknown"
  header
  case "$cmd" in
    -h | --help | help)
      if [[ -n "$SCRIPT_FILE" && -f "$SCRIPT_FILE" ]]; then
        sed -n '2,32p' "$SCRIPT_FILE"
      else
        echo "Siehe https://github.com/${GH_REPO}/blob/main/docs/INSTALL.md"
      fi
      return
      ;;
  esac
  if ! is_pve_host; then
    if [[ -f "$APP_DIR/deploy/update.sh" ]]; then
      update_in_container
      return
    fi
    die "Kein Proxmox-VE-Host (pct/pveam fehlen) und keine ${APP}-Installation gefunden."
  fi
  [[ $EUID -eq 0 ]] || die "Bitte als root auf dem Proxmox-Host ausführen."
  command -v pvesm >/dev/null 2>&1 || die "pvesm fehlt."
  command -v pvesh >/dev/null 2>&1 || die "pvesh fehlt."
  case "$cmd" in
    update)
      update_from_host "${2:-}"
      ;;
    firewall)
      firewall_from_host "${2:-}"
      ;;
    install)
      collect_settings
      ensure_template
      create_container
      isolate_container
      run_install
      show_result
      ;;
    *)
      die "Unbekannter Befehl: $cmd (install | update <CTID> | firewall <CTID>)"
      ;;
  esac
}

main "$@"
