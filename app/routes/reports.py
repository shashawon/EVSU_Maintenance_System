import os
from datetime import datetime
from io import BytesIO
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session
from sqlalchemy import func, extract
from pypdf import PdfReader, PdfWriter, Transformation
from reportlab.pdfgen import canvas
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib.colors import HexColor, black, white
from reportlab.lib.utils import simpleSplit
from reportlab.lib.pagesizes import A4
from docx import Document
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Mm, Pt
from app.database import get_db
from app.models.models import User, MaintenanceRequest, MaintenanceAssignment
from app.security import require_roles

router = APIRouter(prefix="/reports", tags=["Reports"])
REPORT_TEMPLATE = Path(__file__).resolve().parents[1] / "static" / "monthly_accomplishment_report_template.pdf"
REPORT_FONT_DIR = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"
TABLE_LEFT = 72.03
TABLE_RIGHT = 540.10
TABLE_HEADER_TOP = 805.88
TABLE_HEADER_BOTTOM = 778.38
TABLE_BOTTOM = 219.63
TABLE_COLUMNS = [TABLE_LEFT, 157.03, 420.08, TABLE_RIGHT]
ROW_HEIGHT = (TABLE_HEADER_BOTTOM - TABLE_BOTTOM) / 13


def _register_pdf_fonts():
    font_files = {
        "Calibri": "calibri.ttf",
        "Calibri-Bold": "calibrib.ttf",
        "Calibri-Italic": "calibrii.ttf",
        "Calibri-BoldItalic": "calibriz.ttf",
    }
    missing = [filename for filename in font_files.values() if not (REPORT_FONT_DIR / filename).is_file()]
    if missing:
        raise FileNotFoundError(
            f"Calibri font files are required to generate the PDF report: {', '.join(missing)}"
        )
    for font_name, filename in font_files.items():
        if font_name not in pdfmetrics.getRegisteredFontNames():
            pdfmetrics.registerFont(TTFont(font_name, str(REPORT_FONT_DIR / filename)))
    pdfmetrics.registerFontFamily(
        "Calibri",
        normal="Calibri",
        bold="Calibri-Bold",
        italic="Calibri-Italic",
        boldItalic="Calibri-BoldItalic",
    )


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
    details = " ".join((request.description or "").split()).strip()
    location = " ".join((request.location or "").split()).strip()
    if details and details[-1] not in ".!?":
        details += "."
    description = f"{request.request_type}: {details or 'No details provided'}"
    if location:
        description += f" Location: {location}."
    return date_text, description, signature


def _wrapped_lines(paragraphs, width, font_size):
    lines = []
    for paragraph in paragraphs:
        if paragraph:
            lines.extend(simpleSplit(paragraph, "Calibri", font_size, width))
    return lines


def _draw_report_page_header(pdf, month, year):
    pdf.setFillColor(white)
    pdf.rect(TABLE_LEFT - 1, TABLE_BOTTOM - 1, TABLE_RIGHT - TABLE_LEFT + 2,
             TABLE_HEADER_TOP - TABLE_BOTTOM + 2, fill=1, stroke=0)

    month_label = datetime(year, month, 1).strftime("%B %Y")
    pdf.setFillColor(white)
    pdf.rect(335, 811, 205, 18, fill=1, stroke=0)
    pdf.setFillColor(black)
    pdf.setFont("Calibri-Italic", 9)
    pdf.drawRightString(TABLE_RIGHT, 817.47, month_label)

    pdf.setStrokeColor(black)
    pdf.setLineWidth(1)
    pdf.setFillColor(HexColor("#E8E8E8"))
    pdf.rect(TABLE_LEFT, TABLE_HEADER_BOTTOM, TABLE_RIGHT - TABLE_LEFT,
             TABLE_HEADER_TOP - TABLE_HEADER_BOTTOM, fill=1, stroke=1)
    for x in TABLE_COLUMNS[1:-1]:
        pdf.line(x, TABLE_HEADER_BOTTOM, x, TABLE_HEADER_TOP)


