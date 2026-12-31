import io
import sqlite3
import struct
import time
import zipfile

import numpy as np
import pytest
import shapely

from waidtrack import parcels

T = "/api/territories/1"
E, N = 600_000, 5_330_000
REFERENCE = np.array([[622795.048, 5330954.484], [500000.000, 5538630.703], [862155.029, 5260795.342]])


def box(col, row, size=100):
    # benachbarte Flurstücke mit 20 cm Lücke, wie in den echten Daten
    return shapely.box(E + col * size, N + row * size, E + (col + 1) * size - 0.2, N + (row + 1) * size - 0.2)


def geopackage(file, shapes):
    with sqlite3.connect(file) as db:
        db.execute("CREATE TABLE flurstuecksnaeherung (fid INTEGER PRIMARY KEY, geom BLOB, id INTEGER)")
        for i, shape in shapes.items():
            head = b"GP\0\x03" + struct.pack("<i4d", 25832, 0, 0, 0, 0)
            db.execute("INSERT INTO flurstuecksnaeherung (geom, id) VALUES (?, ?)", (head + shapely.to_wkb(shapely.MultiPolygon([shape])), i))


def lonlat(shape):
    return parcels._coordinates(shapely.MultiPolygon([shapely.transform(shape, parcels.to_lonlat)]))


def hectares(boundary):
    return sum(shapely.Polygon(parcels.to_utm(np.array(p[0])), [parcels.to_utm(np.array(h)) for h in p[1:]]).area for p in boundary) / 10_000


@pytest.fixture
def grid(app, tmp_path):
    """3 × 3 Flurstücke zu je einem Hektar, Nummer = 10 * Reihe + Spalte; die Mitte (11) fehlt im Datensatz"""
    geopackage(tmp_path / "q.gpkg", {10 * r + c: box(c, r) for r in range(3) for c in range(3) if (r, c) != (1, 1)})
    (tmp_path / "parcels").mkdir()
    parcels.convert(tmp_path / "q.gpkg", tmp_path / "parcels" / "09778.db")


def view(c, *size):
    w, s, e, n = shapely.transform(shapely.box(E - 5, N - 5, E + (size or [305])[0], N + 305), parcels.to_lonlat).bounds
    return c.get(f"{T}/parcels?west={w}&south={s}&east={e}&north={n}")


def test_coordinates():
    """Referenzwerte aus PROJ (EPSG:4258 → EPSG:25832)"""
    points = np.array([[10.65, 48.12], [9, 50], [13.8, 47.4]])
    assert np.abs(parcels.to_utm(points) - REFERENCE).max() < 0.001
    assert np.abs(parcels.to_lonlat(REFERENCE) - points).max() <= 1e-6


def test_view(admin, add_user, grid):
    boss = add_user("leiter", "Revierleiter")
    r = view(boss)
    assert r.headers["content-encoding"] == "gzip"
    assert sorted(p["id"] for p in r.json()) == [0, 1, 2, 10, 12, 20, 21, 22]
    assert sorted(p["id"] for p in view(boss, 50).json()) == [0, 10, 20]
    first = next(p for p in r.json() if p["id"] == 0)
    assert first["ha"] == pytest.approx(0.996, abs=0.001)
    assert shapely.Polygon(first["shape"][0][0]).contains(shapely.Point(first["point"]))
    assert view(add_user("jo")).status_code == 403


