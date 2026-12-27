import os
import secrets
import smtplib
import ssl
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage

import bcrypt
from fastapi import HTTPException
from sqlalchemy import select

from app.models import VerificationCode
from app.security import hash_password


def send_code(email, purpose, code):
    host = os.getenv("V2_SMTP_HOST")
    sender = os.getenv("V2_SMTP_FROM")
    if not host or not sender:
        raise HTTPException(503, "Email delivery is not configured")
    message = EmailMessage()
    message["From"], message["To"] = sender, email
    label = "email verification" if purpose == "signup" else "password reset"
    message["Subject"] = f"EVSU Maintenance {label}"
    message.set_content(f"Your {label} code is {code}. It expires in 10 minutes.")
    try:
        with smtplib.SMTP(host, int(os.getenv("V2_SMTP_PORT", "587")), timeout=10) as smtp:
            smtp.starttls(context=ssl.create_default_context())
            if os.getenv("V2_SMTP_USER"):
                smtp.login(os.environ["V2_SMTP_USER"], os.getenv("V2_SMTP_PASSWORD", ""))
            smtp.send_message(message)
    except (OSError, ValueError):
        raise HTTPException(503, "Email delivery unavailable") from None


def code_for(db, email, purpose):
    return db.scalar(select(VerificationCode).filter_by(
        email=email, purpose=purpose
    ).with_for_update())


def utc(value):
    # SQLite test fixtures return naive UTC timestamps.
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def issue_code(db, email, purpose):
    # Callers hold the user row lock or have just inserted the user.
    record = code_for(db, email, purpose)
    now = datetime.now(timezone.utc)
    if record:
        if now - utc(record.created_at) < timedelta(seconds=60):
            return
    else:
        record = VerificationCode(email=email, purpose=purpose)
        db.add(record)
    code = f"{secrets.randbelow(1000000):06d}"
    record.code_hash = hash_password(code)
    record.attempts = 0
    record.created_at = now
    record.expires_at = now + timedelta(minutes=10)
    db.flush()
    send_code(email, purpose, code)


def consume_code(db, email, purpose, code):
    record = code_for(db, email, purpose)
    invalid = HTTPException(400, "Code is invalid or expired")
    if not record or record.attempts >= 5:
        raise invalid
    if utc(record.expires_at) <= datetime.now(timezone.utc):
        raise invalid
    if not bcrypt.checkpw(code.encode(), record.code_hash.encode()):
        record.attempts += 1
        db.commit()
        raise invalid
    db.delete(record)