def _draw_report_column_headers(pdf):
    pdf.setFillColor(black)
    pdf.setFont("Calibri-Bold", 9)
    header_y = 788.97
    headers = ("DATE", "WORK DESCRIPTION", "REQUESTOR'S SIGNATURE")
    for index, label in enumerate(headers):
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
            [description], TABLE_COLUMNS[2] - TABLE_COLUMNS[1] - 12, 9
        )
        signature_lines = _wrapped_lines(
            [signature], TABLE_COLUMNS[3] - TABLE_COLUMNS[2] - 10, 9
        )
        height = max(
            ROW_HEIGHT,
            len(work_lines) * 10 + 8,
            len(signature_lines) * 10 + 8,
        )
        row_data.append((date_text, work_lines, signature_lines, height))

    pages = []
    current_page = []
    used_height = 0
    for item in row_data:
        if current_page and used_height + item[3] > available_height + 1e-6:
            pages.append(current_page)
            current_page = []
            used_height = 0
        current_page.append(item)
        used_height += item[3]
    if current_page or not pages:
        pages.append(current_page)

    return pages


def _build_monthly_pdf(rows, month, year):
    _register_pdf_fonts()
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
            pdf.setFont("Calibri", 9)
            pdf.drawCentredString((TABLE_COLUMNS[0] + TABLE_COLUMNS[1]) / 2, bottom + row_height / 2 - 3, date_text)

            pdf.setFont("Calibri", 9)
            work_text_height = len(work_lines) * 10
            line_y = bottom + (row_height + work_text_height) / 2 - 8.5
            for line in work_lines:
                pdf.drawCentredString(
                    (TABLE_COLUMNS[1] + TABLE_COLUMNS[2]) / 2,
                    line_y,
                    line,
                )
                line_y -= 10

            if signature_lines:
                pdf.setFont("Calibri-Bold", 9)
                signature_height = len(signature_lines) * 10
                signature_y = bottom + (row_height + signature_height) / 2 - 8.5
                for line in signature_lines:
                    pdf.drawCentredString(
                        (TABLE_COLUMNS[2] + TABLE_COLUMNS[3]) / 2,
                        signature_y,
                        line,
                    )
                    signature_y -= 10
            y = bottom
        if y > TABLE_BOTTOM + 1:
            pdf.setFillColor(white)
            pdf.rect(
                TABLE_LEFT - 1,
                TABLE_BOTTOM - 1,
                TABLE_RIGHT - TABLE_LEFT + 2,
                3,
                fill=1,
                stroke=0,
            )
        _draw_report_column_headers(pdf)
        pdf.showPage()
    pdf.save()

    overlay_buffer.seek(0)
    overlays = PdfReader(overlay_buffer)
    writer = PdfWriter()
    scale = min(A4[0] / page_width, A4[1] / page_height)
    translate_x = (A4[0] - page_width * scale) / 2
    translate_y = (A4[1] - page_height * scale) / 2
    for overlay in overlays.pages:
        source_writer = PdfWriter()
        source_writer.add_page(PdfReader(str(REPORT_TEMPLATE)).pages[0])
        template_page = source_writer.pages[0]
        template_page.merge_page(overlay)
        a4_page = writer.add_blank_page(width=A4[0], height=A4[1])
        a4_page.merge_transformed_page(
            template_page,
            Transformation().scale(scale).translate(translate_x, translate_y),
        )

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


def _set_cell_shading(cell, fill):
    shading = OxmlElement("w:shd")
    shading.set(qn("w:fill"), fill)
    cell._tc.get_or_add_tcPr().append(shading)


def _set_table_borders(table, value):
    borders = OxmlElement("w:tblBorders")
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        border = OxmlElement(f"w:{edge}")
        border.set(qn("w:val"), value)
        borders.append(border)
    table._tbl.tblPr.append(borders)


def _format_docx_cell(cell, text, *, bold=False, font_size=9, alignment=WD_ALIGN_PARAGRAPH.CENTER):
    cell.text = ""
    cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
    paragraph = cell.paragraphs[0]
    paragraph.alignment = alignment
    paragraph.paragraph_format.space_before = Pt(0)
    paragraph.paragraph_format.space_after = Pt(0)
    run = paragraph.add_run(text)
    run.bold = bold
    run.font.name = "Calibri"
    run.font.size = Pt(font_size)


def _add_signature_block(cell, label, name, caption, *, prepared=False):
    _format_docx_cell(cell, label, bold=True)
    paragraph = cell.add_paragraph()
    paragraph.paragraph_format.space_before = Pt(22)
    paragraph.paragraph_format.space_after = Pt(0)
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    if not prepared:
        run = paragraph.add_run(name)
        run.bold = True
        run.font.name = "Calibri"
        run.font.size = Pt(9)
    line = cell.add_paragraph("________________________________")
    line.alignment = WD_ALIGN_PARAGRAPH.CENTER
    line.paragraph_format.space_before = Pt(0)
    line.paragraph_format.space_after = Pt(0)
    caption_paragraph = cell.add_paragraph(caption)
    caption_paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    caption_paragraph.paragraph_format.space_before = Pt(0)
    caption_paragraph.paragraph_format.space_after = Pt(0)
    for paragraph in (line, caption_paragraph):
        for run in paragraph.runs:
            run.font.name = "Calibri"
            run.font.size = Pt(9)


