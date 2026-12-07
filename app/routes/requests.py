import os, uuid
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form
from pydantic import BaseModel
from sqlalchemy.orm import Session
from sqlalchemy import or_
from app.database import get_db
from app.models.models import User, MaintenanceRequest, RequestStatusHistory, RequestAttachment, MaintenanceAssignment, MaintenanceStaffProfile, DepartmentSecretaryProfile
from app.security import get_current_user, require_roles
from app.services.notifications import notify

router = APIRouter(prefix="/requests", tags=["Maintenance Requests"])
UPLOAD_DIR = "uploads"
os.makedirs(UPLOAD_DIR, exist_ok=True)

class DepartmentReview(BaseModel):
    budget_available: bool | None = None
    materials_available: bool | None = None
    department_remarks: str | None = None

class Decision(BaseModel):
    decision: str
    reason: str | None = None

class StatusUpdate(BaseModel):
    status: str
    remarks: str | None = None

class AssignmentInput(BaseModel):
    staff_profile_id: int

def record_status(db, req, actor, new_status, remarks=None):
    old = req.status
    req.status = new_status
    db.add(RequestStatusHistory(request_id=req.id, changed_by=actor.id,
                                old_status=old, new_status=new_status, remarks=remarks))

def visible_query(db, user):
    q = db.query(MaintenanceRequest)
    if user.role == "student":
        q = q.filter(MaintenanceRequest.submitted_by == user.id)
    elif user.role == "department_secretary":
        profile = db.query(DepartmentSecretaryProfile).filter_by(user_id=user.id).first()
        # Department secretary sees requests submitted by students and requests they submitted.
        q = q.filter(or_(MaintenanceRequest.submitted_by == user.id,
                         MaintenanceRequest.status.in_(["submitted", "under_department_review", "forwarded", "under_inspection", "approved", "assigned", "in_progress", "awaiting_verification", "resolved", "rejected", "cancelled"])))
    elif user.role == "maintenance_staff":
        profile = db.query(MaintenanceStaffProfile).filter_by(user_id=user.id).first()
        q = q.join(MaintenanceAssignment).filter(MaintenanceAssignment.staff_id == profile.id if profile else False).distinct()
    return q

