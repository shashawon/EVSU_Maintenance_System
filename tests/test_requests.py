import os
import re
import unittest
from io import BytesIO
from pathlib import Path
from uuid import uuid4
from unittest.mock import patch

from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.auth import limits
from app.database import get_db
from app.main import app
from app.models import Base, Department, Location, Request, User
from app.security import ADMIN, SECRETARY, create_access_token
from setup_database import LOCATIONS, check_existing_schema, seed_locations

FORM = dict(request_type="Plumbing", location_details="Private location", description="Leaking pipe")
buffer = BytesIO()
Image.new("RGB", (4, 4)).save(buffer, "PNG")
PHOTO = ("photo.png", buffer.getvalue(), "image/png")


class RequestFixture(unittest.TestCase):
    def setUp(self):
        limits.clear()
        self.addCleanup(limits.clear)
        self.root = Path(__file__).parent / uuid4().hex
        self.root.mkdir()
        self.addCleanup(self.clean_photos)
        for mock in (patch.dict(os.environ, V2_SECRET_KEY="fixture-key-" * 4),
                     patch("app.evidence.UPLOAD_DIR", self.root)):
            mock.start()
            self.addCleanup(mock.stop)
        engine = self.fixture_engine()
        self.addCleanup(engine.dispose)

        @event.listens_for(engine, "connect")
        def functions(conn, _):
            conn.create_function("btrim", 1, lambda s: s.strip() if s else s)
            conn.create_function("regexp", 2, lambda pattern, s: bool(re.search(pattern, s)))
            conn.execute("PRAGMA foreign_keys=ON")

        @event.listens_for(engine, "before_cursor_execute", retval=True)
        def sqlite_ddl(conn, cursor, sql, params, context, many):
            return sql.replace("request_code ~", "request_code REGEXP").replace(
                "DEFAULT (now())", "DEFAULT CURRENT_TIMESTAMP"), params

        Base.metadata.create_all(engine)
        self.db = Session(engine)
        self.addCleanup(self.db.close)
        self.db.add_all([Department(name="IT"), Location(name="Library"),
                         Location(name="Closed", is_active=False)])
        self.db.flush()
        tokens = []
        for i, role in enumerate((ADMIN, SECRETARY, SECRETARY)):
            user = User(full_name="Fixture", email=f"user{i}@evsu.edu.ph", role=role,
                        department_id=1 if i else None, password_hash="fixture",
                        is_active=True, is_verified=True)
            self.db.add(user)
            self.db.flush()
            tokens.append({"Authorization": "Bearer " + create_access_token(user)})
        self.admin, self.owner, self.other = tokens
        self.db.commit()

        def fixture():
            with Session(engine, autoflush=False) as session:
                yield session

        app.dependency_overrides[get_db] = fixture
        self.addCleanup(app.dependency_overrides.pop, get_db)
        self.client = TestClient(app)
        self.addCleanup(self.client.close)

    def fixture_engine(self):
        return create_engine("sqlite://", poolclass=StaticPool,
                             connect_args={"check_same_thread": False})

    def clean_photos(self):
        for path in self.root.iterdir():
            path.unlink()
        self.root.rmdir()

    def submit(self, headers=None, photo=PHOTO, **changes):
        path = "/requests/mine" if headers else "/requests/public"
        return self.client.post(path, headers=headers, data=FORM | changes,
                                files={"photo": photo} if photo else {})

    def change(self, **change):
        return self.client.patch("/requests/admin/1", headers=self.admin, json=change)

    def track(self, code):
        return self.client.post("/requests/track", json={"request_code": code})


