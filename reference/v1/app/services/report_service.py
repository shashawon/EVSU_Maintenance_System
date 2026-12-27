from datetime import datetime
from typing import Any

from fastapi import HTTPException
from sqlalchemy import extract, func
from sqlalchemy.orm import Session

from app.models.models import MaintenanceAssignment, MaintenanceRequest


MONTHLY_REPORT_PAGE_SIZE = 13
DEFAULT_APPROVER_NAME = "JUDE J. JABILLES"
DEFAULT_APPROVER_TITLE = "Head, MESO"
REPORT_OFFICE_NAME = "Maintenance and Engineering Services Office"


def _finished_report_rows(db: Session, month: int, year: int):
    finished_at = func.max(MaintenanceAssignment.completed_at).label("finished_at")
    return (
        db.query(MaintenanceRequest, finished_at)
        .join(
            MaintenanceAssignment,
            MaintenanceAssignment.request_id == MaintenanceRequest.id,
        )
        .filter(
            MaintenanceRequest.status == "resolved",
            MaintenanceAssignment.completed_at.isnot(None),
            extract("month", MaintenanceAssignment.completed_at) == month,
            extract("year", MaintenanceAssignment.completed_at) == year,
        )
        .group_by(MaintenanceRequest.id)
        .order_by(finished_at)
        .all()
    )


def _prepare_entry(
    request: MaintenanceRequest, finished_at: datetime
) -> dict[str, str]:
    submitter = request.submitter
    requestor_signature = ""
    if submitter and submitter.role == "department_secretary":
        requestor_signature = (
            f"{submitter.first_name} {submitter.last_name}".strip().upper()
        )

    details = " ".join((request.description or "").split()).strip()
    location = " ".join((request.location or "").split()).strip()
    if details and details[-1] not in ".!?":
        details += "."
    work_description = (
        f"{request.request_type}: {details or 'No details provided'}"
    )
    if location:
        work_description += f" Location: {location}."

    return {
        "date": finished_at.strftime("%b %d, %Y") if finished_at else "",
        "work_description": work_description,
        "requestor_signature": requestor_signature,
        "location": location,
    }


def prepare_monthly_report(
    db: Session,
    month: int,
    year: int,
    *,
    prepared_by_name: str = "",
) -> dict[str, Any]:
    if month < 1 or month > 12:
        raise HTTPException(400, "Month must be 1 to 12")
    if year < 1 or year > 9999:
        raise HTTPException(400, "Year must be between 1 and 9999")

    entries = [
        _prepare_entry(request, finished_at)
        for request, finished_at in _finished_report_rows(db, month, year)
    ]
    locations = sorted({entry["location"] for entry in entries if entry["location"]})
    location_label = ""
    if len(locations) == 1:
        location_label = locations[0]
    elif locations:
        location_label = "Various locations"
    pages = [
        entries[index : index + MONTHLY_REPORT_PAGE_SIZE]
        for index in range(0, len(entries), MONTHLY_REPORT_PAGE_SIZE)
    ] or [[]]

    return {
        "title": "MONTHLY ACCOMPLISHMENT REPORT",
        "office_name": REPORT_OFFICE_NAME,
        "month": month,
        "year": year,
        "month_label": datetime(year, month, 1).strftime("%B %Y"),
        "location": location_label,
        "entries": entries,
        "pages": pages,
        "prepared_by_name": prepared_by_name.strip(),
        "approver_name": DEFAULT_APPROVER_NAME,
        "approver_title": DEFAULT_APPROVER_TITLE,
    }
