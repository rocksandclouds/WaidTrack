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

* Den Port 8080 des Containers am besten per Firewall nur für Traefik öffnen.
* Steht vor Traefik noch ein Proxy (z. B. Cloudflare), muss Traefik dessen `forwardedHeaders.trustedIPs` kennen.
* Fehlgeschlagene Anmeldungen beantwortet WaidTrack mit 401, bei Sperre mit 429. CrowdSec kann das aus den
  Zugriffslogs von Traefik auswerten. Im Journal (`journalctl -u waidtrack`) steht zusätzlich `login.failed user=… ip=…`.

## Update

Denselben Befehl in der Container-Konsole ausführen oder `bash /opt/waidtrack/deploy/update.sh` (sichert vorher).

## Sicherung

Täglich nach `/opt/waidtrack/data/backups`. Die Dateien enthalten auch die 2FA-Schlüssel, also vertraulich behandeln.
Zurückspielen: `systemctl stop waidtrack && waidtrack restore <datei> && waidtrack migrate && systemctl start waidtrack`
