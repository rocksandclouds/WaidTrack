"""Flurstücke zum An- und Abwählen der Reviergrenze.

Bayern gibt Flurstücke frei nur als Kartenbild heraus. Die „Flurstücksnäherung Bayern“ (Minonexus GmbH, CC BY 4.0)
hat daraus Flächen gerechnet: nicht amtlich, ohne Flurstücksnummern. Je Landkreis wird sie auf Wunsch des
Administrators geladen und als eigene SQLite-Datei abgelegt (neu ladbar, deshalb nicht in der Sicherung).
Die Art (Wohnen, Hofstelle …) kommt aus der amtlichen „Tatsächlichen Nutzung“ (BVV, CC BY 4.0).
Geometrien liegen als WKB in UTM 32 (Meter), nach außen gehen Längen- und Breitengrade.
"""

import csv
import json
import logging
import shutil
import sqlite3
import threading
import urllib.request
import zipfile
from collections.abc import Iterable
from contextlib import closing
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path

import numpy as np
import shapefile
import shapely
from shapely import MultiPolygon, Polygon

from .config import get_settings

log = logging.getLogger(__name__)

SOURCE = "https://data.minonexus.com/flurstuecksnaeherung-bayern"
LAND_USE = "https://download1.bayernwolke.de/a/tn/lkr"
MAX_DOWNLOAD = 600_000_000
MAX_UNPACKED = 3_000_000_000
# mehr zeigt die Karte nicht auf einmal
MAX_SHOWN = 10_000
MAX_SNAPPED = 20_000
MAX_POINTS = 20_000
# Toleranzen in Metern: Anzeige/Ablage, Lücken zwischen Flurstücken, dünne Reste nach dem Abziehen
SIMPLIFY, GAP, SLIVER = 0.5, 1.0, 0.5


# Nutzungsart der Vermessungsverwaltung → Gruppe zum Abwählen; alles andere (Wald, Feld, Wasser …) bleibt ohne
KINDS = {
    "Wohnbaufläche": "home",
    "Fläche gemischter Nutzung": "farm",
    "Industrie- und Gewerbefläche": "public",
    "Fläche besonderer funktionaler Prägung": "public",
    "Friedhof": "public",
    "Straßenverkehr": "street",
    "Weg": "street",
    "Platz": "street",
}
BUILT = ("home", "farm", "public")


class ParcelError(ValueError):
    """Meldung für den Benutzer"""


# ------------------------------------------------------------------ Koordinaten (UTM 32, GRS 80)

_N = 1 / 298.257222101 / (2 - 1 / 298.257222101)
_A = 6378137 / (1 + _N) * (1 + _N**2 / 4 + _N**4 / 64) * 0.9996
_E = 2 * np.sqrt(_N) / (1 + _N)
_ALPHA = (_N / 2 - 2 * _N**2 / 3 + 5 * _N**3 / 16, 13 * _N**2 / 48 - 3 * _N**3 / 5, 61 * _N**3 / 240)
_BETA = (_N / 2 - 2 * _N**2 / 3 + 37 * _N**3 / 96, _N**2 / 48 + _N**3 / 15, 17 * _N**3 / 480)
_DELTA = (2 * _N - 2 * _N**2 / 3 - 2 * _N**3, 7 * _N**2 / 3 - 8 * _N**3 / 5, 56 * _N**3 / 15)


def to_utm(lonlat: np.ndarray) -> np.ndarray:
    lam, phi = np.radians(lonlat[:, 0] - 9), np.radians(lonlat[:, 1])
    t = np.sinh(np.arctanh(np.sin(phi)) - _E * np.arctanh(_E * np.sin(phi)))
    xi, eta = np.arctan2(t, np.cos(lam)), np.arcsinh(np.sin(lam) / np.hypot(t, np.cos(lam)))
    x, y = eta.copy(), xi.copy()
    for j, a in enumerate(_ALPHA, 1):
        x += a * np.cos(2 * j * xi) * np.sinh(2 * j * eta)
        y += a * np.sin(2 * j * xi) * np.cosh(2 * j * eta)
    return np.column_stack([500_000 + _A * x, _A * y])


