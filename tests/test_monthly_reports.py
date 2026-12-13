import unittest
from datetime import datetime
from pathlib import Path

from fastapi import HTTPException
from docx import Document
from jinja2 import Environment, FileSystemLoader
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import Base
from app.models.models import (
    MaintenanceAssignment,
    MaintenanceRequest,
    MaintenanceStaffProfile,
    User,
)
from app.services.report_docx import build_monthly_docx
from app.services.report_service import prepare_monthly_report


REPORT_TEMPLATE_DIR = Path(__file__).resolve().parents[1] / "app" / "templates"


class MonthlyReportServiceTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(self.engine)
        self.Session = sessionmaker(bind=self.engine)
        self.db = self.Session()
        self.secretary = self._user("department_secretary", "Department", "Secretary")
        self.maintenance_secretary = self._user(
            "maintenance_secretary", "Report", "Preparer"
        )
        self.staff_user = self._user("maintenance_staff", "Maintenance", "Staff")
        self.staff_profile = MaintenanceStaffProfile(user_id=self.staff_user.id)
        self.db.add(self.staff_profile)
        self.db.commit()

    def tearDown(self):
        self.db.close()
        self.engine.dispose()

    def _user(self, role, first_name, last_name):
        user = User(
            first_name=first_name,
            last_name=last_name,
            email=f"{first_name.lower()}.{last_name.lower()}@example.test",
            role=role,
            is_verified=True,
            is_active=True,
        )
        self.db.add(user)
        self.db.flush()
        return user

    def _add_resolved_request(self, sequence, location="IT Building"):
        request = MaintenanceRequest(
            request_code=f"REPORT-{sequence}",
            submitted_by=self.secretary.id,
            request_type="Electrical",
            location=location,
            description="  Broken fan  ",
            status="resolved",
        )
        self.db.add(request)
        self.db.flush()
        self.db.add(
            MaintenanceAssignment(
                request_id=request.id,
                staff_id=self.staff_profile.id,
                assigned_by=self.maintenance_secretary.id,
                completed_at=datetime(2026, 12, 4, sequence % 24),
            )
        )
        return request

    def test_prepares_formatted_entries_and_report_signatures(self):
        self._add_resolved_request(1)
        self.db.commit()

        report = prepare_monthly_report(
            self.db,
            12,
            2026,
            prepared_by_name="Report Preparer",
        )

        self.assertEqual(report["month_label"], "December 2026")
        self.assertEqual(report["location"], "IT Building")
        self.assertEqual(report["prepared_by_name"], "Report Preparer")
        self.assertEqual(
            report["entries"][0]["work_description"],
            "Electrical: Broken fan. Location: IT Building.",
        )
        self.assertEqual(
            report["entries"][0]["requestor_signature"], "DEPARTMENT SECRETARY"
        )
        self.assertEqual(report["entries"][0]["date"], "Dec 04, 2026")
        self.assertEqual(report["pages"], [report["entries"]])

    def test_student_submitter_is_not_exposed_as_report_requestor(self):
        student = self._user("student", "Jordan", "Student")
        request = MaintenanceRequest(
            request_code="REPORT-STUDENT",
            submitted_by=student.id,
            request_type="Plumbing",
            location="Library",
            description="Leaking sink",
            status="resolved",
        )
        self.db.add(request)
        self.db.flush()
        self.db.add(
            MaintenanceAssignment(
                request_id=request.id,
                staff_id=self.staff_profile.id,
                assigned_by=self.maintenance_secretary.id,
                completed_at=datetime(2026, 12, 5),
            )
        )
        self.db.commit()

        report = prepare_monthly_report(self.db, 12, 2026)
        entry = next(item for item in report["entries"] if item["location"] == "Library")

        self.assertEqual(entry["requestor_signature"], "")
        self.assertNotIn("Jordan", str(entry))

    def test_pdf_template_uses_report_heading_and_blank_signature_cell(self):
        self._add_resolved_request(1)
        self.db.commit()
        report = prepare_monthly_report(self.db, 12, 2026)
        template = Environment(
            loader=FileSystemLoader(REPORT_TEMPLATE_DIR)
        ).get_template("monthly_accomplishment_report.html")

        html = template.render(report=report)

        self.assertIn("MONTHLY ACCOMPLISHMENT REPORT", html)
        self.assertIn("Maintenance and Engineering Services Office", html)
        self.assertIn("<td></td>", html)
        self.assertNotIn("<td>DEPARTMENT SECRETARY</td>", html)

    def test_paginates_prepared_entries_and_validates_month(self):
        for sequence in range(1, 15):
            self._add_resolved_request(sequence)
        self.db.commit()

        report = prepare_monthly_report(self.db, 12, 2026)

        self.assertEqual([len(page) for page in report["pages"]], [13, 1])
        with self.assertRaises(HTTPException) as invalid_month:
            prepare_monthly_report(self.db, 13, 2026)
        self.assertEqual(invalid_month.exception.status_code, 400)

    def test_docx_template_renders_all_entries_and_signatures(self):
        for sequence in range(1, 15):
            request = self._add_resolved_request(sequence)
            request.description = f"  Broken fan {sequence}  "
        self.db.commit()

        report = prepare_monthly_report(
            self.db,
            12,
            2026,
            prepared_by_name="Report Preparer",
        )
        document = Document(build_monthly_docx(report))

        self.assertEqual(len(document.tables[0].rows), 15)
        document_text = "\n".join(
            [paragraph.text for paragraph in document.paragraphs]
            + [
                cell.text
                for table in document.tables
                for row in table.rows
                for cell in row.cells
            ]
        )
        self.assertIn(
            "Electrical: Broken fan 14. Location: IT Building.",
            document_text,
        )
        self.assertIn("DEPARTMENT SECRETARY", document_text)
        self.assertIn("Report Preparer", document_text)
        self.assertIn("JUDE J. JABILLES", document_text)


if __name__ == "__main__":
    unittest.main()
