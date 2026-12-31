"""Karte: Reviergrenze, Flurstücke, Einrichtungen und Wind"""

import gzip
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import TypeAdapter
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import parcels, security, wind
from ..models import Facility
from ..schemas import BoundaryIn, FacilityIn, FacilityOut, Lat, Lon, ParcelFound, ParcelMerge, ParcelOut, ParcelSearch, TerritoryMap, WindOut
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


# Flurstücke ändern nichts am Revier: gespeichert wird erst mit PUT /boundary

_parcel_list = TypeAdapter(list[ParcelOut])


@router.get("/parcels", response_model=list[ParcelOut])
def list_parcels(_: EditTerritory, west: Lon, south: Lat, east: Lon, north: Lat):
    """Flurstücke im Kartenausschnitt; ohne geladenen Landkreis leer"""
    try:
        found = parcels.in_view(west, south, east, north)
    except parcels.ParcelError as e:
        raise HTTPException(422, str(e)) from e
    # am Handy zählt die Datenmenge
    body = gzip.compress(_parcel_list.dump_json(_parcel_list.validate_python(found)), 5)
    return Response(body, media_type="application/json", headers={"Content-Encoding": "gzip"})


@router.post("/parcels/by-kind", response_model=list[ParcelFound])
def parcels_by_kind(body: ParcelSearch, _: EditTerritory):
    try:
        return parcels.by_kind(body.model_dump(mode="json")["boundary"], body.kinds)
    except parcels.ParcelError as e:
        raise HTTPException(422, str(e)) from e


@router.post("/parcels/merge", response_model=BoundaryIn)
def merge_parcels(body: ParcelMerge, _: EditTerritory):
    try:
        return {"boundary": parcels.merge(body.model_dump(mode="json")["boundary"], body.add, body.remove, body.snap)}
    except parcels.ParcelError as e:
        raise HTTPException(422, str(e)) from e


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


# ------------------------------------------------------------------ Wind


@router.get("/wind", response_model=WindOut)
def get_wind(access: Member, db: Db):
    seats = db.execute(select(Facility.lat, Facility.lon).where(Facility.territory_id == access.territory.id)).all()
    place = wind.centre(access.territory.boundary, [tuple(s) for s in seats])
    if place is None:
        raise HTTPException(409, "Für den Wind fehlt der Ort: bitte zuerst die Grenze oder eine Einrichtung anlegen")
    try:
        return wind.forecast(*place)
    except wind.WindError as e:
        raise HTTPException(503, str(e)) from e
