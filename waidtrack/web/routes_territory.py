"""Karte: Reviergrenze und Einrichtungen"""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import security
from ..models import Facility
from ..schemas import BoundaryIn, FacilityIn, FacilityOut, TerritoryMap
from .deps import Access, Db, client_ip, territory_access

router = APIRouter(prefix="/api/territories/{territory_id}", tags=["territory"])

Member = Annotated[Access, Depends(territory_access())]
EditTerritory = Annotated[Access, Depends(territory_access("territory.edit"))]
EditFacilities = Annotated[Access, Depends(territory_access("facilities.edit"))]


@router.get("", response_model=TerritoryMap)
def get_territory(access: Member):
    return access.territory


@router.put("/boundary", response_model=TerritoryMap)
def set_boundary(body: BoundaryIn, request: Request, access: EditTerritory, db: Db):
    access.territory.boundary = body.model_dump(mode="json")["boundary"]
    detail = f"{access.territory.name}: {'geändert' if body.boundary else 'entfernt'}"
    security.audit(db, "boundary.updated", username=access.user.username, detail=detail, ip=client_ip(request))
    db.commit()
    return access.territory


# ------------------------------------------------------------------ Einrichtungen


def _facility(db: Session, access: Access, facility_id: int) -> Facility:
    row = db.get(Facility, facility_id)
    if row is None or row.territory_id != access.territory.id:
        raise HTTPException(404, "Einrichtung nicht gefunden")
    return row


@router.get("/facilities", response_model=list[FacilityOut])
def list_facilities(access: Member, db: Db):
    return db.scalars(select(Facility).where(Facility.territory_id == access.territory.id).order_by(Facility.name)).all()


@router.post("/facilities", response_model=FacilityOut, status_code=201)
def create_facility(body: FacilityIn, access: EditFacilities, db: Db):
    row = Facility(territory_id=access.territory.id, **body.model_dump())
    db.add(row)
    db.commit()
    return row


@router.put("/facilities/{facility_id}", response_model=FacilityOut)
def update_facility(facility_id: int, body: FacilityIn, access: EditFacilities, db: Db):
    row = _facility(db, access, facility_id)
    for key, value in body.model_dump().items():
        setattr(row, key, value)
    db.commit()
    return row


@router.delete("/facilities/{facility_id}", status_code=204)
def delete_facility(facility_id: int, request: Request, access: EditFacilities, db: Db):
    row = _facility(db, access, facility_id)
    security.audit(db, "facility.deleted", username=access.user.username, detail=row.name, ip=client_ip(request))
    db.delete(row)
    db.commit()
