from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session
from app.database import get_db
from app.models.models import User, StudentProfile, DepartmentSecretaryProfile, MaintenanceSecretaryProfile, MaintenanceStaffProfile, AuditLog
from app.security import get_current_user, require_roles, hash_password

router = APIRouter(prefix="/users", tags=["Users"])

class StaffCreate(BaseModel):
    first_name: str
    last_name: str
    email: str
    password: str
    role: str
    department_name: str | None = None
    office_name: str | None = None
    specialization: str | None = None
    contact_number: str | None = None

class NotificationPreferencesInput(BaseModel):
    new_requests: bool
    request_updates: bool
    assignment_changes: bool

@router.get("/me")
def me(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    profile = None
    if user.role == "student":
        profile = db.query(StudentProfile).filter_by(user_id=user.id).first()
    elif user.role == "department_secretary":
        profile = db.query(DepartmentSecretaryProfile).filter_by(user_id=user.id).first()
    elif user.role == "maintenance_secretary":
        profile = db.query(MaintenanceSecretaryProfile).filter_by(user_id=user.id).first()
    elif user.role == "maintenance_staff":
        profile = db.query(MaintenanceStaffProfile).filter_by(user_id=user.id).first()
    return {
    "id": user.id,
    "first_name": user.first_name,
    "last_name": user.last_name,
    "name": f"{user.first_name} {user.last_name}",
    "email": user.email,
    "role": user.role,
    "is_verified": user.is_verified,
    "created_at": user.created_at.isoformat() if user.created_at else None,
    "notification_preferences": user.notification_preferences or {},
    "profile": {
        "id": profile.id,
        **{
            c.name: getattr(profile, c.name)
            for c in profile.__table__.columns
            if c.name not in ("id", "user_id")
        },
    } if profile else {}
}

@router.patch("/me/notification-preferences")
def update_notification_preferences(
    data: NotificationPreferencesInput,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    user.notification_preferences = data.model_dump()
    db.commit()
    return {"notification_preferences": user.notification_preferences}

@router.get("")
def list_users(db: Session = Depends(get_db), user: User = Depends(require_roles("maintenance_secretary"))):
    users = db.query(User).order_by(User.created_at.desc()).all()
    result = []
    for u in users:
        staff_profile = db.query(MaintenanceStaffProfile).filter_by(user_id=u.id).first() if u.role == "maintenance_staff" else None
        result.append({"id": u.id, "name": f"{u.first_name} {u.last_name}", "email": u.email,
                       "role": u.role, "is_verified": u.is_verified, "is_active": u.is_active,
                       "staff_profile_id": staff_profile.id if staff_profile else None})
    return result

@router.post("/staff")
def create_role_account(data: StaffCreate, db: Session = Depends(get_db),
                        admin: User = Depends(require_roles("maintenance_secretary"))):
    allowed = {"department_secretary", "maintenance_staff"}
    if data.role not in allowed:
        raise HTTPException(400, "Only department secretary and maintenance staff accounts can be created here")
    email = data.email.lower()
    if not email.endswith("@evsu.edu.ph") or "@" not in email:
        raise HTTPException(400, "Use an EVSU institutional email")
    if db.query(User).filter_by(email=email).first():
        raise HTTPException(400, "Email already exists")
    user = User(first_name=data.first_name, last_name=data.last_name, email=email,
                password_hash=hash_password(data.password), role=data.role,
                is_verified=True, is_active=True)
    db.add(user)
    db.flush()
    staff_profile = None
    if data.role == "department_secretary":
        db.add(DepartmentSecretaryProfile(user_id=user.id, department_name=data.department_name))
    else:
        staff_profile = MaintenanceStaffProfile(
            user_id=user.id,
            specialization=data.specialization,
            contact_number=data.contact_number,
        )
        db.add(staff_profile)
    db.flush()
    staff_profile_id = staff_profile.id if staff_profile else None
    db.add(AuditLog(user_id=admin.id, action="create_account", details=f"Created {data.role}: {email}"))
    db.commit()
    return {
        "message": "Account created",
        "user_id": user.id,
        "staff_profile_id": staff_profile_id,
    }

@router.patch("/{user_id}/active")
def set_active(user_id: int, active: bool, db: Session = Depends(get_db),
               admin: User = Depends(require_roles("maintenance_secretary"))):
    target = db.query(User).filter_by(id=user_id).first()
    if not target:
        raise HTTPException(404, "User not found")
    target.is_active = active
    db.add(AuditLog(user_id=admin.id, action="change_account_status", details=f"User {user_id}: active={active}"))
    db.commit()
    return {"message": "Account status updated"}
