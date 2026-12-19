import os
from dotenv import load_dotenv
from pathlib import Path
from fastapi import FastAPI
from sqlalchemy import text
from fastapi.staticfiles import StaticFiles
from starlette.middleware.sessions import SessionMiddleware
from app.database import Base, engine, SessionLocal
from app import models
from app.models.models import User, MaintenanceSecretaryProfile
from app.security import SECRET_KEY, hash_password
from app.routes import auth, users, requests, notifications, reports, departments

load_dotenv()
Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="EVSU Maintenance System",
    description="Campus Maintenance Request Management System",
    version="1.0.0"
)
app.add_middleware(SessionMiddleware, secret_key=SECRET_KEY)
app.mount("/static", StaticFiles(directory="app/static"), name="static")
app.mount("/uploads", StaticFiles(directory="uploads"), name="uploads")

app.include_router(auth.router)
app.include_router(users.router)
app.include_router(requests.router)
app.include_router(notifications.router)
app.include_router(reports.router)
app.include_router(departments.router)

@app.on_event("startup")
def sync_notification_schema():
    with engine.begin() as connection:
        connection.execute(text(
            "ALTER TABLE notifications "
            "ADD COLUMN IF NOT EXISTS request_id INTEGER"
        ))
        connection.execute(text(
            "ALTER TABLE notifications "
            "ADD COLUMN IF NOT EXISTS deleted_at TIMESTAMPTZ"
        ))
        connection.execute(text("""
            DO $$
            DECLARE
                notification_fk RECORD;
            BEGIN
                FOR notification_fk IN
                    SELECT conname, confdeltype
                    FROM pg_constraint
                    WHERE conrelid = 'notifications'::regclass
                      AND confrelid = 'maintenance_requests'::regclass
                      AND contype = 'f'
                LOOP
                    IF notification_fk.confdeltype <> 'c' THEN
                        EXECUTE format(
                            'ALTER TABLE notifications DROP CONSTRAINT %I',
                            notification_fk.conname
                        );
                    END IF;
                END LOOP;

                IF NOT EXISTS (
                    SELECT 1
                    FROM pg_constraint
                    WHERE conrelid = 'notifications'::regclass
                      AND confrelid = 'maintenance_requests'::regclass
                      AND contype = 'f'
                      AND confdeltype = 'c'
                ) THEN
                    ALTER TABLE notifications
                        ADD CONSTRAINT fk_notifications_request_id
                        FOREIGN KEY (request_id)
                        REFERENCES maintenance_requests(id)
                        ON DELETE CASCADE;
                END IF;
            END $$;
        """))
        connection.execute(text(
            "CREATE INDEX IF NOT EXISTS ix_notifications_request_id "
            "ON notifications(request_id)"
        ))

@app.on_event("startup")
def sync_user_profile_schema():
    with engine.begin() as connection:
        connection.execute(text(
            "ALTER TABLE users ADD COLUMN IF NOT EXISTS avatar_filename VARCHAR(255)"
        ))
        connection.execute(text(
            "ALTER TABLE users ADD COLUMN IF NOT EXISTS "
            "email_notifications BOOLEAN NOT NULL DEFAULT TRUE"
        ))

@app.on_event("startup")
def sync_policy_acceptance_schema():
    with engine.begin() as connection:
        connection.execute(text(
            "ALTER TABLE users ADD COLUMN IF NOT EXISTS privacy_policy_version VARCHAR(20)"
        ))
        connection.execute(text(
            "ALTER TABLE users ADD COLUMN IF NOT EXISTS terms_version VARCHAR(20)"
        ))
        connection.execute(text(
            "ALTER TABLE users ADD COLUMN IF NOT EXISTS policies_accepted_at TIMESTAMPTZ"
        ))
        connection.execute(text(
            "ALTER TABLE users ADD COLUMN IF NOT EXISTS "
            "policy_acceptance_required BOOLEAN NOT NULL DEFAULT FALSE"
        ))

@app.on_event("startup")
def sync_verification_attempt_schema():
    with engine.begin() as connection:
        connection.execute(text(
            "ALTER TABLE verification_codes ADD COLUMN IF NOT EXISTS "
            "attempts INTEGER NOT NULL DEFAULT 0"
        ))

@app.on_event("startup")
def bootstrap_maintenance_secretary():
    email = os.getenv("BOOTSTRAP_ADMIN_EMAIL")
    password = os.getenv("BOOTSTRAP_ADMIN_PASSWORD")
    if not email or not password:
        print("BOOTSTRAP SKIPPED: Missing email or password in .env")
        return
    db = SessionLocal()
    try:
        existing = db.query(User).filter_by(email=email.lower()).first()
        if existing:
            existing.password_hash = hash_password(password)
            existing.role = "maintenance_secretary"
            existing.is_verified = True
            existing.is_active = True
            db.commit()
            print(f"Bootstrap maintenance secretary updated: {email}")
        else:
            user = User(
                first_name=os.getenv("BOOTSTRAP_ADMIN_FIRST_NAME", "Maintenance"),
                last_name=os.getenv("BOOTSTRAP_ADMIN_LAST_NAME", "Secretary"),
                email=email.lower(),
                password_hash=hash_password(password),
                role="maintenance_secretary",
                is_verified=True,
                is_active=True
            )
            db.add(user)
            db.flush()
            db.add(MaintenanceSecretaryProfile(user_id=user.id, office_name="Maintenance Office"))
            db.commit()
            print(f"Bootstrap maintenance secretary created: {email}")
    finally:
        db.close()

@app.get("/")
def home():
    from fastapi.responses import FileResponse
    return FileResponse("app/static/index.html")

@app.get("/app")
def application_home():
    from fastapi.responses import FileResponse
    return FileResponse("app/static/app.html")

@app.get("/app/{page}")
def application_page(page: str):
    allowed_pages = {
        "dashboard", "requests", "history", "notifications", "profile", "users", "accounts",
        "department-assignment", "department-secretaries", "departments", "locations",
        "campus-management",
        "triage-queue", "reports",
    }
    if page not in allowed_pages:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="Page not found")
    from fastapi.responses import FileResponse
    return FileResponse("app/static/app.html")

@app.get("/privacy-notice")
def privacy_notice_page():
    from fastapi.responses import FileResponse
    return FileResponse("app/static/pages/privacy-notice.html")

@app.get("/terms")
def terms_page():
    from fastapi.responses import FileResponse
    return FileResponse("app/static/pages/terms.html")

@app.get("/complete-registration")
def complete_registration_page():
    from fastapi.responses import FileResponse
    return FileResponse("app/static/pages/complete-registration.html")

@app.get("/reset-password")
def reset_password_page():
    from fastapi.responses import FileResponse
    return FileResponse("app/static/pages/reset-password.html")

@app.get("/api/health")
def health():
    return {"status": "success", "application": "EVSU Maintenance System"}
