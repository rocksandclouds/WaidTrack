import argparse
import logging
import re
import sys
from pathlib import Path

from .config import get_settings


def upgrade(url: str | None = None, revision: str = "head") -> None:
    from alembic import command
    from alembic.config import Config

    root = Path(__file__).resolve().parent
    cfg = Config()
    cfg.set_main_option("script_location", str(root / "migrations"))
    cfg.set_main_option("sqlalchemy.url", (url or get_settings().db_url).replace("%", "%%"))
    get_settings().data_dir.mkdir(parents=True, exist_ok=True)
    command.upgrade(cfg, revision)


def run_seed() -> None:
    from .db import session_scope
    from .seed import seed

    with session_scope() as db:
        added = seed(db)
    print("Startdaten:", ", ".join(f"{k}={v}" for k, v in added.items()) or "nichts zu tun")


def admin_link(username: str, only_first: bool) -> int:
    """Administrator anlegen bzw. ausgesperrten wieder hereinlassen (Passwort-Link, 2FA entfernt)"""
    from sqlalchemy import select

    from . import security
    from .db import session_scope
    from .models import User

    username = username.lower()
    if not re.fullmatch(r"[a-z0-9._-]{2,50}", username):
        print("Benutzername: 2–50 Zeichen, nur a–z, 0–9, Punkt, Strich, Unterstrich", file=sys.stderr)
        return 1
    with session_scope() as db:
        if only_first and db.scalar(select(User.id).where(User.is_admin, User.password_hash.is_not(None)).limit(1)):
            return 0
        user = db.scalar(select(User).where(User.username == username))
        if user is None:
            user = User(username=username, display_name=username, is_admin=True)
            db.add(user)
            db.flush()
        user.is_admin = user.active = True
        security.clear_totp(db, user)
        security.end_sessions(db, user.id)
        path = security.create_link(db, user)
        security.audit(db, "admin.link", username=username, detail="Kommandozeile")
        db.commit()
    base = get_settings().public_url.rstrip("/") or "https://<adresse>"
    print(f"Passwort für „{username}“ festlegen ({security.LINK_HOURS} Stunden gültig, einmal benutzbar):")
    print(f"  {base}{path}")
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="waidtrack", description="WaidTrack – Revierverwaltung")
    sub = p.add_subparsers(dest="cmd", required=True)
    sp = sub.add_parser("serve", help="Webserver starten")
    sp.add_argument("--host")
    sp.add_argument("--port", type=int)
    sub.add_parser("migrate", help="Datenbank auf den neuesten Stand bringen")
    sub.add_parser("seed", help="Startdaten in leere Bereiche schreiben")
    sub.add_parser("init", help="migrate + seed")
    sub.add_parser("backup", help="Sicherung anlegen und alte löschen")
    rp = sub.add_parser("restore", help="Sicherung zurückspielen (Dienst vorher stoppen)")
    rp.add_argument("file", type=Path)
    ap = sub.add_parser("admin-link", help="Administrator anlegen oder zurücksetzen (Passwort-Link, 2FA wird entfernt)")
    ap.add_argument("username", nargs="?", default="admin")
    ap.add_argument("--first", action="store_true", help="nur, wenn es noch keinen Administrator gibt")
    args = p.parse_args(argv)

    if args.cmd == "serve":
        import uvicorn

        logging.basicConfig(level=logging.INFO, format="%(name)s: %(message)s")
        s = get_settings()
        if "*" in s.trusted_proxies:
            print("WAIDTRACK_TRUSTED_PROXIES darf nicht * sein (Login-Sperre wäre umgehbar)", file=sys.stderr)
            return 1
        uvicorn.run(
            "waidtrack.web.app:create_app", factory=True, host=args.host or s.host, port=args.port or s.port,
            proxy_headers=True, forwarded_allow_ips=s.trusted_proxies, server_header=False,
        )
    elif args.cmd == "migrate":
        upgrade()
    elif args.cmd == "seed":
        run_seed()
    elif args.cmd == "init":
        upgrade()
        run_seed()
    elif args.cmd == "backup":
        from .backup import prune, run_backup

        print("Sicherung:", run_backup())
        for f in prune():
            print("gelöscht:", f)
        from . import photos
        from .db import session_scope

        with session_scope() as db:
            print("Fotos aufgeräumt:", len(photos.prune(db)))
    elif args.cmd == "restore":
        from .backup import restore

        restore(args.file)
        print("zurückgespielt:", args.file)
    elif args.cmd == "admin-link":
        return admin_link(args.username, args.first)
    return 0


if __name__ == "__main__":
    sys.exit(main())
