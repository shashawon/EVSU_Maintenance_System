from datetime import datetime, timezone
from unittest.mock import patch

from app.models import Assignment, Personnel, Request
from app.report_pdf import render_report
from test_requests import RequestFixture


class ReportTests(RequestFixture):
    summary = "/reports/summary?month=12&year=2026"
    pdf = "/reports/monthly.pdf?month=12&year=2026"

    def test_access_and_docs(self):
        with self.client:
            for path in ("/api/health", "/docs", "/openapi.json"):
                self.assertEqual(self.client.get(path).status_code, 200)
            for path in (self.summary, self.pdf):
                self.assertEqual(self.client.get(path).status_code, 401)
                self.assertEqual(self.client.get(path, headers=self.owner).status_code, 403)
            self.assertEqual(self.client.get("/reports/summary?month=13&year=2026",
                                             headers=self.admin).status_code, 422)
            self.assertEqual(self.client.get(self.summary, headers=self.admin).json()["completed_count"], 0)

    def test_manila_month_and_assignments(self):
        start = datetime(2026, 11, 30, 16, tzinfo=timezone.utc)
        end = datetime(2026, 12, 31, 16, tzinfo=timezone.utc)
        before = start.replace(hour=15)
        for i, finished in enumerate([before, start, end.replace(hour=15), end, None]):
            self.db.add(Request(request_code=f"WRF-{i:032X}", request_type="Electrical",
                                description="private details", location_details="private room",
                                submitted_by=2 if i == 2 else None, location_id=1,
                                status="completed" if finished else "pending",
                                completed_at=finished, created_at=start if i >= 2 else before,
                                estimated_completion_date=end.date()))
        self.db.add_all([Personnel(full_name="Ben"), Personnel(full_name="Ana", is_active=False)])
        self.db.flush()
        self.db.add_all([Assignment(request_id=2, personnel_id=i) for i in (1, 2)])
        self.db.commit()
        result = self.client.get(self.summary, headers=self.admin).json()
        self.assertEqual(result["total_requests"], 3)
        self.assertEqual(result["by_status"]["pending"], 1)
        self.assertEqual(result["completed_count"], 2)
        anon, secretary = result["accomplishments"]
        self.assertEqual(anon["personnel"], ["Ana", "Ben"])
        self.assertNotIn("requestor", anon)
        self.assertNotIn("private", str(anon))
        self.assertNotIn("WRF-", str(result))
        self.assertEqual(secretary["department"], "IT")
        self.assertEqual(secretary["personnel"], [])
        with patch("app.reports.build_monthly_pdf", return_value=b"fixture") as build:
            response = self.client.get(self.pdf, headers=self.admin)
            self.assertEqual(response.headers["content-type"], "application/pdf")
            entries, month, year, name = build.call_args.args
        html = render_report(entries, month, year, name)
        self.assertIn("Dec 01, 2026", html)
        self.assertIn("Dec 31, 2026", html)
        self.assertIn("Personnel: Ana, Ben", html)
        self.assertIn("Fixture (IT)", html)
        self.assertIn("<td></td>", html)
        self.assertNotIn("private room", html)
        self.assertEqual(render_report(entries * 7, month, year, name).count('<main class="report">'), 2)
