from io import BytesIO
from datetime import datetime
import os
import tempfile
import unittest
from unittest.mock import patch

from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from starlette.datastructures import Headers, UploadFile

from app.database import Base
from app.models.models import (
    CampusLocation,
    Department,
    DepartmentSecretaryProfile,
    MaintenanceAssignment,
    MaintenanceRequest,
    MaintenanceStaffProfile,
    RequestStatusHistory,
    StudentProfile,
    User,
)
from app.routes.requests import (
    AssignmentInput,
    DepartmentReview,
    StatusUpdate,
    TriageForward,
    VerificationReview,
    assign_staff,
    cancel_request,
    create_request,
    department_review,
    forward_triage_request,
    get_request,
    save_uploaded_photo,
    staff_update,
    unassign_staff,
    visible_query,
    request_dict,
    verify_completion,
)
import app.routes.requests as requests_router
import app.services.uploads as uploads_service
from app.routes.departments import (
    AssignmentDecision,
    DepartmentChoice,
    confirm_academic_department,
    decide_secretary_assignment,
    submit_secretary_assignment,
)
from app.routes.users import list_users


class DepartmentRoutingTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(self.engine)
        self.Session = sessionmaker(bind=self.engine)
        self.db = self.Session()

        self.department_a = Department(name="Computer Studies", is_active=True)
        self.department_b = Department(name="Engineering", is_active=True)
        self.department_without_secretary = Department(name="Administration", is_active=True)
        self.db.add_all((self.department_a, self.department_b, self.department_without_secretary))
        self.db.flush()

        self.student = self.make_user("student", "student@example.test")
        self.other_student = self.make_user("student", "other@example.test")
        self.admin = self.make_user("maintenance_secretary", "admin@example.test")
        self.secretary_a = self.make_user("department_secretary", "secretary-a@example.test")
        self.secretary_b = self.make_user("department_secretary", "secretary-b@example.test")
        self.unassigned_secretary = self.make_user(
            "department_secretary", "unassigned@example.test"
        )
        self.department_profile_a = DepartmentSecretaryProfile(
            user_id=self.secretary_a.id,
            department_id=self.department_a.id,
            assignment_status="approved",
        )
        self.department_profile_b = DepartmentSecretaryProfile(
            user_id=self.secretary_b.id,
            department_id=self.department_b.id,
            assignment_status="approved",
        )
        self.unassigned_profile = DepartmentSecretaryProfile(
            user_id=self.unassigned_secretary.id,
            assignment_status="unassigned",
        )
        self.student_profile = StudentProfile(
            user_id=self.student.id,
            academic_department_id=self.department_b.id,
        )
        self.other_student_profile = StudentProfile(user_id=self.other_student.id)
        self.db.add_all(
            (
                self.department_profile_a,
                self.department_profile_b,
                self.unassigned_profile,
                self.student_profile,
                self.other_student_profile,
            )
        )
        self.db.flush()
        self.location_a = CampusLocation(
            name="IT Building", department_id=self.department_a.id, is_active=True
        )
        self.location_b = CampusLocation(
            name="Engineering Building", department_id=self.department_b.id, is_active=True
        )
        self.location_without_secretary = CampusLocation(
            name="Admin Building",
            department_id=self.department_without_secretary.id,
            is_active=True,
        )
        self.db.add_all((self.location_a, self.location_b, self.location_without_secretary))
        self.db.commit()

    def tearDown(self):
        self.db.close()
        self.engine.dispose()

    def make_user(self, role, email):
        user = User(
            first_name=role.title(),
            last_name="Test",
            email=email,
            role=role,
            is_verified=True,
            is_active=True,
        )
        self.db.add(user)
        self.db.flush()
        return user

    def submit(self, **overrides):
        values = {
            "request_type": "Electrical",
            "location": None,
            "location_id": self.location_a.id,
            "custom_location_description": None,
            "description": "Broken fan",
            "additional_details": "",
            "photo": None,
            "db": self.db,
            "user": self.student,
        }
        values.update(overrides)
        return create_request(**values)

    def test_mapped_location_routes_to_approved_department_secretary(self):
        result = self.submit()
        request = self.db.query(MaintenanceRequest).filter_by(id=result["id"]).one()

        self.assertEqual(request.status, "under_department_review")
        self.assertEqual(request.responsible_department_id, self.department_a.id)
        self.assertEqual(
            request.assigned_department_secretary_id, self.department_profile_a.id
        )
        history = self.db.query(RequestStatusHistory).filter_by(request_id=request.id).one()
        self.assertIsNone(history.old_status)
        self.assertEqual(history.new_status, "under_department_review")

    def test_request_history_is_sorted_newest_first_with_id_tiebreaker(self):
        result = self.submit()
        request = self.db.query(MaintenanceRequest).filter_by(id=result["id"]).one()
        timestamp = datetime(2030, 1, 1)
        first = RequestStatusHistory(
            request_id=request.id,
            changed_by=self.student.id,
            old_status="submitted",
            new_status="first",
            changed_at=timestamp,
        )
        second = RequestStatusHistory(
            request_id=request.id,
            changed_by=self.student.id,
            old_status="first",
            new_status="second",
            changed_at=timestamp,
        )
        self.db.add_all((first, second))
        self.db.flush()

        history = request_dict(request)["history"]

        self.assertEqual([entry["new_status"] for entry in history[:2]], ["second", "first"])

    def test_student_identity_is_visible_only_to_the_request_owner(self):
        self.student.first_name = "Jordan"
        self.student.last_name = "Student"
        self.student.email = "jordan.student@example.test"
        self.student_profile.student_number = "EVSU-12345"
        result = self.submit()
        request = self.db.query(MaintenanceRequest).filter_by(id=result["id"]).one()

        secretary_view = request_dict(request, self.secretary_a)
        student_view = request_dict(request, self.student)

        self.assertEqual(secretary_view["submitted_by"], self.student.id)
        self.assertEqual(secretary_view["submitter"], "Anonymous Student")
        self.assertIsNone(secretary_view["submitter_email"])
        self.assertIsNone(secretary_view["student_number"])
        self.assertEqual(secretary_view["academic_department"], "Engineering")
        self.assertEqual(secretary_view["history"][0]["actor"], "Anonymous Student")
        self.assertEqual(student_view["submitter"], "Jordan Student")
        self.assertEqual(student_view["submitter_email"], "jordan.student@example.test")
        self.assertEqual(student_view["student_number"], "EVSU-12345")
        self.assertEqual(student_view["history"][0]["actor"], "Jordan Student")

    def test_secretary_users_lists_exclude_student_accounts(self):
        maintenance_users = list_users(self.db, self.admin)
        department_users = list_users(self.db, self.secretary_a)

        self.assertTrue(all(user["role"] != "student" for user in maintenance_users))
        self.assertTrue(all(user["role"] != "student" for user in department_users))

    def test_verify_completion_accepts_legacy_query_parameters(self):
        request = MaintenanceRequest(
            request_code="WRF-VERIFY001",
            submitted_by=self.student.id,
            request_type="Electrical",
            location="IT Building",
            description="Ready for review",
            status="awaiting_verification",
        )
        self.db.add(request)
        self.db.commit()

        with patch.object(requests_router, "notify"):
            result = verify_completion(
                request.id,
                data=None,
                approved=True,
                remarks="Verified via legacy query",
                db=self.db,
                user=self.admin,
            )

        self.assertEqual(result["status"], "resolved")
        history = self.db.query(RequestStatusHistory).filter_by(request_id=request.id).one()
        self.assertEqual(history.remarks, "Verified via legacy query")

    def test_verify_completion_prefers_json_body_over_query_parameters(self):
        request = MaintenanceRequest(
            request_code="WRF-VERIFY002",
            submitted_by=self.student.id,
            request_type="Electrical",
            location="IT Building",
            description="Needs additional work",
            status="awaiting_verification",
        )
        self.db.add(request)
        self.db.commit()

        with patch.object(requests_router, "notify"):
            result = verify_completion(
                request.id,
                data=VerificationReview(approved=False, remarks="Needs additional work"),
                approved=True,
                remarks="Ignored query remark",
                db=self.db,
                user=self.admin,
            )

        self.assertEqual(result["status"], "in_progress")
        history = self.db.query(RequestStatusHistory).filter_by(request_id=request.id).one()
        self.assertEqual(history.remarks, "Needs additional work")

    def test_verify_completion_requires_approved(self):
        with self.assertRaises(HTTPException) as error:
            verify_completion(
                1,
                data=None,
                approved=None,
                remarks=None,
                db=self.db,
                user=self.admin,
            )

        self.assertEqual(error.exception.status_code, 422)
        self.assertEqual(error.exception.detail, "approved is required")

    def test_additional_assignment_preserves_in_progress_status(self):
        staff_user = self.make_user("maintenance_staff", "additional-staff@example.test")
        staff_profile = MaintenanceStaffProfile(user_id=staff_user.id)
        request = MaintenanceRequest(
            request_code="WRF-MULTI001",
            submitted_by=self.student.id,
            request_type="Electrical",
            location="IT Building",
            description="Work in progress",
            status="in_progress",
        )
        self.db.add_all((staff_profile, request))
        self.db.flush()

        assign_staff(
            request.id,
            AssignmentInput(staff_profile_id=staff_profile.id),
            self.db,
            self.admin,
        )

        self.db.refresh(request)
        history = self.db.query(RequestStatusHistory).filter_by(request_id=request.id).one()
        self.assertEqual(request.status, "in_progress")
        self.assertEqual(history.old_status, "in_progress")
        self.assertEqual(history.new_status, "in_progress")

    def test_unassigning_last_staff_reverts_request_to_approved(self):
        staff_user = self.make_user("maintenance_staff", "remove-last@example.test")
        staff_profile = MaintenanceStaffProfile(user_id=staff_user.id)
        request = MaintenanceRequest(
            request_code="WRF-REMOVE001",
            submitted_by=self.student.id,
            request_type="Electrical",
            location="IT Building",
            description="Remove final assignment",
            status="assigned",
        )
        self.db.add_all((staff_profile, request))
        self.db.flush()
        self.db.add(
            MaintenanceAssignment(
                request_id=request.id,
                staff_id=staff_profile.id,
                assigned_by=self.admin.id,
            )
        )
        self.db.commit()

        result = unassign_staff(
            request.id, staff_profile.id, self.db, self.admin
        )

        self.assertEqual(result, {"message": "Staff member unassigned", "status": "approved"})
        self.assertEqual(
            self.db.query(MaintenanceAssignment).filter_by(request_id=request.id).count(),
            0,
        )
        history = self.db.query(RequestStatusHistory).filter_by(request_id=request.id).one()
        self.assertEqual(history.old_status, "assigned")
        self.assertEqual(history.new_status, "approved")
        self.assertEqual(history.remarks, "Unassigned Maintenance_Staff Test")

    def test_unassigning_staff_preserves_in_progress_with_other_assignments(self):
        removable_user = self.make_user("maintenance_staff", "remove-one@example.test")
        active_user = self.make_user("maintenance_staff", "keep-one@example.test")
        removable_profile = MaintenanceStaffProfile(user_id=removable_user.id)
        active_profile = MaintenanceStaffProfile(user_id=active_user.id)
        request = MaintenanceRequest(
            request_code="WRF-REMOVE002",
            submitted_by=self.student.id,
            request_type="Electrical",
            location="IT Building",
            description="Keep an active assignment",
            status="in_progress",
        )
        self.db.add_all((removable_profile, active_profile, request))
        self.db.flush()
        self.db.add_all(
            (
                MaintenanceAssignment(
                    request_id=request.id,
                    staff_id=removable_profile.id,
                    assigned_by=self.admin.id,
                ),
                MaintenanceAssignment(
                    request_id=request.id,
                    staff_id=active_profile.id,
                    assigned_by=self.admin.id,
                    acknowledged=True,
                ),
            )
        )
        self.db.commit()

        result = unassign_staff(
            request.id, removable_profile.id, self.db, self.admin
        )

        self.assertEqual(result["status"], "in_progress")
        remaining = (
            self.db.query(MaintenanceAssignment)
            .filter_by(request_id=request.id)
            .all()
        )
        self.assertEqual([assignment.staff_id for assignment in remaining], [active_profile.id])
        history = self.db.query(RequestStatusHistory).filter_by(request_id=request.id).one()
        self.assertEqual(history.old_status, "in_progress")
        self.assertEqual(history.new_status, "in_progress")

    def test_unassign_rejects_staff_who_acknowledged_or_completed_work(self):
        for index, (acknowledged, completed_at) in enumerate(
            ((True, None), (False, datetime(2026, 1, 1))),
            start=1,
        ):
            staff_user = self.make_user(
                "maintenance_staff", f"started-{index}@example.test"
            )
            staff_profile = MaintenanceStaffProfile(user_id=staff_user.id)
            request = MaintenanceRequest(
                request_code=f"WRF-REMOVE00{index + 2}",
                submitted_by=self.student.id,
                request_type="Electrical",
                location="IT Building",
                description="Work already started or completed",
                status="in_progress",
            )
            self.db.add_all((staff_profile, request))
            self.db.flush()
            self.db.add(
                MaintenanceAssignment(
                    request_id=request.id,
                    staff_id=staff_profile.id,
                    assigned_by=self.admin.id,
                    acknowledged=acknowledged,
                    completed_at=completed_at,
                )
            )
            self.db.commit()

            with self.assertRaises(HTTPException) as error:
                unassign_staff(
                    request.id, staff_profile.id, self.db, self.admin
                )

            self.assertEqual(error.exception.status_code, 400)
            self.assertEqual(
                error.exception.detail,
                "Cannot remove a staff member who has already started or completed work",
            )
            self.db.rollback()

    def test_staff_can_acknowledge_while_another_assignment_is_in_progress(self):
        staff_user = self.make_user("maintenance_staff", "worker@example.test")
        staff_profile = MaintenanceStaffProfile(user_id=staff_user.id)
        request = MaintenanceRequest(
            request_code="WRF-INDEP001",
            submitted_by=self.student.id,
            request_type="Electrical",
            location="IT Building",
            description="Independent staff progress",
            status="in_progress",
        )
        self.db.add_all((staff_profile, request))
        self.db.flush()
        assignment = MaintenanceAssignment(
            request_id=request.id,
            staff_id=staff_profile.id,
            assigned_by=self.admin.id,
        )
        self.db.add(assignment)
        self.db.commit()

        staff_update(
            request.id,
            StatusUpdate(status="in_progress"),
            self.db,
            staff_user,
        )

        self.db.refresh(request)
        self.db.refresh(assignment)
        history = self.db.query(RequestStatusHistory).filter_by(request_id=request.id).one()
        self.assertTrue(assignment.acknowledged)
        self.assertEqual(request.status, "in_progress")
        self.assertEqual(history.old_status, "in_progress")
        self.assertEqual(history.new_status, "in_progress")

    def test_photo_size_limit_removes_partial_upload(self):
        image_bytes = b"\x89PNG\r\n\x1a\n" + b"x" * (5 * 1024 * 1024)
        photo = UploadFile(
            filename="oversized.png",
            file=BytesIO(image_bytes),
            headers=Headers({"content-type": "image/png"}),
        )
        with tempfile.TemporaryDirectory() as upload_dir:
            with patch.object(uploads_service, "UPLOAD_DIR", upload_dir):
                with self.assertRaises(HTTPException) as error:
                    save_uploaded_photo(photo)

            self.assertEqual(error.exception.status_code, 413)
            self.assertEqual(os.listdir(upload_dir), [])

    def test_location_without_approved_secretary_goes_to_triage(self):
        result = self.submit(location_id=self.location_without_secretary.id)
        request = self.db.query(MaintenanceRequest).filter_by(id=result["id"]).one()

        self.assertEqual(request.status, "submitted_for_triage")
        self.assertEqual(
            request.responsible_department_id,
            self.department_without_secretary.id,
        )
        self.assertIsNone(request.assigned_department_secretary_id)

    def test_other_location_requires_description_and_can_be_forwarded(self):
        with self.assertRaises(HTTPException) as missing_description:
            self.submit(location_id=None)
        self.assertEqual(missing_description.exception.status_code, 400)

        result = self.submit(
            location_id=None,
            custom_location_description="Walkway beside the library",
        )
        request = self.db.query(MaintenanceRequest).filter_by(id=result["id"]).one()
        self.assertEqual(request.status, "submitted_for_triage")
        self.assertEqual(
            request.custom_location_description, "Walkway beside the library"
        )

        forward_triage_request(
            request.id,
            TriageForward(
                department_id=self.department_a.id,
                remarks="Inspected location",
            ),
            self.db,
            self.admin,
        )
        self.db.refresh(request)
        self.assertEqual(request.status, "under_department_review")
        self.assertEqual(
            request.assigned_department_secretary_id, self.department_profile_a.id
        )
        self.assertIsNotNone(
            self.db.query(RequestStatusHistory)
            .filter_by(request_id=request.id, action="triage_forwarded")
            .first()
        )

    def test_secretaries_and_students_are_limited_to_authorized_requests(self):
        request_a = MaintenanceRequest(
            request_code="WRF-ROUTE001",
            submitted_by=self.student.id,
            request_type="Electrical",
            location="IT Building",
            responsible_department_id=self.department_a.id,
            assigned_department_secretary_id=self.department_profile_a.id,
            description="A",
            status="under_department_review",
        )
        request_b = MaintenanceRequest(
            request_code="WRF-ROUTE002",
            submitted_by=self.other_student.id,
            request_type="Electrical",
            location="Engineering Building",
            responsible_department_id=self.department_b.id,
            assigned_department_secretary_id=self.department_profile_b.id,
            description="B",
            status="under_department_review",
        )
        self.db.add_all((request_a, request_b))
        self.db.commit()

        self.assertEqual(
            [row.id for row in visible_query(self.db, self.secretary_a).all()],
            [request_a.id],
        )
        self.assertEqual(
            [row.id for row in visible_query(self.db, self.unassigned_secretary).all()],
            [],
        )
        self.assertEqual(
            [row.id for row in visible_query(self.db, self.student).all()],
            [request_a.id],
        )

        with self.assertRaises(HTTPException) as denied_view:
            get_request(request_b.id, self.db, self.secretary_a)
        self.assertEqual(denied_view.exception.status_code, 403)
        with self.assertRaises(HTTPException) as denied_student_view:
            get_request(request_b.id, self.db, self.student)
        self.assertEqual(denied_student_view.exception.status_code, 403)
        with self.assertRaises(HTTPException) as denied_review:
            department_review(
                request_a.id,
                DepartmentReview(department_remarks="Cross-department attempt"),
                self.db,
                self.secretary_b,
            )
        self.assertEqual(denied_review.exception.status_code, 403)

    def test_department_secretary_can_cancel_assigned_request(self):
        request = MaintenanceRequest(
        request_code="WRF-CANCEL001",
        submitted_by=self.student.id,
        request_type="Electrical",
        location="IT Building",
        responsible_department_id=self.department_a.id,
        assigned_department_secretary_id=self.department_profile_a.id,
        description="Cancel by department",
        status="under_department_review",
        )
        other_department_request = MaintenanceRequest(
        request_code="WRF-CANCEL002",
        submitted_by=self.student.id,
        request_type="Electrical",
        location="Engineering Building",
        responsible_department_id=self.department_b.id,
        assigned_department_secretary_id=self.department_profile_b.id,
        description="Wrong department",
        status="under_department_review",
        )
        self.db.add_all((request, other_department_request))
        self.db.commit()

        result = cancel_request(request.id, self.db, self.secretary_a)
        self.db.refresh(request)
        self.assertEqual(result["status"], "cancelled")
        self.assertEqual(request.status, "cancelled")

        with self.assertRaises(HTTPException) as denied:
            cancel_request(other_department_request.id, self.db, self.secretary_a)
        self.assertEqual(denied.exception.status_code, 403)

    def test_staff_only_sees_assigned_requests(self):
        staff_user = self.make_user("maintenance_staff", "staff@example.test")
        staff_profile = MaintenanceStaffProfile(user_id=staff_user.id)
        self.db.add(staff_profile)
        self.db.flush()
        request = MaintenanceRequest(
            request_code="WRF-STAFF001",
            submitted_by=self.student.id,
            request_type="Electrical",
            location="IT Building",
            description="Assigned work",
            status="assigned",
        )
        self.db.add(request)
        self.db.flush()
        self.db.add(
            MaintenanceAssignment(
                request_id=request.id,
                staff_id=staff_profile.id,
                assigned_by=self.admin.id,
            )
        )
        self.db.commit()

        self.assertEqual(visible_query(self.db, staff_user).count(), 1)

    def test_secretary_assignment_requires_admin_approval(self):
        request = MaintenanceRequest(
            request_code="WRF-APPROVAL1",
            submitted_by=self.student.id,
            request_type="Electrical",
            location="Admin Building",
            responsible_department_id=self.department_without_secretary.id,
            description="Waiting for department assignment",
            status="under_department_review",
        )
        self.db.add(request)
        self.db.commit()

        submit_secretary_assignment(
            DepartmentChoice(department_id=self.department_without_secretary.id),
            self.db,
            self.unassigned_secretary,
        )
        self.db.refresh(self.unassigned_profile)
        self.assertEqual(self.unassigned_profile.assignment_status, "pending")
        self.assertEqual(visible_query(self.db, self.unassigned_secretary).count(), 0)

        decide_secretary_assignment(
            self.unassigned_profile.id,
            AssignmentDecision(approved=True),
            self.db,
            self.admin,
        )
        self.db.refresh(self.unassigned_profile)
        self.assertEqual(self.unassigned_profile.assignment_status, "approved")
        self.assertEqual(visible_query(self.db, self.unassigned_secretary).count(), 1)

    def test_student_department_can_only_be_confirmed_once(self):
        confirm_academic_department(
            DepartmentChoice(department_id=self.department_a.id),
            self.db,
            self.other_student,
        )
        self.db.refresh(self.other_student_profile)
        self.assertEqual(
            self.other_student_profile.academic_department_id, self.department_a.id
        )

        with self.assertRaises(HTTPException) as duplicate_confirmation:
            confirm_academic_department(
                DepartmentChoice(department_id=self.department_b.id),
                self.db,
                self.other_student,
            )
        self.assertEqual(duplicate_confirmation.exception.status_code, 409)


if __name__ == "__main__":
    unittest.main()