def to_lonlat(utm: np.ndarray) -> np.ndarray:
    xi, eta = utm[:, 1] / _A, (utm[:, 0] - 500_000) / _A
    x, e = xi.copy(), eta.copy()
    for j, b in enumerate(_BETA, 1):
        x -= b * np.sin(2 * j * xi) * np.cosh(2 * j * eta)
        e -= b * np.cos(2 * j * xi) * np.sinh(2 * j * eta)
    chi = np.arcsin(np.sin(x) / np.cosh(e))
    phi = chi + sum(d * np.sin(2 * j * chi) for j, d in enumerate(_DELTA, 1))
    # 6 Nachkommastellen, ca. 10 cm
    return np.round(np.column_stack([9 + np.degrees(np.arctan2(np.sinh(e), np.cos(x))), np.degrees(phi)]), 6)


def _coordinates(geometry) -> list:
    """GeoJSON-Koordinaten eines MultiPolygons"""
    parts = shapely.get_parts(geometry)
    return [[shapely.get_coordinates(ring).tolist() for ring in shapely.get_rings(p)] for p in parts]


def _polygons(geometry) -> MultiPolygon:
    """Nur die Flächen (beim Schneiden bleiben auch Linien und Punkte übrig)"""
    parts = shapely.get_parts(geometry, return_index=False)
    flat = [q for p in parts for q in (p.geoms if hasattr(p, "geoms") else [p])]
    return MultiPolygon([p for p in flat if isinstance(p, Polygon) and not p.is_empty])


# ------------------------------------------------------------------ Landkreise


@dataclass(frozen=True)
class District:
    key: str
    name: str


@lru_cache
def districts() -> dict[str, District]:
    with open(Path(__file__).with_name("districts.csv"), encoding="utf-8", newline="") as f:
        rows = [(r["kreis"], f"{r['name']} ({r['art']})") for r in csv.DictReader(f)]
    return {k: District(k, n) for k, n in sorted(rows, key=lambda r: r[1])}


def _dir() -> Path:
    return get_settings().data_dir / "parcels"


def _file(key: str) -> Path:
    # nur bekannte Schlüssel: der Name kommt aus der Adresse der Anfrage
    if key not in districts():
        raise ParcelError("Unbekannter Landkreis")
    return _dir() / f"{key}.db"


def _open(file: Path) -> sqlite3.Connection:
    db = sqlite3.connect(f"{file.resolve().as_uri()}?mode=ro", uri=True)
    db.execute("PRAGMA trusted_schema=OFF")
    return db


def _has_kinds(db: sqlite3.Connection) -> bool:
    """Bis 0.3.1 geladene Dateien kennen die Art noch nicht"""
    return any(row[1] == "kind" for row in db.execute("PRAGMA table_info(parcels)"))


def _loaded() -> list[Path]:
    return [f for key in districts() if (f := _file(key)).is_file()]


def loaded() -> list[dict]:
    result = []
    for f in _loaded():
        with closing(_open(f)) as db:
            outdated = not _has_kinds(db)
            count, at = db.execute("SELECT count, loaded_at FROM meta").fetchone()
        result.append({"key": f.stem, "name": districts()[f.stem].name, "count": count, "loaded_at": at, "bytes": f.stat().st_size, "outdated": outdated})
    return result


def remove(key: str) -> None:
    _file(key).unlink(missing_ok=True)


# ------------------------------------------------------------------ Laden


@dataclass(frozen=True)
class Job:
    key: str
    name: str
    step: str = "download"  # download | convert | done | failed
    percent: int = 0
    error: str = ""

    @property
    def running(self) -> bool:
        return self.step in ("download", "convert")


_lock = threading.Lock()
_job: Job | None = None


def job() -> Job | None:
    return _job


def _progress(**changes) -> None:
    global _job
    _job = replace(_job, **changes)


def start(key: str) -> None:
    """Landkreis im Hintergrund laden; immer nur einer gleichzeitig"""
    global _job
    _file(key)
    with _lock:
        if _job and _job.running:
            raise ParcelError(f"{_job.name} wird gerade geladen")
        _job = Job(key, districts()[key].name)
    threading.Thread(target=_run, args=(key,), daemon=True, name="parcels").start()


