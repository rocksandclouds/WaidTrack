from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints, field_validator, model_validator

from .permissions import PERMISSIONS

Username = Annotated[
    str, StringConstraints(strip_whitespace=True, to_lower=True, min_length=2, max_length=50, pattern=r"^[A-Za-z0-9._-]+$")
]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
# Obergrenze: argon2 soll keine Megabytes hashen
Password = Annotated[str, StringConstraints(min_length=1, max_length=200)]
Code = Annotated[str, StringConstraints(strip_whitespace=True, max_length=40)]
Token = Annotated[str, StringConstraints(min_length=20, max_length=100)]
TotpPolicy = Literal["all", "admins", "none"]


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ------------------------------------------------------------------ Anmeldung


class LoginIn(BaseModel):
    username: Annotated[str, StringConstraints(strip_whitespace=True, to_lower=True, min_length=1, max_length=50)]
    password: Password
    code: Code = ""


class LoginOut(BaseModel):
    status: Literal["ok", "code_required"]


class MyTerritory(BaseModel):
    id: int
    name: str
    role: str
    permissions: list[str]


class Me(BaseModel):
    id: int
    username: str
    display_name: str
    is_admin: bool
    totp_active: bool
    # 2FA ist Pflicht, aber noch nicht eingerichtet: bis dahin ist alles andere gesperrt
    totp_missing: bool
    territories: list[MyTerritory]


class AuthState(BaseModel):
    user: Me | None


class LinkIn(BaseModel):
    token: Token


class LinkInfo(BaseModel):
    username: str
    display_name: str


class LinkAccept(LinkIn):
    password: Password


class PasswordChange(BaseModel):
    current: Password
    new: Password
    code: Code = ""


class Reauth(BaseModel):
    password: Password
    code: Code = ""


class CodeIn(BaseModel):
    code: Code


class TotpStart(BaseModel):
    secret: str
    uri: str


class RecoveryCodes(BaseModel):
    recovery_codes: list[str]


class SessionOut(BaseModel):
    id: int
    created_at: datetime
    last_seen_at: datetime
    ip: str
    user_agent: str
    current: bool


# ------------------------------------------------------------------ Verwaltung


class MembershipIn(BaseModel):
    territory_id: int
    role_id: int


class MembershipOut(ORM, MembershipIn):
    pass


class UserIn(BaseModel):
    display_name: Name
    is_admin: bool = False
    active: bool = True
    memberships: list[MembershipIn] = []

    @field_validator("memberships")
    @classmethod
    def _one_role(cls, v):
        if len({m.territory_id for m in v}) != len(v):
            raise ValueError("Je Revier nur eine Rolle")
        return v


class UserCreate(UserIn):
    username: Username


class UserOut(ORM):
    id: int
    username: str
    display_name: str
    is_admin: bool
    active: bool
    has_password: bool
    totp_active: bool
    last_login_at: datetime | None
    memberships: list[MembershipOut]


class LinkOut(BaseModel):
    # Pfad ab der Adresse der App
    path: str
    hours: int


class UserCreated(BaseModel):
    user: UserOut
    link: LinkOut


class RoleIn(BaseModel):
    name: Name
    permissions: list[str]

    @field_validator("permissions")
    @classmethod
    def _known(cls, v):
        if unknown := set(v) - set(PERMISSIONS):
            raise ValueError(f"Unbekannte Rechte: {', '.join(sorted(unknown))}")
        return [p for p in PERMISSIONS if p in v]


class RoleOut(ORM):
    id: int
    name: str
    permissions: list[str]


class PermissionOut(BaseModel):
    key: str
    label: str


class TerritoryIn(BaseModel):
    name: Name


class TerritoryOut(ORM):
    id: int
    name: str


class AuditOut(ORM):
    id: int
    at: datetime
    username: str
    action: str
    detail: str
    ip: str


class SystemSettings(BaseModel):
    require_totp: TotpPolicy


# ------------------------------------------------------------------ Karte

FacilityKind = Literal["highseat", "ladder", "drive_stand", "bait", "salt", "feeder", "camera", "other"]

Lon = Annotated[float, Field(ge=-180, le=180)]
Lat = Annotated[float, Field(ge=-90, le=90)]
Ring = Annotated[list[tuple[Lon, Lat]], Field(min_length=4)]
Boundary = Annotated[list[Annotated[list[Ring], Field(min_length=1, max_length=100)]], Field(min_length=1, max_length=100)]
MAX_BOUNDARY_POINTS = 20_000


class BoundaryIn(BaseModel):
    # null = Grenze entfernen
    boundary: Boundary | None

    @field_validator("boundary")
    @classmethod
    def _rings(cls, v):
        rings = [ring for polygon in v or [] for ring in polygon]
        if any(ring[0] != ring[-1] for ring in rings):
            raise ValueError("Die Grenze ist nicht geschlossen")
        if sum(map(len, rings)) > MAX_BOUNDARY_POINTS:
            raise ValueError(f"Die Grenze hat mehr als {MAX_BOUNDARY_POINTS} Punkte")
        return v


