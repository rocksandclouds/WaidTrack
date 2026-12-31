"""Systemverwaltung: Benutzer, Rollen, Reviere, Einstellungen, Flurstücke, Protokoll (nur Administratoren)."""

from fastapi import APIRouter, HTTPException, Query, Request
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .. import parcels, security
from ..models import AuditEntry, Harvest, Membership, Role, Territory, User
from ..permissions import PERMISSIONS
from ..schemas import (
    AuditOut, LinkOut, ParcelDistrict, ParcelStatus, PermissionOut, RoleIn, RoleOut, SystemSettings, TerritoryIn,
    TerritoryOut, UserCreate, UserCreated, UserIn, UserOut,
)
from ..seed import get_setting, set_setting
from .deps import Admin, Db, client_ip

router = APIRouter(prefix="/api/admin", tags=["admin"])


def _get(db: Session, model, id_: int, name: str):
    row = db.get(model, id_)
    if row is None:
        raise HTTPException(404, f"{name} nicht gefunden")
    return row


def _commit(db: Session, conflict: str) -> None:
    try:
        db.commit()
    except IntegrityError as e:
        db.rollback()
        raise HTTPException(409, conflict) from e


def _user_out(u: User) -> UserOut:
    return UserOut(
        id=u.id, username=u.username, display_name=u.display_name, is_admin=u.is_admin, active=u.active,
        has_password=u.password_hash is not None, totp_active=u.totp_secret is not None,
        last_login_at=u.last_login_at, memberships=u.memberships,
    )


def _apply(db: Session, user: User, body: UserIn) -> None:
    user.display_name, user.is_admin, user.active = body.display_name, body.is_admin, body.active
    wanted = {m.territory_id: m.role_id for m in body.memberships}
    for territory_id, role_id in wanted.items():
        _get(db, Territory, territory_id, "Revier")
        _get(db, Role, role_id, "Rolle")
    for m in list(user.memberships):
        if m.territory_id in wanted:
            m.role_id = wanted.pop(m.territory_id)
        else:
            user.memberships.remove(m)
    for territory_id, role_id in wanted.items():
        user.memberships.append(Membership(territory_id=territory_id, role_id=role_id))


def _keep_an_admin(db: Session, user: User) -> None:
    others = select(func.count()).select_from(User).where(
        User.is_admin, User.active, User.password_hash.is_not(None), User.id != user.id
    )
    if not db.scalar(others):
        raise HTTPException(409, "Mindestens ein aktiver Administrator muss übrig bleiben")


# ------------------------------------------------------------------ Benutzer


@router.get("/users", response_model=list[UserOut])
def list_users(_: Admin, db: Db):
    return [_user_out(u) for u in db.scalars(select(User).order_by(User.display_name))]


@router.post("/users", response_model=UserCreated, status_code=201)
def create_user(body: UserCreate, request: Request, auth: Admin, db: Db):
    user = User(username=body.username, display_name=body.display_name)
    db.add(user)
    try:
        db.flush()
    except IntegrityError as e:
        db.rollback()
        raise HTTPException(409, "Diesen Benutzernamen gibt es schon") from e
    _apply(db, user, body)
    path = security.create_link(db, user)
    security.audit(db, "user.created", username=auth.user.username, detail=user.username, ip=client_ip(request))
    db.commit()
    db.refresh(user)
    return UserCreated(user=_user_out(user), link=LinkOut(path=path, hours=security.LINK_HOURS))


@router.put("/users/{user_id}", response_model=UserOut)
def update_user(user_id: int, body: UserIn, request: Request, auth: Admin, db: Db):
    user = _get(db, User, user_id, "Benutzer")
    if user.is_admin and user.active and not (body.is_admin and body.active):
        _keep_an_admin(db, user)
    _apply(db, user, body)
    if not user.active:
        security.end_sessions(db, user.id)
    detail = f"{user.username} admin={user.is_admin} aktiv={user.active}"
    security.audit(db, "user.updated", username=auth.user.username, detail=detail, ip=client_ip(request))
    db.commit()
    db.refresh(user)
    return _user_out(user)


@router.delete("/users/{user_id}", status_code=204)
def delete_user(user_id: int, request: Request, auth: Admin, db: Db):
    user = _get(db, User, user_id, "Benutzer")
    if user.is_admin and user.active:
        _keep_an_admin(db, user)
    if db.scalar(select(Harvest.id).where(Harvest.owner_id == user_id).limit(1)) is not None:
        raise HTTPException(409, "Zu diesem Benutzer gehört eine Strecke. Bitte deaktivieren statt löschen.")
    security.audit(db, "user.deleted", username=auth.user.username, detail=user.username, ip=client_ip(request))
    db.delete(user)
    db.commit()


@router.post("/users/{user_id}/link", response_model=LinkOut)
def password_link(user_id: int, request: Request, auth: Admin, db: Db):
    """Neuer Einladungs-/Passwort-Link; das bisherige Passwort gilt, bis der Link benutzt wird"""
    user = _get(db, User, user_id, "Benutzer")
    path = security.create_link(db, user)
    security.audit(db, "user.link", username=auth.user.username, detail=user.username, ip=client_ip(request))
    db.commit()
    return LinkOut(path=path, hours=security.LINK_HOURS)


