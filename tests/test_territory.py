import sqlite3

import pytest

T = "/api/territories/1"
RING = [[11.0, 48.0], [11.1, 48.0], [11.1, 48.1], [11.0, 48.0]]
SEAT = {"kind": "highseat", "name": "Eichenkanzel", "lat": 48.05, "lon": 11.05, "note": "Leiter morsch", "no_go": [3, 4]}


def test_boundary(admin, add_user):
    jo, boss = add_user("jo"), add_user("leiter", "Revierleiter")
    assert jo.get(T).json() == {"id": 1, "name": "Mein Revier", "boundary": None}
    assert jo.put(T + "/boundary", json={"boundary": [[RING]]}).status_code == 403
    assert boss.put(T + "/boundary", json={"boundary": [[RING], [RING, RING]]}).status_code == 200
    assert jo.get(T).json()["boundary"] == [[RING], [RING, RING]]
    assert admin.get("/api/admin/audit?limit=1").json()[0]["action"] == "boundary.updated"
    assert boss.put(T + "/boundary", json={"boundary": None}).json()["boundary"] is None


@pytest.mark.parametrize("bad", [
    [], [[]], [[RING[:3]]], [[[*RING[:3], [11.0, 48.01]]]], [[[[4467000, 5333000]] * 4]], [[[[11, 48, 500]] * 4]],
    [[[[11.0, 48.0]] * 20001]],
])
def test_bad_boundary(admin, bad):
    assert admin.put(T + "/boundary", json={"boundary": bad}).status_code == 422


def test_facilities(admin, add_user):
    jo, boss = add_user("jo"), add_user("leiter", "Revierleiter")
    assert jo.post(T + "/facilities", json=SEAT).status_code == 403
    seat = boss.post(T + "/facilities", json=SEAT).json()
    assert seat == {"id": seat["id"], **SEAT}
    assert jo.get(T + "/facilities").json() == [seat]
    url = f"{T}/facilities/{seat['id']}"
    assert boss.put(url, json={**SEAT, "kind": "ladder", "lat": 48.06}).json()["lat"] == 48.06
    assert jo.delete(url).status_code == jo.put(url, json=SEAT).status_code == 403
    for bad in ({"kind": "erdsitz"}, {"name": " "}, {"lat": 91}, {"lon": None}):
        assert boss.post(T + "/facilities", json={**SEAT, **bad}).status_code == 422
    assert boss.delete(url).status_code == 204
    assert boss.delete(url).status_code == 404


def test_other_territories_are_closed(admin, add_user):
    from waidtrack.db import session_scope
    from waidtrack.models import Territory

    with session_scope() as db:
        db.add(Territory(name="Nachbarrevier"))
        db.commit()
    other = admin.post("/api/territories/2/facilities", json=SEAT).json()["id"]
    boss = add_user("leiter", "Revierleiter")
    for r in (
        boss.get("/api/territories/2"), boss.get("/api/territories/2/facilities"),
        boss.put("/api/territories/2/boundary", json={"boundary": None}),
        # fremde Einrichtung über das eigene Revier
        boss.put(f"{T}/facilities/{other}", json=SEAT), boss.delete(f"{T}/facilities/{other}"),
    ):
        assert r.status_code == 404
    assert boss.get(T + "/facilities").json() == []


def test_migration_keeps_data(tmp_path):
    from waidtrack.cli import upgrade

    file = tmp_path / "alt.db"
    upgrade(f"sqlite:///{file}", "0001")
    with sqlite3.connect(file) as c:
        c.executescript("""
            PRAGMA foreign_keys=ON;
            INSERT INTO territories VALUES (1, 'Hochwald', '2026-12-31');
            INSERT INTO roles VALUES (1, 'Jäger', '[]');
            INSERT INTO users VALUES (1, 'jo', 'Jo', 'x', 0, 1, NULL, 0, '2026-12-31', NULL);
            INSERT INTO memberships VALUES (1, 1, 1, 1);
        """)
    upgrade(f"sqlite:///{file}")
    with sqlite3.connect(file) as c:
        assert c.execute("SELECT name, boundary FROM territories").fetchall() == [("Hochwald", None)]
        assert c.execute("SELECT count(*) FROM memberships").fetchone() == (1,)
