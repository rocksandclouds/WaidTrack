# WaidTrack

Selbst gehostete Revierverwaltung für Jäger: Karte, Einrichtungen, Aufgaben, Strecke und Wind – für mehrere Benutzer.
Schwesterprojekt von [WaidLabel](https://github.com/rocksandclouds/WaidLabel).

**Stand 0.1.0:** Grundgerüst mit Anmeldung (Passwort + 2FA), Rollen und Rechten, Verwaltung und Installer.
Karte, Einrichtungen, Aufgaben, Strecke, Wind und die Anbindung an WaidLabel folgen.

## Installation auf Proxmox

```bash
bash -c "$(curl -fsSL https://raw.githubusercontent.com/rocksandclouds/WaidTrack/main/deploy/pve/waidtrack-lxc.sh)"
```

Reverse Proxy, CrowdSec, Update und Sicherung: [docs/INSTALL.md](docs/INSTALL.md)

Lizenz: [MIT](LICENSE)
