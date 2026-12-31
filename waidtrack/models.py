import secrets
from datetime import date, datetime, timezone

from sqlalchemy import JSON, Boolean, Date, DateTime, Float, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship
from sqlalchemy.types import TypeDecorator


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class UTC(TypeDecorator):
    """Speichert UTC; SQLite liefert Zeiten ohne Zeitzone, hier kommt sie wieder dazu."""

    impl = DateTime
    cache_ok = True

    def process_bind_param(self, value, dialect):
        return None if value is None else value.astimezone(timezone.utc).replace(tzinfo=None)

    def process_result_value(self, value, dialect):
        return None if value is None else value.replace(tzinfo=timezone.utc)


class Base(DeclarativeBase):
    pass


# ------------------------------------------------------------------ Benutzer und Anmeldung


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    # immer klein geschrieben
    username: Mapped[str] = mapped_column(String(50), unique=True)
    display_name: Mapped[str] = mapped_column(String(100))
    # NULL = Einladung noch nicht angenommen
    password_hash: Mapped[str | None] = mapped_column(String(300), nullable=True)
    # Systemverwaltung (Benutzer, Rollen, Einstellungen) und alle Rechte in allen Revieren
    is_admin: Mapped[bool] = mapped_column(Boolean, default=False)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    totp_secret: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # zuletzt benutzter Zeitschritt: jeder Code gilt nur einmal
    totp_last_step: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(UTC, default=utcnow)
    last_login_at: Mapped[datetime | None] = mapped_column(UTC, nullable=True)

    memberships: Mapped[list["Membership"]] = relationship(
        cascade="all, delete-orphan", lazy="selectin", back_populates="user"
    )


class RecoveryCode(Base):
    """Einmal-Codes, falls das Handy mit der 2FA-App fehlt (nur als Hash)."""

    __tablename__ = "recovery_codes"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    code_hash: Mapped[str] = mapped_column(String(64))


class UserSession(Base):
    __tablename__ = "sessions"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    created_at: Mapped[datetime] = mapped_column(UTC, default=utcnow)
    last_seen_at: Mapped[datetime] = mapped_column(UTC, default=utcnow)
    ip: Mapped[str] = mapped_column(String(45), default="")
    user_agent: Mapped[str] = mapped_column(String(300), default="")
    # 2FA-Einrichtung begonnen, aber noch nicht bestätigt
    totp_pending: Mapped[str | None] = mapped_column(String(64), nullable=True)


class PasswordLink(Base):
    """Einmal-Link für Einladung und Passwort-Zurücksetzen (höchstens einer je Benutzer)."""

    __tablename__ = "password_links"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime] = mapped_column(UTC)


class LoginFailure(Base):
    """Fehlversuche für die Login-Sperre."""

    __tablename__ = "login_failures"
    __table_args__ = (Index("ix_login_failures_user", "username", "at"), Index("ix_login_failures_net", "net", "at"))

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(50))
    # IPv4-Adresse oder IPv6-/64-Netz
    net: Mapped[str] = mapped_column(String(50))
    at: Mapped[datetime] = mapped_column(UTC, default=utcnow)


class AuditEntry(Base):
    __tablename__ = "audit_log"

    id: Mapped[int] = mapped_column(primary_key=True)
    at: Mapped[datetime] = mapped_column(UTC, default=utcnow, index=True)
    # Text statt Verweis: bleibt lesbar, wenn der Benutzer gelöscht ist
    username: Mapped[str] = mapped_column(String(50), default="")
    action: Mapped[str] = mapped_column(String(50))
    detail: Mapped[str] = mapped_column(String(300), default="")
    ip: Mapped[str] = mapped_column(String(45), default="")


# ------------------------------------------------------------------ Reviere und Rechte