@router.get("/monthly.docx")
def monthly_docx(month: int, year: int, db: Session = Depends(get_db),
                 user: User = Depends(require_roles("maintenance_secretary"))):
    if month < 1 or month > 12:
        raise HTTPException(400, "Month must be 1 to 12")
    rows = finished_report_rows(db, month, year)
    template_page = PdfReader(str(REPORT_TEMPLATE)).pages[0]
    template_images = sorted(
        template_page.images,
        key=lambda image: image.image.width * image.image.height,
        reverse=True,
    )
    if len(template_images) < 2:
        raise HTTPException(500, "The report template is missing its header or footer artwork.")

    doc = Document()
    section = doc.sections[0]
    section.page_width = Mm(210)
    section.page_height = Mm(297)
    section.top_margin = Mm(39)
    section.bottom_margin = Mm(25)
    section.left_margin = Mm(12)
    section.right_margin = Mm(12)
    section.header_distance = Mm(5)
    section.footer_distance = Mm(5)

    header = section.header.paragraphs[0]
    header.alignment = WD_ALIGN_PARAGRAPH.CENTER
    header.add_run().add_picture(BytesIO(template_images[0].data), width=Mm(180))
    footer = section.footer.paragraphs[0]
    footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
    footer.add_run().add_picture(BytesIO(template_images[1].data), width=Mm(110))

    normal_style = doc.styles["Normal"]
    normal_style.font.name = "Calibri"
    normal_style.font.size = Pt(9)

    title = doc.add_paragraph()
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    title.paragraph_format.space_after = Pt(3)
    title_run = title.add_run("MONTHLY ACCOMPLISHMENT REPORT")
    title_run.bold = True
    title_run.font.name = "Calibri"
    title_run.font.size = Pt(9)

    office = doc.add_paragraph()
    office.alignment = WD_ALIGN_PARAGRAPH.CENTER
    office.paragraph_format.space_after = Pt(14)
    office_run = office.add_run("Maintenance and Engineering Services Office")
    office_run.font.name = "Calibri"
    office_run.font.size = Pt(9)

    month_label = doc.add_paragraph()
    month_label.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    month_label.paragraph_format.space_after = Pt(5)
    month_run = month_label.add_run(datetime(year, month, 1).strftime("%B %Y"))
    month_run.italic = True
    month_run.font.name = "Calibri"
    month_run.font.size = Pt(9)

    table = doc.add_table(rows=1, cols=3)
    table.style = "Table Grid"
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False
    column_widths = (Mm(35), Mm(103), Mm(48))
    header_cells = table.rows[0].cells
    for cell, width, label in zip(
        header_cells,
        column_widths,
        ("DATE", "WORK DESCRIPTION", "REQUESTOR'S SIGNATURE"),
    ):
        cell.width = width
        _set_cell_shading(cell, "E8E8E8")
        _format_docx_cell(cell, label, bold=True)
    header_properties = OxmlElement("w:tblHeader")
    header_properties.set(qn("w:val"), "true")
    table.rows[0]._tr.get_or_add_trPr().append(header_properties)

    for request, finished_at in rows:
        date_text, description, signature = _report_row_data(request, finished_at)
        cells = table.add_row().cells
        for cell, width, value in zip(
            cells,
            column_widths,
            (date_text, description, signature),
        ):
            cell.width = width
            _format_docx_cell(cell, value)

    signatures = doc.add_table(rows=1, cols=2)
    signatures.alignment = WD_TABLE_ALIGNMENT.CENTER
    signatures.autofit = False
    for cell, width in zip(signatures.rows[0].cells, (Mm(93), Mm(93))):
        cell.width = width
    _set_table_borders(signatures, "nil")
    _add_signature_block(
        signatures.rows[0].cells[0],
        "Prepared by:",
        "",
        "Name and signature",
        prepared=True,
    )
    _add_signature_block(
        signatures.rows[0].cells[1],
        "Approved by:",
        "JUDE J. JABILLES",
        "Head, MESO",
    )

    buffer = BytesIO()
    doc.save(buffer)
    buffer.seek(0)
    return StreamingResponse(buffer, media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers={"Content-Disposition": f"attachment; filename=evsu_report_{year}_{month:02}.docx"})
