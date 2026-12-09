from io import BytesIO
from pathlib import Path
from typing import Any

from docxtpl import DocxTemplate


TEMPLATE_DIR = Path(__file__).resolve().parents[1] / "templates"
DOCX_TEMPLATE = TEMPLATE_DIR / "monthly_accomplishment_report.docx"


def build_monthly_docx(report: dict[str, Any]) -> BytesIO:
    document = DocxTemplate(DOCX_TEMPLATE)
    document.render({"report": report}, autoescape=True)
    output = BytesIO()
    document.save(output)
    output.seek(0)
    return output
