from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import Role, Setting, Territory
from .permissions import DEFAULT_ROLES

# Wer 2FA einrichten muss: all | admins | none
SETTING_DEFAULTS: dict[str, object] = {"require_totp": "all"}


def get_setting(db: Session, key: str):
    row = db.get(Setting, key)
    return SETTING_DEFAULTS[key] if row is None else row.value


def set_setting(db: Session, key: str, value) -> None:
    db.merge(Setting(key=key, value=value))


def seed(db: Session) -> dict[str, int]:
    """Startdaten nur in leere Bereiche"""
    added = {}
    if db.scalar(select(Role.id).limit(1)) is None:
        db.add_all(Role(name=n, permissions=p) for n, p in DEFAULT_ROLES.items())
        added["Rollen"] = len(DEFAULT_ROLES)
    if db.scalar(select(Territory.id).limit(1)) is None:
        db.add(Territory(name="Mein Revier"))
        added["Reviere"] = 1
    db.commit()
    return added
