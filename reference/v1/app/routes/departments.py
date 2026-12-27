from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.models import (
    CampusLocation,
    Department,
    DepartmentSecretaryProfile,
    MaintenanceRequest,
    Notification,
    StudentProfile,
    User,
)
from app.security import get_current_user, require_roles
from app.services.notifications import notify

router = APIRouter(tags=["Departments and Locations"])


class DepartmentInput(BaseModel):
    name: str = Field(min_length=1, max_length=150)
    description: str | None = None


class DepartmentUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=150)
    description: str | None = None
    is_active: bool | None = None


class LocationInput(BaseModel):
    name: str = Field(min_length=1, max_length=180)
    building_name: str | None = Field(default=None, max_length=180)
    description: str | None = None
    department_id: int | None = None
    is_active: bool = True


class LocationUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=180)
    building_name: str | None = Field(default=None, max_length=180)
    description: str | None = None
    department_id: int | None = None
    is_active: bool | None = None


class DepartmentChoice(BaseModel):
    department_id: int


class AssignmentDecision(BaseModel):
    approved: bool
    reason: str | None = None


class SecretaryDepartmentChange(BaseModel):
    department_id: int


@router.get("/departments")
def list_departments(
    include_inactive: bool = False,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    query = db.query(Department)
    if user.role != "maintenance_secretary" or not include_inactive:
        query = query.filter(Department.is_active.is_(True))
    return [
        {
            "id": item.id,
            "name": item.name,
            "description": item.description,
            "is_active": item.is_active,
            "created_at": item.created_at.isoformat() if item.created_at else None,
            "assigned_secretaries": [
                f"{profile.user.first_name} {profile.user.last_name}"
                for profile in item.secretaries
                if profile.assignment_status == "approved"
                and profile.user.is_active
                and profile.user.is_verified
            ],
        }
        for item in query.order_by(Department.name).all()
    ]


@router.post("/departments")
def create_department(
    data: DepartmentInput,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles("maintenance_secretary")),
):
    name = data.name.strip()
    if not name:
        raise HTTPException(400, "Department name cannot be empty")
    department = Department(name=name, description=data.description)
    db.add(department)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "A department with that name already exists")
    db.refresh(department)
    return {"id": department.id, "name": department.name}


@router.patch("/departments/{department_id}")
def update_department(
    department_id: int,
    data: DepartmentUpdate,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles("maintenance_secretary")),
):
    department = db.query(Department).filter_by(id=department_id).first()
    if not department:
        raise HTTPException(404, "Department not found")
    if data.name is not None:
        department.name = data.name.strip()
        if not department.name:
            raise HTTPException(400, "Department name cannot be empty")
    if data.description is not None:
        department.description = data.description
    if data.is_active is not None:
        department.is_active = data.is_active
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "A department with that name already exists")
    return {"message": "Department updated"}


@router.get("/locations")
def list_locations(
    include_inactive: bool = False,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    query = db.query(CampusLocation)
    if user.role != "maintenance_secretary" or not include_inactive:
        query = query.filter(CampusLocation.is_active.is_(True))
    return [
        {
            "id": item.id,
            "name": item.name,
            "building_name": item.building_name,
            "description": item.description,
            "department_id": item.department_id,
            "department_name": item.department.name if item.department else None,
            "is_active": item.is_active,
            "created_at": item.created_at.isoformat() if item.created_at else None,
        }
        for item in query.order_by(CampusLocation.name).all()
    ]


@router.post("/locations")
def create_location(
    data: LocationInput,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles("maintenance_secretary")),
):
    if data.department_id is not None:
        department = db.query(Department).filter_by(id=data.department_id).first()
        if not department:
            raise HTTPException(404, "Department not found")
    location = CampusLocation(**data.dict())
    location.name = location.name.strip()
    if not location.name:
        raise HTTPException(400, "Location name cannot be empty")
    db.add(location)
    db.commit()
    db.refresh(location)
    return {"id": location.id, "name": location.name}


@router.patch("/locations/{location_id}")
def update_location(
    location_id: int,
    data: LocationUpdate,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles("maintenance_secretary")),
):
    location = db.query(CampusLocation).filter_by(id=location_id).first()
    if not location:
        raise HTTPException(404, "Location not found")
    values = data.dict(exclude_unset=True)
    if values.get("department_id") is not None:
        if not db.query(Department).filter_by(id=values["department_id"]).first():
            raise HTTPException(404, "Department not found")
    if "name" in values and not (values["name"] or "").strip():
        raise HTTPException(400, "Location name cannot be empty")
    for key, value in values.items():
        setattr(location, key, value.strip() if key == "name" and value else value)
    db.commit()
    return {"message": "Location updated"}


@router.post("/departments/me/academic")
def confirm_academic_department(
    data: DepartmentChoice,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("student")),
):
    profile = db.query(StudentProfile).filter_by(user_id=user.id).first()
    department = db.query(Department).filter_by(id=data.department_id, is_active=True).first()
    if not profile:
        raise HTTPException(404, "Student profile not found")
    if not department:
        raise HTTPException(404, "Active department not found")
    if profile.academic_department_id is not None:
        raise HTTPException(409, "Your academic department is already confirmed; contact an administrator for a correction")
    profile.academic_department_id = department.id
    profile.department_confirmed_at = datetime.now(timezone.utc)
    db.commit()
    return {"message": "Academic department confirmed", "department": department.name}


