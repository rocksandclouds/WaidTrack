# WaidTrack

Selbst gehostete Revierverwaltung für Jäger: Karte, Einrichtungen, Aufgaben, Strecke und Wind – für mehrere Benutzer.
Schwesterprojekt von [WaidLabel](https://github.com/rocksandclouds/WaidLabel).

**Stand 0.5.0:** Karte mit Reviergrenze (zeichnen, aus GPX/KML/GeoJSON oder in Bayern durch Antippen von Flurstücken) und Einrichtungen; Flurstücke und Gemarkungen für
Bayern einblendbar. Anmeldung mit 2FA, Rollen und Rechte, Verwaltung, Installer. Aufgaben mit Material, Werkzeug und Packliste. Strecke mit Fotos, Fundort und Freigabe.
Wind und die Anbindung an WaidLabel folgen.

## Installation auf Proxmox

```bash
bash -c "$(curl -fsSL https://raw.githubusercontent.com/rocksandclouds/WaidTrack/main/deploy/pve/waidtrack-lxc.sh)"
```

Reverse Proxy, CrowdSec, Update und Sicherung: [docs/INSTALL.md](docs/INSTALL.md)

Lizenz: [MIT](LICENSE)
