import os, secrets
from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, Depends, HTTPException, Request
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
    code = f"{secrets.randbelow(10000):04d}"
    db.query(VerificationCode).filter_by(email=email, purpose=purpose).delete()
    db.add(VerificationCode(
        email=email, code_hash=hash_password(code), purpose=purpose,
        expires_at=datetime.now(timezone.utc) + timedelta(minutes=10)
    ))
    db.commit()
    send_email(email, "EVSU Maintenance System verification code",
               f"Your verification code is {code}. It expires in 10 minutes.")

@router.post("/register")
def register(data: RegisterInput, db: Session = Depends(get_db)):
    email = str(data.email).lower()
    if not valid_evsu_email(email):
        raise HTTPException(400, "Use firstname.lastname@evsu.edu.ph")
    if db.query(User).filter_by(email=email).first():
        raise HTTPException(400, "Email is already registered")
    user = User(first_name=data.first_name.strip(), last_name=data.last_name.strip(),
                email=email, password_hash=hash_password(data.password),
                role="student", is_verified=False, is_active=True)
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
    record = db.query(VerificationCode).filter_by(email=email, purpose="signup").first()
    if not record or record.expires_at < datetime.now(timezone.utc):
        raise HTTPException(400, "Code is invalid or expired")
    if not verify_password(data.code, record.code_hash):
        raise HTTPException(400, "Incorrect verification code")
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
    if not user or user.is_verified:
        raise HTTPException(400, "Account not found or already verified")
    issue_code(db, email, "signup")
    return {"message": "A new code has been sent"}

@router.post("/login")
def login(form: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    email = form.username.lower()
    user = db.query(User).filter_by(email=email).first()
    if not user or not user.password_hash or not verify_password(form.password, user.password_hash):
        raise HTTPException(401, "Incorrect email or password")
    if not user.is_verified:
        raise HTTPException(403, "Please verify your email before signing in")
    if not user.is_active:
        raise HTTPException(403, "Your account is inactive")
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
    record = db.query(VerificationCode).filter_by(email=email, purpose="reset").first()
    if not record or record.expires_at < datetime.now(timezone.utc) or not verify_password(data.code, record.code_hash):
        raise HTTPException(400, "Code is invalid or expired")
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
        user = User(first_name=info.get("given_name", "EVSU"),
                    last_name=info.get("family_name", "User"), email=email,
                    role="student", is_verified=True, is_active=True)
        db.add(user)
        db.flush()
        db.add(StudentProfile(user_id=user.id))
        db.commit()
    if not user.is_active or not user.is_verified:
        raise HTTPException(403, "Account is not active or verified")
    jwt_token = create_access_token(user)
    return RedirectResponse(f"/?google_token={jwt_token}")
