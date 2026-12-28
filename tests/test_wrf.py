from datetime import datetime, timezone
from unittest.mock import patch

from app.models import Assignment, Personnel, Request, RequestUpdate
from test_requests import RequestFixture


EDITS = dict(office="Office <A>", description="<script>alert(1)</script>", location="West gate",
             duration="90 minutes", date_start="2026-12-01", date_finish="2026-12-02",
             time_start="08:00", time_finish="09:30", personnel_needed=3, materials="available",
             personnel=[], checked_only=False, requested_by="Fixture Head", recommending="Name A",
             approver="Name B")


class WorkRequestTests(RequestFixture):
    path = "/requests/admin/1/wrf"

    def create(self, owner=None, **fields):
        self.assertEqual(self.submit(owner, **fields).status_code, 201)
        self.assertEqual(self.change(status="approved", remarks="Internal only").status_code, 200)

    def preview(self):
        response = self.client.get(self.path, headers=self.admin)
        self.assertEqual(response.status_code, 200, response.text[:100])
        self.assertIn("no-store", response.headers["cache-control"])
        return response.json()["html"]

    def pdf(self, **fields):
        return self.client.post(self.path+".pdf", headers=self.admin, json=EDITS | fields)

    def test_authorization_and_status(self):
        self.assertEqual(self.client.get(self.path, headers=self.admin).status_code, 404)
        self.create(self.owner)
        for headers, expected in (({}, 401), (self.owner, 403), (self.other, 403)):
            self.assertEqual(self.client.get(self.path, headers=headers).status_code, expected)
            self.assertEqual(self.client.post(self.path+".pdf", headers=headers, json=EDITS).status_code, expected)
        row = self.db.get(Request, 1)
        with patch("app.wrf.render_pdf", return_value=b"pdf") as renderer:
            for status in ("pending", "rejected", "approved", "in_progress", "on_hold", "completed"):
                row.status = status
                row.completed_at = datetime.now(timezone.utc) if status == "completed" else None
                self.db.commit()
                expected = 409 if status in ("pending", "rejected") else 200
                self.assertEqual(self.client.get(self.path, headers=self.admin).status_code, expected)
                self.assertEqual(self.pdf().status_code, expected)
            self.assertEqual(renderer.call_count, 4)

    def test_dates_locations_and_anonymous_privacy(self):
        self.create(description='</textarea><img src="https://example.test/">')
        row = self.db.get(Request, 1)
        row.created_at = datetime(2026, 12, 1, 17, tzinfo=timezone.utc)
        row.estimated_completion_date = datetime(2026, 12, 9).date()
        self.db.commit()
        html = self.preview()
        for value in ("Anonymous Report", "Private location", "2026-12-02", "2026-12-09",
                      "&lt;/textarea&gt;&lt;img", 'class="estimated">Estimated', "data:image/jpeg;base64,"):
            self.assertIn(value, html)
        for value in (row.request_code, "Internal only", "user0@", '<img src="https:', "Fixture"):
            self.assertNotIn(value, html)
        self.assertIn('aria-label="Personnel needed" value=""', html)
        self.assertIn('aria-label="Time start" value=""', html)
        row.status = "completed"
        row.completed_at = datetime(2026, 12, 5, 16, tzinfo=timezone.utc)
        self.db.commit()
        html = self.preview()
        self.assertIn("2026-12-06", html)
        self.assertNotIn("2026-12-09", html)
        self.assertNotIn(">Estimated</span>", html)

    def test_department_types_materials(self):
        self.create(self.owner, location_id=1)
        row = self.db.get(Request, 1)
        for kind, materials in (("Plumbing", "unavailable"), ("Electrical", "available"),
                                ("Repair and Maintenance", "not_assessed"), ("Cleaning", "partially_available")):
            row.request_type = kind
            row.materials_status = materials
            self.db.commit()
            html = self.preview()
            self.assertIn(">IT</textarea>", html)
            self.assertIn("Library — Private location", html)
            self.assertNotIn("Fixture", html)
            self.assertIn('aria-label="Requested by" spellcheck="false"></textarea>', html)
            self.assertIn('checked>'+("Others:" if kind == "Cleaning" else kind), html)
            self.assertIn(kind, html)
            options = html.split('<td class="materials">')[1].split("</td>")[0]
            if materials in ("available", "unavailable"):
                self.assertIn(f'value="{materials}" checked', options)
            else:
                self.assertNotIn("checked", options)

    def test_roster_and_export_do_not_change_records(self):
        self.create()
        self.db.add_all([Personnel(full_name="Active"), Personnel(full_name="Retired", is_active=False),
                         Personnel(full_name="Hidden", is_active=False), Personnel(full_name="Available person")])
        self.db.flush()
        self.db.add_all([Assignment(request_id=1, personnel_id=i) for i in (1, 2)])
        self.db.commit()
        before = self.preview()
        self.assertIn('aria-label="Personnel needed" value="2"', before)
        self.assertIn('value="2" checked><span>Retired', before)
        self.assertIn('value="4"><span>Available person', before)
        self.assertNotIn(">Hidden<", before)
        with patch("app.wrf.render_pdf", return_value=b"%PDF-test") as renderer:
            response = self.pdf(personnel=[4], checked_only=True)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.headers["content-type"], "application/pdf")
            self.assertIn("no-store", response.headers["cache-control"])
            self.assertRegex(response.headers["content-disposition"], r'attachment; filename="WRF-001-\d{4}-\d\d-\d\d.pdf"')
            html = renderer.call_args.args[0]
            for text in ("&lt;script&gt;", "Office &lt;A&gt;", "Fixture Head", "Name A", "Name B",
                         "90 minutes", "08:00", "09:30", 'value="4" checked', 'value="available" checked'):
                self.assertIn(text, html)
            for text in ("<script>", "<textarea", "Retired", "Internal only"):
                self.assertNotIn(text, html)
        self.db.expire_all()
        self.assertEqual(before, self.preview())
        self.assertEqual(self.db.query(RequestUpdate).count(), 1)
        self.assertEqual(self.db.query(Assignment).count(), 2)
        self.assertEqual(self.db.get(Request, 1).materials_status, "not_assessed")

    def test_invalid_overrides(self):
        self.create()
        for change in (dict(personnel=[99]), dict(html="untrusted"), dict(description="x"*5001),
                       dict(time_finish="25:00"), dict(date_start="2026-02-31"), dict(personnel_needed=-1),
                       dict(materials="unknown"), dict(status="completed"), dict(office="x"*301)):
            self.assertEqual(self.pdf(**change).status_code, 422)
