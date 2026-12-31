import pytest
from conftest import PASSWORD, login
from fastapi import HTTPException
from fastapi.routing import APIRoute

from waidtrack.db import session_scope
from waidtrack.models import User, UserSession
from waidtrack.web import routes_admin, routes_auth, routes_harvest, routes_tasks, routes_territory
from waidtrack.web.deps import Auth, admin_auth, current_auth, signed_in, territory_access

PUBLIC = {
    "/api/health", "/api/auth/me", "/api/auth/login", "/api/auth/logout", "/api/auth/link", "/api/auth/link/accept",
}


def test_every_route_is_protected(app):
    """Neue Routen müssen eine Anmeldung verlangen oder hier bewusst eingetragen werden"""
    def calls(dep):
        yield dep.call
        for d in dep.dependencies:
            yield from calls(d)

    # neuere FastAPI-Versionen verschachteln eingebundene Router, deshalb die Router selbst prüfen
    routes = [r for m in (routes_auth, routes_admin, routes_territory, routes_tasks, routes_harvest) for r in m.router.routes]
    routes += [r for r in app.routes if isinstance(r, APIRoute)]
    documented = {p for p in app.openapi()["paths"] if p.startswith("/api/")}
    assert documented <= {r.path for r in routes}, "neuen Router hier eintragen"

    seen = 0
    for route in routes:
        path = route.path
        if not path.startswith("/api/"):
            continue
        seen += 1
        used = set(calls(route.dependant))
        if path.startswith("/api/admin/"):
            assert admin_auth in used, path
        elif path.startswith("/api/auth/"):
            assert path in PUBLIC or signed_in in used, path
        else:
            assert path in PUBLIC or current_auth in used, path
    assert seen > 20


def test_admin_area_is_closed(add_user, browser):
    jo = add_user("jo")
    assert jo.get("/api/admin/users").status_code == 403
    assert browser().get("/api/admin/users").status_code == 401


def test_territory_permissions(add_user):
    jo, guest, outsider = add_user("jo"), add_user("gast", "Gast"), add_user("fremd", None)
    mine = jo.get("/api/auth/me").json()["user"]["territories"]
    assert mine == [{
        "id": 1, "name": "Mein Revier", "role": "Jäger",
        "permissions": ["tasks.edit", "tasks.complete", "harvest.record"],
    }]
    assert outsider.get("/api/auth/me").json()["user"]["territories"] == []

    def check(client, permission=None, territory=1):
        with session_scope() as db:
            auth = Auth(user=db.get(User, client.user_id), session=UserSession())
            try:
                territory_access(permission)(territory, auth, db)
            except HTTPException as e:
                return e.status_code
            return 200

    assert check(jo) == check(jo, "tasks.edit") == check(guest) == 200
    assert check(jo, "facilities.edit") == check(guest, "tasks.edit") == 403
    assert check(outsider) == check(jo, None, 99) == 404
    with pytest.raises(RuntimeError):
        territory_access("gibt.es.nicht")


def test_change_role_and_deactivate(admin, add_user, browser):
    jo = add_user("jo")
    roles = {r["name"]: r["id"] for r in admin.get("/api/admin/roles").json()}
    body = {"display_name": "Jo", "memberships": [{"territory_id": 1, "role_id": roles["Gast"]}]}
    r = admin.put(f"/api/admin/users/{jo.user_id}", json=body)
    assert r.json()["memberships"] == body["memberships"]
    assert jo.get("/api/auth/me").json()["user"]["territories"][0]["role"] == "Gast"

    admin.put(f"/api/admin/users/{jo.user_id}", json={**body, "active": False})
    assert jo.get("/api/auth/me").json()["user"] is None
    assert login(browser(), "jo").status_code == 401


def test_last_admin_stays(admin, add_user):
    users = admin.get("/api/admin/users").json()
    chef = next(u for u in users if u["username"] == "chef")
    url = f"/api/admin/users/{chef['id']}"
    assert admin.put(url, json={"display_name": "Chef", "is_admin": False}).status_code == 409
    assert admin.delete(url).status_code == 409
    add_user("zweite", None, is_admin=True)
    assert admin.delete(url).status_code == 204


def test_user_validation(admin, add_user):
    add_user("jo")
    bad = [("jo", 409), ("JO", 409), ("mit leer", 422), ("x", 422)]
    for name, status in bad:
        assert admin.post("/api/admin/users", json={"username": name, "display_name": "X"}).status_code == status
    r = admin.post("/api/admin/users", json={
        "username": "neu", "display_name": "X", "memberships": [{"territory_id": 1, "role_id": 99}],
    })
    assert r.status_code == 404
    assert "neu" not in {u["username"] for u in admin.get("/api/admin/users").json()}


def test_reset_totp(admin, add_user, browser):
    jo = add_user("jo")
    assert admin.post(f"/api/admin/users/{jo.user_id}/reset-totp").status_code == 204
    assert jo.get("/api/auth/me").json()["user"] is None
    assert login(browser(), "jo", PASSWORD).status_code == 200


def test_roles(admin, add_user):
    r = admin.post("/api/admin/roles", json={"name": "Wegebau", "permissions": ["tasks.complete", "tasks.edit"]})
    assert r.status_code == 201 and r.json()["permissions"] == ["tasks.edit", "tasks.complete"]
    url = f"/api/admin/roles/{r.json()['id']}"
    assert admin.put(url, json={"name": "Jäger", "permissions": []}).status_code == 409
    assert admin.put(url, json={"name": "Wege", "permissions": ["alles"]}).status_code == 422
    jo = add_user("jo", "Wegebau")
    assert admin.delete(url).status_code == 409
    admin.delete(f"/api/admin/users/{jo.user_id}")
    assert admin.delete(url).status_code == 204


def test_settings_territory_audit(admin):
    assert admin.put("/api/admin/settings", json={"require_totp": "admins"}).status_code == 200
    # greift sofort, auch für den, der es einstellt
    assert admin.get("/api/admin/settings").status_code == 403


def test_rename_territory(admin):
    assert admin.put("/api/admin/territories/1", json={"name": "Hochwald"}).json()["name"] == "Hochwald"
    assert admin.get("/api/admin/audit?limit=1").json()[0]["action"] == "login.ok"


def test_backup(app, tmp_path):
    from waidtrack.cli import main
    main(["backup"])
    assert len(list((tmp_path / "backups").glob("waidtrack-*.db"))) == 1
