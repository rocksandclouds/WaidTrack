import base64
import time
from datetime import timedelta

from conftest import PASSWORD, login, token_of
from sqlalchemy import select, update

from waidtrack import security
from waidtrack.db import session_scope
from waidtrack.models import AuditEntry, PasswordLink, User, UserSession, utcnow
from waidtrack.seed import set_setting


def me(c):
    return c.get("/api/auth/me").json()["user"]


def code(secret, shift=0):
    return security.totp_at(secret, int(time.time()) // 30 + shift)


def enroll(c):
    secret = c.post("/api/auth/totp/start", json={"password": PASSWORD}).json()["secret"]
    r = c.post("/api/auth/totp/confirm", json={"code": code(secret, -1)})
    assert r.status_code == 200, r.text
    return secret, r.json()["recovery_codes"]


def test_totp_rfc_vectors():
    # öffentlicher Prüfwert aus RFC 6238, als Text statt Base32: sonst melden Secret-Scanner einen Schlüssel
    secret = base64.b32encode(b"12345678901234567890").decode()
    assert security.totp_at(secret, 59 // 30) == "287082"
    assert security.totp_at(secret, 1111111109 // 30) == "081804"


def test_cookie_and_logout(browser, admin):
    c = browser()
    assert me(c) is None
    cookie = login(c, "CHEF ").headers["set-cookie"]
    for part in ("__Host-waidtrack=", "HttpOnly", "Secure", "SameSite=strict", "Path=/"):
        assert part in cookie
    assert me(c)["username"] == "chef"
    token = c.cookies["__Host-waidtrack"]
    with session_scope() as db:
        assert token not in {s.token_hash for s in db.scalars(select(UserSession))}
    c.post("/api/auth/logout")
    c.cookies.set("__Host-waidtrack", token)
    assert me(c) is None


def test_login_errors_look_alike(browser, admin):
    c = browser()
    a, b = login(c, "chef", "falsch"), login(c, "niemand", "falsch")
    assert a.status_code == b.status_code == 401 and a.json() == b.json()


def test_lockout_per_network(browser, admin):
    c = browser("198.51.100.7")
    assert [login(c, "chef", "falsch").status_code for _ in range(6)] == [401] * 5 + [429]
    assert login(c, "chef").status_code == 429
    # der echte Benutzer kommt von woanders weiter hinein
    assert login(browser("192.0.2.50"), "chef").status_code == 200


def test_lockout_many_usernames(browser, admin):
    c = browser("2001:db8:1:2::1")
    for i in range(20):
        assert login(c, f"name{i}", "falsch").status_code == 401
    # andere Adresse im selben /64
    assert login(browser("2001:db8:1:2:ffff::9"), "chef").status_code == 429


def test_lockout_ends(browser, admin):
    c = browser("198.51.100.7")
    for _ in range(7):
        login(c, "chef", "falsch")
    from waidtrack.models import LoginFailure
    with session_scope() as db:
        db.execute(update(LoginFailure).values(at=utcnow() - timedelta(minutes=16)))
        db.commit()
    assert login(c, "chef").status_code == 200


def test_totp_required_until_enrolled(browser, admin):
    with session_scope() as db:
        set_setting(db, "require_totp", "all")
        db.commit()
    assert me(admin)["totp_missing"] and me(admin)["territories"] == []
    assert admin.get("/api/admin/users").status_code == 403
    enroll(admin)
    assert admin.get("/api/admin/users").status_code == 200


def test_totp_login_and_replay(browser, admin):
    secret, recovery = enroll(admin)
    c = browser()
    assert login(c, "chef").json() == {"status": "code_required"}
    assert me(c) is None
    assert login(c, "chef", code="000000").status_code == 401
    now = code(secret)
    assert login(c, "chef", code=now).json() == {"status": "ok"}
    assert login(browser(), "chef", code=now).status_code == 401
    # Wiederherstellungscode gilt genau einmal
    assert login(browser(), "chef", code=recovery[0].upper()).status_code == 200
    assert login(browser(), "chef", code=recovery[0]).status_code == 401


def test_totp_code_guessing_is_limited(browser, admin):
    enroll(admin)
    c = browser("198.51.100.7")
    codes = []
    for _ in range(6):
        login(c, "chef")  # Passwort allein setzt die Zählung nicht zurück
        codes.append(login(c, "chef", code="000000").status_code)
    assert codes == [401] * 5 + [429]


def test_changing_totp_needs_password_and_code(admin):
    _, recovery = enroll(admin)
    assert admin.post("/api/auth/totp/start", json={"password": PASSWORD}).status_code == 403
    assert admin.post("/api/auth/totp/start", json={"password": PASSWORD, "code": recovery[0]}).status_code == 200


def test_password_change_ends_other_sessions(browser, admin):
    other = browser()
    login(other, "chef")
    new = "Abendansitz an der Kanzel"
    assert admin.post("/api/auth/password", json={"current": "falsch", "new": new}).status_code == 403
    assert admin.post("/api/auth/password", json={"current": PASSWORD, "new": "kurz"}).status_code == 422
    assert admin.post("/api/auth/password", json={"current": PASSWORD, "new": new}).status_code == 204
    assert me(admin) and me(other) is None
    assert login(browser(), "chef").status_code == 401
    assert login(browser(), "chef", new).status_code == 200


def test_link_once_and_expiry(browser, admin, capsys):
    from waidtrack.cli import main
    main(["admin-link", "zweiter"])
    token = token_of(capsys.readouterr().out)
    c = browser()
    assert c.post("/api/auth/link", json={"token": token}).json()["username"] == "zweiter"
    assert c.post("/api/auth/link/accept", json={"token": token, "password": "zu kurz"}).status_code == 422
    assert c.post("/api/auth/link/accept", json={"token": token, "password": PASSWORD}).status_code == 204
    assert c.post("/api/auth/link/accept", json={"token": token, "password": PASSWORD}).status_code == 404

    main(["admin-link", "zweiter"])
    token = token_of(capsys.readouterr().out)
    with session_scope() as db:
        db.execute(update(PasswordLink).values(expires_at=utcnow() - timedelta(seconds=1)))
        db.commit()
    assert c.post("/api/auth/link", json={"token": token}).status_code == 404


def test_first_admin_link_only_once(admin, capsys):
    from waidtrack.cli import main
    main(["admin-link", "--first"])
    assert capsys.readouterr().out == ""


def test_session_expiry(admin):
    with session_scope() as db:
        db.execute(update(UserSession).values(last_seen_at=utcnow() - timedelta(days=15)))
        db.commit()
    assert me(admin) is None


def test_foreign_sessions_are_hidden(admin, add_user):
    jo = add_user("jo")
    mine = admin.get("/api/auth/sessions").json()
    assert [s["current"] for s in mine] == [True]
    assert jo.delete(f"/api/auth/sessions/{mine[0]['id']}").status_code == 404


def test_csrf_and_host(admin, browser):
    assert admin.post("/api/auth/logout", headers={"X-WaidTrack": ""}).status_code == 403
    assert admin.post("/api/auth/logout", headers={"Sec-Fetch-Site": "cross-site"}).status_code == 403
    assert me(admin)
    assert admin.get("/api/auth/me", headers={"Host": "böse.example".encode("idna").decode()}).status_code == 421
    assert admin.get("/api/health", headers={"Host": "10.0.0.5"}).status_code == 200
    assert admin.post("/api/auth/login", content=b"x", headers={"Content-Length": "99999999"}).status_code == 413


def test_headers(browser):
    h = browser().get("/api/health").headers
    assert "frame-ancestors 'none'" in h["content-security-policy"] and h["cache-control"] == "no-store"
    assert browser().get("/api/docs").status_code == 404


def test_audit_has_no_secrets(admin, browser):
    login(browser(), "chef", "geheimes-falsches-passwort")
    with session_scope() as db:
        entries = db.scalars(select(AuditEntry)).all()
        assert "login.failed" in {e.action for e in entries}
        assert not any("geheim" in e.detail for e in entries)
        assert db.scalar(select(User)).password_hash.startswith("$argon2id$")
