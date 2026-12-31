import sqlite3

T = "/api/territories/1"
SEAT = {"kind": "highseat", "name": "Eichenkanzel", "lat": 48.05, "lon": 11.05}
TASK = {
    "title": "Sprosse tauschen", "facility_id": None, "note": "dritte von unten", "due_on": "2027-03-01", "assignee_id": None,
    "items": [{"kind": "material", "name": "Rundholz", "amount": "1 m"}, {"kind": "tool", "name": "Säge", "amount": ""}],
}


def test_tasks(admin, add_user):
    jo, helper, guest = add_user("jo"), add_user("hilde", "Helfer"), add_user("gast", "Gast")
    seat = admin.post(T + "/facilities", json=SEAT).json()["id"]
    task = jo.post(T + "/tasks", json={**TASK, "facility_id": seat, "assignee_id": helper.user_id}).json()
    assert task == {**TASK, "id": task["id"], "facility_id": seat, "assignee_id": helper.user_id, "assignee_name": "Hilde", "done_at": None, "done_by_name": None}
    url = f"{T}/tasks/{task['id']}"
    assert guest.get(T + "/tasks").json() == [task]

    # Rechte: Helfer haken nur ab, Gäste lesen nur
    for c in (helper, guest):
        assert c.post(T + "/tasks", json=TASK).status_code == c.put(url, json=TASK).status_code == c.delete(url).status_code == 403
    assert guest.put(url + "/done", json={"done": True}).status_code == 403
    done = helper.put(url + "/done", json={"done": True}).json()
    assert done["done_by_name"] == "Hilde" and done["done_at"]
    assert jo.put(url + "/done", json={"done": True}).json() == done
    assert jo.get(T + "/tasks").json() == []
    assert jo.get(T + "/tasks?done=true").json() == [done]
    assert helper.put(url + "/done", json={"done": False}).json() == task

    assert jo.put(url, json={**TASK, "title": "Dach decken"}).json()["assignee_name"] is None
    assert jo.delete(url).status_code == 204
    assert jo.delete(url).status_code == 404
    assert admin.get("/api/admin/audit?limit=1").json()[0]["detail"] == "Dach decken"


def test_order_and_input(admin):
    for title, due in (("ohne", None), ("später", "2027-05-01"), ("bald", "2027-01-05")):
        assert admin.post(T + "/tasks", json={"title": title, "due_on": due}).status_code == 201
    assert [t["title"] for t in admin.get(T + "/tasks").json()] == ["bald", "später", "ohne"]
    for bad in (
        {"title": " "}, {"due_on": "morgen"}, {"facility_id": 99}, {"assignee_id": 99},
        {"items": [{"kind": "tier", "name": "Reh"}]}, {"items": [{"kind": "tool", "name": ""}]}, {"items": TASK["items"] * 26},
    ):
        assert admin.post(T + "/tasks", json={**TASK, **bad}).status_code == 422, bad


def test_other_territory(admin, add_user):
    from waidtrack.db import session_scope
    from waidtrack.models import Territory

    with session_scope() as db:
        db.add(Territory(name="Nachbarrevier"))
        db.commit()
    seat = admin.post("/api/territories/2/facilities", json=SEAT).json()["id"]
    other = admin.post("/api/territories/2/tasks", json=TASK).json()["id"]
    boss, stranger = add_user("leiter", "Revierleiter"), add_user("fremd", None)
    for r in (
        boss.get("/api/territories/2/tasks"), boss.get("/api/territories/2/members"), boss.post("/api/territories/2/tasks", json=TASK),
        boss.put(f"{T}/tasks/{other}", json=TASK), boss.put(f"{T}/tasks/{other}/done", json={"done": True}), boss.delete(f"{T}/tasks/{other}"),
        stranger.get(T + "/tasks"),
    ):
        assert r.status_code == 404
    assert boss.post(T + "/tasks", json={**TASK, "facility_id": seat}).status_code == 422
    assert boss.post(T + "/tasks", json={**TASK, "assignee_id": stranger.user_id}).status_code == 422
    assert [m["display_name"] for m in boss.get(T + "/members").json()] == ["Leiter", "chef"]


def test_deleting_people_and_facilities(admin, add_user):
    jo = add_user("jo")
    seat = admin.post(T + "/facilities", json=SEAT).json()["id"]
    kept = admin.post(T + "/tasks", json={**TASK, "assignee_id": jo.user_id}).json()["id"]
    admin.post(T + "/tasks", json={**TASK, "facility_id": seat})
    jo.put(f"{T}/tasks/{kept}/done", json={"done": True})
    assert admin.delete(f"/api/admin/users/{jo.user_id}").status_code == 204
    row = admin.get(T + "/tasks?done=true").json()[0]
    assert (row["id"], row["assignee_name"], row["done_by_name"]) == (kept, None, None)
    assert admin.delete(f"{T}/facilities/{seat}").status_code == 204
    assert admin.get(T + "/tasks").json() == []


def test_migration(tmp_path):
    from alembic.autogenerate import compare_metadata
    from alembic.migration import MigrationContext
    from sqlalchemy import create_engine

    from waidtrack.cli import upgrade
    from waidtrack.models import Base

    file = tmp_path / "alt.db"
    upgrade(f"sqlite:///{file}", "0002")
    with sqlite3.connect(file) as c:
        c.execute("INSERT INTO territories VALUES (1, 'Hochwald', '2026-12-31', '[]')")
        c.execute("INSERT INTO facilities VALUES (1, 1, 'ladder', 'Leiter', 48, 11, '', '2026-12-31')")
    upgrade(f"sqlite:///{file}")
    with sqlite3.connect(file) as c:
        assert c.execute("SELECT name FROM facilities").fetchall() == [("Leiter",)]
    with create_engine(f"sqlite:///{file}").connect() as c:
        assert compare_metadata(MigrationContext.configure(c), Base.metadata) == []
