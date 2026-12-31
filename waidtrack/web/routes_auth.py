from fastapi import APIRouter, HTTPException, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import security
from ..config import get_settings
from ..models import Territory, User, UserSession
from ..permissions import PERMISSIONS
from ..schemas import (
    AuthState, CodeIn, LinkAccept, LinkIn, LinkInfo, LoginIn, LoginOut, Me, MyTerritory, PasswordChange, Reauth,
    RecoveryCodes, SessionOut, TotpStart,
)
from .deps import Db, SignedIn, client_ip, optional_auth, totp_missing

router = APIRouter(prefix="/api/auth", tags=["auth"])


def _territories(db: Session, user: User) -> list[MyTerritory]:
    if user.is_admin:
        return [
            MyTerritory(id=t.id, name=t.name, role="Administrator", permissions=list(PERMISSIONS))
            for t in db.scalars(select(Territory).order_by(Territory.id))
        ]
    return [
        MyTerritory(id=m.territory_id, name=m.territory.name, role=m.role.name, permissions=m.role.permissions)
        for m in sorted(user.memberships, key=lambda m: m.territory_id)
    ]


@router.get("/me", response_model=AuthState)
def me(request: Request, db: Db):
    """Ohne Anmeldung `null` statt 401: sonst hält CrowdSec normale Besucher für Angreifer"""
    auth = optional_auth(request, db)
    if auth is None:
        return AuthState(user=None)
    u, missing = auth.user, totp_missing(db, auth.user)
    return AuthState(user=Me(
        id=u.id, username=u.username, display_name=u.display_name, is_admin=u.is_admin,
        totp_active=u.totp_secret is not None, totp_missing=missing,
        territories=[] if missing else _territories(db, u),
    ))


@router.post("/login", response_model=LoginOut)
def login(body: LoginIn, request: Request, response: Response, db: Db):
    ip = client_ip(request)
    attempt = security.begin_attempt(db, body.username, ip)
    user = db.scalar(select(User).where(User.username == body.username, User.active))

    def fail(reason: str):
        security.audit(db, "login.failed", username=body.username, detail=reason, ip=ip)
        db.commit()
        raise HTTPException(401, "Anmeldung fehlgeschlagen")

    if not security.verify_password(user, body.password):
        fail("Passwort")
    if user.totp_secret:
        if not body.code:
            security.attempt_ok(db, attempt)
            db.commit()
            return LoginOut(status="code_required")
        if not security.use_second_factor(db, user, body.code):
            fail("Code")
    security.attempt_ok(db, attempt)
    token = security.create_session(db, user, ip, request.headers.get("user-agent", ""))
    security.audit(db, "login.ok", username=user.username, ip=ip)
    db.commit()
    s = get_settings()
    response.set_cookie(
        s.cookie_name, token, max_age=s.session_max_days * 86400, path="/",
        secure=not s.insecure_cookies, httponly=True, samesite="strict",
    )
    return LoginOut(status="ok")


@router.post("/logout", status_code=204)
def logout(request: Request, response: Response, db: Db):
    if auth := optional_auth(request, db):
        db.delete(auth.session)
        db.commit()
    s = get_settings()
    response.delete_cookie(s.cookie_name, path="/", secure=not s.insecure_cookies, httponly=True, samesite="strict")


# ------------------------------------------------------------------ Einladung / neues Passwort


@router.post("/link", response_model=LinkInfo)
def link_info(body: LinkIn, db: Db):
    user = security.link_user(db, body.token)
    if user is None:
        raise HTTPException(404, "Der Link ist ungültig oder abgelaufen")
    return LinkInfo(username=user.username, display_name=user.display_name)


@router.post("/link/accept", status_code=204)
def link_accept(body: LinkAccept, request: Request, db: Db):
    user = security.link_user(db, body.token)
    if user is None:
        raise HTTPException(404, "Der Link ist ungültig oder abgelaufen")
    security.check_password_rules(user, body.password)
    password_hash = security.hash_password(body.password)
    if not security.consume_link(db, body.token):
        db.rollback()
        raise HTTPException(404, "Der Link ist ungültig oder abgelaufen")
    user.password_hash = password_hash
    security.end_sessions(db, user.id)
    security.audit(db, "password.set", username=user.username, detail="per Link", ip=client_ip(request))
    db.commit()


# ------------------------------------------------------------------ eigenes Konto


def _reauth(db: Session, user: User, body: Reauth | PasswordChange, password: str, ip: str) -> None:
    """Heikle Änderungen brauchen Passwort und Code, damit eine offene Sitzung allein nicht reicht"""
    attempt = security.begin_attempt(db, user.username, ip)
    if not security.verify_password(user, password) or (
        user.totp_secret and not security.use_second_factor(db, user, body.code)
    ):
        security.audit(db, "reauth.failed", username=user.username, ip=ip)
        db.commit()
        raise HTTPException(403, "Passwort oder Code ist falsch")
    security.attempt_ok(db, attempt)


@router.post("/password", status_code=204)
def change_password(body: PasswordChange, request: Request, auth: SignedIn, db: Db):
    security.check_password_rules(auth.user, body.new)
    ip = client_ip(request)
    _reauth(db, auth.user, body, body.current, ip)
    auth.user.password_hash = security.hash_password(body.new)
    security.end_sessions(db, auth.user.id, keep=auth.session.id)
    security.audit(db, "password.set", username=auth.user.username, ip=ip)
    db.commit()


@router.post("/totp/start", response_model=TotpStart)
def totp_start(body: Reauth, request: Request, auth: SignedIn, db: Db):
    """Auch zum Wechsel des Handys; der alte Schlüssel gilt, bis der neue bestätigt ist"""
    _reauth(db, auth.user, body, body.password, client_ip(request))
    secret = security.new_totp_secret()
    auth.session.totp_pending = secret
    db.commit()
    return TotpStart(secret=secret, uri=security.totp_uri(auth.user, secret))


@router.post("/totp/confirm", response_model=RecoveryCodes)
def totp_confirm(body: CodeIn, request: Request, auth: SignedIn, db: Db):
    secret = auth.session.totp_pending
    if secret is None:
        raise HTTPException(409, "Bitte die Einrichtung neu beginnen")
    step = security.totp_step(secret, body.code.replace(" ", ""))
    if step is None:
        raise HTTPException(422, "Der Code stimmt nicht. Geht die Uhr des Handys richtig?")
    auth.user.totp_secret, auth.user.totp_last_step = secret, step
    auth.session.totp_pending = None
    codes = security.new_recovery_codes(db, auth.user)
    security.end_sessions(db, auth.user.id, keep=auth.session.id)
    security.audit(db, "totp.enabled", username=auth.user.username, ip=client_ip(request))
    db.commit()
    return RecoveryCodes(recovery_codes=codes)


@router.get("/sessions", response_model=list[SessionOut])
def sessions(auth: SignedIn, db: Db):
    rows = db.scalars(
        select(UserSession).where(UserSession.user_id == auth.user.id).order_by(UserSession.last_seen_at.desc())
    )
    return [
        SessionOut(
            id=s.id, created_at=s.created_at, last_seen_at=s.last_seen_at, ip=s.ip, user_agent=s.user_agent,
            current=s.id == auth.session.id,
        )
        for s in rows
    ]


@router.delete("/sessions/{session_id}", status_code=204)
def end_session(session_id: int, auth: SignedIn, db: Db):
    session = db.get(UserSession, session_id)
    if session is None or session.user_id != auth.user.id:
        raise HTTPException(404, "Sitzung nicht gefunden")
    db.delete(session)
    db.commit()
