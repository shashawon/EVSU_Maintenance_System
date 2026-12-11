import unittest
from datetime import datetime, timedelta, timezone

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import Base
from app.models.models import MaintenanceRequest, Notification, User
from app.routes.notifications import (
    clear_read_notifications,
    list_notifications,
    unread_count,
    restore_recently_cleared,
)
from app.services.notifications import notify


class NotificationManagementTests(unittest.TestCase):
    def test_notification_model_matches_request_schema(self):
        request_id = Notification.__table__.c.request_id
        request_fk = next(iter(request_id.foreign_keys))

        self.assertEqual(Notification.__tablename__, "notifications")
        self.assertEqual(request_fk.target_fullname, "maintenance_requests.id")
        self.assertEqual(request_fk.ondelete, "CASCADE")
        self.assertIn("deleted_at", Notification.__table__.c)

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
        )
        self.db.add(self.user)
        self.db.flush()

    def tearDown(self):
        self.db.close()
        self.engine.dispose()

    def _request(self, code, status):
        request = MaintenanceRequest(
            request_code=code,
            submitted_by=self.user.id,
            request_type="Electrical",
            location="Library",
            description="Test request",
            status=status,
        )
        self.db.add(request)
        self.db.flush()
        return request

    def _notification(self, title, *, is_read, request=None, created_at=None):
        notification = Notification(
            user_id=self.user.id,
            request_id=request.id if request else None,
            title=title,
            message=title,
            is_read=is_read,
        )
        if created_at is not None:
            notification.created_at = created_at
        self.db.add(notification)
        self.db.flush()
        return notification

    def test_unread_count_excludes_archived_and_read_notifications(self):
        unread = self._notification("Unread", is_read=False)
        read = self._notification("Read", is_read=True)
        archived = self._notification("Archived", is_read=False)
        archived.deleted_at = datetime.now(timezone.utc)
        self.db.commit()

        self.assertEqual(unread_count(self.db, self.user)["unread_count"], 1)
        self.assertEqual(
            {row["id"] for row in list_notifications(self.db, self.user)},
            {unread.id, read.id},
        )

    def test_clear_preserves_unread_and_active_request_notifications_and_restores(self):
        active = self._request("ACTIVE-1", "in_progress")
        closed = self._request("CLOSED-1", "resolved")
        active_read = self._notification("Active read", is_read=True, request=active)
        closed_read = self._notification("Closed read", is_read=True, request=closed)
        general_read = self._notification("General read", is_read=True)
        unread = self._notification("Unread", is_read=False, request=active)
        self.db.commit()

        result = clear_read_notifications(self.db, self.user)

        self.assertEqual(result["cleared_count"], 2)
        self.assertIsNone(self.db.get(Notification, active_read.id).deleted_at)
        self.assertIsNotNone(self.db.get(Notification, closed_read.id).deleted_at)
        self.assertIsNotNone(self.db.get(Notification, general_read.id).deleted_at)
        self.assertIsNone(self.db.get(Notification, unread.id).deleted_at)
        self.assertEqual(unread_count(self.db, self.user)["unread_count"], 1)

        restored = restore_recently_cleared(self.db, self.user)

        self.assertEqual(restored["restored_count"], 2)
        self.assertIsNone(self.db.get(Notification, closed_read.id).deleted_at)
        self.assertIsNone(self.db.get(Notification, general_read.id).deleted_at)

    def test_old_read_notifications_are_auto_archived(self):
        old_read = self._notification(
            "Old read",
            is_read=True,
            created_at=datetime.now(timezone.utc) - timedelta(days=91),
        )
        self.db.commit()

        rows = list_notifications(self.db, self.user)

        self.assertEqual(rows, [])
        self.assertIsNotNone(self.db.get(Notification, old_read.id).deleted_at)

    def test_rapid_request_notifications_are_grouped(self):
        request = self._request("GROUP-1", "in_progress")
        self.db.commit()

        notify(self.db, self.user.id, "First update", "Started", request_id=request.id)
        notify(self.db, self.user.id, "Latest update", "Still working", request_id=request.id)

        notifications = self.db.query(Notification).filter_by(user_id=self.user.id).all()
        self.assertEqual(len(notifications), 1)
        self.assertEqual(notifications[0].title, "Latest update")
        self.assertEqual(notifications[0].message, "Still working")


if __name__ == "__main__":
    unittest.main()
