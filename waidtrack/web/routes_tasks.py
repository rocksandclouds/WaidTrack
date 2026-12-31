"""Aufgaben im Revier mit Material und Werkzeug"""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from .. import security
from ..models import Facility, Membership, Task, User, utcnow
from ..schemas import MemberOut, TaskDone, TaskIn, TaskOut
from .deps import Access, Db, client_ip, territory_access

router = APIRouter(prefix="/api/territories/{territory_id}", tags=["tasks"])

Member = Annotated[Access, Depends(territory_access())]
EditTasks = Annotated[Access, Depends(territory_access("tasks.edit"))]
CompleteTasks = Annotated[Access, Depends(territory_access("tasks.complete"))]

MAX_DONE = 200


def _task(db: Session, access: Access, task_id: int) -> Task:
    row = db.get(Task, task_id)
    if row is None or row.territory_id != access.territory.id:
        raise HTTPException(404, "Aufgabe nicht gefunden")
    return row


def _members(territory_id: int):
    """Wer Aufgaben bekommen kann: Mitglieder des Reviers und Administratoren"""
    member = select(Membership.user_id).where(Membership.territory_id == territory_id)
    return select(User).where(User.active, or_(User.is_admin, User.id.in_(member))).order_by(User.display_name)


def _apply(db: Session, access: Access, row: Task, body: TaskIn) -> None:
    if body.facility_id is not None:
        facility = db.get(Facility, body.facility_id)
        if facility is None or facility.territory_id != access.territory.id:
            raise HTTPException(422, "Einrichtung nicht gefunden")
    # wer inzwischen nicht mehr dabei ist, darf beim Bearbeiten stehen bleiben
    if body.assignee_id is not None and body.assignee_id != row.assignee_id:
        if db.scalar(_members(access.territory.id).where(User.id == body.assignee_id)) is None:
            raise HTTPException(422, "Diese Person gehört nicht zum Revier")
    for key, value in body.model_dump().items():
        setattr(row, key, value)


@router.get("/members", response_model=list[MemberOut])
def list_members(access: Member, db: Db):
    return db.scalars(_members(access.territory.id)).all()


@router.get("/tasks", response_model=list[TaskOut])
def list_tasks(access: Member, db: Db, done: bool = False):
    """Offene Aufgaben, die dringendsten zuerst, oder die zuletzt erledigten"""
    query = select(Task).where(Task.territory_id == access.territory.id)
    if done:
        query = query.where(Task.done_at.is_not(None)).order_by(Task.done_at.desc(), Task.id.desc()).limit(MAX_DONE)
    else:
        query = query.where(Task.done_at.is_(None)).order_by(Task.due_on.is_(None), Task.due_on, Task.id)
    return db.scalars(query).all()


@router.post("/tasks", response_model=TaskOut, status_code=201)
def create_task(body: TaskIn, access: EditTasks, db: Db):
    row = Task(territory_id=access.territory.id)
    _apply(db, access, row, body)
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


@router.put("/tasks/{task_id}", response_model=TaskOut)
def update_task(task_id: int, body: TaskIn, access: EditTasks, db: Db):
    row = _task(db, access, task_id)
    _apply(db, access, row, body)
    db.commit()
    db.refresh(row)
    return row


@router.put("/tasks/{task_id}/done", response_model=TaskOut)
def complete_task(task_id: int, body: TaskDone, access: CompleteTasks, db: Db):
    row = _task(db, access, task_id)
    # schon erledigt: nicht überschreiben, wer es war
    if body.done != (row.done_at is not None):
        row.done_at, row.done_by_id = (utcnow(), access.user.id) if body.done else (None, None)
        db.commit()
        db.refresh(row)
    return row


@router.delete("/tasks/{task_id}", status_code=204)
def delete_task(task_id: int, request: Request, access: EditTasks, db: Db):
    row = _task(db, access, task_id)
    security.audit(db, "task.deleted", username=access.user.username, detail=row.title, ip=client_ip(request))
    db.delete(row)
    db.commit()