@router.get("")
def list_requests(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    rows = visible_query(db, user).order_by(MaintenanceRequest.created_at.desc()).all()
    return [request_dict(r) for r in rows]

def request_dict(r):
    return {
        "id": r.id, "request_code": r.request_code, "submitted_by": r.submitted_by,
        "submitter": f"{r.submitter.first_name} {r.submitter.last_name}" if r.submitter else "",
        "request_type": r.request_type, "location": r.location, "description": r.description,
        "additional_details": r.additional_details, "status": r.status,
        "budget_available": r.budget_available, "materials_available": r.materials_available,
        "department_remarks": r.department_remarks, "rejection_reason": r.rejection_reason,
        "created_at": r.created_at.isoformat() if r.created_at else None,
        "attachments": [{"id": a.id, "url": f"/uploads/{a.filename}", "name": a.original_filename,
                         "type": a.attachment_type,
                         "uploaded_at": a.uploaded_at.isoformat() if a.uploaded_at else None} for a in r.attachments],
        "history": [{"old_status": h.old_status, "new_status": h.new_status,
                     "actor": f"{h.actor.first_name} {h.actor.last_name}" if h.actor else "",
                     "remarks": h.remarks, "changed_at": h.changed_at.isoformat() if h.changed_at else None} for h in r.histories],
        "assignments": [{"id": a.id, "staff_profile_id": a.staff_id,
                         "staff_name": f"{a.staff_profile.user.first_name} {a.staff_profile.user.last_name}" if a.staff_profile and a.staff_profile.user else "",
                         "acknowledged": a.acknowledged, "completion_remarks": a.completion_remarks,
                         "completed_at": a.completed_at.isoformat() if a.completed_at else None} for a in r.assignments]
    }

@router.post("")
def create_request(request_type: str = Form(...), location: str = Form(...),
                   description: str = Form(...), additional_details: str = Form(""),
                   photo: UploadFile | None = File(None),
                   db: Session = Depends(get_db), user: User = Depends(require_roles("student", "department_secretary"))):
    code = "WRF-" + uuid.uuid4().hex[:8].upper()
    req = MaintenanceRequest(request_code=code, submitted_by=user.id,
                             request_type=request_type, location=location,
                             description=description, additional_details=additional_details,
                             status="submitted")
    db.add(req)
    db.flush()
    db.add(RequestStatusHistory(request_id=req.id, changed_by=user.id,
                                old_status=None, new_status="submitted", remarks="Request submitted"))
    if photo and photo.filename:
        ext = os.path.splitext(photo.filename or "")[1].lower()
        if ext not in [".jpg", ".jpeg", ".png", ".webp"]:
            raise HTTPException(400, "Only JPG, PNG, and WEBP photos are allowed")
        filename = f"{uuid.uuid4().hex}{ext}"
        with open(os.path.join(UPLOAD_DIR, filename), "wb") as out:
            out.write(photo.file.read())
        db.add(RequestAttachment(request_id=req.id, uploaded_by=user.id,
                                 filename=filename, original_filename=photo.filename))
    db.commit()
    db.refresh(req)
    notify(db, user.id, "Request submitted", f"{req.request_code} was submitted successfully")
    return request_dict(req)

@router.get("/{request_id}")
def get_request(request_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    req = db.query(MaintenanceRequest).filter_by(id=request_id).first()
    if not req:
        raise HTTPException(404, "Request not found")
    if user.role == "student" and req.submitted_by != user.id:
        raise HTTPException(403, "Not your request")
    if user.role == "maintenance_staff":
        profile = db.query(MaintenanceStaffProfile).filter_by(user_id=user.id).first()
        if not profile or not any(a.staff_id == profile.id for a in req.assignments):
            raise HTTPException(403, "This request is not assigned to you")
    return request_dict(req)

@router.post("/{request_id}/department-review")
def department_review(request_id: int, data: DepartmentReview, db: Session = Depends(get_db),
                      user: User = Depends(require_roles("department_secretary"))):
    req = db.query(MaintenanceRequest).filter_by(id=request_id).first()
    if not req:
        raise HTTPException(404, "Request not found")
    if req.status not in ("submitted", "under_department_review"):
        raise HTTPException(400, "This request is not awaiting department review")
    if data.budget_available is None and data.materials_available is None and not data.department_remarks:
        raise HTTPException(400, "Provide a resource review or remarks before forwarding")
    if data.budget_available is not None:
        req.budget_available = data.budget_available
    if data.materials_available is not None:
        req.materials_available = data.materials_available
    if data.department_remarks:
        req.department_remarks = data.department_remarks
    record_status(db, req, user, "forwarded", data.department_remarks or "Reviewed by department")
    db.commit()
    notify(db, req.submitted_by, "Request forwarded", f"{req.request_code} was forwarded to maintenance")
    return {"message": "Request forwarded to maintenance secretary"}

@router.post("/{request_id}/decision")
def maintenance_decision(request_id: int, data: Decision, db: Session = Depends(get_db),
                         user: User = Depends(require_roles("maintenance_secretary"))):
    req = db.query(MaintenanceRequest).filter_by(id=request_id).first()
    if not req:
        raise HTTPException(404, "Request not found")
    decision = data.decision.lower()
    if decision not in ("approve", "reject"):
        raise HTTPException(400, "Decision must be approve or reject")
    if req.status != "forwarded":
        raise HTTPException(400, "Only forwarded requests can be approved or rejected")
    if decision == "reject" and not data.reason:
        raise HTTPException(400, "Please provide a rejection reason")
    req.rejection_reason = data.reason if decision == "reject" else None
    outcome = "approved" if decision == "approve" else "rejected"
    record_status(db, req, user, outcome, data.reason)
    db.commit()
    notify(db, req.submitted_by, "Request decision", f"{req.request_code} was {outcome}.")
    return {"message": f"Request {outcome}"}

@router.post("/{request_id}/assign")
def assign_staff(request_id: int, data: AssignmentInput, db: Session = Depends(get_db),
                 user: User = Depends(require_roles("maintenance_secretary"))):
    req = db.query(MaintenanceRequest).filter_by(id=request_id).first()
    staff = db.query(MaintenanceStaffProfile).filter_by(id=data.staff_profile_id).first()
    if not req or not staff:
        raise HTTPException(404, "Request or staff profile not found")
    if req.status != "approved":
        raise HTTPException(400, "Only approved requests can be assigned")
    if any(a.staff_id == staff.id for a in req.assignments):
        raise HTTPException(400, "This staff member is already assigned to the request")
    db.add(MaintenanceAssignment(request_id=req.id, staff_id=staff.id, assigned_by=user.id))
    record_status(db, req, user, "assigned", f"Assigned to {staff.user.first_name} {staff.user.last_name}")
    db.commit()
    notify(db, staff.user_id, "New maintenance assignment", f"You have been assigned {req.request_code}")
    return {"message": "Staff assigned successfully"}

@router.post("/{request_id}/staff-update")
def staff_update(request_id: int, data: StatusUpdate, db: Session = Depends(get_db),
                 user: User = Depends(require_roles("maintenance_staff"))):
    req = db.query(MaintenanceRequest).filter_by(id=request_id).first()
    profile = db.query(MaintenanceStaffProfile).filter_by(user_id=user.id).first()
    assignment = db.query(MaintenanceAssignment).filter_by(request_id=request_id, staff_id=profile.id if profile else -1).first()
    if not req or not assignment:
        raise HTTPException(404, "Assigned request not found")
    allowed = {"in_progress", "awaiting_verification"}
    if data.status not in allowed:
        raise HTTPException(400, "Staff can set status to in_progress or awaiting_verification")
    if req.status not in ("assigned", "in_progress"):
        raise HTTPException(400, "This request is not ready for a work update")
    if data.status == "in_progress" and req.status != "assigned":
        raise HTTPException(400, "Work has already been started")
    if data.status == "awaiting_verification" and req.status != "in_progress":
        raise HTTPException(400, "Start the work before submitting it for verification")
    if data.status == "in_progress":
        assignment.acknowledged = True
    if data.status == "awaiting_verification":
        assignment.completion_remarks = data.remarks
    record_status(db, req, user, data.status, data.remarks)
    db.commit()
    if data.status == "awaiting_verification":
        secretaries = db.query(User).filter(User.role == "maintenance_secretary", User.is_active == True).all()
        for secretary in secretaries:
            notify(db, secretary.id, "Completion awaiting verification", f"{req.request_code} is ready for verification")
    return {"message": "Work status updated"}

@router.post("/{request_id}/verify-completion")
def verify_completion(request_id: int, approved: bool, remarks: str = "",
                      db: Session = Depends(get_db), user: User = Depends(require_roles("maintenance_secretary"))):
    req = db.query(MaintenanceRequest).filter_by(id=request_id).first()
    if not req:
        raise HTTPException(404, "Request not found")
    if req.status != "awaiting_verification":
        raise HTTPException(400, "No completion is awaiting verification")
    if approved:
        record_status(db, req, user, "resolved", remarks or "Completion verified")
        for a in req.assignments:
            a.completed_at = datetime.now(timezone.utc)
    else:
        record_status(db, req, user, "in_progress", remarks or "Completion requires more work")
        for a in req.assignments:
            a.completed_at = None
    db.commit()
    notify(db, req.submitted_by, "Maintenance update", f"{req.request_code}: {req.status}")
    for a in req.assignments:
        notify(db, a.staff_profile.user_id, "Completion review", f"{req.request_code}: {req.status}")
    return {"message": "Completion review saved", "status": req.status}

@router.post("/{request_id}/cancel")
def cancel_request(request_id: int, db: Session = Depends(get_db),
                   user: User = Depends(require_roles("student", "department_secretary"))):
    req = db.query(MaintenanceRequest).filter_by(id=request_id).first()
    if not req:
        raise HTTPException(404, "Request not found")
    if req.submitted_by != user.id:
        raise HTTPException(403, "You can only cancel your own request")
    if req.status in ("resolved", "rejected", "cancelled"):
        raise HTTPException(400, "This request can no longer be cancelled")
    record_status(db, req, user, "cancelled", "Cancelled by submitter")
    db.commit()
    notify(db, req.submitted_by, "Request cancelled", f"{req.request_code} was cancelled")
    for a in req.assignments:
        notify(db, a.staff_profile.user_id, "Request cancelled", f"{req.request_code} was cancelled")
    return {"message": "Request cancelled", "status": req.status}

@router.post("/{request_id}/upload")
def upload_progress_photo(request_id: int, photo: UploadFile = File(...),
                          db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    req = db.query(MaintenanceRequest).filter_by(id=request_id).first()
    if not req:
        raise HTTPException(404, "Request not found")
    if user.role == "student" and req.submitted_by != user.id:
        raise HTTPException(403, "Not your request")
    if user.role == "maintenance_staff":
        profile = db.query(MaintenanceStaffProfile).filter_by(user_id=user.id).first()
        if not profile or not any(a.staff_id == profile.id for a in req.assignments):
            raise HTTPException(403, "Not assigned to this request")
    if req.status in ("cancelled", "rejected", "resolved"):
        raise HTTPException(400, "Photos cannot be added to a closed request")
    ext = os.path.splitext(photo.filename or "")[1].lower()
    if ext not in [".jpg", ".jpeg", ".png", ".webp"]:
        raise HTTPException(400, "Only JPG, PNG, and WEBP photos are allowed")
    filename = f"{uuid.uuid4().hex}{ext}"
    with open(os.path.join(UPLOAD_DIR, filename), "wb") as out:
        out.write(photo.file.read())
    db.add(RequestAttachment(request_id=req.id, uploaded_by=user.id, filename=filename,
                             original_filename=photo.filename, attachment_type="progress"))
    db.commit()
    return {"message": "Photo uploaded", "url": f"/uploads/{filename}"}
