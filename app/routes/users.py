from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from pydantic import BaseModel
from sqlalchemy.orm import Session
from app.database import get_db
from app.models.models import (
    User,
    StudentProfile,
    DepartmentSecretaryProfile,
    MaintenanceSecretaryProfile,
    MaintenanceStaffProfile,
    MaintenanceRequest,
    MaintenanceAssignment,
    RequestStatusHistory,
    AuditLog,
)
from app.security import get_current_user, require_roles, hash_password, verify_password
from app.services.uploads import delete_uploaded_file, save_uploaded_photo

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

class ChangePasswordInput(BaseModel):
    current_password: str | None = None
    new_password: str

class NotificationPreferencesInput(BaseModel):
    email_notifications: bool

class CloseAccountInput(BaseModel):
    password: str | None = None
    confirmation: str


def _active_maintenance_secretaries(db: Session):
    return (
        db.query(User)
        .filter(User.role == "maintenance_secretary", User.is_active.is_(True))
        .order_by(User.id)
        .with_for_update()
        .all()
    )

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
    profile_data = {}
    if profile:
        profile_data = {
            c.name: getattr(profile, c.name)
            for c in profile.__table__.columns
            if c.name not in ("id", "user_id")
        }
        if user.role == "student":
            profile_data.pop("academic_department_id", None)
            profile_data.pop("department_confirmed_at", None)
            profile_data["department_name"] = (
                profile.academic_department.name
                if profile.academic_department
                else "Not assigned"
            )
    if user.role == "student":
        profile_data["is_department_confirmed"] = bool(
            profile and profile.academic_department_id is not None
        )
    return {
    "id": user.id,
    "first_name": user.first_name,
    "last_name": user.last_name,
    "name": f"{user.first_name} {user.last_name}",
    "email": user.email,
    "role": user.role,
    "is_verified": user.is_verified,
    "avatar_url": f"/uploads/{user.avatar_filename}" if user.avatar_filename else None,
    "email_notifications": user.email_notifications,
    "has_password": bool(user.password_hash),
    "created_at": user.created_at.isoformat() if user.created_at else None,
    "profile": profile_data
}

