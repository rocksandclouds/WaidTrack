# CLAUDE.md – WaidTrack

Leitfaden für Claude-Code-Sitzungen. **Bei Änderungen an Architektur, Datenmodell oder
Konventionen diese Datei mit aktualisieren.**

## Was ist WaidTrack?

Selbst gehostete Web-App fürs Jagdrevier: Karte mit Reviergrenzen, Einrichtungen (mit Aufgaben), Strecke und Wind.
Mehrere Benutzer; **öffentlich erreichbar** über Traefik + CrowdSec. Betrieb in **einem** LXC (Debian 12/13) auf Proxmox.
Oberfläche deutsch. Schwesterprojekt: [WaidLabel](https://github.com/rocksandclouds/WaidLabel) (Etiketten, Lager),
Aufbau und Bezeichnungen orientieren sich daran.

## Stand und Plan

1. ✅ Grundgerüst, Anmeldung, Rollen/Rechte, Installer (0.1.0)
2. ✅ Karte: Reviergrenzen (zeichnen, GPX/KML/GeoJSON importieren), Einrichtungen (0.2.0)
   Flurstücke an- und abwählen (0.3.0)
3. ✅ Aufgaben je Einrichtung mit Material/Werkzeug, Zuständigen, Fälligkeit (0.4.0)
4. ✅ Strecke: Fotos (GPS aus EXIF, Pin von Hand änderbar, „Mein Standort“), Einrichtung/Schussposition, Fundort, Freigabe (0.5.0)
5. ✅ Wind: Open-Meteo, No-Go-Sektoren je Ansitz, Zeitregler (0.6.0)
6. API für WaidLabel und Import dort
7. Offline-Erfassung (PWA)

## Entscheidungen

| Thema | Entscheidung | Grund |
|---|---|---|
| Backend | Python ≥ 3.11, FastAPI, SQLAlchemy 2, Alembic, SQLite (WAL) | wie WaidLabel |
| Frontend | Svelte 5 (Runes) + Vite + Bootstrap-SCSS, eigener Hash-Router; kein niimblue | wie WaidLabel, ohne Druck |
| Farben/Schrift | `app.scss` aus WaidLabel (`--wl-*`), eigene Klassen `wt-*`; Josefin Sans für den Schriftzug | Familie |
| Reviere | Datenmodell für mehrere (`territories`), Oberfläche zeigt das erste (`session.territory`) | Wunsch Nutzer |
| Gemeinsam/privat | Einrichtungen, Aufgaben, Grenzen gehören dem Revier; Strecke und WaidLabel-Anbindung dem Benutzer. Strecke ist privat und je Benutzer als Ganzes freigebbar (`harvest_shares`), einzelne Stücke ausnehmbar (`private`). Administratoren sehen alles, der Revierleiter nur Freigegebenes; ändern nur der Besitzer. Einziges Tor: `_visible` in `routes_harvest.py` | Wunsch Nutzer |
| Rechte | Rolle je Benutzer und Revier (`memberships`), Rollen in der DB änderbar, Rechte-Schlüssel fest in `permissions.py`. `users.is_admin` = Systemverwaltung + alle Rechte. Kein Rollenrecht zum Lesen fremder Strecken | Wunsch Nutzer |
| Karte | Leaflet + Geoman (Grenze zeichnen), eigener Chunk, erst mit `pages/MapPage.svelte` geladen (`core/map.ts`). Luftbild Bayern/Esri/OSM/OpenTopoMap, dazu WMS der BVV (CC BY 4.0): Flurstücke (ab Zoom 16) und Gemarkungen. Reviergrenzen gibt es in Bayern nicht als offene Daten (nur über die Untere Jagdbehörde) | |
| Reviergrenze | `territories.boundary` = Koordinaten eines GeoJSON-MultiPolygons `[lon, lat]`, Import im Browser (`core/geo.ts`), max. 20.000 Punkte | |
| Flurstücke | Amtliche Flächen sind in Bayern nicht frei (nur Kartenbild). `parcels.py` lädt je Landkreis die „Flurstücksnäherung Bayern“ (Minonexus, CC BY 4.0, Namensnennung nötig, nicht amtlich) nach `data/parcels/<kreis>.db` (UTM 32, auf 0,5 m vereinfacht, nicht in der Sicherung). Dazu die Art aus der amtlichen „Tatsächlichen Nutzung“ (BVV, Shape je Kreis): Gruppen `KINDS`, Mehrheit der Fläche; Straßen nur, wenn sie überwiegend an Bebauung grenzen. Nur Admins laden. `merge` verrechnet mit shapely, gespeichert wird erst über `PUT /boundary` | in Siebnach 98 % Deckung mit der amtlichen Gemarkung |
| Einrichtungen | Arten in `schemas.FacilityKind` und `core/facilities.ts` (eigene Symbole, Farbgruppe); `stand` = Ansitz (Wind). Kein Erdsitz (Wunsch Nutzer) | |
| Fotos | Browser liest EXIF (exifr), verkleinert auf rund 2 MB (`core/photo.ts`) und lädt JPEG roh hoch; der Server prüft nach und entfernt Metadaten (`photos.py`). Dateien in `data/photos`, nicht in der DB-Sicherung; gelöschte erst nach `backup_keep_days` entfernt | Zielwert Nutzer |
| Wind | Open-Meteo `icon_seamless` (48 h ICON-D2, danach ICON-EU), Abruf über den Server (`wind.py`: 15 min Zwischenspeicher, Ort auf 0,01° gerundet, bei Ausfall bis 6 h alte Werte). `facilities.no_go` = 16 Sektoren, **woher** der Wind kommt; Bewertung nur im Browser (`core/wind.ts`: passt, grenzwertig bei < 15° Abstand oder < 5 km/h, No-Go). Windy: 990 €/Jahr, Testzugang liefert verfälschte Werte. Raster ~2 km: keine Hangwinde | kostenlos für private Nutzung (Quellenangabe nötig) |
| WaidLabel | WaidTrack stellt eine **nur lesende** API bereit, WaidLabel holt ab (Server zu Server, Token je Benutzer, feste Fremd-ID je Stück). Feldnamen wie WaidLabel `animals`: species, sex, animal_type, harvested_on, hunter, place, dressed_weight_g, lat/lon. place = Einrichtung, lat/lon = Fundort | WaidTrack führt die Strecke |

## Sicherheit (nicht aufweichen)

* Jede Route hängt an `SignedIn`, `Current`, `Admin` oder `territory_access(recht)` aus `web/deps.py`.
  `tests/test_admin.py::test_every_route_is_protected` prüft das; neue Router dort eintragen.
  Revierdaten immer unter `/api/territories/{territory_id}/…` und Abfragen auf dieses Revier einschränken; fremd = 404.
* `Current` sperrt, solange die 2FA-Pflicht offen ist (Setting `require_totp`: all/admins/none, Standard all).
* Passwörter argon2id (max. 2 gleichzeitig, 64 MB je Prüfung), 2FA TOTP (Code gilt einmal) + 10 Wiederherstellungscodes.
* Sitzungen, Links und Wiederherstellungscodes nur als SHA-256 in der DB. Das TOTP-Geheimnis liegt im Klartext: Sicherungen vertraulich behandeln.
* Cookie `__Host-waidtrack`: Secure, HttpOnly, SameSite=Strict. Ohne HTTPS keine Anmeldung (außer localhost).
* CSRF: jede schreibende Anfrage braucht `X-WaidTrack: 1` (macht `core/api.ts`).
* Login-Sperre in `security.begin_attempt` (Benutzer+Netz 5/15 min, Netz 20/15 min, Benutzer 50/h); zählt vor der Prüfung.
* `WAIDTRACK_TRUSTED_PROXIES` nie `*` (WaidLabel macht das!): sonst umgeht ein gefälschtes X-Forwarded-For die Sperre.
* `GET /api/auth/me` liefert ohne Anmeldung `null` statt 401, damit CrowdSec normale Besucher nicht sperrt; Fehlversuche liefern 401.
* Kein offenes „erster Benutzer wird Admin“: Einmal-Link über `waidtrack admin-link` (Token hinter `#`, nie in Logs).
* CSP in `web/middleware.py`: neue Kartenserver dort bei `TILES` ergänzen. Referrer-Policy nicht auf no-referrer (OSM verlangt Referer).
* **Ein übernommener Container darf nicht ins LAN, auf PVE-Hosts oder andere Container kommen** (Vorgabe Nutzer). Regeln in der
  Proxmox-Firewall durch `deploy/pve/waidtrack-lxc.sh` (`write_firewall`, `verify_isolation`), nie im Container. Ausgehend nur DNS und
  TCP 80/443 ins Internet über IPv4: neue Funktionen dürfen keine LAN-Ziele brauchen (WaidLabel holt ab, WaidTrack ruft nie an).
  Host-Skripte dürfen Angaben aus einem bestehenden Container nicht vertrauen.
* systemd-Unit ist eng (SystemCallFilter, ProtectSystem=strict …): nach Änderungen den Dienst wirklich starten.
* Das Repo ist öffentlich: auch in Tests nichts, was wie ein Schlüssel aussieht (GitHub Secret Scanning meldet es).
* Heikles in `security.audit` protokollieren, nie Passwörter oder Token.

## Datenmodell (`waidtrack/models.py`)

`users`, `recovery_codes`, `sessions`, `password_links` (Einladung/Zurücksetzen, 72 h, einmalig), `login_failures`, `audit_log`,
`territories` (boundary), `facilities` (territory, kind, name, lat/lon, note, no_go), `tasks` (facility oder ganzes Revier, items als JSON, due_on, assignee, done_at/done_by; Einrichtung löschen löscht ihre Aufgaben), `harvest` (uid = feste Fremd-ID für WaidLabel, owner, place = Name der Einrichtung als Kopie, shot_lat/lon, lat/lon = Fundort), `harvest_photos`, `harvest_shares`, `roles` (permissions als JSON), `memberships` (user, territory, role), `settings`.
Benutzer mit Strecke sind nicht löschbar (409), nur deaktivierbar.
Zeiten: Typ `UTC` (in der DB ohne Zeitzone, in Python mit).

**Migrationen:** 0.1.0 ist installiert, also nur neue Revisionen, mit Test. `territories` nie per batch neu bauen (Mitgliedschaften hängen per CASCADE daran). `waidtrack init` = migrate + seed (nur leere Bereiche).

## Struktur

```
waidtrack/       config, db, models, schemas, permissions, security, seed, backup, parcels, photos, wind, cli, migrations/, districts.csv
  web/           app, middleware, deps, routes_{auth,admin,territory,tasks,harvest}.py, dist/ (gebaut, nicht im Git)
frontend/src/    core/ (api, session, router, theme, toasts, types), components/, pages/
deploy/          install.sh (idempotent = Update), update.sh, backup.sh, build-frontend.sh, systemd/, pve/waidtrack-lxc.sh
docs/INSTALL.md  Installation, Traefik, CrowdSec
```

## Entwickeln und Testen

* `python3 -m venv .venv && .venv/bin/pip install -e '.[dev]'`
* `bash tests/run.sh` (Dateien parallel), `.venv/bin/pyflakes waidtrack tests`
* `cd frontend && npm ci && npm run check && npm test && npm run build` (Node portabel in `.node/`, siehe build-frontend.sh)
* Ausprobieren: `waidtrack init && waidtrack admin-link && waidtrack serve`, dann `http://localhost:8080` (localhost darf Secure-Cookies)

Version in `waidtrack/__init__.py`, `pyproject.toml`, `frontend/package.json` gleich halten; Änderungen in `CHANGELOG.md`.
