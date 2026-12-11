import unittest
from datetime import datetime, timedelta, timezone

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import Base
from app.models.models import MaintenanceRequest, Notification, User
from app.routes.notifications import (
    clear_read_notifications,
    list_notifications,
    restore_recently_cleared,
    unread_count,
)
from app.services.notifications import notify


class NotificationManagementTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(self.engine)
        self.Session = sessionmaker(bind=self.engine)
        self.db = self.Session()
        self.user = User(
            first_name="Test",
            last_name="User",
            email="test.user@example.test",
            role="student",
            is_verified=True,
            is_active=True,
        )
        self.db.add(self.user)
        self.db.flush()

    def tearDown(self):
        self.db.close()
        self.engine.dispose()

    def make_request(self, request_code, status):
        request = MaintenanceRequest(
            request_code=request_code,
            submitted_by=self.user.id,
            request_type="Electrical",
            location="IT Building",
            description="Test request",
            status=status,
        )
        self.db.add(request)
        self.db.flush()
        return request

    def test_unread_count_excludes_read_and_archived_notifications(self):
        self.db.add_all(
            [
                Notification(user_id=self.user.id, title="Unread", message="Unread"),
                Notification(
                    user_id=self.user.id,
                    title="Read",
                    message="Read",
                    is_read=True,
                ),
                Notification(
                    user_id=self.user.id,
                    title="Archived",
                    message="Archived",
                    deleted_at=datetime.now(timezone.utc),
                ),
            ]
        )
        self.db.commit()

        self.assertEqual(unread_count(self.db, self.user)["unread_count"], 1)

    def test_clear_preserves_unread_and_active_request_alerts_and_can_restore(self):
        active_request = self.make_request("ACTIVE-001", "in_progress")
        closed_request = self.make_request("CLOSED-001", "resolved")
        clearable = Notification(
            user_id=self.user.id, title="Read", message="Read", is_read=True
        )
        active_alert = Notification(
            user_id=self.user.id,
            request_id=active_request.id,
            title="Active",
            message="Active",
            is_read=True,
        )
        closed_alert = Notification(
            user_id=self.user.id,
            request_id=closed_request.id,
            title="Closed",
            message="Closed",
            is_read=True,
        )
        unread = Notification(
            user_id=self.user.id, title="Unread", message="Unread", is_read=False
        )
        self.db.add_all((clearable, active_alert, closed_alert, unread))
        self.db.commit()

        result = clear_read_notifications(self.db, self.user)
        self.assertEqual(result["cleared_count"], 2)
        self.assertIsNotNone(clearable.deleted_at)
        self.assertIsNotNone(closed_alert.deleted_at)
        self.assertIsNone(active_alert.deleted_at)
        self.assertIsNone(unread.deleted_at)

        restored = restore_recently_cleared(self.db, self.user)
        self.assertEqual(restored["restored_count"], 2)
        self.assertIsNone(clearable.deleted_at)
        self.assertIsNone(closed_alert.deleted_at)

    def test_listing_auto_archives_old_read_notifications(self):
        old_read = Notification(
            user_id=self.user.id,
            title="Old read",
            message="Old read",
            is_read=True,
            created_at=datetime.now(timezone.utc) - timedelta(days=91),
        )
        self.db.add(old_read)
        self.db.commit()

        self.assertEqual(list_notifications(self.db, self.user), [])
        self.db.refresh(old_read)
        self.assertIsNotNone(old_read.deleted_at)

    def test_rapid_request_notifications_are_grouped(self):
        request = self.make_request("GROUP-001", "in_progress")
        notify(self.db, self.user.id, "First status", "Started", request_id=request.id)
        notify(self.db, self.user.id, "Latest status", "Waiting for verification", request_id=request.id)

        rows = self.db.query(Notification).filter_by(user_id=self.user.id).all()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0].title, "Latest status")
        self.assertEqual(rows[0].message, "Waiting for verification")


if __name__ == "__main__":
    unittest.main()
