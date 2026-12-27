from io import BytesIO
from pathlib import Path
from typing import Any

from jinja2 import Environment, FileSystemLoader, select_autoescape
from playwright.sync_api import sync_playwright


TEMPLATE_DIR = Path(__file__).resolve().parents[1] / "templates"
PDF_TEMPLATE = "monthly_accomplishment_report.html"


def build_monthly_pdf(report: dict[str, Any]) -> BytesIO:
    environment = Environment(
        loader=FileSystemLoader(TEMPLATE_DIR),
        autoescape=select_autoescape(("html", "xml")),
    )
    html = environment.get_template(PDF_TEMPLATE).render(report=report)

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            page = browser.new_page()
            page.set_content(html, wait_until="load")
            pdf_bytes = page.pdf(
                format="Legal",
                print_background=True,
                prefer_css_page_size=True,
            )
        finally:
            browser.close()

    return BytesIO(pdf_bytes)
