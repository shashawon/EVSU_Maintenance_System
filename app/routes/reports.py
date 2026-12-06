from datetime import datetime
from io import BytesIO
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session
from sqlalchemy import func, extract
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas
from docx import Document
from app.database import get_db
from app.models.models import User, MaintenanceRequest, MaintenanceAssignment
from app.security import require_roles

router = APIRouter(prefix="/reports", tags=["Reports"])

@router.get("/summary")
def summary(db: Session = Depends(get_db), user: User = Depends(require_roles("maintenance_secretary"))):
    total = db.query(MaintenanceRequest).count()
    rows = db.query(MaintenanceRequest.status, func.count(MaintenanceRequest.id)).group_by(MaintenanceRequest.status).all()
    return {"total_requests": total, "by_status": {status: count for status, count in rows}}

def report_rows(db, month, year):
    q = db.query(MaintenanceRequest).filter(
        extract("month", MaintenanceRequest.created_at) == month,
        extract("year", MaintenanceRequest.created_at) == year
    ).order_by(MaintenanceRequest.created_at)
    return q.all()

@router.get("/monthly.pdf")
def monthly_pdf(month: int, year: int, db: Session = Depends(get_db),
                user: User = Depends(require_roles("maintenance_secretary"))):
    if month < 1 or month > 12:
        raise HTTPException(400, "Month must be 1 to 12")
    rows = report_rows(db, month, year)
    buffer = BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=A4)
    width, height = A4
    y = height - 50
    pdf.setFont("Helvetica-Bold", 16)
    pdf.drawString(40, y, f"EVSU Maintenance Accomplishment Report - {month}/{year}")
    y -= 35
    pdf.setFont("Helvetica", 9)
    for r in rows:
        line = f"{r.request_code} | {r.request_type} | {r.location} | {r.status}"
        pdf.drawString(40, y, line[:115])
        y -= 18
        if y < 50:
            pdf.showPage()
            y = height - 50
            pdf.setFont("Helvetica", 9)
    pdf.save()
    buffer.seek(0)
    return StreamingResponse(buffer, media_type="application/pdf",
        headers={"Content-Disposition": f"attachment; filename=evsu_report_{year}_{month:02}.pdf"})

@router.get("/monthly.docx")
def monthly_docx(month: int, year: int, db: Session = Depends(get_db),
                 user: User = Depends(require_roles("maintenance_secretary"))):
    if month < 1 or month > 12:
        raise HTTPException(400, "Month must be 1 to 12")
    rows = report_rows(db, month, year)
    doc = Document()
    doc.add_heading(f"EVSU Maintenance Accomplishment Report - {month}/{year}", 0)
    doc.add_paragraph(f"Total requests: {len(rows)}")
    table = doc.add_table(rows=1, cols=4)
    table.style = "Light Shading Accent 1"
    cells = table.rows[0].cells
    for c, value in zip(cells, ["Request ID", "Type", "Location", "Status"]):
        c.text = value
    for r in rows:
        cells = table.add_row().cells
        for c, value in zip(cells, [r.request_code, r.request_type, r.location, r.status]):
            c.text = str(value)
    buffer = BytesIO()
    doc.save(buffer)
    buffer.seek(0)
    return StreamingResponse(buffer, media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers={"Content-Disposition": f"attachment; filename=evsu_report_{year}_{month:02}.docx"})
