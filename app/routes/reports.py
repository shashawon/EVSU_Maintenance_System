from datetime import datetime
from io import BytesIO
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session
from sqlalchemy import func, extract
from pypdf import PdfReader, PdfWriter
from reportlab.pdfgen import canvas
from reportlab.lib.colors import HexColor, black, white
from reportlab.lib.utils import simpleSplit
from docx import Document
from app.database import get_db
from app.models.models import User, MaintenanceRequest, MaintenanceAssignment
from app.security import require_roles

router = APIRouter(prefix="/reports", tags=["Reports"])
REPORT_TEMPLATE = Path(__file__).resolve().parents[1] / "static" / "monthly_accomplishment_report_template.pdf"
TABLE_LEFT = 72.03
TABLE_RIGHT = 540.10
TABLE_HEADER_TOP = 808.67
TABLE_HEADER_BOTTOM = 781.17
TABLE_BOTTOM = 219.63
TABLE_COLUMNS = [TABLE_LEFT, 157.03, 420.08, TABLE_RIGHT]
ROW_HEIGHT = 39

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


def finished_report_rows(db, month, year):
    finished_at = func.max(MaintenanceAssignment.completed_at).label("finished_at")
    return (
        db.query(MaintenanceRequest, finished_at)
        .join(MaintenanceAssignment, MaintenanceAssignment.request_id == MaintenanceRequest.id)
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


def _report_row_data(request, finished_at):
    submitter = request.submitter
    signature = ""
    if submitter and submitter.role == "department_secretary":
        signature = f"{submitter.first_name} {submitter.last_name}".strip().upper()

    date_text = finished_at.strftime("%b %d, %Y") if finished_at else ""
    description = " ".join(
        f"{request.request_type} request at {request.location}. "
        f"Details include: {request.description or ''}.".split()
    )
    return date_text, description, signature


def _wrapped_lines(paragraphs, width, font_size):
    lines = []
    for paragraph in paragraphs:
        if paragraph:
            lines.extend(simpleSplit(paragraph, "Helvetica", font_size, width))
    return lines


def _draw_report_page_header(pdf, month, year):
    pdf.setFillColor(white)
    pdf.rect(TABLE_LEFT - 1, TABLE_BOTTOM - 1, TABLE_RIGHT - TABLE_LEFT + 2,
             TABLE_HEADER_TOP - TABLE_BOTTOM + 2, fill=1, stroke=0)

    month_label = datetime(year, month, 1).strftime("%B %Y")
    pdf.setFillColor(white)
    pdf.rect(335, 814, 205, 18, fill=1, stroke=0)
    pdf.setFillColor(black)
    pdf.setFont("Helvetica-Oblique", 8)
    pdf.drawRightString(TABLE_RIGHT, 820.28, month_label)

    pdf.setStrokeColor(black)
    pdf.setLineWidth(1)
    pdf.setFillColor(HexColor("#E8E8E8"))
    pdf.rect(TABLE_LEFT, TABLE_HEADER_BOTTOM, TABLE_RIGHT - TABLE_LEFT,
             TABLE_HEADER_TOP - TABLE_HEADER_BOTTOM, fill=1, stroke=1)
    for x in TABLE_COLUMNS[1:-1]:
        pdf.line(x, TABLE_HEADER_BOTTOM, x, TABLE_HEADER_TOP)


def _draw_report_column_headers(pdf):
    pdf.setFillColor(black)
    pdf.setFont("Helvetica-Bold", 10)
    header_y = 791.78
    headers = (("DATE", 10), ("WORK DESCRIPTION", 10), ("REQUESTOR'S SIGNATURE", 8.5))
    for index, (label, font_size) in enumerate(headers):
        pdf.setFont("Helvetica-Bold", font_size)
        pdf.drawCentredString(
            (TABLE_COLUMNS[index] + TABLE_COLUMNS[index + 1]) / 2,
            header_y,
            label,
        )


def _report_pages(rows):
    available_height = TABLE_HEADER_BOTTOM - TABLE_BOTTOM
    row_data = []
    for request, finished_at in rows:
        date_text, description, signature = _report_row_data(request, finished_at)
        work_lines = _wrapped_lines(
            [description], TABLE_COLUMNS[2] - TABLE_COLUMNS[1] - 12, 7
        )
        signature_lines = _wrapped_lines(
            [signature], TABLE_COLUMNS[3] - TABLE_COLUMNS[2] - 10, 7
        )
        height = max(
            ROW_HEIGHT,
            len(work_lines) * 8 + 8,
            len(signature_lines) * 8 + 8,
        )
        row_data.append((date_text, work_lines, signature_lines, height))

    pages = []
    current_page = []
    used_height = 0
    for item in row_data:
        if current_page and used_height + item[3] > available_height:
            pages.append(current_page)
            current_page = []
            used_height = 0
        current_page.append(item)
        used_height += item[3]
    if current_page or not pages:
        pages.append(current_page)

    return pages


def _build_monthly_pdf(rows, month, year):
    overlay_buffer = BytesIO()
    template = PdfReader(str(REPORT_TEMPLATE)).pages[0]
    page_width = float(template.mediabox.width)
    page_height = float(template.mediabox.height)
    pdf = canvas.Canvas(overlay_buffer, pagesize=(page_width, page_height))
    pages = _report_pages(rows)

    for page_rows in pages:
        _draw_report_page_header(pdf, month, year)
        y = TABLE_HEADER_BOTTOM
        for date_text, work_lines, signature_lines, row_height in page_rows:
            bottom = y - row_height
            pdf.setStrokeColor(black)
            pdf.setLineWidth(0.8)
            pdf.rect(TABLE_LEFT, bottom, TABLE_RIGHT - TABLE_LEFT, row_height, fill=0, stroke=1)
            for x in TABLE_COLUMNS[1:-1]:
                pdf.line(x, bottom, x, y)

            pdf.setFillColor(black)
            pdf.setFont("Helvetica", 8)
            pdf.drawCentredString((TABLE_COLUMNS[0] + TABLE_COLUMNS[1]) / 2, bottom + row_height / 2 - 3, date_text)

            pdf.setFont("Helvetica", 7)
            line_y = y - 10
            for line in work_lines:
                pdf.drawString(TABLE_COLUMNS[1] + 6, line_y, line)
                line_y -= 8

            if signature_lines:
                pdf.setFont("Helvetica-Bold", 7)
                signature_height = len(signature_lines) * 8
                signature_y = bottom + (row_height + signature_height) / 2 - 6
                for line in signature_lines:
                    pdf.drawCentredString(
                        (TABLE_COLUMNS[2] + TABLE_COLUMNS[3]) / 2,
                        signature_y,
                        line,
                    )
                    signature_y -= 8
            y = bottom
        _draw_report_column_headers(pdf)
        pdf.showPage()
    pdf.save()

    overlay_buffer.seek(0)
    overlays = PdfReader(overlay_buffer)
    writer = PdfWriter()
    for overlay in overlays.pages:
        writer.add_page(PdfReader(str(REPORT_TEMPLATE)).pages[0])
        writer.pages[-1].merge_page(overlay)

    output = BytesIO()
    writer.write(output)
    output.seek(0)
    return output


@router.get("/monthly.pdf")
def monthly_pdf(month: int, year: int, db: Session = Depends(get_db),
                user: User = Depends(require_roles("maintenance_secretary"))):
    if month < 1 or month > 12:
        raise HTTPException(400, "Month must be 1 to 12")
    rows = finished_report_rows(db, month, year)
    buffer = _build_monthly_pdf(rows, month, year)
    return StreamingResponse(buffer, media_type="application/pdf",
        headers={"Content-Disposition": f"attachment; filename=evsu_monthly_accomplishment_report_{year}_{month:02}.pdf"})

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
