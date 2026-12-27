import os, secrets
from datetime import datetime, timedelta, timezone
from urllib.parse import quote
from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import RedirectResponse
from fastapi.security import OAuth2PasswordRequestForm
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy.orm import Session
from passlib.context import CryptContext
from authlib.integrations.starlette_client import OAuth
from app.database import get_db
from app.models.models import User, StudentProfile, VerificationCode, AuditLog
from app.security import hash_password, verify_password, valid_evsu_email, create_access_token
from app.services.notifications import send_email

router = APIRouter(prefix="/auth", tags=["Authentication"])
PRIVACY_POLICY_VERSION = "1.0"
TERMS_VERSION = "1.0"
MAX_CODE_ATTEMPTS = 5
CODE_RESEND_COOLDOWN = timedelta(seconds=60)
oauth = OAuth()
if os.getenv("GOOGLE_CLIENT_ID") and os.getenv("GOOGLE_CLIENT_SECRET"):
    oauth.register(
        name="google", client_id=os.getenv("GOOGLE_CLIENT_ID"),
        client_secret=os.getenv("GOOGLE_CLIENT_SECRET"),
        server_metadata_url="https://accounts.google.com/.well-known/openid-configuration",
        client_kwargs={"scope": "openid email profile"}
    )

class RegisterInput(BaseModel):
    first_name: str = Field(min_length=1, max_length=100)
    last_name: str = Field(min_length=1, max_length=100)
    email: EmailStr
    password: str = Field(min_length=8)
    student_number: str | None = None
    course: str | None = None
    year_level: str | None = None
    privacy_policy_accepted: bool
    terms_accepted: bool

class GoogleRegistrationAcceptance(BaseModel):
    privacy_policy_accepted: bool
    terms_accepted: bool

class VerifyInput(BaseModel):
    email: EmailStr
    code: str = Field(min_length=4, max_length=4)

class ResendInput(BaseModel):
    email: EmailStr

class ForgotInput(BaseModel):
    email: EmailStr

class ResetInput(BaseModel):
    email: EmailStr
    code: str = Field(min_length=4, max_length=4)
    new_password: str = Field(min_length=8)

def issue_code(db, email, purpose):
    now = datetime.now(timezone.utc)
    existing = db.query(VerificationCode).filter_by(email=email, purpose=purpose).first()
    if existing and existing.created_at:
        created_at = existing.created_at
        if created_at.tzinfo is None:
            created_at = created_at.replace(tzinfo=timezone.utc)
        if now - created_at < CODE_RESEND_COOLDOWN:
            return False
    code = f"{secrets.randbelow(10000):04d}"
    db.query(VerificationCode).filter_by(email=email, purpose=purpose).delete()
    db.add(VerificationCode(
        email=email, code_hash=hash_password(code), purpose=purpose,
        expires_at=now + timedelta(minutes=10)
    ))
    db.commit()
    base_url = os.getenv("PUBLIC_BASE_URL", "http://127.0.0.1:8000").rstrip("/")
    if purpose == "signup":
        body = (
            f"Your verification code is {code}. It expires in 10 minutes.\n\n"
            "Please review the EVSU Maintenance System policies:\n"
            f"Privacy Notice: {base_url}/privacy-notice\n"
            f"Terms and Conditions: {base_url}/terms"
        )
        subject = "EVSU Maintenance System email verification"
    else:
        body = (
            f"Your password reset code is {code}. It expires in 10 minutes.\n\n"
            "Complete the reset here:\n"
            f"{base_url}/reset-password?email={quote(email)}"
        )
        subject = "EVSU Maintenance System password reset"
    send_email(email, subject, body)
    return True


def validate_code(db, email, purpose, submitted_code):
    record = (
        db.query(VerificationCode)
        .filter_by(email=email, purpose=purpose)
        .with_for_update()
        .first()
    )
    expires_at = record.expires_at if record else None
    if expires_at and expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if not record or not expires_at or expires_at < datetime.now(timezone.utc):
        if record:
            db.delete(record)
            db.commit()
        raise HTTPException(400, "Code is invalid or expired")
    if not verify_password(submitted_code, record.code_hash):
        record.attempts += 1
        if record.attempts >= MAX_CODE_ATTEMPTS:
            db.delete(record)
        db.commit()
        raise HTTPException(400, "Code is invalid or expired")
    return record

@router.post("/register")
def register(data: RegisterInput, db: Session = Depends(get_db)):
    if not data.privacy_policy_accepted or not data.terms_accepted:
        raise HTTPException(400, "Accept the Privacy Notice and Terms and Conditions to create an account")
    email = str(data.email).lower()
    if not valid_evsu_email(email):
        raise HTTPException(400, "Use firstname.lastname@evsu.edu.ph")
    if db.query(User).filter_by(email=email).first():
        raise HTTPException(400, "Email is already registered")
    user = User(first_name=data.first_name.strip(), last_name=data.last_name.strip(),
                email=email, password_hash=hash_password(data.password),
                role="student", is_verified=False, is_active=True,
                privacy_policy_version=PRIVACY_POLICY_VERSION,
                terms_version=TERMS_VERSION,
                policies_accepted_at=datetime.now(timezone.utc))
    db.add(user)
    db.flush()
    db.add(StudentProfile(user_id=user.id, student_number=data.student_number,
                          course=data.course, year_level=data.year_level))
    db.commit()
    issue_code(db, email, "signup")
    return {"message": "Account created. Enter the four-digit code sent to your email. If SMTP is not configured, check the server terminal."}