@router.post("/users/{user_id}/reset-totp", status_code=204)
def reset_totp(user_id: int, request: Request, auth: Admin, db: Db):
    """Handy verloren: 2FA entfernen und alle Sitzungen beenden"""
    user = _get(db, User, user_id, "Benutzer")
    security.clear_totp(db, user)
    security.end_sessions(db, user.id)
    security.audit(db, "totp.reset", username=auth.user.username, detail=user.username, ip=client_ip(request))
    db.commit()


# ------------------------------------------------------------------ Rollen


@router.get("/permissions", response_model=list[PermissionOut])
def list_permissions(_: Admin):
    return [PermissionOut(key=k, label=v) for k, v in PERMISSIONS.items()]


@router.get("/roles", response_model=list[RoleOut])
def list_roles(_: Admin, db: Db):
    return db.scalars(select(Role).order_by(Role.id)).all()


@router.post("/roles", response_model=RoleOut, status_code=201)
def create_role(body: RoleIn, request: Request, auth: Admin, db: Db):
    role = Role(**body.model_dump())
    db.add(role)
    security.audit(db, "role.created", username=auth.user.username, detail=role.name, ip=client_ip(request))
    _commit(db, "Diese Rolle gibt es schon")
    return role


@router.put("/roles/{role_id}", response_model=RoleOut)
def update_role(role_id: int, body: RoleIn, request: Request, auth: Admin, db: Db):
    role = _get(db, Role, role_id, "Rolle")
    role.name, role.permissions = body.name, body.permissions
    detail = f"{body.name}: {', '.join(body.permissions)}"
    security.audit(db, "role.updated", username=auth.user.username, detail=detail, ip=client_ip(request))
    _commit(db, "Diese Rolle gibt es schon")
    return role


@router.delete("/roles/{role_id}", status_code=204)
def delete_role(role_id: int, request: Request, auth: Admin, db: Db):
    role = _get(db, Role, role_id, "Rolle")
    if db.scalar(select(Membership.id).where(Membership.role_id == role_id).limit(1)):
        raise HTTPException(409, "Die Rolle ist noch Benutzern zugewiesen")
    security.audit(db, "role.deleted", username=auth.user.username, detail=role.name, ip=client_ip(request))
    db.delete(role)
    db.commit()


# ------------------------------------------------------------------ Reviere, Einstellungen, Flurstücke, Protokoll


@router.get("/territories", response_model=list[TerritoryOut])
def list_territories(_: Admin, db: Db):
    return db.scalars(select(Territory).order_by(Territory.id)).all()


@router.put("/territories/{territory_id}", response_model=TerritoryOut)
def rename_territory(territory_id: int, body: TerritoryIn, _: Admin, db: Db):
    territory = _get(db, Territory, territory_id, "Revier")
    territory.name = body.name
    _commit(db, "Dieses Revier gibt es schon")
    return territory


@router.get("/settings", response_model=SystemSettings)
def read_settings(_: Admin, db: Db):
    return SystemSettings(require_totp=get_setting(db, "require_totp"))


@router.put("/settings", response_model=SystemSettings)
def write_settings(body: SystemSettings, request: Request, auth: Admin, db: Db):
    set_setting(db, "require_totp", body.require_totp)
    detail = f"2FA-Pflicht: {body.require_totp}"
    security.audit(db, "settings.updated", username=auth.user.username, detail=detail, ip=client_ip(request))
    db.commit()
    return body


@router.get("/parcels", response_model=ParcelStatus)
def parcel_status(_: Admin):
    return {"loaded": parcels.loaded(), "job": parcels.job()}


@router.get("/parcels/districts", response_model=list[ParcelDistrict])
def parcel_districts(_: Admin):
    return [{"key": d.key, "name": d.name} for d in parcels.districts().values()]


def _district(key: str) -> str:
    if key not in parcels.districts():
        raise HTTPException(404, "Landkreis nicht gefunden")
    return parcels.districts()[key].name


@router.post("/parcels/{key}", response_model=ParcelStatus, status_code=202)
def load_parcels(key: str, request: Request, auth: Admin, db: Db):
    name = _district(key)
    try:
        parcels.start(key)
    except parcels.ParcelError as e:
        raise HTTPException(409, str(e)) from e
    security.audit(db, "parcels.loaded", username=auth.user.username, detail=name, ip=client_ip(request))
    db.commit()
    return parcel_status(auth)


@router.delete("/parcels/{key}", status_code=204)
def delete_parcels(key: str, request: Request, auth: Admin, db: Db):
    name = _district(key)
    parcels.remove(key)
    security.audit(db, "parcels.deleted", username=auth.user.username, detail=name, ip=client_ip(request))
    db.commit()


@router.get("/audit", response_model=list[AuditOut])
def audit_log(_: Admin, db: Db, limit: int = Query(default=100, ge=1, le=500), before: int | None = None):
    query = select(AuditEntry).order_by(AuditEntry.id.desc()).limit(limit)
    if before is not None:
        query = query.where(AuditEntry.id < before)
    return db.scalars(query).all()
