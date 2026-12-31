# Installation

## Container anlegen (auf dem Proxmox-Host)

```bash
bash -c "$(curl -fsSL https://raw.githubusercontent.com/rocksandclouds/WaidTrack/main/deploy/pve/waidtrack-lxc.sh)"
```

Der Installer fragt nach der öffentlichen Adresse und der IP von Traefik. Am Ende zeigt er einen Einmal-Link, mit dem du
das Passwort des Administrators (`admin`) festlegst. Danach richtest du die Zwei-Faktor-Anmeldung ein.

Neuer Link, auch wenn du dich ausgesperrt hast (entfernt die 2FA dieses Benutzers): `waidtrack admin-link`

## Einstellungen (`/opt/waidtrack/.env`, danach `systemctl restart waidtrack`)

| Variable | Bedeutung |
|---|---|
| `WAIDTRACK_PUBLIC_URL` | `https://revier.example.de`; Anfragen mit anderem Host werden abgelehnt |
| `WAIDTRACK_TRUSTED_PROXIES` | IP von Traefik (mit Komma getrennt, auch Netze). Nur diesen glaubt WaidTrack die Besucheradresse. Fehlt sie, teilen sich alle Besucher eine Login-Sperre. |
| `WAIDTRACK_PORT` | Standard 8080 |
| `WAIDTRACK_BACKUP_KEEP_DAYS` | Standard 14 |

## Traefik (dynamische Konfiguration)

Namen von EntryPoint, Resolver und CrowdSec-Middleware an deine Installation anpassen.

```yaml
http:
  routers:
    waidtrack:
      rule: Host(`revier.example.de`)
      entryPoints: [websecure]
      service: waidtrack
      middlewares: [crowdsec]
      tls:
        certResolver: letsencrypt
  services:
    waidtrack:
      loadBalancer:
        servers:
          - url: http://192.168.1.50:8080
        healthCheck:
          path: /api/health
```

* Port 8080 des Containers ist nur für die beim Installieren angegebene Traefik-IP offen (siehe Abschottung).
* Steht vor Traefik noch ein Proxy (z. B. Cloudflare), muss Traefik dessen `forwardedHeaders.trustedIPs` kennen.
* Fehlgeschlagene Anmeldungen beantwortet WaidTrack mit 401, bei Sperre mit 429. CrowdSec kann das aus den
  Zugriffslogs von Traefik auswerten. Im Journal (`journalctl -u waidtrack`) steht zusätzlich `login.failed user=… ip=…`.

## Abschottung des Containers

Ziel: Wer die App oder den ganzen Container übernimmt, kommt trotzdem nicht ins LAN, auf PVE-Hosts oder andere Container.
Die Regeln liegen in der **Proxmox-Firewall** (`/etc/pve/firewall/<CTID>.fw`), also außerhalb des Containers.

| Richtung | Erlaubt |
|---|---|
| eingehend | nur Traefik auf den App-Port |
| ausgehend | DNS zu den eingetragenen Servern, TCP 80/443 ins Internet (Wetter, Updates); private Netze und IPv6 gesperrt |

* **Voraussetzung:** Datacenter → Firewall → Options → Firewall = Ja. Sonst erzeugt Proxmox gar keine Regeln; der Installer
  bricht dann ab. Achtung: Das Einschalten sperrt auch den Eingang der PVE-Hosts. Zugriff auf Port 8006/22 hat danach nur
  das lokale Netz der Hosts und die IP-Gruppe `management`; andere Dienste der Hosts (z. B. NFS) brauchen eigene Regeln.
* Nimm eine feste IP. Nur dann verwirft Proxmox gefälschte Absenderadressen, und der DNS-Server kann außerhalb des LAN liegen.
* Der Installer prüft aus dem Container heraus, ob der Host wirklich gesperrt ist, und stoppt den Container sonst.
* Regeln erneuern (neue Traefik-IP, SSH-Freigabe entfernen), auf dem Host:

```bash
var_trusted_proxies=192.168.1.10 var_ns=9.9.9.9 bash -c "$(curl -fsSL https://raw.githubusercontent.com/rocksandclouds/WaidTrack/main/deploy/pve/waidtrack-lxc.sh)" -- firewall <CTID>
```

* Selbst prüfen (muss scheitern): `pct exec <CTID> -- timeout 3 bash -c '</dev/tcp/<IP im LAN>/<Port>'`

**Was bleibt:** Ein Angreifer im Container könnte Daten der App lesen und über Port 80/443 mit dem Internet sprechen. Und ein LXC teilt
sich den Kernel mit dem Host: Gegen eine Kernel-Lücke hilft keine Firewall. Der Container ist deshalb unprivilegiert und der Dienst
läuft ohne Root mit eingeschränkten Systemaufrufen. `nesting=1` bleibt an, weil systemd diese Einschränkungen sonst nicht einrichten kann.
Noch stärker trennt nur eine VM; dort läuft `deploy/install.sh` genauso.

## Update

Denselben Befehl in der Container-Konsole ausführen oder `bash /opt/waidtrack/deploy/update.sh` (sichert vorher).

## Sicherung

Täglich nach `/opt/waidtrack/data/backups`. Die Dateien enthalten auch die 2FA-Schlüssel, also vertraulich behandeln.

Fotos der Strecke liegen in `/opt/waidtrack/data/photos` und sind **nicht** in dieser Sicherung. Sie sichert nur ein Backup des ganzen
Containers (Proxmox) oder eine Kopie des Ordners.
Zurückspielen: `systemctl stop waidtrack && waidtrack restore <datei> && waidtrack migrate && systemctl start waidtrack`
Geladene Flurstücke (`data/parcels`) sind nicht dabei; sie lassen sich unter Verwaltung → Einstellungen neu laden.
