import os, smtplib
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from app.models.models import Notification


def notify(db, user_id, title, message, *, request_id=None, commit=True):
    now = datetime.now(timezone.utc)
    notification = None
    if request_id is not None:
        notification = (
            db.query(Notification)
            .filter(
                Notification.user_id == user_id,
                Notification.request_id == request_id,
                Notification.deleted_at.is_(None),
                Notification.created_at >= now - timedelta(seconds=30),
            )
            .order_by(Notification.created_at.desc(), Notification.id.desc())
            .first()
        )
    if notification:
        notification.title = title
        notification.message = message
        notification.created_at = now
        notification.is_read = False
    else:
        db.add(Notification(
            user_id=user_id,
            request_id=request_id,
            title=title,
            message=message,
        ))
    if commit:
        db.commit()

def send_email(to_email: str, subject: str, body: str):
    host = os.getenv("SMTP_HOST")
    if not host:
        print(f"\n[EMAIL NOT CONFIGURED] To: {to_email}\nSubject: {subject}\n{body}\n")
        return
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = os.getenv("SMTP_FROM") or os.getenv("SMTP_USER")
    msg["To"] = to_email
    msg.set_content(body)
    with smtplib.SMTP(host, int(os.getenv("SMTP_PORT", "587"))) as server:
        server.starttls()
        server.login(os.getenv("SMTP_USER"), os.getenv("SMTP_PASSWORD"))
        server.send_message(msg)
