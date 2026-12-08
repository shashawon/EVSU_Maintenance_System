import os
from dotenv import load_dotenv
from pathlib import Path
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from starlette.middleware.sessions import SessionMiddleware
from app.database import Base, engine, SessionLocal
from app import models
from app.models.models import User, MaintenanceSecretaryProfile
from app.security import hash_password
from app.routes import auth, users, requests, notifications, reports, departments

load_dotenv()
Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="EVSU Maintenance System",
    description="Campus Maintenance Request Management System",
    version="1.0.0"
)
app.add_middleware(SessionMiddleware, secret_key=os.getenv("SECRET_KEY", "development-only-change-this-secret"))
app.mount("/static", StaticFiles(directory="app/static"), name="static")
app.mount("/uploads", StaticFiles(directory="uploads"), name="uploads")

app.include_router(auth.router)
app.include_router(users.router)
app.include_router(requests.router)
app.include_router(notifications.router)
app.include_router(reports.router)
app.include_router(departments.router)

# @app.on_event("startup")
# def bootstrap_maintenance_secretary():
#     email = os.getenv("BOOTSTRAP_ADMIN_EMAIL")
#     password = os.getenv("BOOTSTRAP_ADMIN_PASSWORD")
#     if not email or not password:
#         return
#     db = SessionLocal()
#     try:
#         existing = db.query(User).filter_by(email=email.lower()).first()
#         if not existing:
#             user = User(
#                 first_name=os.getenv("BOOTSTRAP_ADMIN_FIRST_NAME", "Maintenance"),
#                 last_name=os.getenv("BOOTSTRAP_ADMIN_LAST_NAME", "Secretary"),
#                 email=email.lower(), password_hash=hash_password(password),
#                 role="maintenance_secretary", is_verified=True, is_active=True
#             )
#             db.add(user)
#             db.flush()
#             db.add(MaintenanceSecretaryProfile(user_id=user.id, office_name="Maintenance Office"))
#             db.commit()
#             print(f"Bootstrap maintenance secretary created: {email}")
#     finally:
#         db.close()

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

@app.get("/api/health")
def health():
    return {"status": "success", "application": "EVSU Maintenance System"}
