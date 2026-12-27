import re
from threading import Lock
from time import monotonic

import bcrypt
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.codes import consume_code, issue_code
from app.database import get_db
from app.models import AuditLog, Department, User
from app.security import ADMIN, SECRETARY, create_access_token, hash_password

router = APIRouter(prefix="/auth", tags=["Authentication"])
sent = {"message": "If eligible, a code will be emailed. Allow 60 seconds before resending."}
limits = {}
lock = Lock()


def throttle(request: Request):
    key = (request.client.host if request.client else "unknown", request.url.path)
    now = monotonic()
    with lock:
        for old in [k for k, (end, _) in limits.items() if end <= now]:
            del limits[old]
        end, count = limits.get(key, (now + 60, 0))
        if count >= 10:
            raise HTTPException(429, "Too many attempts. Try again in a minute.")
        limits[key] = end, count + 1


limited = [Depends(throttle)]


class Email(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: EmailStr = Field(max_length=180)

    @field_validator("email")
    @classmethod
    def normalize(cls, value):
        return value.lower()


class Login(Email):
    password: str = Field(min_length=1, max_length=72)


class Register(Login):
    full_name: str = Field(min_length=1, max_length=200)
    department_id: int = Field(strict=True, gt=0, le=2147483647)


class Verify(Email):
    code: str = Field(pattern=r"^[0-9]{6}$")


class Reset(Verify):
    new_password: str = Field(min_length=8, max_length=72)


def new_hash(password):
    if len(password.strip()) < 8 or len(password.encode()) > 72:
        raise HTTPException(422, "Use at least eight characters and at most 72 bytes")
    return hash_password(password)


def locked_user(db, email):
    return db.scalar(select(User).filter_by(email=email).with_for_update())


@router.get("/departments")
def departments(db: Session = Depends(get_db)):
    return [dict(row) for row in db.execute(select(Department.id, Department.name)
            .where(Department.is_active).order_by(Department.name)).mappings()]


@router.post("/register", dependencies=limited)
def register(data: Register, db: Session = Depends(get_db)):
    if not re.fullmatch(r"[a-z]+\.[a-z]+@evsu\.edu\.ph", data.email):
        raise HTTPException(422, "Use firstname.lastname@evsu.edu.ph")
    if not data.full_name.strip():
        raise HTTPException(422, "Enter your full name")
    department = db.get(Department, data.department_id, with_for_update={"read": True})
    if not department or not department.is_active:
        raise HTTPException(422, "Choose an active department")
    user = User(email=data.email, full_name=data.full_name.strip(), role=SECRETARY,
                department_id=department.id, password_hash=new_hash(data.password),
                is_verified=False, is_active=False)
    db.add(user)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Account exists. Use resend or password recovery.") from None
    issue_code(db, user.email, "signup")
    db.commit()
    return sent


@router.post("/resend", dependencies=limited)
def resend(data: Email, db: Session = Depends(get_db)):
    user = locked_user(db, data.email)
    if user and user.role == SECRETARY and not user.is_verified:
        issue_code(db, data.email, "signup")
        db.commit()
    return sent


@router.post("/verify", dependencies=limited)
def verify(data: Verify, db: Session = Depends(get_db)):
    user = locked_user(db, data.email)
    if not user or user.role != SECRETARY or user.is_verified:
        raise HTTPException(400, "Code is invalid or expired")
    consume_code(db, data.email, "signup", data.code)
    user.is_verified = True
    db.commit()
    return {"message": "Email verified. Await administrator approval."}


@router.post("/login", dependencies=limited)
def login(data: Login, db: Session = Depends(get_db)):
    user = db.scalar(select(User).filter_by(email=data.email))
    raw = data.password.encode()
    if not user or len(raw) > 72 or not bcrypt.checkpw(raw, user.password_hash.encode()):
        raise HTTPException(401, "Invalid email or password")
    if not user.is_verified or not user.is_active or user.role not in (ADMIN, SECRETARY):
        raise HTTPException(403, "Email verification and active account required")
    return {"access_token": create_access_token(user), "token_type": "bearer"}


@router.post("/forgot-password", dependencies=limited)
def forgot(data: Email, db: Session = Depends(get_db)):
    user = locked_user(db, data.email)
    if user and user.is_verified:
        issue_code(db, data.email, "reset")
        db.commit()
    return sent


@router.post("/reset-password", dependencies=limited)
def reset(data: Reset, db: Session = Depends(get_db)):
    user = locked_user(db, data.email)
    if not user or not user.is_verified:
        raise HTTPException(400, "Code is invalid or expired")
    consume_code(db, data.email, "reset", data.code)
    user.password_hash = new_hash(data.new_password)
    db.add(AuditLog(user_id=user.id, action="password_reset"))
    db.commit()
    return {"message": "Password reset. Sign in again."}
