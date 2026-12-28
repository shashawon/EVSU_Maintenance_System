from datetime import date
from pathlib import Path

from fastapi import HTTPException
from jinja2 import Environment, FileSystemLoader, select_autoescape
from playwright.sync_api import Error, sync_playwright

templates = Environment(loader=FileSystemLoader(Path(__file__).parent / "templates"),
                        autoescape=select_autoescape(["html"]))


def render_report(entries, month, year, prepared_by):
    rows = []
    for entry in entries:
        work = entry["request_type"]
        if "requestor" in entry:
            work += f': {entry["description"]} — {entry["requestor"]} ({entry["department"]})'
        work += " · " + entry["location"]
        if entry["personnel"]:
            work += " · Personnel: " + ", ".join(entry["personnel"])
        rows.append(dict(date=entry["completed_at"].strftime("%b %d, %Y"), work_description=work))
    report = dict(title="MONTHLY ACCOMPLISHMENT REPORT",
                  office_name="Maintenance and Engineering Services Office",
                  month_label=date(year, month, 1).strftime("%B %Y"),
                  pages=[rows[i:i + 13] for i in range(0, len(rows), 13)] or [[]],
                  prepared_by_name=prepared_by)
    return templates.get_template("monthly_accomplishment_report.html").render(report=report)


def build_monthly_pdf(entries, month, year, prepared_by):
    return render_pdf(render_report(entries, month, year, prepared_by))


def render_pdf(html, *, single_page=False):
    try:
        with sync_playwright() as playwright:
            try:
                browser = playwright.chromium.launch()
            except Error as exc:
                if "Executable doesn't exist" not in str(exc):
                    raise
                browser = playwright.chromium.launch(channel="chrome")
            try:
                page = browser.new_page()
                if single_page:
                    page.route("**/*", lambda route: route.abort())
                    page.emulate_media(media="print")
                page.set_content(html, wait_until="load")
                if single_page:
                    if not page.locator("header img").evaluate("img => img.naturalWidth > 0"):
                        raise HTTPException(503, "Unable to load the institutional letterhead.")
                    if page.locator("main").evaluate(
                        "el => el.offsetHeight > 1121 || el.scrollWidth > el.clientWidth"
                    ):
                        raise HTTPException(422, "The form exceeds one A4 page. Shorten entries or list checked personnel only.")
                return page.pdf(print_background=True, prefer_css_page_size=True)
            finally:
                browser.close()
    except Error:
        raise HTTPException(503, "PDF rendering unavailable. Check Playwright Chromium.") from None
