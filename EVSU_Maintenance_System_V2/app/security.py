import hmac
import os
from datetime import datetime, timedelta, timezone

import bcrypt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import jwt, JWTError
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import User

ADMIN = "maintenance_secretary"
SECRETARY = "department_secretary"
bearer = HTTPBearer(auto_error=False)


def signing_key():
    key = os.getenv("V2_SECRET_KEY", "")
    if len(key.strip()) < 32:
        raise HTTPException(503, "Authentication key is not configured")
    return key


def hash_password(password: str):
    raw = password.encode()
    if len(raw) > 72:
        raise ValueError("Password exceeds bcrypt limit")
    return bcrypt.hashpw(raw, bcrypt.gensalt()).decode()


def password_tag(user, key):
    # A password reset invalidates outstanding tokens without another DB column.
    return hmac.digest(key.encode(), user.password_hash.encode(), "sha256").hex()


def create_access_token(user):
    key = signing_key()
    return jwt.encode({
        "sub": str(user.id),
        "role": user.role,
        "pwd": password_tag(user, key),
        "exp": datetime.now(timezone.utc) + timedelta(hours=8),
    }, key, algorithm="HS256")


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
):
    denied = HTTPException(401, "Invalid or expired token", headers={"WWW-Authenticate": "Bearer"})
    if not credentials:
        raise denied
    key = signing_key()
    try:
        claims = jwt.decode(credentials.credentials, key, algorithms=["HS256"],
                            options={"require_exp": True, "require_sub": True})
        user_id = int(claims["sub"])
    except (JWTError, ValueError, TypeError, OverflowError):
        raise denied from None
    user = db.get(User, user_id)
    if (not user or not user.is_verified or not user.is_active
            or user.role not in (ADMIN, SECRETARY) or user.role != claims.get("role")
            or not hmac.compare_digest(password_tag(user, key), claims.get("pwd", ""))):
        raise denied
    return user


def require_roles(*roles):
    def check(user: User = Depends(get_current_user)):
        if user.role not in roles:
            raise HTTPException(403, "Insufficient permissions")
        return user
    return check