def test_merge(admin, add_user, grid):
    def merge(c, **body):
        return c.post(T + "/parcels/merge", json={"boundary": None, **body})

    two = merge(admin, add=[0, 1]).json()["boundary"]
    assert len(two) == 1 and len(two[0]) == 1  # Lücke geschlossen
    assert hectares(two) == pytest.approx(2, abs=0.02)
    one = merge(admin, boundary=two, remove=[1]).json()["boundary"]
    assert len(one) == 1 and hectares(one) == pytest.approx(1, abs=0.02)
    assert merge(admin, boundary=one, remove=[0]).json()["boundary"] is None

    # rundherum: die Lücke im Datensatz wird gefüllt, ein abgewähltes Flurstück bleibt ein Loch
    ring = merge(admin, add=[0, 1, 2, 10, 12, 20, 21, 22]).json()["boundary"]
    assert len(ring[0]) == 1 and hectares(ring) == pytest.approx(9, abs=0.05)
    # vorhandene Löcher (von Hand gezeichnet) bleiben
    drawn = lonlat(shapely.box(E - 50, N - 50, E + 350, N + 350).difference(box(1, 1)))
    assert len(merge(admin, boundary=drawn, add=[0]).json()["boundary"][0]) == 2

    # grob gezeichnet: Flurstücke, die mehr als zur Hälfte drin liegen
    rough = lonlat(shapely.box(E + 10, N + 10, E + 240, N + 90))
    snapped = merge(admin, boundary=rough, snap=True).json()["boundary"]
    assert len(snapped) == 1 and hectares(snapped) == pytest.approx(2, abs=0.02)
    assert merge(add_user("jo"), add=[0]).status_code == 403
    assert "neu geladen" in merge(admin, add=[999]).json()["detail"]
    assert merge(admin, boundary=lonlat(shapely.box(E + 5000, N, E + 5100, N + 100)), snap=True).status_code == 422
    assert merge(admin, boundary=[[[[100, 48], [101, 48], [101, 49], [100, 48]]]], add=[0]).status_code == 422


def test_untouched_boundary_when_nothing_is_loaded(admin):
    assert view(admin).json() == []
    assert admin.get("/api/admin/parcels").json() == {"loaded": [], "job": None}


def wait(c):
    for _ in range(100):
        job = c.get("/api/admin/parcels").json()["job"]
        if job["step"] in ("done", "failed"):
            return job
        time.sleep(0.05)
    raise AssertionError(job)


def test_load(admin, add_user, tmp_path, monkeypatch):
    geopackage(tmp_path / "q.gpkg", {1: box(0, 0)})
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as z:
        z.write(tmp_path / "q.gpkg", "09778.gpkg")
    asked = []

    def download(url, target):
        asked.append(url)
        target.write_bytes(data.getvalue())

    monkeypatch.setattr(parcels, "_job", None)
    monkeypatch.setattr(parcels, "_download", download)
    assert len(admin.get("/api/admin/parcels/districts").json()) == 96
    assert add_user("leiter", "Revierleiter").post("/api/admin/parcels/09778").status_code == 403
    assert admin.post("/api/admin/parcels/..%2Fwaidtrack").status_code in (404, 405)
    assert admin.post("/api/admin/parcels/12345").status_code == 404
    assert admin.post("/api/admin/parcels/09778").status_code == 202
    assert wait(admin)["step"] == "done"
    assert asked == [parcels.SOURCE + "/09778.gpkg.zip"]
    loaded = admin.get("/api/admin/parcels").json()["loaded"]
    assert [(d["name"], d["count"]) for d in loaded] == [("Unterallgäu (Landkreis)", 1)]
    assert [p["id"] for p in view(admin).json()] == [1]

    # kaputte Datei: Meldung, die alten Daten bleiben
    data.seek(0)
    data.truncate(100)
    admin.post("/api/admin/parcels/09778")
    assert wait(admin)["step"] == "failed"
    assert [p.name for p in (tmp_path / "parcels").iterdir()] == ["09778.db"]
    assert view(admin).json()
    assert admin.delete("/api/admin/parcels/09778").status_code == 204
    assert view(admin).json() == []


def test_only_one_download(admin, monkeypatch):
    monkeypatch.setattr(parcels, "_job", parcels.Job("09762", "Kaufbeuren (Stadt)"))
    r = admin.post("/api/admin/parcels/09778")
    assert (r.status_code, r.json()["detail"]) == (409, "Kaufbeuren (Stadt) wird gerade geladen")
