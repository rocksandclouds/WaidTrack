"""Strecke: gehört dem Benutzer, andere sehen sie nur nach Freigabe (Administratoren immer)"""

from typing import Annotated

from fastapi import APIRouter, Body, Depends, HTTPException, Request
from fastapi.responses import FileResponse
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from .. import photos, security
from ..models import Facility, Harvest, HarvestPhoto, HarvestShare
from ..schemas import HarvestIn, HarvestOut, HarvestShares, PhotoOut
from .deps import Access, Db, client_ip, territory_access
from .routes_tasks import members

router = APIRouter(prefix="/api/territories/{territory_id}/harvest", tags=["harvest"])

Member = Annotated[Access, Depends(territory_access())]
Record = Annotated[Access, Depends(territory_access("harvest.record"))]

MAX_PHOTOS = 12


def _visible(access: Access):
    """Alles, was dieser Benutzer sehen darf. Jede Abfrage der Strecke muss hierüber laufen."""
    query = select(Harvest).where(Harvest.territory_id == access.territory.id)
    if access.user.is_admin:
        return query
    owners = select(HarvestShare.owner_id).where(
        HarvestShare.territory_id == access.territory.id, HarvestShare.viewer_id == access.user.id
    )
    return query.where(or_(Harvest.owner_id == access.user.id, Harvest.owner_id.in_(owners) & ~Harvest.private))


def _own(db: Session, access: Access, harvest_id: int) -> Harvest:
    row = db.scalar(_visible(access).where(Harvest.id == harvest_id))
    if row is None:
        raise HTTPException(404, "Stück nicht gefunden")
    if row.owner_id != access.user.id:
        raise HTTPException(403, "Ändern kann nur, wem das Stück gehört")
    return row


def _apply(db: Session, access: Access, row: Harvest, body: HarvestIn) -> None:
    data = body.model_dump()
    if body.facility_id is not None:
        facility = db.get(Facility, body.facility_id)
        if facility is None or facility.territory_id != access.territory.id:
            raise HTTPException(422, "Einrichtung nicht gefunden")
        data |= {"place": facility.name, "shot_lat": None, "shot_lon": None}
    for key, value in data.items():
        setattr(row, key, value)


@router.get("", response_model=list[HarvestOut])
def list_harvest(access: Member, db: Db):
    return db.scalars(_visible(access).order_by(Harvest.harvested_on.desc(), Harvest.id.desc())).all()


@router.post("", response_model=HarvestOut, status_code=201)
def create_harvest(body: HarvestIn, access: Record, db: Db):
    row = Harvest(territory_id=access.territory.id, owner_id=access.user.id)
    _apply(db, access, row, body)
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


# ------------------------------------------------------------------ Freigabe


@router.get("/shares", response_model=HarvestShares)
def get_shares(access: Record, db: Db):
    query = select(HarvestShare.viewer_id).where(
        HarvestShare.territory_id == access.territory.id, HarvestShare.owner_id == access.user.id
    )
    return {"viewer_ids": db.scalars(query).all()}


@router.put("/shares", response_model=HarvestShares)
def set_shares(body: HarvestShares, request: Request, access: Record, db: Db):
    people = {u.id: u.username for u in db.scalars(members(access.territory.id)) if u.id != access.user.id}
    wanted = set(body.viewer_ids)
    if not wanted <= set(people):
        raise HTTPException(422, "Diese Person gehört nicht zum Revier")
    rows = db.scalars(select(HarvestShare).where(
        HarvestShare.territory_id == access.territory.id, HarvestShare.owner_id == access.user.id
    )).all()
    for row in rows:
        if row.viewer_id in wanted:
            wanted.remove(row.viewer_id)
        else:
            db.delete(row)
    db.add_all(HarvestShare(territory_id=access.territory.id, owner_id=access.user.id, viewer_id=v) for v in wanted)
    names = ", ".join(sorted(people[v] for v in set(body.viewer_ids))) or "niemand"
    security.audit(db, "harvest.shared", username=access.user.username, detail=names[:300], ip=client_ip(request))
    db.commit()
    return {"viewer_ids": sorted(set(body.viewer_ids))}


# ------------------------------------------------------------------ Fotos


@router.get("/photos/{photo_id}.jpg", response_class=FileResponse)
def get_photo(photo_id: int, access: Member, db: Db, thumb: bool = False):
    name = db.scalar(
        select(HarvestPhoto.name).where(
            HarvestPhoto.id == photo_id, HarvestPhoto.harvest_id.in_(_visible(access).with_only_columns(Harvest.id))
        )
    )
    path = photos.photo_path(name, thumb) if name else None
    if path is None or not path.is_file():
        raise HTTPException(404, "Foto nicht gefunden")
    # kurz und nur im Browser: nach dem Entzug einer Freigabe soll nichts lange liegen bleiben
    return FileResponse(path, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=3600"})


@router.post("/{harvest_id}/photos", response_model=PhotoOut, status_code=201)
def add_photo(harvest_id: int, access: Record, db: Db, image: Annotated[bytes, Body(media_type="image/jpeg")]):
    row = _own(db, access, harvest_id)
    if len(row.photos) >= MAX_PHOTOS:
        raise HTTPException(422, f"Höchstens {MAX_PHOTOS} Fotos je Stück")
    try:
        photo = HarvestPhoto(harvest_id=row.id, name=photos.save(image))
    except photos.PhotoError as e:
        raise HTTPException(422, str(e)) from e
    db.add(photo)
    db.commit()
    return photo


@router.delete("/photos/{photo_id}", status_code=204)
def delete_photo(photo_id: int, access: Record, db: Db):
    photo = db.get(HarvestPhoto, photo_id)
    if photo is None:
        raise HTTPException(404, "Foto nicht gefunden")
    _own(db, access, photo.harvest_id)
    name = photo.name
    db.delete(photo)
    db.commit()
    photos.discard(name)


# ------------------------------------------------------------------ einzelnes Stück


@router.put("/{harvest_id}", response_model=HarvestOut)
def update_harvest(harvest_id: int, body: HarvestIn, access: Record, db: Db):
    row = _own(db, access, harvest_id)
    _apply(db, access, row, body)
    db.commit()
    db.refresh(row)
    return row


@router.delete("/{harvest_id}", status_code=204)
def delete_harvest(harvest_id: int, request: Request, access: Record, db: Db):
    row = _own(db, access, harvest_id)
    names = [p.name for p in row.photos]
    detail = f"{row.species} {row.harvested_on:%d.%m.%Y}"
    security.audit(db, "harvest.deleted", username=access.user.username, detail=detail, ip=client_ip(request))
    db.delete(row)
    db.commit()
    for name in names:
        photos.discard(name)
