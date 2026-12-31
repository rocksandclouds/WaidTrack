"""Zugriffsschutz: jede Route hängt an genau einer dieser Abhängigkeiten."""

from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import security
from ..config import get_settings
from ..db import get_db
from ..models import Membership, Territory, User, UserSession
from ..permissions import PERMISSIONS
from ..seed import get_setting

Db = Annotated[Session, Depends(get_db)]


@dataclass
class Auth:
    user: User
    session: UserSession


def client_ip(request: Request) -> str:
    """uvicorn setzt die Adresse aus X-Forwarded-For nur bei Anfragen von `trusted_proxies`"""
    return request.client.host if request.client else ""


def optional_auth(request: Request, db: Db) -> Auth | None:
    token = request.cookies.get(get_settings().cookie_name)
    found = security.find_session(db, token) if token else None
    return Auth(user=found[1], session=found[0]) if found else None


def totp_missing(db: Session, user: User) -> bool:
    policy = get_setting(db, "require_totp")
    return user.totp_secret is None and (policy == "all" or (policy == "admins" and user.is_admin))


def signed_in(auth: Annotated[Auth | None, Depends(optional_auth)]) -> Auth:
    """Nur für das eigene Konto: gilt auch, solange die 2FA-Pflicht noch offen ist"""
    if auth is None:
        raise HTTPException(401, "Nicht angemeldet")
    return auth


def current_auth(auth: Annotated[Auth, Depends(signed_in)], db: Db) -> Auth:
    if totp_missing(db, auth.user):
        raise HTTPException(403, "Bitte zuerst die Zwei-Faktor-Anmeldung einrichten")
    return auth


def admin_auth(auth: Annotated[Auth, Depends(current_auth)]) -> Auth:
    if not auth.user.is_admin:
        raise HTTPException(403, "Nur für Administratoren")
    return auth


SignedIn = Annotated[Auth, Depends(signed_in)]
Current = Annotated[Auth, Depends(current_auth)]
Admin = Annotated[Auth, Depends(admin_auth)]


@dataclass
class Access:
    """Zugriff des Benutzers auf ein Revier"""

    user: User
    territory: Territory
    permissions: frozenset[str]


def territory_access(permission: str | None = None):
    """Abhängigkeit für Routen unter `/api/territories/{territory_id}/…`; ohne Recht = jedes Mitglied"""
    if permission is not None and permission not in PERMISSIONS:
        raise RuntimeError(f"Unbekanntes Recht {permission}")

    def dependency(territory_id: int, auth: Current, db: Db) -> Access:
        territory = db.get(Territory, territory_id)
        if auth.user.is_admin:
            granted = frozenset(PERMISSIONS)
        else:
            member = db.scalar(
                select(Membership).where(Membership.user_id == auth.user.id, Membership.territory_id == territory_id)
            )
            granted = frozenset(member.role.permissions) if member else None
        # fremde Reviere sehen aus wie nicht vorhandene
        if territory is None or granted is None:
            raise HTTPException(404, "Revier nicht gefunden")
        if permission and permission not in granted:
            raise HTTPException(403, "Dafür fehlt dir das Recht")
        return Access(user=auth.user, territory=territory, permissions=granted)

    return dependency
