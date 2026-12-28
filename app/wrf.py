"""Read-only document generation. Only form values cross the PDF boundary."""
import os
import re
from datetime import date, datetime, time, timezone
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel, ConfigDict, Field, PositiveInt, field_validator
from sqlalchemy import select

from app.models import Assignment, Department, Location, Personnel, Request, User
from app.report_pdf import render_pdf, templates
from app.reports import Admin, DB, MANILA

router = APIRouter(prefix="/requests/admin", tags=["Work request forms"])
ELIGIBLE = {"approved", "in_progress", "on_hold", "completed"}
STANDARD = ("Electrical", "Plumbing", "Repair and Maintenance")
NO_STORE = "private, no-store"
ShortText = Annotated[str, Field(max_length=200)]


class FormValues(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    office: Annotated[str, Field(max_length=300)]
    description: Annotated[str, Field(max_length=5000)]
    location: Annotated[str, Field(max_length=1000)]
    duration: ShortText
    date_start: date | None
    date_finish: date | None
    time_start: time | None
    time_finish: time | None
    personnel_needed: Annotated[int, Field(strict=True, ge=0, le=9999)] | None
    materials: Literal["available", "unavailable"] | None
    personnel: list[Annotated[PositiveInt, Field(strict=True)]] = Field(max_length=500)
    checked_only: bool = Field(strict=True)
    requested_by: ShortText
    recommending: ShortText
    approver: ShortText

    @field_validator("date_start", "date_finish", "time_start", "time_finish", mode="before")
    @classmethod
    def validate_format(cls, value, info):
        pattern = r"\d{4}-\d{2}-\d{2}" if info.field_name.startswith("date") else r"\d{2}:\d{2}"
        if value is not None and (not isinstance(value, str) or not re.fullmatch(pattern, value)):
            raise ValueError("Use YYYY-MM-DD dates and HH:MM times")
        return value


def local_date(value):
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(MANILA).date()


def document(db, request_id, edits=None):
    item = db.get(Request, request_id)
    if not item:
        raise HTTPException(404, "Request not found")
    if item.status not in ELIGIBLE:
        raise HTTPException(409, "This request is not eligible for a work request form.")

    assigned = set(db.scalars(select(Assignment.personnel_id).filter_by(request_id=request_id)))
    roster = db.execute(select(Personnel.id, Personnel.full_name).where(
        Personnel.is_active | Personnel.id.in_(assigned)).order_by(Personnel.id)).all()
    if edits:
        values = edits.model_dump()
        selected = set(edits.personnel)
        if len(selected) != len(edits.personnel) or not selected.issubset({p.id for p in roster}):
            raise HTTPException(422, "Invalid personnel selection. Reopen the form to refresh the list.")
        if edits.checked_only:
            roster = [p for p in roster if p.id in selected]
    else:
        office = "Anonymous Report"
        if item.submitted_by is not None:
            office = db.scalar(select(Department.name).join(User, User.department_id == Department.id)
                               .where(User.id == item.submitted_by)) or ""
        building = db.scalar(select(Location.name).where(Location.id == item.location_id))
        values = dict(
            office=office, description=item.description,
            location=" — ".join(filter(None, (building, item.location_details))),
            date_finish=local_date(item.completed_at) if item.completed_at else item.estimated_completion_date,
            personnel_needed=len(assigned) or None, personnel=assigned, materials=item.materials_status,
            recommending=os.getenv("V2_WRF_RECOMMENDING", "JUDE J. JABILLES"),
            approver=os.getenv("V2_WRF_APPROVER", "DR. RICHARD P. IMPAS"),
        )
    for key, value in values.items():
        if isinstance(value, time):
            values[key] = value.strftime("%H:%M")
        elif value is None:
            values[key] = ""
    return templates.get_template("work_request.html").render(
        values=values, preview=edits is None, roster=roster, standard=STANDARD,
        category=item.request_type, submitted=local_date(item.created_at),
        estimated=item.completed_at is None,
        office_title=os.getenv("V2_WRF_OFFICE_TITLE", "Office Head"),
        recommending_title=os.getenv("V2_WRF_RECOMMENDING_TITLE",
                                     "Head, Maintenance and Engineering Services Office"),
        approver_title=os.getenv("V2_WRF_APPROVER_TITLE", "Head, Administrative and Finance Services"),
    )


@router.get("/{request_id}/wrf")
def preview(request_id: int, db: DB, admin: Admin, response: Response):
    response.headers["Cache-Control"] = NO_STORE
    return {"html": document(db, request_id)}


@router.post("/{request_id}/wrf.pdf", response_class=Response,
             responses={200: {"content": {"application/pdf": {}}}})
def download(request_id: int, edits: FormValues, db: DB, admin: Admin):
    html = document(db, request_id, edits)
    db.close()
    pdf = render_pdf(html, single_page=True)
    filename = f"WRF-{request_id:03d}-{datetime.now(MANILA):%Y-%m-%d}.pdf"
    return Response(pdf, media_type="application/pdf", headers={
        "Cache-Control": NO_STORE, "Content-Disposition": f'attachment; filename="{filename}"',
    })
