from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.models import MaintenanceRequest, User
from app.security import require_roles
from app.services.report_docx import build_monthly_docx
from app.services.report_pdf import build_monthly_pdf
from app.services.report_service import prepare_monthly_report


router = APIRouter(prefix="/reports", tags=["Reports"])


@router.get("/summary")
def summary(
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("maintenance_secretary")),
):
    total = db.query(MaintenanceRequest).count()
    rows = (
        db.query(MaintenanceRequest.status, func.count(MaintenanceRequest.id))
        .group_by(MaintenanceRequest.status)
        .all()
    )
    return {
        "total_requests": total,
        "by_status": {status: count for status, count in rows},
    }


def _prepared_by_name(user: User) -> str:
    return f"{user.first_name} {user.last_name}".strip()


@router.get("/monthly.pdf")
def monthly_pdf(
    month: int,
    year: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("maintenance_secretary")),
):
    report = prepare_monthly_report(
        db,
        month,
        year,
        prepared_by_name=_prepared_by_name(user),
    )
    buffer = build_monthly_pdf(report)
    return StreamingResponse(
        buffer,
        media_type="application/pdf",
        headers={
            "Content-Disposition": (
                f"attachment; filename=evsu_monthly_accomplishment_report_"
                f"{year}_{month:02}.pdf"
            )
        },
    )


@router.get("/monthly.docx")
def monthly_docx(
    month: int,
    year: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("maintenance_secretary")),
):
    report = prepare_monthly_report(
        db,
        month,
        year,
        prepared_by_name=_prepared_by_name(user),
    )
    buffer = build_monthly_docx(report)
    return StreamingResponse(
        buffer,
        media_type=(
            "application/vnd.openxmlformats-officedocument."
            "wordprocessingml.document"
        ),
        headers={
            "Content-Disposition": (
                f"attachment; filename=evsu_monthly_accomplishment_report_"
                f"{year}_{month:02}.docx"
            )
        },
    )