@router.patch("/students/{user_id}/academic-department")
def correct_student_department(
    user_id: int,
    data: DepartmentChoice,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles("maintenance_secretary")),
):
    profile = db.query(StudentProfile).filter_by(user_id=user_id).first()
    department = db.query(Department).filter_by(id=data.department_id, is_active=True).first()
    if not profile or not department:
        raise HTTPException(404, "Student profile or department not found")
    profile.academic_department_id = department.id
    profile.department_confirmed_at = datetime.now(timezone.utc)
    db.commit()
    return {"message": "Student academic department updated"}


@router.post("/department-secretaries/assignment")
def submit_secretary_assignment(
    data: DepartmentChoice,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("department_secretary")),
):
    profile = db.query(DepartmentSecretaryProfile).filter_by(user_id=user.id).first()
    department = db.query(Department).filter_by(id=data.department_id, is_active=True).first()
    if not profile:
        raise HTTPException(404, "Department Secretary profile not found")
    if not department:
        raise HTTPException(404, "Active department not found")
    if profile.assignment_status in ("pending", "approved"):
        raise HTTPException(409, "A department assignment has already been submitted or approved")
    profile.department_id = department.id
    profile.department_name = department.name
    profile.assignment_status = "pending"
    profile.assigned_at = None
    admins = db.query(User).filter_by(role="maintenance_secretary", is_active=True).all()
    for admin in admins:
        notify(
            db, admin.id, "Department assignment pending",
            f"{user.first_name} {user.last_name} requested assignment to {department.name}.",
            commit=False,
        )
    db.commit()
    return {"message": "Department assignment submitted for approval"}


@router.get("/department-secretaries")
def list_department_secretaries(
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles("maintenance_secretary")),
):
    profiles = (
        db.query(DepartmentSecretaryProfile)
        .join(User)
        .order_by(User.last_name, User.first_name)
        .all()
    )
    result = []
    for profile in profiles:
        pending_count = (
            db.query(MaintenanceRequest)
            .filter(
                MaintenanceRequest.assigned_department_secretary_id == profile.id,
                MaintenanceRequest.status.in_(("under_department_review", "submitted", "submitted_for_triage")),
            )
            .count()
        )
        result.append({
            "profile_id": profile.id,
            "user_id": profile.user_id,
            "name": f"{profile.user.first_name} {profile.user.last_name}",
            "email": profile.user.email,
            "contact": None,
            "department_id": profile.department_id,
            "department": profile.department.name if profile.department else profile.department_name,
            "assignment_status": profile.assignment_status,
            "assigned_at": profile.assigned_at.isoformat() if profile.assigned_at else None,
            "is_verified": profile.user.is_verified,
            "is_active": profile.user.is_active,
            "pending_requests": pending_count,
        })
    return result


@router.post("/department-secretaries/{profile_id}/decision")
def decide_secretary_assignment(
    profile_id: int,
    data: AssignmentDecision,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles("maintenance_secretary")),
):
    profile = db.query(DepartmentSecretaryProfile).filter_by(id=profile_id).first()
    if not profile:
        raise HTTPException(404, "Department Secretary not found")
    if profile.user_id == admin.id:
        raise HTTPException(403, "You cannot approve your own department assignment")
    if profile.assignment_status != "pending" or not profile.department_id:
        raise HTTPException(409, "This secretary has no pending department assignment")
    if not db.query(Department).filter_by(id=profile.department_id, is_active=True).first():
        raise HTTPException(409, "The selected department is no longer active")
    if not data.approved and not (data.reason or "").strip():
        raise HTTPException(400, "Provide a reason when rejecting a department assignment")
    profile.assignment_status = "approved" if data.approved else "rejected"
    profile.assigned_at = datetime.now(timezone.utc) if data.approved else None
    state = profile.assignment_status
    notify(
        db,
        profile.user_id,
        f"Department assignment {state}",
        data.reason or f"Your assignment to {profile.department.name} was {state}.",
        commit=False,
    )
    db.commit()
    return {"message": f"Department assignment {state}"}


@router.patch("/department-secretaries/{profile_id}/department")
def change_secretary_department(
    profile_id: int,
    data: SecretaryDepartmentChange,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles("maintenance_secretary")),
):
    profile = db.query(DepartmentSecretaryProfile).filter_by(id=profile_id).first()
    department = db.query(Department).filter_by(id=data.department_id, is_active=True).first()
    if not profile or not department:
        raise HTTPException(404, "Secretary or department not found")
    previous_department_id = profile.department_id
    profile.department_id = department.id
    profile.department_name = department.name
    profile.assignment_status = "approved"
    profile.assigned_at = datetime.now(timezone.utc)
    db.add(Notification(
        user_id=profile.user_id,
        title="Department assignment changed",
        message=f"Your approved department assignment is now {department.name}.",
    ))
    db.commit()
    return {"message": "Department assignment updated", "previous_department_id": previous_department_id}