def _run(key: str) -> None:
    tmp = _dir() / "tmp"
    try:
        shutil.rmtree(tmp, ignore_errors=True)
        tmp.mkdir(parents=True)
        archive = tmp / "download.zip"
        _download(f"{SOURCE}/{key}.gpkg.zip", archive)
        _progress(step="convert", percent=0)
        source = tmp / "source.gpkg"
        with zipfile.ZipFile(archive) as z:
            if z.getinfo(f"{key}.gpkg").file_size > MAX_UNPACKED:
                raise ParcelError("Die Datei ist unerwartet groß")
            with z.open(f"{key}.gpkg") as src, open(source, "wb") as dst:
                shutil.copyfileobj(src, dst, 1 << 20)
        archive.unlink()
        _progress(step="download", percent=0)
        _download(f"{LAND_USE}/tn_{key}.zip", archive)
        _progress(step="convert", percent=0)
        with zipfile.ZipFile(archive) as z:
            for part in ("shp", "shx", "dbf"):
                if z.getinfo(f"Nutzung.{part}").file_size > MAX_UNPACKED:
                    raise ParcelError("Die Datei ist unerwartet groß")
                with z.open(f"Nutzung.{part}") as src, open(tmp / f"use.{part}", "wb") as dst:
                    shutil.copyfileobj(src, dst, 1 << 20)
        convert(source, tmp / "use", tmp / "new.db", lambda p: _progress(percent=p))
        (tmp / "new.db").replace(_file(key))
        _progress(step="done", percent=100)
    except ParcelError as e:
        _progress(step="failed", error=str(e))
    except Exception as e:
        log.exception("Flurstücke %s", key)
        network = isinstance(e, OSError) and not isinstance(e, (FileNotFoundError, PermissionError))
        _progress(step="failed", error="Laden fehlgeschlagen – bitte später noch einmal versuchen" if network else "Die Datei konnte nicht gelesen werden")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _download(url: str, target: Path) -> None:
    # die Voreinstellung „Python-urllib“ weist der Server ab
    request = urllib.request.Request(url, headers={"User-Agent": "parcel-import/1.0"})
    with urllib.request.urlopen(request, timeout=30) as src, open(target, "wb") as dst:
        size = int(src.headers.get("Content-Length") or 0)
        if size > MAX_DOWNLOAD:
            raise ParcelError("Die Datei ist unerwartet groß")
        # ausgepackt etwa das 2,5-fache, dazu das Ergebnis
        if shutil.disk_usage(target.parent).free < size * 4.5 + 200_000_000:
            raise ParcelError("Zu wenig freier Speicherplatz")
        done = 0
        while chunk := src.read(1 << 20):
            done += len(chunk)
            if done > MAX_DOWNLOAD:
                raise ParcelError("Die Datei ist unerwartet groß")
            dst.write(chunk)
            if size:
                _progress(percent=min(99, done * 100 // size))
        if done < size:
            raise ConnectionError("Übertragung abgebrochen")


def _wkb(blob: bytes) -> bytes:
    """GeoPackage-Kopf (8 Byte + Umriss) vor dem WKB abschneiden"""
    return blob[8 + (0, 32, 48, 48, 64)[(blob[3] >> 1) & 7]:]


class LandUse:
    """Bebaute Flächen und Straßen eines Landkreises"""

    def __init__(self, file: Path):
        shapes, kinds = [], []
        with shapefile.Reader(str(file), encoding="utf-8") as reader:
            for i, record in enumerate(reader.iterRecords(fields=["nutzart"])):
                if kind := KINDS.get(record["nutzart"]):
                    shapes.append(shapely.geometry.shape(reader.shape(i).__geo_interface__))
                    kinds.append(kind)
        self.shapes = shapely.make_valid(np.array(shapes, dtype=object))
        self.kinds = np.array(kinds)
        self.tree = shapely.STRtree(self.shapes)

    def _shares(self, geoms: np.ndarray, kinds: Iterable[str]) -> list[np.ndarray]:
        """Anteil jeder Gruppe an den Flächen"""
        a, b = self.tree.query(geoms, predicate="intersects")
        covered = shapely.area(shapely.intersection(geoms[a], self.shapes[b])) / shapely.area(geoms)[a]
        return [np.bincount(a, covered * (self.kinds[b] == k), len(geoms)) for k in kinds]

    def classify(self, geoms: np.ndarray) -> list[str]:
        """Gruppe, die mehr als die Hälfte des Flurstücks ausmacht; Straßen nur innerorts"""
        if not len(self.kinds):
            return [""] * len(geoms)
        result = np.full(len(geoms), "", dtype="U10")
        for kind, share in zip((*BUILT, "street"), self._shares(geoms, (*BUILT, "street")), strict=True):
            result[share > 0.5] = kind
        streets = np.flatnonzero(result == "street")
        if len(streets):
            # innerorts: mehr als die Hälfte des Randes grenzt an bebaute Flächen
            edge = shapely.difference(shapely.buffer(geoms[streets], 3), geoms[streets])
            result[streets[sum(self._shares(edge, BUILT)) <= 0.5]] = ""
        return result.tolist()


def convert(source: Path, land_use: Path, target: Path, progress=lambda percent: None) -> None:
    """GeoPackage eines Landkreises in die eigene, kleinere Datei umrechnen"""
    use = LandUse(land_use)
    with closing(_open(source)) as src, closing(sqlite3.connect(target)) as dst:
        dst.executescript("""
            PRAGMA journal_mode=OFF; PRAGMA synchronous=OFF;
            CREATE TABLE meta (count INTEGER NOT NULL, loaded_at TEXT NOT NULL);
            CREATE TABLE parcels (id INTEGER PRIMARY KEY, x REAL NOT NULL, y REAL NOT NULL, kind TEXT NOT NULL, geom BLOB NOT NULL);
            CREATE VIRTUAL TABLE bounds USING rtree(id, x1, x2, y1, y2);
        """)
        total = src.execute("SELECT count(*) FROM flurstuecksnaeherung").fetchone()[0]
        rows = src.execute("SELECT id, geom FROM flurstuecksnaeherung WHERE geom IS NOT NULL")
        done = 0
        while batch := rows.fetchmany(5000):
            ids = [r[0] for r in batch]
            geoms = shapely.make_valid(shapely.simplify(shapely.from_wkb([_wkb(r[1]) for r in batch]), SIMPLIFY, preserve_topology=True))
            # ein Punkt sicher innerhalb, daran erkennt die Karte, ob das Flurstück im Revier liegt
            points = shapely.get_coordinates(shapely.point_on_surface(geoms)).tolist()
            dst.executemany("INSERT INTO parcels VALUES (?, ?, ?, ?, ?)", ((i, *p, k, g) for i, p, k, g in zip(ids, points, use.classify(geoms), shapely.to_wkb(geoms), strict=True)))
            dst.executemany("INSERT INTO bounds VALUES (?, ?, ?, ?, ?)", ((i, b[0], b[2], b[1], b[3]) for i, b in zip(ids, shapely.bounds(geoms).tolist(), strict=True)))
            done += len(batch)
            progress(min(99, done * 100 // max(total, 1)))
        if not done:
            raise ParcelError("Die Datei enthält keine Flurstücke")
        dst.execute("INSERT INTO meta VALUES (?, ?)", (done, datetime.now(timezone.utc).isoformat(timespec="seconds")))
        dst.commit()


# ------------------------------------------------------------------ Abfragen

IN_BOX = "FROM bounds b JOIN parcels p ON p.id = b.id WHERE b.x2 >= ? AND b.x1 <= ? AND b.y2 >= ? AND b.y1 <= ? LIMIT ?"


def _in_box(columns: str, box: Iterable[float], limit: int) -> list[tuple]:
    x1, y1, x2, y2 = box
    rows: list[tuple] = []
    for f in _loaded():
        with closing(_open(f)) as db:
            wanted = columns if _has_kinds(db) else columns.replace("p.kind", "''")
            rows += db.execute(f"SELECT {wanted} {IN_BOX}", (x1, x2, y1, y2, limit + 1 - len(rows))).fetchall()
        if len(rows) > limit:
            raise ParcelError("Zu viele Flurstücke – bitte näher heranzoomen")
    return rows


def in_view(west: float, south: float, east: float, north: float) -> list[dict]:
    corners = to_utm(np.array([(west, south), (west, north), (east, south), (east, north)]))
    rows = _in_box("p.id, p.x, p.y, p.geom, p.kind", [*corners.min(axis=0), *corners.max(axis=0)], MAX_SHOWN)
    if not rows:
        return []
    geoms = shapely.from_wkb([r[3] for r in rows])
    hectares = np.round(shapely.area(geoms) / 10_000, 4).tolist()
    points = to_lonlat(np.array([r[1:3] for r in rows])).tolist()
    shapes = shapely.transform(geoms, to_lonlat)
    return [{"id": r[0], "point": p, "ha": h, "kind": r[4], "shape": _coordinates(g)} for r, p, h, g in zip(rows, points, hectares, shapes, strict=True)]


def _by_id(ids: list[int]) -> np.ndarray:
    wanted = json.dumps(ids)
    found: list[bytes] = []
    for f in _loaded():
        with closing(_open(f)) as db:
            found += [r[0] for r in db.execute("SELECT geom FROM parcels WHERE id IN (SELECT value FROM json_each(?))", (wanted,))]
    if len(found) != len(set(ids)):
        raise ParcelError("Die Flurstücke wurden inzwischen neu geladen – bitte noch einmal auswählen")
    # vor 0.3.2 geladene Dateien enthalten vereinzelt ungültige Flächen
    return shapely.make_valid(shapely.from_wkb(found))


def _grow(geometry, distance: float):
    # spitze Verbindungen: Ecken bleiben Ecken
    return shapely.buffer(geometry, distance, join_style="mitre", mitre_limit=3)


def _fill_gaps(area, before) -> MultiPolygon:
    """Neue Löcher schließen, in denen kein Flurstück liegt (Lücken im Datensatz, niemand könnte sie antippen)"""
    old_holes = shapely.union_all([Polygon(r) for p in before.geoms for r in p.interiors])
    result = []
    for polygon in _polygons(area).geoms:
        keep = []
        for ring in polygon.interiors:
            hole = Polygon(ring)
            points = [r[:2] for r in _in_box("p.x, p.y", hole.bounds, MAX_SNAPPED)]
            known = points and shapely.contains_xy(hole, points).any()
            if known or shapely.area(shapely.intersection(hole, old_holes)) > hole.area / 2:
                keep.append(ring)
        result.append(Polygon(polygon.exterior, keep))
    return MultiPolygon(result)


def _area(boundary: list) -> MultiPolygon:
    area = MultiPolygon([(p[0], p[1:]) for p in boundary])
    west, south, east, north = area.bounds
    if west < 5 or east > 17 or south < 45 or north > 53:
        raise ParcelError("Flurstücke gibt es nur für Bayern")
    return _polygons(shapely.make_valid(shapely.transform(area, to_utm)))


def by_kind(boundary: list, kinds: list[str]) -> list[dict]:
    """Flurstücke dieser Gruppen, die in der Grenze liegen"""
    area = _area(boundary)
    if area.is_empty:
        return []
    rows = _in_box("p.id, p.x, p.y, p.geom, p.kind", area.bounds, MAX_SNAPPED)
    rows = [r for r in rows if r[4] in kinds]
    if not rows and any(d["outdated"] for d in loaded()):
        raise ParcelError("Die geladenen Flurstücke kennen die Art noch nicht – bitte den Landkreis neu laden (Verwaltung → Einstellungen)")
    if not rows:
        return []
    inside = shapely.contains_xy(area, [r[1:3] for r in rows])
    hectares = np.round(shapely.area(shapely.from_wkb([r[3] for r in rows])) / 10_000, 4).tolist()
    return [{"id": r[0], "ha": h, "kind": r[4]} for r, h, i in zip(rows, hectares, inside, strict=True) if i]


def merge(boundary: list | None, add: list[int], remove: list[int], snap: bool) -> list | None:
    """Flurstücke zur Grenze dazunehmen und abziehen.

    `snap` ersetzt die Grenze vorher durch alle Flurstücke, die zu mehr als der Hälfte darin liegen.
    """
    area = _area(boundary) if boundary else MultiPolygon()
    before = area
    if snap and not area.is_empty:
        geoms = shapely.make_valid(shapely.from_wkb([r[0] for r in _in_box("p.geom", area.bounds, MAX_SNAPPED)]))
        shapely.prepare(area)
        geoms = geoms[shapely.intersects(area, geoms)] if len(geoms) else geoms
        inside = shapely.area(shapely.intersection(geoms, area)) > shapely.area(geoms) / 2 if len(geoms) else []
        if not np.any(inside):
            raise ParcelError("In der Grenze liegen keine geladenen Flurstücke")
        area = shapely.union_all(geoms[inside])
        area = _grow(_grow(area, GAP), -GAP)
    if remove:
        # an der Grenze bleiben sonst hauchdünne Streifen stehen
        area = _grow(_grow(shapely.difference(area, shapely.union_all(_by_id(remove))), -SLIVER), SLIVER)
    if add:
        # Lücken zwischen benachbarten Flurstücken schließen
        area = _grow(_grow(shapely.union_all([area, *_by_id(add)]), GAP), -GAP)
    if snap or add:
        area = _fill_gaps(area, before)
    for tolerance in (SIMPLIFY, 1, 3, 10):
        result = _polygons(shapely.make_valid(shapely.simplify(area, tolerance)))
        if shapely.get_num_coordinates(result) <= MAX_POINTS:
            break
    result = _coordinates(shapely.transform(result, to_lonlat))
    return [p for p in result if len(p[0]) >= 4] or None
