import re

import pytest
from argon2 import PasswordHasher
from fastapi.testclient import TestClient

from waidtrack import security

# schwächeres argon2 nur für die Tests, sonst dauern sie ein Vielfaches
security._hasher = PasswordHasher(time_cost=1, memory_cost=1024, parallelism=1)

PASSWORD = "Morgenansitz-am-Waldrand"


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setenv("WAIDTRACK_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("WAIDTRACK_FRONTEND_DIR", str(tmp_path / "dist"))
    monkeypatch.setenv("WAIDTRACK_PUBLIC_URL", "https://revier.example")
    from waidtrack import config, db
    from waidtrack.cli import main

    config.get_settings.cache_clear()
    db.reset_engine()
    main(["init"])
    from waidtrack.web.app import create_app

    yield create_app()
    db.reset_engine()
    config.get_settings.cache_clear()


@pytest.fixture
def browser(app):
    """Erzeugt unabhängige Browser (eigene Cookies), optional mit eigener Adresse"""
    def make(ip="192.0.2.1") -> TestClient:
        return TestClient(app, base_url="https://revier.example", headers={"X-WaidTrack": "1"}, client=(ip, 50000))
    return make


def token_of(text: str) -> str:
    return re.search(r"token=([\w-]+)", text)[1]


def login(c, username, password=PASSWORD, code=""):
    return c.post("/api/auth/login", json={"username": username, "password": password, "code": code})


@pytest.fixture
def admin(browser, capsys):
    """Angemeldeter Administrator, 2FA-Pflicht für diese Tests aus"""
    from waidtrack.cli import main
    from waidtrack.db import session_scope
    from waidtrack.seed import set_setting

    main(["admin-link", "chef"])
    c = browser()
    token = token_of(capsys.readouterr().out)
    assert c.post("/api/auth/link/accept", json={"token": token, "password": PASSWORD}).status_code == 204
    with session_scope() as db:
        set_setting(db, "require_totp", "none")
        db.commit()
    assert login(c, "chef").json() == {"status": "ok"}
    return c


@pytest.fixture
def add_user(admin, browser):
    """Benutzer anlegen, Einladung annehmen, anmelden"""
    def make(username, role="Jäger", **extra):
        roles = {r["name"]: r["id"] for r in admin.get("/api/admin/roles").json()}
        members = [{"territory_id": 1, "role_id": roles[role]}] if role else []
        r = admin.post("/api/admin/users", json={
            "username": username, "display_name": username.title(), "memberships": members, **extra,
        })
        assert r.status_code == 201, r.text
        c = browser()
        c.post("/api/auth/link/accept", json={"token": token_of(r.json()["link"]["path"]), "password": PASSWORD})
        assert login(c, username).status_code == 200
        c.user_id = r.json()["user"]["id"]
        return c
    return make
