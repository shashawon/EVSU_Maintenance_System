import os
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import bcrypt
from fastapi.testclient import TestClient
from fastapi import HTTPException
from jose import jwt
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.auth import limits
from app.database import get_db
from app.main import app
from app.models import AuditLog, Base, Department, User, VerificationCode
from app.security import ADMIN, SECRETARY

KEY = "test-only-random-signing-key-for-fixtures"
PASSWORD = "fixture-password"
ADMIN_EMAIL = "office@evsu.edu.ph"
EMAIL = "ana.cruz@evsu.edu.ph"
SIGNUP = dict(email=EMAIL, full_name="Ana Cruz", department_id=1, password=PASSWORD)


class AuthTests(unittest.TestCase):
    def setUp(self):
        limits.clear()
        self.addCleanup(limits.clear)
        env = patch.dict(os.environ, V2_SECRET_KEY=KEY)
        env.start()
        self.addCleanup(env.stop)
        mail = patch("app.codes.send_code")
        self.mail = mail.start()
        self.addCleanup(mail.stop)
        salt = bcrypt.gensalt(rounds=4)
        fast = patch("app.security.bcrypt.gensalt", return_value=salt)
        fast.start()
        self.addCleanup(fast.stop)
        engine = create_engine("sqlite://", poolclass=StaticPool,
                               connect_args={"check_same_thread": False})
        self.addCleanup(engine.dispose)

        @event.listens_for(engine, "connect")
        def functions(conn, _):
            conn.create_function("btrim", 1, str.strip)
            conn.create_function("now", 0, lambda: datetime.now(timezone.utc).isoformat())
            conn.execute("PRAGMA foreign_keys=ON")

        Base.metadata.create_all(engine, tables=[model.__table__ for model in
                                 (Department, User, AuditLog, VerificationCode)])
        self.db = Session(engine)
        self.addCleanup(self.db.close)
        self.db.add_all([Department(name="IT"), Department(name="Closed", is_active=False),
                         User(full_name="Admin", email=ADMIN_EMAIL, role=ADMIN,
                              is_verified=True, is_active=True,
                              password_hash=bcrypt.hashpw(PASSWORD.encode(), salt).decode())])
        self.db.commit()

        def fixture():
            with Session(engine, autoflush=False) as session:
                yield session

        app.dependency_overrides[get_db] = fixture
        self.addCleanup(app.dependency_overrides.pop, get_db)
        self.client = TestClient(app)
        self.addCleanup(self.client.close)
        self.admin = self.token(ADMIN_EMAIL)

    def post(self, path, **data):
        return self.client.post("/auth/" + path, json=data)

    def token(self, email, password=PASSWORD):
        response = self.post("login", email=email, password=password)
        self.assertEqual(response.status_code, 200)
        return {"Authorization": "Bearer " + response.json()["access_token"]}

    def signup(self):
        self.assertEqual(self.post("register", **SIGNUP).status_code, 200)
        return self.mail.call_args.args[2]

    def activate(self, uid, active, headers=None):
        return self.client.patch(f"/accounts/{uid}/activation", json={"is_active": active},
                                 headers=headers or self.admin)

    def test_approval_and_revocation(self):
        code = self.signup()
        self.assertEqual(self.activate(2, True).status_code, 409)
        self.assertEqual(self.post("login", email=EMAIL, password=PASSWORD).status_code, 403)
        self.assertEqual(self.post("verify", email=EMAIL, code=code).status_code, 200)
        self.assertEqual(self.post("login", email=EMAIL, password=PASSWORD).status_code, 403)
        self.assertEqual(self.activate(2, True).status_code, 200)
        token = self.token(EMAIL)
        me = self.client.get("/accounts/me", headers=token).json()
        self.assertEqual((me["department"], me["role"]), ("IT", SECRETARY))
        self.assertNotIn("password_hash", me)
        self.assertEqual(self.client.get("/accounts", headers=token).status_code, 403)
        self.assertEqual(self.activate(1, False, token).status_code, 403)
        self.assertEqual(self.activate(2, False).status_code, 200)
        self.assertEqual(self.client.get("/accounts/me", headers=token).status_code, 401)
        self.assertEqual(self.db.scalars(select(AuditLog.action).order_by(AuditLog.id)).all(),
                         ["account_activated", "account_deactivated"])

    def test_signup_restrictions(self):
        self.assertEqual(self.client.get("/auth/departments").json(), [{"id": 1, "name": "IT"}])
        for fields in (dict(role=ADMIN), dict(email="ana@example.com"), dict(department_id=2),
                       dict(department_id=999), dict(password="short"), dict(student_number="1")):
            response = self.post("register", **(SIGNUP | fields))
            self.assertEqual(response.status_code, 422)
            self.assertNotIn(PASSWORD, response.text)
        self.mail.assert_not_called()

    def test_attempt_limit_and_cooldown(self):
        code = self.signup()
        self.post("resend", email=EMAIL)
        self.mail.assert_called_once()
        wrong = "000000" if code != "000000" else "111111"
        for _ in range(5):
            self.assertEqual(self.post("verify", email=EMAIL, code=wrong).status_code, 400)
        self.assertEqual(self.post("verify", email=EMAIL, code=code).status_code, 400)
        record = self.db.scalar(select(VerificationCode))
        self.assertEqual(record.attempts, 5)
        self.assertNotEqual(record.code_hash, code)
        record.created_at -= timedelta(seconds=61)
        self.db.commit()
        self.post("resend", email=EMAIL)
        self.assertEqual(self.mail.call_count, 2)
        self.assertEqual(record.attempts, 0)

    def test_expiry(self):
        code = self.signup()
        record = self.db.scalar(select(VerificationCode))
        self.assertEqual(record.expires_at - record.created_at, timedelta(minutes=10))
        record.expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
        self.db.commit()
        self.assertEqual(self.post("verify", email=EMAIL, code=code).status_code, 400)

    def test_reset_and_replay(self):
        self.post("forgot-password", email=ADMIN_EMAIL)
        code = self.mail.call_args.args[2]
        data = dict(email=ADMIN_EMAIL, code=code, new_password="new-fixture-password")
        self.assertEqual(self.post("reset-password", **data).status_code, 200)
        self.assertEqual(self.post("reset-password", **data).status_code, 400)
        self.assertEqual(self.client.get("/accounts", headers=self.admin).status_code, 401)
        self.assertEqual(self.post("login", email=ADMIN_EMAIL, password=PASSWORD).status_code, 401)
        self.token(ADMIN_EMAIL, data["new_password"])

    def test_last_admin_and_invalid_tokens(self):
        self.assertEqual(self.activate(1, False).status_code, 409)
        self.assertEqual(self.client.get("/accounts", headers=self.admin).status_code, 200)
        self.assertEqual(self.client.get("/accounts").status_code, 401)
        claims = jwt.get_unverified_claims(self.admin["Authorization"].split()[1])
        for token in ("invalid", jwt.encode(claims | {"exp": 1}, KEY),
                      jwt.encode(claims | {"role": SECRETARY}, KEY)):
            headers = {"Authorization": "Bearer " + token}
            self.assertEqual(self.client.get("/accounts/me", headers=headers).status_code, 401)

    def test_throttle(self):
        for _ in range(10):
            self.post("forgot-password", email=EMAIL)
        self.assertEqual(self.post("forgot-password", email=EMAIL).status_code, 429)
        self.mail.assert_not_called()

    def test_mail_failure_rolls_back_signup(self):
        self.mail.side_effect = HTTPException(503, "Email unavailable")
        self.assertEqual(self.post("register", **SIGNUP).status_code, 503)
        self.assertIsNone(self.db.scalar(select(User).filter_by(email=EMAIL)))
        self.assertIsNone(self.db.scalar(select(VerificationCode)))

    def test_reset_never_approves_pending_user(self):
        code = self.signup()
        self.assertEqual(self.post("verify", email=EMAIL, code=code).status_code, 200)
        self.post("forgot-password", email=EMAIL)
        reset = self.mail.call_args.args[2]
        response = self.post("reset-password", email=EMAIL, code=reset,
                             new_password="pending-password")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.post("login", email=EMAIL, password="pending-password").status_code, 403)