class RequestTests(RequestFixture):
    def test_required_details_and_unlisted(self):
        for headers in (None, self.owner):
            for values in (dict(location_id=1, location_details=None),
                           dict(location_id=1, location_details="   "),
                           dict(location_details=None), dict(location_id=2), dict(location_id=999)):
                self.assertEqual(self.submit(headers, **values).status_code, 422, values)
            self.assertEqual(self.submit(headers, location_id=1, location_details=" Room 2 ").status_code, 201)
            self.assertEqual(self.submit(headers, location_details="West gate").status_code, 201)
        rows = self.db.execute(select(Request.location_id, Request.location_details).order_by(Request.id))
        self.assertEqual(rows.all(), [(1, "Room 2"), (None, "West gate")] * 2)

    def test_anonymous_and_tracking_privacy(self):
        response = self.submit()
        self.assertEqual(response.status_code, 201, response.text)
        code = response.json()["request_code"]
        self.assertRegex(code, "^WRF-[0-9A-F]{32}$")
        item = self.db.get(Request, 1)
        self.assertIsNone(item.submitted_by)
        self.assertEqual(self.db.query(User).count(), 3)
        self.assertEqual(item.status, "pending")
        self.assertEqual(self.change(status="approved", remarks="internal").status_code, 200)
        result = self.track(code).json()
        self.assertEqual(set(result), {"status", "request_type", "location", "created_at",
                                      "budget_status", "materials_status",
                                      "estimated_completion_date", "completed_at", "milestones"})
        self.assertEqual(len(result["milestones"]), 1)
        self.assertEqual(set(result["milestones"][0]), {"status", "created_at"})
        self.assertEqual(result["milestones"][0]["status"], "approved")
        self.assertEqual(result["location"], "Unlisted location")
        self.assertEqual(result["status"], "approved")
        self.assertEqual(self.track(code[:-1]).status_code, 422)
        self.assertEqual(self.track("WRF-" + "0" * 32).status_code, 404)
        self.assertEqual(self.client.get("/requests/attachments/1").status_code, 401)
        self.assertEqual(self.client.get("/requests/attachments/1", headers=self.owner).status_code, 404)

    def test_ownership_and_evidence(self):
        self.assertEqual(self.submit(self.owner, location_id=1).status_code, 201)
        self.assertEqual(self.db.get(Request, 1).submitted_by, 2)
        self.assertEqual(self.submit(self.admin).status_code, 403)
        self.assertEqual(self.client.get("/requests/admin", headers=self.owner).status_code, 403)
        self.assertEqual(self.client.get("/requests/mine", headers=self.other).json(), [])
        self.assertEqual(self.client.get("/requests/mine/1", headers=self.other).status_code, 404)
        self.assertEqual(self.client.patch("/requests/admin/1", headers=self.owner,
                                          json={"status": "approved"}).status_code, 403)
        self.change(status="approved")
        progress = self.client.post("/requests/admin/1/progress", headers=self.admin,
                                    files={"photo": PHOTO}, data={"remarks": "private"})
        self.assertEqual(progress.status_code, 201)
        detail = self.client.get("/requests/mine/1", headers=self.owner).json()
        self.assertEqual(detail["location"], "Library")
        self.assertEqual(len(detail["attachments"]), 2)
        self.assertNotIn("private", str(detail))
        for path in ("/requests/attachments/1", "/requests/attachments/2"):
            self.assertEqual(self.client.get(path, headers=self.other).status_code, 404)
            for headers in (self.admin, self.owner):
                self.assertEqual(self.client.get(path, headers=headers).content, PHOTO[1])

    def test_duplicate_screening_and_collision(self):
        with patch("app.requests.secrets.token_hex", side_effect=["a"*32, "a"*32, "b"*32]):
            first = self.submit()
            second = self.submit()
        self.assertNotEqual(first.json()["request_code"], second.json()["request_code"])
        queue = self.client.get("/requests/admin", headers=self.admin).json()
        self.assertEqual([r["status"] for r in queue], ["pending", "pending"])
        self.assertEqual(self.change(status="rejected").status_code, 422)
        self.assertEqual(self.change(status="rejected", rejection_reason="Duplicate").status_code, 200)
        self.assertEqual(self.change(status="approved").status_code, 409)
        detail = self.client.get("/requests/admin/1", headers=self.admin).json()
        self.assertIn("Duplicate", detail["history"][0]["remarks"])
        self.assertNotIn("Duplicate", self.track(first.json()["request_code"]).text)

    def test_transitions_and_history(self):
        self.submit()
        self.assertEqual(self.change(status="completed").status_code, 409)
        self.assertEqual(self.change(completed_at="2020-01-01").status_code, 422)
        self.assertEqual(self.change(status="approved", estimated_completion_date="2032-01-01",
                                     budget_status="available", materials_status="partially_available").status_code, 200)
        self.assertEqual(self.change(status="rejected", rejection_reason="late").status_code, 409)
        for state in ("on_hold", "in_progress", "completed"):
            self.assertEqual(self.change(status=state).status_code, 200)
        self.assertEqual(self.change(remarks="reopen").status_code, 409)
        detail = self.client.get("/requests/admin/1", headers=self.admin).json()
        self.assertEqual(len(detail["history"]), 4)
        self.assertIn("2032-01-01", detail["history"][0]["remarks"])
        self.assertEqual(detail["completed_at"], detail["updated_at"])
        self.assertIsNotNone(detail["completed_at"])

    def test_invalid_submission(self):
        for changes in (dict(photo=None), dict(photo=("bad.png", b"fake", "image/png")),
                        dict(photo=("bad.jpg", PHOTO[1], "image/jpeg")),
                        dict(photo=("bad.png", PHOTO[1], "image/jpeg")),
                        dict(location_details=" "), dict(location_id=2), dict(description=" "),
                        dict(request_type="Bogus"), dict(submitted_by=2)):
            self.assertEqual(self.submit(**changes).status_code, 422, changes)
        self.assertEqual(self.submit(photo=("big.png", b"x" * 5242881, "image/png")).status_code, 413)
        self.assertEqual(self.db.query(Request).count(), 0)
        self.assertEqual(list(self.root.iterdir()), [])

    def test_failed_commit_cleanup(self):
        with patch.object(Session, "commit", side_effect=RuntimeError("fixture")):
            with self.assertRaises(RuntimeError):
                self.submit()
        self.assertEqual(list(self.root.iterdir()), [])
        self.assertEqual(self.db.query(Request).count(), 0)

    def test_spam_limits(self):
        for _ in range(10):
            self.submit(request_type="invalid")
            self.track("WRF-" + "0"*32)
        self.assertEqual(self.submit().status_code, 429)
        self.assertEqual(self.track("WRF-" + "0"*32).status_code, 429)