@router.post("/me/avatar")
async def upload_avatar(
    photo: UploadFile = File(...),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    filename = save_uploaded_photo(photo)
    try:
        previous_filename = user.avatar_filename
        user.avatar_filename = filename
        db.add(AuditLog(user_id=user.id, action="update_avatar", details="Updated profile photo"))
        db.commit()
    except Exception:
        db.rollback()
        delete_uploaded_file(filename)
        raise

    if previous_filename and previous_filename != filename:
        delete_uploaded_file(previous_filename)
    return {"avatar_url": f"/uploads/{filename}"}

@router.delete("/me/avatar")
def remove_avatar(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    previous_filename = user.avatar_filename
    user.avatar_filename = None
    db.add(AuditLog(user_id=user.id, action="remove_avatar", details="Removed profile photo"))
    db.commit()
    if previous_filename:
        delete_uploaded_file(previous_filename)
    return {"message": "Profile photo removed"}

@router.post("/me/password")
def change_password(
    data: ChangePasswordInput,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if user.password_hash and (
        not data.current_password
        or not verify_password(data.current_password, user.password_hash)
    ):
        raise HTTPException(400, "Current password is incorrect")
    if len(data.new_password) < 8:
        raise HTTPException(400, "New password must be at least 8 characters")
    if data.current_password and data.new_password == data.current_password:
        raise HTTPException(400, "New password must differ from the current password")

    user.password_hash = hash_password(data.new_password)
    db.add(AuditLog(user_id=user.id, action="change_password", details="Changed password"))
    db.commit()
    return {"message": "Password updated successfully"}

@router.patch("/me/preferences")
def update_preferences(
    data: NotificationPreferencesInput,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    user.email_notifications = data.email_notifications
    db.commit()
    return {"email_notifications": user.email_notifications}

@router.post("/me/delete")
def close_account(
    data: CloseAccountInput,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if data.confirmation != "DELETE":
        raise HTTPException(400, 'Type "DELETE" to confirm account closure')
    if user.password_hash and (
        not data.password or not verify_password(data.password, user.password_hash)
    ):
        raise HTTPException(400, "Password is incorrect")
    if user.role == "maintenance_secretary":
        other_active_secretaries = [
            secretary
            for secretary in _active_maintenance_secretaries(db)
            if secretary.id != user.id
        ]
        if not other_active_secretaries:
            raise HTTPException(
                400,
                "Cannot close the only active Maintenance Secretary account",
            )

    if user.role == "maintenance_staff":
        active_assignment = (
            db.query(MaintenanceAssignment.id)
            .join(MaintenanceStaffProfile)
            .join(MaintenanceRequest)
            .filter(
                MaintenanceStaffProfile.user_id == user.id,
                MaintenanceRequest.status.in_(
                    ("assigned", "in_progress", "awaiting_verification")
                ),
            )
            .first()
        )
        if active_assignment:
            raise HTTPException(
                400,
                "Complete or unassign your active maintenance requests before closing your account",
            )

    if user.role == "department_secretary":
        secretary_profile = (
            db.query(DepartmentSecretaryProfile).filter_by(user_id=user.id).first()
        )
        if secretary_profile:
            assigned_requests = (
                db.query(MaintenanceRequest)
                .filter_by(assigned_department_secretary_id=secretary_profile.id)
                .all()
            )
            for request in assigned_requests:
                if request.status == "under_department_review":
                    request.status = "submitted_for_triage"
                    db.add(
                        RequestStatusHistory(
                            request_id=request.id,
                            changed_by=user.id,
                            old_status="under_department_review",
                            new_status="submitted_for_triage",
                            remarks=(
                                "Returned to triage because the assigned "
                                "Department Secretary closed their account."
                            ),
                            action="department_secretary_account_closed",
                            previous_department_id=request.responsible_department_id,
                            previous_secretary_id=secretary_profile.id,
                        )
                    )
                request.assigned_department_secretary_id = None

    previous_filename = user.avatar_filename
    user.is_active = False
    user.avatar_filename = None
    db.add(AuditLog(user_id=user.id, action="close_account", details="Closed account"))
    db.commit()
    if previous_filename:
        delete_uploaded_file(previous_filename)
    return {"message": "Account closed"}

@router.get("")
def list_users(
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("maintenance_secretary")),
):
    users = (
        db.query(User)
        .filter(User.role != "student")
        .order_by(User.role, User.last_name, User.first_name)
        .all()
    )
    result = []
    for u in users:
        staff_profile = db.query(MaintenanceStaffProfile).filter_by(user_id=u.id).first() if u.role == "maintenance_staff" else None
        result.append({"id": u.id, "name": f"{u.first_name} {u.last_name}", "email": u.email,
                       "role": u.role, "is_verified": u.is_verified, "is_active": u.is_active,
                       "staff_profile_id": staff_profile.id if staff_profile else None,
                       "contact_number": staff_profile.contact_number if staff_profile else None,
                       "specialization": staff_profile.specialization if staff_profile else None})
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
                is_verified=True, is_active=True, policy_acceptance_required=True)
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
    if not active and target.id == admin.id:
        raise HTTPException(409, "You cannot deactivate your own account here")
    if not active and target.role == "maintenance_secretary" and target.is_active:
        active_admins = _active_maintenance_secretaries(db)
        if len(active_admins) <= 1:
            raise HTTPException(
                409,
                "The only active Maintenance Secretary account cannot be deactivated.",
            )
    target.is_active = active
    db.add(AuditLog(user_id=admin.id, action="change_account_status", details=f"User {user_id}: active={active}"))
    db.commit()
    return {"message": "Account status updated"}
