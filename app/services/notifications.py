import os, smtplib
from email.message import EmailMessage
from app.models.models import Notification


def notify(db, user_id, title, message, *, commit=True):
    db.add(Notification(user_id=user_id, title=title, message=message))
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
