# WaidTrack

Selbst gehostete Revierverwaltung für Jäger: Karte, Einrichtungen, Aufgaben, Strecke und Wind – für mehrere Benutzer.
Schwesterprojekt von [WaidLabel](https://github.com/rocksandclouds/WaidLabel).

**Stand 0.3.0:** Karte mit Reviergrenze (zeichnen, aus GPX/KML/GeoJSON oder in Bayern durch Antippen von Flurstücken) und Einrichtungen; Flurstücke und Gemarkungen für
Bayern einblendbar. Anmeldung mit 2FA, Rollen und Rechte, Verwaltung, Installer. Aufgaben, Strecke, Wind und die Anbindung an WaidLabel folgen.

## Installation auf Proxmox

```bash
bash -c "$(curl -fsSL https://raw.githubusercontent.com/rocksandclouds/WaidTrack/main/deploy/pve/waidtrack-lxc.sh)"
```

Reverse Proxy, CrowdSec, Update und Sicherung: [docs/INSTALL.md](docs/INSTALL.md)

Lizenz: [MIT](LICENSE)