class TerritoryMap(ORM):
    id: int
    name: str
    boundary: Boundary | None


ParcelIds = Annotated[list[int], Field(max_length=5000)]


class ParcelMerge(BoundaryIn):
    """Flurstücke zur Grenze dazunehmen und abziehen; snap = Grenze vorher an die Flurstücke anpassen"""

    add: ParcelIds = []
    remove: ParcelIds = []
    snap: bool = False


ParcelKind = Literal["home", "farm", "public", "street"]


class ParcelSearch(BaseModel):
    boundary: Boundary
    kinds: list[ParcelKind]


class ParcelFound(BaseModel):
    id: int
    ha: float
    # Gruppe zum Abwählen, siehe parcels.KINDS; leer = Wald, Feld …
    kind: ParcelKind | Literal[""]


class ParcelOut(ParcelFound):
    # liegt sicher innerhalb: daran erkennt die Karte, ob das Flurstück im Revier liegt
    point: tuple[float, float]
    shape: list[list[list[tuple[float, float]]]]


class ParcelDistrict(BaseModel):
    key: str
    name: str


class ParcelDistrictLoaded(ParcelDistrict):
    count: int
    loaded_at: datetime
    bytes: int
    # vor 0.3.2 geladen: ohne Art
    outdated: bool


class ParcelJob(ORM):
    key: str
    name: str
    step: Literal["download", "convert", "done", "failed"]
    percent: int
    error: str


class ParcelStatus(BaseModel):
    loaded: list[ParcelDistrictLoaded]
    job: ParcelJob | None


class FacilityIn(BaseModel):
    kind: FacilityKind
    name: Name
    lat: Lat
    lon: Lon
    note: Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)] = ""
    # Windrichtungen, bei denen man hier nicht sitzt (16 Sektoren, 0 = N, 4 = O)
    no_go: Annotated[list[Annotated[int, Field(ge=0, le=15)]], Field(max_length=16), AfterValidator(lambda v: sorted(set(v)))] = []


class FacilityOut(FacilityIn, ORM):
    id: int


class WindStep(BaseModel):
    # Unix-Zeit
    at: int
    # woher, in Grad
    direction: int
    # km/h
    speed: int
    gusts: int


class SunDay(BaseModel):
    rise: int
    set: int


class WindOut(BaseModel):
    steps: list[WindStep]
    sun: list[SunDay]
    fetched_at: int


# ------------------------------------------------------------------ Aufgaben


class TaskItem(BaseModel):
    kind: Literal["material", "tool"]
    name: Name
    # frei: „2“, „3 m“, „1 Eimer“
    amount: Annotated[str, StringConstraints(strip_whitespace=True, max_length=50)] = ""


class TaskIn(BaseModel):
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
    facility_id: int | None = None
    note: Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)] = ""
    items: Annotated[list[TaskItem], Field(max_length=50)] = []
    due_on: date | None = None
    assignee_id: int | None = None


class TaskOut(TaskIn, ORM):
    id: int
    assignee_name: str | None
    done_at: datetime | None
    done_by_name: str | None


class TaskDone(BaseModel):
    done: bool


class MemberOut(ORM):
    id: int
    display_name: str


# ------------------------------------------------------------------ Strecke

Text200 = Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)]


class HarvestIn(BaseModel):
    species: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
    sex: Literal["m", "w"] | None = None
    animal_type: Annotated[str, StringConstraints(strip_whitespace=True, max_length=100)] = ""
    harvested_on: date
    harvested_at: Annotated[str, StringConstraints(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")] | None = None
    hunter: Text200 = ""
    facility_id: int | None = None
    # nur ohne Einrichtung, sonst setzt der Server ihren Namen ein
    place: Text200 = ""
    shot_lat: Lat | None = None
    shot_lon: Lon | None = None
    lat: Lat | None = None
    lon: Lon | None = None
    dressed_weight_g: Annotated[int, Field(gt=0, le=1_000_000)] | None = None
    note: Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)] = ""
    private: bool = False

    @model_validator(mode="after")
    def _positions(self):
        if (self.lat is None) != (self.lon is None) or (self.shot_lat is None) != (self.shot_lon is None):
            raise ValueError("Position braucht Breite und Länge")
        return self


class PhotoOut(ORM):
    id: int


class HarvestOut(HarvestIn, ORM):
    id: int
    owner_id: int
    owner_name: str
    photos: list[PhotoOut]


class HarvestShares(BaseModel):
    viewer_ids: Annotated[list[int], Field(max_length=500)]
