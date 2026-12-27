"""Monthly submission statistics and completed work for MESO."""

from datetime import datetime, timezone
from typing import Annotated
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy import and_, func, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Assignment, Department, Location, Personnel, Request, User
from app.report_pdf import build_monthly_pdf
from app.security import ADMIN, SECRETARY, require_roles
from app.workflow import NEXT

MANILA = ZoneInfo("Asia/Manila")
router = APIRouter(prefix="/reports", tags=["Reports"])
Admin = Annotated[User, Depends(require_roles(ADMIN))]
DB = Annotated[Session, Depends(get_db)]
Month = Annotated[int, Query(ge=1, le=12)]
Year = Annotated[int, Query(ge=2, le=9998)]


def boundaries(month, year):
    start = datetime(year, month, 1, tzinfo=MANILA)
    end = datetime(year + (month == 12), month % 12 + 1, 1, tzinfo=MANILA)
    return start.astimezone(timezone.utc), end.astimezone(timezone.utc)


def accomplishments(db, start, end):
    # A left join keeps unassigned work and historical inactive personnel.
    rows = db.execute(
        select(Request.id, Request.completed_at, Request.request_type, Request.description,
               Location.name, User.full_name, Department.name, Personnel.full_name)
        .select_from(Request)
        .outerjoin(Location, Location.id == Request.location_id)
        .outerjoin(User, and_(User.id == Request.submitted_by, User.role == SECRETARY))
        .outerjoin(Department, Department.id == User.department_id)
        .outerjoin(Assignment, Assignment.request_id == Request.id)
        .outerjoin(Personnel, Personnel.id == Assignment.personnel_id)
        .where(Request.status == "completed", Request.completed_at >= start,
               Request.completed_at < end)
        .order_by(Request.completed_at, Request.id, Personnel.full_name, Personnel.id)
    )
    entries = {}
    for key, finished, category, description, location, secretary, department, worker in rows:
        if key not in entries:
            if finished.tzinfo is None:  # SQLite fixtures store UTC without an offset.
                finished = finished.replace(tzinfo=timezone.utc)
            entries[key] = {
                "completed_at": finished.astimezone(MANILA),
                "request_type": category,
                "location": location or "Unlisted location",
                "personnel": [],
            }
            # Anonymous free text may contain names or contact details.
            if secretary:
                entries[key].update(requestor=secretary, department=department,
                                    description=" ".join(description.split()))
        if worker:
            entries[key]["personnel"].append(worker)
    return list(entries.values())


@router.get("/summary")
def summary(month: Month, year: Year, db: DB, admin: Admin, response: Response):
    start, end = boundaries(month, year)
    counts = dict.fromkeys(NEXT, 0)
    counts.update(db.execute(
        select(Request.status, func.count()).where(Request.created_at >= start,
                                                   Request.created_at < end)
        .group_by(Request.status)
    ).all())
    entries = accomplishments(db, start, end)
    response.headers["Cache-Control"] = "private, no-store"
    return dict(month=month, year=year, total_requests=sum(counts.values()),
                by_status=counts, completed_count=len(entries), accomplishments=entries)


@router.get("/monthly.pdf", response_class=Response,
            responses={200: {"content": {"application/pdf": {}}}})
def monthly_pdf(month: Month, year: Year, db: DB, admin: Admin):
    entries = accomplishments(db, *boundaries(month, year))
    prepared_by = admin.full_name
    db.close()  # Release the connection before launching Chromium.
    pdf = build_monthly_pdf(entries, month, year, prepared_by)
    return Response(pdf, media_type="application/pdf", headers={
        "Cache-Control": "private, no-store",
        "Content-Disposition": f'attachment; filename="evsu_monthly_accomplishment_report_{year}_{month:02}.pdf"',
    })
