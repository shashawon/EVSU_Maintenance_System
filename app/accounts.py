from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, StrictBool
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import AuditLog, Department, User
from app.security import ADMIN, get_current_user, require_roles

router = APIRouter(prefix="/accounts", tags=["Accounts"])
admin_only = require_roles(ADMIN)


class Activation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    is_active: StrictBool


def account(user, department):
    return dict(id=user.id, email=user.email, full_name=user.full_name, role=user.role,
                department_id=user.department_id, department=department,
                is_verified=user.is_verified, is_active=user.is_active)


@router.get("/me")
def me(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    name = db.scalar(select(Department.name).where(Department.id == user.department_id))
    return account(user, name)


@router.get("")
def accounts(admin: User = Depends(admin_only), db: Session = Depends(get_db)):
    rows = db.execute(select(User, Department.name).outerjoin(Department).order_by(User.id))
    return [account(user, name) for user, name in rows]


@router.patch("/{user_id}/activation")
def activate(user_id: int, data: Activation, admin: User = Depends(admin_only),
             db: Session = Depends(get_db)):
    # Serialize changes in a consistent order and refresh the caller after locking.
    admins = db.scalars(select(User).filter_by(role=ADMIN).order_by(User.id)
                        .with_for_update().execution_options(populate_existing=True)).all()
    if admin not in admins or not admin.is_active or not admin.is_verified:
        raise HTTPException(403, "Active administrator required")
    target = db.get(User, user_id, with_for_update=True)
    if not target:
        raise HTTPException(404, "Account not found")
    if data.is_active and not target.is_verified:
        raise HTTPException(409, "Verify the email before approval")
    if target.is_active != data.is_active:
        if target.role == ADMIN and not data.is_active and sum(a.is_active for a in admins) == 1:
            raise HTTPException(409, "At least one active administrator is required")
        target.is_active = data.is_active
        db.add(AuditLog(user_id=admin.id, details=f"account_id={target.id}",
                        action="account_activated" if data.is_active else "account_deactivated"))
        db.commit()
    return {"id": user_id, "is_active": data.is_active}
