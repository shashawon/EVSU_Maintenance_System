import asyncio
import tempfile
import unittest
from io import BytesIO
from pathlib import Path
from uuid import UUID
from unittest.mock import patch

from fastapi import HTTPException
from starlette.datastructures import Headers
from starlette.datastructures import UploadFile
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import Base
from app.models.models import (
    AuditLog,
    Department,
    DepartmentSecretaryProfile,
    MaintenanceAssignment,
    MaintenanceRequest,
    MaintenanceStaffProfile,
    RequestStatusHistory,
    StudentProfile,
    User,
)
from app.routes import users
import app.services.uploads as uploads_service
from app.security import hash_password, verify_password


class UserProfileSettingsTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(self.engine)
        self.Session = sessionmaker(bind=self.engine)
        self.db = self.Session()
        self.user = User(
            first_name="Test",
            last_name="User",
            email="test.user@example.test",
            password_hash=hash_password("current-pass"),
        )
        self.db.add(self.user)
        self.db.commit()

    def tearDown(self):
        self.db.close()
        self.engine.dispose()

    def test_student_profile_reports_department_confirmation_state(self):
        missing_profile = users.me(self.user, self.db)
        self.assertFalse(missing_profile["profile"]["is_department_confirmed"])

        department = Department(name="Computer Studies", is_active=True)
        profile = StudentProfile(user_id=self.user.id)
        self.db.add_all((department, profile))
        self.db.commit()

        unconfirmed = users.me(self.user, self.db)
        self.assertFalse(unconfirmed["profile"]["is_department_confirmed"])
        self.assertNotIn("academic_department_id", unconfirmed["profile"])

        profile.academic_department_id = department.id
        self.db.commit()

        confirmed = users.me(self.user, self.db)
        self.assertTrue(confirmed["profile"]["is_department_confirmed"])
        self.assertEqual(confirmed["profile"]["department_name"], department.name)

    def test_change_password_checks_old_password_and_saves_new_hash(self):
        with self.assertRaises(HTTPException) as error:
            users.change_password(
                users.ChangePasswordInput(
                    current_password="incorrect",
                    new_password="new-password",
                ),
                self.user,
                self.db,
            )
        self.assertEqual(error.exception.detail, "Current password is incorrect")

        result = users.change_password(
            users.ChangePasswordInput(
                current_password="current-pass",
                new_password="new-password",
            ),
            self.user,
            self.db,
        )
        self.assertEqual(result["message"], "Password updated successfully")
        self.assertTrue(verify_password("new-password", self.user.password_hash))
        self.assertEqual(
            self.db.query(AuditLog).filter_by(action="change_password").count(), 1
        )

    def test_password_requires_minimum_length_and_must_differ(self):
        for password in ("short", "current-pass"):
            with self.subTest(password=password):
                with self.assertRaises(HTTPException):
                    users.change_password(
                        users.ChangePasswordInput(
                            current_password="current-pass",
                            new_password=password,
                        ),
                        self.user,
                        self.db,
                    )

    def test_avatar_upload_validates_type_and_replaces_previous_photo(self):
        with tempfile.TemporaryDirectory() as upload_dir:
            upload_path = Path(upload_dir)
            (upload_path / "old.png").write_bytes(b"old")
            self.user.avatar_filename = "old.png"
            self.db.commit()
            photo = UploadFile(
                filename="profile.png",
                file=BytesIO(b"\x89PNG\r\n\x1a\nvalid-image-data"),
                headers=Headers({"content-type": "image/png"}),
            )

            with patch.object(uploads_service, "UPLOAD_DIR", upload_path):
                result = asyncio.run(users.upload_avatar(photo, self.user, self.db))

            self.assertTrue(result["avatar_url"].startswith("/uploads/"))
            filename = Path(result["avatar_url"]).name
            self.assertEqual(UUID(hex=Path(filename).stem).hex, Path(filename).stem)
            self.assertFalse((upload_path / "old.png").exists())
            self.assertTrue((upload_path / self.user.avatar_filename).is_file())
            self.assertEqual(
                self.db.query(AuditLog).filter_by(action="update_avatar").count(), 1
            )

    def test_avatar_upload_rejects_mime_mismatch_and_files_over_five_mb(self):
        mismatch = UploadFile(
            filename="profile.png",
            file=BytesIO(b"not-a-png"),
            headers=Headers({"content-type": "image/png"}),
        )
        with self.assertRaises(HTTPException) as error:
            asyncio.run(users.upload_avatar(mismatch, self.user, self.db))
        self.assertEqual(error.exception.status_code, 400)

        oversized = UploadFile(
            filename="profile.png",
            file=BytesIO(
                b"\x89PNG\r\n\x1a\n" * 1
                + b"x" * (uploads_service.MAX_PHOTO_SIZE + 1)
            ),
            headers=Headers({"content-type": "image/png"}),
        )
        with self.assertRaises(HTTPException) as error:
            asyncio.run(users.upload_avatar(oversized, self.user, self.db))
        self.assertEqual(error.exception.status_code, 413)

    def test_preferences_update_and_account_closure_preserve_requests(self):
        request = MaintenanceRequest(
            request_code="PROFILE-1",
            submitted_by=self.user.id,
            request_type="Electrical",
            location="Library",
            description="Test request",
        )
        self.db.add(request)
        self.db.commit()

        preferences = users.update_preferences(
            users.NotificationPreferencesInput(email_notifications=False),
            self.user,
            self.db,
        )
        self.assertFalse(preferences["email_notifications"])

        with self.assertRaises(HTTPException):
            users.close_account(
                users.CloseAccountInput(
                    password="current-pass",
                    confirmation="CLOSE",
                ),
                self.user,
                self.db,
            )
        with self.assertRaises(HTTPException):
            users.close_account(
                users.CloseAccountInput(password="wrong", confirmation="DELETE"),
                self.user,
                self.db,
            )

        result = users.close_account(
            users.CloseAccountInput(
                password="current-pass",
                confirmation="DELETE",
            ),
            self.user,
            self.db,
        )
        self.assertEqual(result["message"], "Account closed")
        self.assertFalse(self.user.is_active)
        self.assertIsNotNone(self.db.get(MaintenanceRequest, request.id))
        self.assertEqual(
            self.db.query(AuditLog).filter_by(action="close_account").count(), 1
        )

    def test_passwordless_user_can_close_account_without_password(self):
        oauth_user = User(
            first_name="Google",
            last_name="User",
            email="google.user@example.test",
            password_hash=None,
        )
        self.db.add(oauth_user)
        self.db.commit()

        result = users.close_account(
            users.CloseAccountInput(password=None, confirmation="DELETE"),
            oauth_user,
            self.db,
        )

        self.assertEqual(result["message"], "Account closed")
        self.assertFalse(oauth_user.is_active)

    def test_only_active_maintenance_secretary_cannot_close_account(self):
        self.user.role = "maintenance_secretary"
        self.db.commit()
        with self.assertRaises(HTTPException) as error:
            users.close_account(
                users.CloseAccountInput(
                    password="current-pass",
                    confirmation="DELETE",
                ),
                self.user,
                self.db,
            )
        self.assertEqual(error.exception.status_code, 400)
        self.assertEqual(
            error.exception.detail,
            "Cannot close the only active Maintenance Secretary account",
        )

    def test_staff_cannot_close_account_with_active_assignment(self):
        self.user.role = "maintenance_staff"
        staff_profile = MaintenanceStaffProfile(user_id=self.user.id)
        request = MaintenanceRequest(
            request_code="PROFILE-ACTIVE",
            submitted_by=self.user.id,
            request_type="Electrical",
            location="Library",
            description="Active work",
            status="awaiting_verification",
        )
        self.db.add_all((staff_profile, request))
        self.db.flush()
        self.db.add(
            MaintenanceAssignment(
                request_id=request.id,
                staff_id=staff_profile.id,
                assigned_by=self.user.id,
            )
        )
        self.db.commit()

        with self.assertRaises(HTTPException) as error:
            users.close_account(
                users.CloseAccountInput(
                    password="current-pass",
                    confirmation="DELETE",
                ),
                self.user,
                self.db,
            )
        self.assertEqual(error.exception.status_code, 400)
        self.assertEqual(
            error.exception.detail,
            "Complete or unassign your active maintenance requests before closing your account",
        )

    def test_department_secretary_closure_returns_review_requests_to_triage(self):
        self.user.role = "department_secretary"
        profile = DepartmentSecretaryProfile(
            user_id=self.user.id,
            department_name="Computer Studies",
            assignment_status="approved",
        )
        self.db.add(profile)
        self.db.flush()
        request = MaintenanceRequest(
            request_code="PROFILE-REVIEW",
            submitted_by=self.user.id,
            request_type="Electrical",
            location="Library",
            description="Awaiting department review",
            status="under_department_review",
            assigned_department_secretary_id=profile.id,
        )
        other_request = MaintenanceRequest(
            request_code="PROFILE-FORWARDED",
            submitted_by=self.user.id,
            request_type="Electrical",
            location="Library",
            description="Already forwarded",
            status="forwarded",
            assigned_department_secretary_id=profile.id,
        )
        self.db.add_all((request, other_request))
        self.db.commit()

        users.close_account(
            users.CloseAccountInput(
                password="current-pass",
                confirmation="DELETE",
            ),
            self.user,
            self.db,
        )

        self.assertEqual(request.status, "submitted_for_triage")
        self.assertIsNone(request.assigned_department_secretary_id)
        self.assertIsNone(other_request.assigned_department_secretary_id)
        history = self.db.query(RequestStatusHistory).filter_by(
            request_id=request.id
        ).one()
        self.assertEqual(history.old_status, "under_department_review")
        self.assertEqual(history.new_status, "submitted_for_triage")
        self.assertEqual(history.action, "department_secretary_account_closed")


if __name__ == "__main__":
    unittest.main()
