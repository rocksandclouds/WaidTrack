"""Anmeldung: Passwörter, 2FA (TOTP), Sitzungen, Einmal-Links und Login-Sperre."""

import base64
import hashlib
import hmac
import ipaddress
import logging
import secrets
import struct
import threading
import time
from datetime import timedelta
from urllib.parse import quote

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import HTTPException
from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.orm import Session

from .config import get_settings
from .models import AuditEntry, LoginFailure, PasswordLink, RecoveryCode, User, UserSession, utcnow

log = logging.getLogger("waidtrack.auth")

_hasher = PasswordHasher()
# argon2 braucht 64 MB je Prüfung: gleichzeitige Anmeldungen dürfen den Container nicht füllen
_hash_slots = threading.Semaphore(2)
_dummy_hash: str | None = None

MIN_PASSWORD = 12
LINK_HOURS = 72

# Login-Sperre: (Fehlversuche, Zeitraum)
LIMIT_USER_NET = (5, timedelta(minutes=15))
LIMIT_NET = (20, timedelta(minutes=15))
# verteilte Angriffe auf einen Benutzer; hoch genug, dass Fremde ihn nicht leicht aussperren
LIMIT_USER = (50, timedelta(hours=1))


def sha256(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def audit(db: Session, action: str, *, username: str = "", detail: str = "", ip: str = "") -> None:
    """Eintrag im Protokoll (Commit macht der Aufrufer) und im Journal"""
    db.add(AuditEntry(username=username[:50], action=action, detail=detail[:300], ip=ip))
    log.info("%s user=%r ip=%s %r", action, username, ip, detail)


# ------------------------------------------------------------------ Passwörter


def hash_password(password: str) -> str:
    with _hash_slots:
        return _hasher.hash(password)


def verify_password(user: User | None, password: str) -> bool:
    """Ohne Benutzer oder Passwort wird gegen einen Platzhalter geprüft: gleiche Antwortzeit"""
    global _dummy_hash
    if _dummy_hash is None:
        _dummy_hash = hash_password(secrets.token_hex(16))
    stored = user.password_hash if user and user.password_hash else None
    with _hash_slots:
        try:
            _hasher.verify(stored or _dummy_hash, password)
        except (VerificationError, InvalidHashError):
            return False
    return stored is not None


def check_password_rules(user: User, password: str) -> None:
    if len(password) < MIN_PASSWORD:
        raise HTTPException(422, f"Das Passwort braucht mindestens {MIN_PASSWORD} Zeichen")
    if (len(user.username) > 3 and user.username in password.lower()) or len(set(password)) < 6:
        raise HTTPException(422, "Das Passwort ist zu leicht zu erraten")


# ------------------------------------------------------------------ Login-Sperre


def network_of(ip: str) -> str:
    """IPv6-Anschlüsse haben ein ganzes /64, deshalb zählt dort das Netz"""
    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return ip[:50]
    if isinstance(addr, ipaddress.IPv6Address):
        if addr.ipv4_mapped:
            return str(addr.ipv4_mapped)
        return str(ipaddress.ip_network((addr, 64), strict=False))
    return str(addr)


def begin_attempt(db: Session, username: str, ip: str) -> LoginFailure:
    """Versuch VOR der Prüfung als Fehlversuch zählen, sonst umgehen parallele Anfragen die Sperre.
    Bei Erfolg `attempt_ok` aufrufen."""
    net, now = network_of(ip), utcnow()
    db.execute(delete(LoginFailure).where(LoginFailure.at < now - timedelta(days=1)))
    attempt = LoginFailure(username=username, net=net)
    db.add(attempt)
    db.commit()

    def count(limit, *where) -> bool:
        n, period = limit
        return db.scalar(select(func.count()).select_from(LoginFailure).where(LoginFailure.at > now - period, *where)) > n

    if (
        count(LIMIT_USER_NET, LoginFailure.username == username, LoginFailure.net == net)
        or count(LIMIT_NET, LoginFailure.net == net)
        or count(LIMIT_USER, LoginFailure.username == username)
    ):
        # gesperrte Versuche zählen nicht weiter, sonst endet die Sperre nie
        db.delete(attempt)
        audit(db, "login.blocked", username=username, ip=ip)
        db.commit()
        raise HTTPException(429, "Zu viele Fehlversuche. Bitte später erneut versuchen.", headers={"Retry-After": "900"})
    return attempt


def attempt_ok(db: Session, attempt: LoginFailure) -> None:
    db.delete(attempt)


# ------------------------------------------------------------------ 2FA (RFC 6238)


def new_totp_secret() -> str:
    return base64.b32encode(secrets.token_bytes(20)).decode()


def totp_at(secret: str, step: int) -> str:
    digest = hmac.new(base64.b32decode(secret), struct.pack(">Q", step), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    return f"{(struct.unpack('>I', digest[offset:offset + 4])[0] & 0x7FFFFFFF) % 1_000_000:06d}"


def totp_step(secret: str, code: str) -> int | None:
    """Zeitschritt des Codes, ± 30 s Abweichung der Uhr erlaubt"""
    now = int(time.time()) // 30
    for step in (now, now - 1, now + 1):
        if hmac.compare_digest(totp_at(secret, step).encode(), code.encode()):
            return step
    return None


def totp_uri(user: User, secret: str) -> str:
    return f"otpauth://totp/{quote(f'WaidTrack:{user.username}')}?secret={secret}&issuer=WaidTrack"


def _normalize_recovery(code: str) -> str:
    return code.replace("-", "").replace(" ", "").lower()


def use_second_factor(db: Session, user: User, code: str) -> bool:
    """Code aus der App oder Wiederherstellungscode; beide gelten nur einmal"""
    code = code.strip()
    digits = code.replace(" ", "")
    if user.totp_secret and len(digits) == 6 and digits.isascii() and digits.isdigit():
        step = totp_step(user.totp_secret, digits)
        if step is None:
            return False
        done = db.execute(
            update(User).where(User.id == user.id, User.totp_last_step < step).values(totp_last_step=step)
            .execution_options(synchronize_session=False)
        )
        return done.rowcount == 1
    done = db.execute(
        delete(RecoveryCode).where(
            RecoveryCode.user_id == user.id, RecoveryCode.code_hash == sha256(_normalize_recovery(code))
        )
    )
    return done.rowcount >= 1


def new_recovery_codes(db: Session, user: User) -> list[str]:
    db.execute(delete(RecoveryCode).where(RecoveryCode.user_id == user.id))
    codes = []
    for _ in range(10):
        raw = secrets.token_hex(8)
        db.add(RecoveryCode(user_id=user.id, code_hash=sha256(raw)))
        codes.append("-".join(raw[i:i + 4] for i in range(0, 16, 4)))
    return codes


def clear_totp(db: Session, user: User) -> None:
    user.totp_secret = None
    db.execute(delete(RecoveryCode).where(RecoveryCode.user_id == user.id))


# ------------------------------------------------------------------ Sitzungen


def _expired():
    s, now = get_settings(), utcnow()
    return or_(
        UserSession.last_seen_at < now - timedelta(days=s.session_idle_days),
        UserSession.created_at < now - timedelta(days=s.session_max_days),
    )


def create_session(db: Session, user: User, ip: str, user_agent: str) -> str:
    db.execute(delete(UserSession).where(_expired()))
    token = secrets.token_urlsafe(32)
    db.add(UserSession(user_id=user.id, token_hash=sha256(token), ip=ip, user_agent=user_agent[:300]))
    user.last_login_at = utcnow()
    return token


def find_session(db: Session, token: str) -> tuple[UserSession, User] | None:
    row = db.execute(
        select(UserSession, User).join(User, User.id == UserSession.user_id)
        .where(UserSession.token_hash == sha256(token), User.active, ~_expired())
    ).first()
    if row is None:
        return None
    session, user = row
    # nicht bei jeder Anfrage schreiben
    if utcnow() - session.last_seen_at > timedelta(minutes=5):
        session.last_seen_at = utcnow()
        db.commit()
    return session, user


def end_sessions(db: Session, user_id: int, keep: int | None = None) -> None:
    db.execute(delete(UserSession).where(UserSession.user_id == user_id, UserSession.id != (keep or 0)))


# ------------------------------------------------------------------ Einmal-Links


def create_link(db: Session, user: User) -> str:
    """Ersetzt einen vorhandenen Link. Das Token steht hinter dem #, landet also nie in Server-Logs."""
    db.execute(delete(PasswordLink).where(PasswordLink.user_id == user.id))
    token = secrets.token_urlsafe(32)
    db.add(PasswordLink(user_id=user.id, token_hash=sha256(token), expires_at=utcnow() + timedelta(hours=LINK_HOURS)))
    return f"/#/passwort?token={token}"


def link_user(db: Session, token: str) -> User | None:
    return db.scalar(
        select(User).join(PasswordLink, PasswordLink.user_id == User.id)
        .where(PasswordLink.token_hash == sha256(token), PasswordLink.expires_at > utcnow(), User.active)
    )


def consume_link(db: Session, token: str) -> bool:
    return db.execute(delete(PasswordLink).where(PasswordLink.token_hash == sha256(token))).rowcount == 1