@router.post("/verify")
def verify(data: VerifyInput, db: Session = Depends(get_db)):
    email = str(data.email).lower()
    record = validate_code(db, email, "signup", data.code)
    user = db.query(User).filter_by(email=email).first()
    if not user:
        raise HTTPException(404, "Account not found")
    user.is_verified = True
    db.delete(record)
    db.commit()
    return {"message": "Email verified. You can now sign in."}

@router.post("/resend-code")
def resend(data: ResendInput, db: Session = Depends(get_db)):
    email = str(data.email).lower()
    user = db.query(User).filter_by(email=email).first()
    if user and not user.is_verified:
        issue_code(db, email, "signup")
    return {"message": "If the account is eligible, a new code has been sent"}

@router.post("/login")
def login(
    form: OAuth2PasswordRequestForm = Depends(),
    privacy_policy_accepted: bool = Form(False),
    terms_accepted: bool = Form(False),
    db: Session = Depends(get_db),
):
    email = form.username.lower()
    user = db.query(User).filter_by(email=email).first()
    if not user or not user.password_hash or not verify_password(form.password, user.password_hash):
        raise HTTPException(401, "Incorrect email or password")
    if not user.is_verified:
        raise HTTPException(403, "Please verify your email before signing in")
    if not user.is_active:
        raise HTTPException(403, "Your account is inactive")
    if user.policy_acceptance_required:
        if not privacy_policy_accepted or not terms_accepted:
            raise HTTPException(428, "Review and accept both policies to continue signing in")
        user.privacy_policy_version = PRIVACY_POLICY_VERSION
        user.terms_version = TERMS_VERSION
        user.policies_accepted_at = datetime.now(timezone.utc)
        user.policy_acceptance_required = False
        db.commit()
    return {"access_token": create_access_token(user), "token_type": "bearer",
            "user": {"id": user.id, "name": f"{user.first_name} {user.last_name}",
                     "email": user.email, "role": user.role}}

@router.post("/forgot-password")
def forgot(data: ForgotInput, db: Session = Depends(get_db)):
    email = str(data.email).lower()
    user = db.query(User).filter_by(email=email).first()
    if user:
        issue_code(db, email, "reset")
    return {"message": "If the account exists, a reset code has been sent"}

@router.post("/reset-password")
def reset(data: ResetInput, db: Session = Depends(get_db)):
    email = str(data.email).lower()
    record = validate_code(db, email, "reset", data.code)
    user = db.query(User).filter_by(email=email).first()
    if not user:
        raise HTTPException(404, "Account not found")
    user.password_hash = hash_password(data.new_password)
    db.delete(record)
    db.commit()
    return {"message": "Password updated successfully"}

@router.get("/google")
async def google_login(request: Request):
    if not os.getenv("GOOGLE_CLIENT_ID") or not os.getenv("GOOGLE_CLIENT_SECRET"):
        raise HTTPException(501, "Google OAuth is not configured. Add Google credentials to .env")
    redirect_uri = os.getenv("GOOGLE_REDIRECT_URI", "http://127.0.0.1:8000/auth/google/callback")
    return await oauth.google.authorize_redirect(request, redirect_uri)

@router.get("/google/callback")
async def google_callback(request: Request, db: Session = Depends(get_db)):
    token = await oauth.google.authorize_access_token(request)
    info = token.get("userinfo")
    if not info:
        info = await oauth.google.userinfo(token=token)
    email = str(info.get("email", "")).lower()
    if not valid_evsu_email(email) or not info.get("email_verified"):
        raise HTTPException(403, "Use a verified firstname.lastname@evsu.edu.ph Google account")
    user = db.query(User).filter_by(email=email).first()
    if not user:
        request.session["pending_google_registration"] = {
            "email": email,
            "first_name": info.get("given_name") or "EVSU",
            "last_name": info.get("family_name") or "User",
        }
        return RedirectResponse("/complete-registration", status_code=303)
    if not user.is_active or not user.is_verified:
        raise HTTPException(403, "Account is not active or verified")
    jwt_token = create_access_token(user)
    return RedirectResponse(f"/app#google_token={jwt_token}")

@router.post("/google/complete-registration")
def complete_google_registration(
    data: GoogleRegistrationAcceptance,
    request: Request,
    db: Session = Depends(get_db),
):
    pending = request.session.get("pending_google_registration")
    if not pending:
        raise HTTPException(400, "Google registration has expired. Please start again.")
    if not data.privacy_policy_accepted or not data.terms_accepted:
        raise HTTPException(400, "Accept the Privacy Notice and Terms and Conditions to create an account")
    email = pending["email"]
    if db.query(User).filter_by(email=email).first():
        request.session.pop("pending_google_registration", None)
        raise HTTPException(409, "An account with this email already exists. Please sign in.")
    user = User(
        first_name=pending["first_name"], last_name=pending["last_name"], email=email,
        role="student", is_verified=True, is_active=True,
        privacy_policy_version=PRIVACY_POLICY_VERSION,
        terms_version=TERMS_VERSION,
        policies_accepted_at=datetime.now(timezone.utc),
    )
    db.add(user)
    db.flush()
    db.add(StudentProfile(user_id=user.id))
    db.commit()
    request.session.pop("pending_google_registration", None)
    return {"access_token": create_access_token(user), "token_type": "bearer",
            "user": {"id": user.id, "name": f"{user.first_name} {user.last_name}",
                     "email": user.email, "role": user.role}}