class Territory(Base):
    """Revier. Alle Revierdaten hängen hieran; die Oberfläche zeigt vorerst nur eines."""

    __tablename__ = "territories"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100), unique=True)
    # Reviergrenze: Koordinaten eines GeoJSON-MultiPolygons ([lon, lat]), auch mehrere Teilflächen und Löcher
    boundary: Mapped[list | None] = mapped_column(JSON(none_as_null=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTC, default=utcnow)


class Facility(Base):
    """Einrichtung im Revier (Kanzel, Kirrung, Wildkamera …)"""

    __tablename__ = "facilities"

    id: Mapped[int] = mapped_column(primary_key=True)
    territory_id: Mapped[int] = mapped_column(ForeignKey("territories.id", ondelete="CASCADE"), index=True)
    # siehe schemas.FacilityKind
    kind: Mapped[str] = mapped_column(String(20))
    name: Mapped[str] = mapped_column(String(100))
    lat: Mapped[float] = mapped_column(Float)
    lon: Mapped[float] = mapped_column(Float)
    note: Mapped[str] = mapped_column(Text, default="")
    # Ansitze: Windrichtungen (woher), bei denen man hier nicht sitzt; 16 Sektoren, 0 = N, 4 = O
    no_go: Mapped[list[int]] = mapped_column(JSON, default=list, server_default="[]")
    created_at: Mapped[datetime] = mapped_column(UTC, default=utcnow)


class Task(Base):
    """Aufgabe im Revier, meist an einer Einrichtung"""

    __tablename__ = "tasks"

    id: Mapped[int] = mapped_column(primary_key=True)
    territory_id: Mapped[int] = mapped_column(ForeignKey("territories.id", ondelete="CASCADE"), index=True)
    # NULL = für das ganze Revier
    facility_id: Mapped[int | None] = mapped_column(ForeignKey("facilities.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(200))
    note: Mapped[str] = mapped_column(Text, default="")
    # Material und Werkzeug, siehe schemas.TaskItem
    items: Mapped[list[dict]] = mapped_column(JSON, default=list)
    due_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    assignee_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    # NULL = offen
    done_at: Mapped[datetime | None] = mapped_column(UTC, nullable=True)
    done_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(UTC, default=utcnow)

    assignee: Mapped[User | None] = relationship(foreign_keys=assignee_id, lazy="joined")
    done_by: Mapped[User | None] = relationship(foreign_keys=done_by_id, lazy="joined")

    @property
    def assignee_name(self) -> str | None:
        return self.assignee and self.assignee.display_name

    @property
    def done_by_name(self) -> str | None:
        return self.done_by and self.done_by.display_name


class Harvest(Base):
    """Erlegtes Stück. Gehört einem Benutzer; Feldnamen wie WaidLabel `animals`."""

    __tablename__ = "harvest"

    id: Mapped[int] = mapped_column(primary_key=True)
    # feste Kennung für WaidLabel (SQLite vergibt die id nach dem Löschen neu)
    uid: Mapped[str] = mapped_column(String(32), unique=True, default=lambda: secrets.token_hex(16))
    territory_id: Mapped[int] = mapped_column(ForeignKey("territories.id", ondelete="CASCADE"), index=True)
    # kein CASCADE: wer eine Strecke hat, wird deaktiviert statt gelöscht
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    species: Mapped[str] = mapped_column(String(200))
    # m, w oder unbekannt
    sex: Mapped[str | None] = mapped_column(String(1), nullable=True)
    animal_type: Mapped[str] = mapped_column(String(100), default="")
    harvested_on: Mapped[date] = mapped_column(Date, index=True)
    # HH:MM, Ortszeit
    harvested_at: Mapped[str | None] = mapped_column(String(5), nullable=True)
    hunter: Mapped[str] = mapped_column(String(200), default="")
    # Einrichtung, von der geschossen wurde; place hält ihren Namen, falls sie gelöscht wird
    facility_id: Mapped[int | None] = mapped_column(ForeignKey("facilities.id", ondelete="SET NULL"), index=True)
    place: Mapped[str] = mapped_column(String(200), default="")
    # Schussposition ohne Einrichtung (Pirsch)
    shot_lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    shot_lon: Mapped[float | None] = mapped_column(Float, nullable=True)
    # Fundort
    lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    lon: Mapped[float | None] = mapped_column(Float, nullable=True)
    dressed_weight_g: Mapped[int | None] = mapped_column(Integer, nullable=True)
    note: Mapped[str] = mapped_column(Text, default="")
    # von der Freigabe ausgenommen
    private: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(UTC, default=utcnow)

    owner: Mapped[User] = relationship(lazy="joined")
    photos: Mapped[list["HarvestPhoto"]] = relationship(
        cascade="all, delete-orphan", lazy="selectin", order_by="HarvestPhoto.id"
    )

    @property
    def owner_name(self) -> str:
        return self.owner.display_name


class HarvestPhoto(Base):
    """Foto zu einem Stück; die Bilder liegen als Dateien in `data/photos` (siehe photos.py)"""

    __tablename__ = "harvest_photos"

    id: Mapped[int] = mapped_column(primary_key=True)
    harvest_id: Mapped[int] = mapped_column(ForeignKey("harvest.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(32), unique=True)
    created_at: Mapped[datetime] = mapped_column(UTC, default=utcnow)


class HarvestShare(Base):
    """owner gibt viewer die eigene Strecke in diesem Revier frei (ohne als privat markierte Stücke)"""

    __tablename__ = "harvest_shares"
    __table_args__ = (UniqueConstraint("territory_id", "owner_id", "viewer_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    territory_id: Mapped[int] = mapped_column(ForeignKey("territories.id", ondelete="CASCADE"))
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    viewer_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)


class Role(Base):
    __tablename__ = "roles"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100), unique=True)
    # Schlüssel aus permissions.PERMISSIONS
    permissions: Mapped[list[str]] = mapped_column(JSON, default=list)


class Membership(Base):
    """Benutzer hat im Revier genau eine Rolle; ohne Eintrag kein Zugriff."""

    __tablename__ = "memberships"
    __table_args__ = (UniqueConstraint("user_id", "territory_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    territory_id: Mapped[int] = mapped_column(ForeignKey("territories.id", ondelete="CASCADE"), index=True)
    role_id: Mapped[int] = mapped_column(ForeignKey("roles.id"), index=True)

    user: Mapped[User] = relationship(back_populates="memberships")
    role: Mapped[Role] = relationship(lazy="joined")
    territory: Mapped[Territory] = relationship(lazy="joined")


class Setting(Base):
    __tablename__ = "settings"

    key: Mapped[str] = mapped_column(String(50), primary_key=True)
    value: Mapped[object] = mapped_column(JSON)
