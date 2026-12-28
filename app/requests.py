from typing import Annotated
import secrets

from fastapi import APIRouter, Depends, Form, HTTPException, Query, Response, UploadFile
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app import evidence, workflow
from app.auth import throttle
from app.database import get_db
from app.models import Assignment, Attachment, Location, Personnel, Request, RequestUpdate, User
from app.security import ADMIN, SECRETARY, require_roles


def no_store(response: Response):
    response.headers["Cache-Control"] = "private, no-store"


router = APIRouter(prefix="/requests", tags=["Requests"], dependencies=[Depends(no_store)])
DB = Annotated[Session, Depends(get_db)]
Secretary = Annotated[User, Depends(require_roles(SECRETARY))]
Admin = Annotated[User, Depends(require_roles(ADMIN))]
limited = [Depends(throttle)]
TYPES = ("Electrical", "Plumbing", "Repair and Maintenance", "Cleaning", "Other")
WARNING = "Do not include names, contact information or identifying details in text or photos."


class Submission(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    request_type: str
    location_id: int | None = Field(None, gt=0, le=2147483647)
    location_details: str = Field(min_length=1, description="Specific room, floor or landmark")
    description: str = Field(min_length=1)
    photo: UploadFile


FormData = Annotated[Submission, Form(media_type="multipart/form-data")]


class Tracking(BaseModel):
    model_config = ConfigDict(extra="forbid")
    request_code: str = Field(pattern=r"^WRF-[0-9A-F]{32}$", min_length=36, max_length=36)


def active_locations(db: DB):
    locations = db.execute(select(Location.id, Location.name)
                           .where(Location.is_active).order_by(Location.name))
    return [dict(row) for row in locations.mappings()]


@router.get("/options")
def options(db: DB):
    return {"request_types": TYPES, "locations": active_locations(db),
            "privacy_notice": WARNING}


def submit(db, data, owner_id):
    if data.request_type not in TYPES:
        raise HTTPException(422, "Choose a listed request type")
    if data.location_id:
        location = db.get(Location, data.location_id, with_for_update={"read": True})
        if not location or not location.is_active:
            raise HTTPException(422, "Choose an active location")
    photo = evidence.validate(data.photo)
    for _ in range(4):
        code = "WRF-" + secrets.token_hex(16).upper()
        statement = insert(Request).values(
            request_code=code, submitted_by=owner_id, status="pending",
            request_type=data.request_type, location_id=data.location_id,
            location_details=data.location_details, description=data.description,
        ).on_conflict_do_nothing(index_elements=[Request.request_code]).returning(Request.id)
        request_id = db.scalar(statement)
        if request_id is not None:
            evidence.commit_with_photo(db, request_id, "initial", photo)
            return {"request_code": code, "status": "pending"}
    raise HTTPException(503, "Unable to issue a tracking code. Try again.")


@router.post("/public", status_code=201, dependencies=limited, description=WARNING)
def public_submit(data: FormData, db: DB):
    return submit(db, data, None)


@router.post("/mine", status_code=201, dependencies=limited, description=WARNING)
def secretary_submit(data: FormData, db: DB, user: Secretary):
    return submit(db, data, user.id)


def summary(item, location):
    # Unlisted location text can contain identifying details.
    return dict(status=item.status, request_type=item.request_type,
                location=location or "Unlisted location", created_at=item.created_at,
                budget_status=item.budget_status, materials_status=item.materials_status,
                estimated_completion_date=item.estimated_completion_date,
                completed_at=item.completed_at)


@router.post("/track", dependencies=limited)
def track(data: Tracking, db: DB):
    row = db.execute(select(Request, Location.name).outerjoin(Location)
                     .where(Request.request_code == data.request_code)).one_or_none()
    if not row:
        raise HTTPException(404, "Request not found")
    # Omit same-status activity such as assignments, progress notes and photos.
    milestones = []
    previous = "pending"
    updates = select(RequestUpdate.status, RequestUpdate.created_at).where(
        RequestUpdate.request_id == row[0].id).order_by(RequestUpdate.id)
    for status, created_at in db.execute(updates):
        if status != previous:
            milestones.append(dict(status=status, created_at=created_at))
            previous = status
    return dict(summary(*row), milestones=milestones)


def listing(db, owner_id, offset, limit):
    query = select(Request, Location.name).outerjoin(Location)
    if owner_id is not None:
        query = query.where(Request.submitted_by == owner_id)
    rows = db.execute(query.order_by(Request.id.desc()).offset(offset).limit(limit))
    return [dict(summary(item, name), id=item.id, description=item.description,
                 location_details=item.location_details) for item, name in rows]


@router.get("/mine")
def mine(db: DB, user: Secretary, offset: int = Query(0, ge=0), limit: int = Query(50, ge=1, le=100)):
    return listing(db, user.id, offset, limit)


@router.get("/admin")
def queue(db: DB, admin: Admin, offset: int = Query(0, ge=0), limit: int = Query(50, ge=1, le=100)):
    return listing(db, None, offset, limit)


def find(db, request_id, owner_id=None, lock=False):
    query = select(Request).where(Request.id == request_id)
    if owner_id is not None:
        query = query.where(Request.submitted_by == owner_id)
    item = db.scalar(query.with_for_update() if lock else query)
    if not item:
        raise HTTPException(404, "Request not found")
    return item


def details(db, item, internal):
    name = db.scalar(select(Location.name).where(Location.id == item.location_id))
    result = dict(summary(item, name), id=item.id, description=item.description,
                  location_details=item.location_details, updated_at=item.updated_at)
    photos = db.execute(select(Attachment.id, Attachment.attachment_type, Attachment.created_at)
                        .filter_by(request_id=item.id).order_by(Attachment.id))
    result["attachments"] = [dict(row) for row in photos.mappings()]
    fields = [RequestUpdate.status, RequestUpdate.created_at]
    if internal:
        fields.extend([RequestUpdate.updated_by, RequestUpdate.remarks])
        result["submitted_by"] = item.submitted_by
        result["personnel_ids"] = db.scalars(select(Assignment.personnel_id)
                                             .filter_by(request_id=item.id)).all()
    history = db.execute(select(*fields).filter_by(request_id=item.id).order_by(RequestUpdate.id))
    result["history"] = [dict(row) for row in history.mappings()]
    return result


@router.get("/mine/{request_id}")
def own_detail(request_id: int, db: DB, user: Secretary):
    return details(db, find(db, request_id, user.id), False)


@router.get("/admin/{request_id}")
def admin_detail(request_id: int, db: DB, admin: Admin):
    return details(db, find(db, request_id), True)


@router.patch("/admin/{request_id}")
def update(request_id: int, change: workflow.Review, db: DB, admin: Admin):
    item = find(db, request_id, lock=True)
    workflow.review(db, item, admin.id, change)
    result = {"status": item.status, "updated_at": item.updated_at, "completed_at": item.completed_at}
    db.commit()
    return result


def change_assignment(db, request_id, personnel_id, actor_id, *, remove):
    item = find(db, request_id, lock=True)
    if item.status not in {"approved", "on_hold", "in_progress"}:
        raise HTTPException(409, "Assignments require an open accepted request")
    person = db.get(Personnel, personnel_id, with_for_update={"read": True})
    if person is None:
        raise HTTPException(404, "Personnel record not found")
    pair = dict(request_id=request_id, personnel_id=personnel_id)
    assignment = db.scalar(select(Assignment).filter_by(**pair))
    if remove:
        if assignment is None:
            raise HTTPException(404, "Assignment not found")
        db.delete(assignment)
        action = "Removed"
    else:
        if not person.is_active:
            raise HTTPException(409, "Choose active personnel")
        if assignment is not None:
            raise HTTPException(409, "Already assigned")
        db.add(Assignment(**pair))
        action = "Assigned"
    workflow.record_update(db, item, actor_id, f"{action} {person.full_name} (personnel #{person.id})")
    result = dict(pair, status=item.status, assigned=not remove)
    db.commit()
    return result


@router.post("/admin/{request_id}/assignments/{personnel_id}", status_code=201)
def assign(request_id: int, personnel_id: int, db: DB, admin: Admin):
    return change_assignment(db, request_id, personnel_id, admin.id, remove=False)


@router.delete("/admin/{request_id}/assignments/{personnel_id}")
def unassign(request_id: int, personnel_id: int, db: DB, admin: Admin):
    return change_assignment(db, request_id, personnel_id, admin.id, remove=True)


@router.post("/admin/{request_id}/progress", status_code=201)
def progress(request_id: int, db: DB, admin: Admin, photo: UploadFile, remarks: str = Form(...)):
    item = find(db, request_id, lock=True)
    if item.status not in {"approved", "in_progress", "on_hold"}:
        raise HTTPException(409, "Progress photos require an open accepted request")
    if not remarks.strip():
        raise HTTPException(422, "Describe the progress photo")
    image = evidence.validate(photo)
    workflow.record_update(db, item, admin.id, "Progress photo: " + remarks.strip())
    evidence.commit_with_photo(db, item.id, "progress", image)
    return {"message": "Progress recorded"}


@router.get("/attachments/{attachment_id}")
def attachment(attachment_id: int, db: DB, user: User = Depends(require_roles(ADMIN, SECRETARY))):
    query = select(Attachment.filename).join(Request).where(Attachment.id == attachment_id)
    if user.role == SECRETARY:
        query = query.where(Request.submitted_by == user.id)
    filename = db.scalar(query)
    if not filename:
        raise HTTPException(404, "Photo not found")
    return evidence.download(filename)