class AdministrationTests(RequestFixture):
    def create_person(self, name):
        result = self.client.post("/personnel", headers=self.admin, json={"full_name": name})
        self.assertEqual(result.status_code, 201, result.text)
        self.assertEqual(set(result.json()), {"id", "full_name", "is_active"})
        return result.json()["id"]

    def edit(self, path, **fields):
        return self.client.patch(path, headers=self.admin, json=fields)

    def test_permissions(self):
        for path in ("/personnel", "/departments"):
            for method, suffix in (("GET", ""), ("GET", "/1"), ("POST", ""), ("PATCH", "/1")):
                for headers, expected in ((None, 401), (self.owner, 403)):
                    result = self.client.request(method, path + suffix, headers=headers, json={})
                    self.assertEqual(result.status_code, expected)
        for method in ("POST", "DELETE"):
            path = "/requests/admin/1/assignments/1"
            self.assertEqual(self.client.request(method, path, headers=self.owner).status_code, 403)

    def test_personnel(self):
        uid = self.create_person("Ana")
        path = f"/personnel/{uid}"
        self.assertEqual(self.edit(path, specialization="x").status_code, 422)
        self.assertEqual(self.edit(path, full_name=" ").status_code, 422)
        self.assertEqual(self.edit(path, full_name="Ana Cruz").json()["full_name"], "Ana Cruz")
        self.assertFalse(self.edit(path, is_active=False).json()["is_active"])
        self.assertEqual(len(self.client.get("/personnel", headers=self.admin).json()), 1)
        self.assertTrue(self.edit(path, is_active=True).json()["is_active"])
        self.assertEqual(self.client.get(path, headers=self.admin).json()["id"], uid)
        self.assertEqual(self.client.delete(path, headers=self.admin).status_code, 405)

    def test_departments_and_signup(self):
        def create(name):
            return self.client.post("/departments", headers=self.admin, json={"name": name})

        new = create("Arts and Sciences")
        self.assertEqual(new.status_code, 201)
        self.assertEqual(create(" arts   AND Sciences ").status_code, 409)
        self.assertEqual(self.edit("/departments/1", name="Arts and Sciences").status_code, 409)
        self.assertEqual(self.edit("/departments/1", name="Computing").status_code, 200)
        self.assertFalse(self.edit("/departments/1", is_active=False).json()["is_active"])
        self.assertEqual(create("Computing").status_code, 409)
        self.assertEqual(self.db.get(User, 2).department_id, 1)
        self.assertEqual(len(self.client.get("/departments", headers=self.admin).json()), 2)
        self.assertEqual(self.client.get("/auth/departments").json(),
                         [{"id": new.json()["id"], "name": "Arts and Sciences"}])
        self.assertTrue(self.edit("/departments/1", is_active=True).json()["is_active"])
        self.assertEqual(len(self.client.get("/auth/departments").json()), 2)

    def test_assignment_history_and_restrictions(self):
        self.submit()
        first, second = self.create_person("Ana"), self.create_person("Ben")
        path = "/requests/admin/1"

        def change_person(uid, method="POST"):
            return self.client.request(method, f"{path}/assignments/{uid}", headers=self.admin)

        def detail():
            return self.client.get(path, headers=self.admin).json()

        self.assertEqual(change_person(first).status_code, 409)
        self.change(status="approved")
        self.assertEqual(change_person(first).status_code, 201)
        self.assertEqual(change_person(first).status_code, 409)
        self.change(status="on_hold")
        self.assertEqual(change_person(second).status_code, 201)
        self.edit(f"/personnel/{first}", is_active=False)
        self.assertCountEqual(detail()["personnel_ids"], [first, second])
        self.assertEqual(change_person(first, "DELETE").json()["status"], "on_hold")
        self.assertEqual(change_person(first).status_code, 409)
        self.change(status="in_progress")
        self.edit(f"/personnel/{first}", is_active=True)
        self.assertEqual(change_person(first).json()["status"], "in_progress")
        self.change(status="completed")
        self.assertEqual(change_person(second, "DELETE").status_code, 409)
        changes = [r for r in detail()["history"] if "personnel #" in r["remarks"]]
        self.assertEqual([r["status"] for r in changes], ["approved", "on_hold", "on_hold", "in_progress"])
        self.assertTrue(all(r["updated_by"] == 1 for r in changes))
        self.assertIn("Removed Ana", changes[2]["remarks"])

    def test_seed_and_public_locations(self):
        check_existing_schema(self.db.connection())
        seed_locations(self.db)
        self.db.commit()
        before = dict(self.db.execute(select(Location.name, Location.id)).all())
        self.assertEqual(len(before), 14)  # two existing fixture locations
        self.assertEqual(set(before) - {"Library", "Closed"}, set(LOCATIONS))
        luna = self.db.get(Location, before["Luna Campus"])
        luna.is_active = False
        self.db.commit()
        seed_locations(self.db)
        self.db.commit()
        self.assertEqual(before, dict(self.db.execute(select(Location.name, Location.id)).all()))
        rows = self.client.get("/locations").json()
        self.assertEqual({r["name"] for r in rows}, set(before) - {"Closed", "Luna Campus"})
        self.assertEqual(rows, self.client.get("/locations", headers=self.owner).json())
        self.assertEqual(rows, self.client.get("/requests/options").json()["locations"])
        self.assertEqual(self.client.post("/locations", headers=self.admin).status_code, 405)
