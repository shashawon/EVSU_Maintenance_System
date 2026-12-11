import os, smtplib
from email.message import EmailMessage
from app.models.models import Notification, User


def _preference_for(title: str):
    title = title.lower()
    if any(term in title for term in ("triage", "new department maintenance request", "department review completed")):
        return "new_requests"
    if "assignment" in title or "assigned" in title:
        return "assignment_changes"
    if any(term in title for term in ("request", "maintenance update", "completion", "verification")):
        return "request_updates"
    return None

def notify(db, user_id, title, message, *, commit=True):
    category = _preference_for(title)
    if category:
        user = db.query(User).filter_by(id=user_id).first()
        preferences = (user.notification_preferences or {}) if user else {}
        if preferences.get(category) is False:
            return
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
