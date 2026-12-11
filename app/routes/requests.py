import os, uuid
from datetime import datetime, timezone
from fastapi import (
    APIRouter,
    Body,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    UploadFile,
)
from pydantic import BaseModel
from sqlalchemy.orm import Session
from app.database import get_db
from app.models.models import (
    CampusLocation, Department, User, MaintenanceRequest, RequestStatusHistory,
    RequestAttachment, MaintenanceAssignment, MaintenanceStaffProfile,
    DepartmentSecretaryProfile,
)
from app.security import get_current_user, require_roles
from app.services.notifications import notify

router = APIRouter(prefix="/requests", tags=["Maintenance Requests"])
UPLOAD_DIR = "uploads"
MAX_PHOTO_SIZE = 5 * 1024 * 1024
PHOTO_CONTENT_TYPES = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
}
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

class VerificationReview(BaseModel):
    approved: bool
    remarks: str | None = None

class AssignmentInput(BaseModel):
    staff_profile_id: int

class TriageForward(BaseModel):
    department_id: int
    remarks: str | None = None

def record_status(
    db, req, actor, new_status, remarks=None, *, action=None,
    previous_department_id=None, new_department_id=None,
    previous_secretary_id=None, new_secretary_id=None, initial: bool = False,
):
    old = None if initial else req.status
    req.status = new_status
    db.add(RequestStatusHistory(request_id=req.id, changed_by=actor.id,
                                old_status=old, new_status=new_status, remarks=remarks,
                                action=action, previous_department_id=previous_department_id,
                                new_department_id=new_department_id,
                                previous_secretary_id=previous_secretary_id,
                                new_secretary_id=new_secretary_id))

def _has_valid_photo_signature(header, content_type):
    if content_type == "image/jpeg":
        return header.startswith(b"\xff\xd8\xff")
    if content_type == "image/png":
        return header.startswith(b"\x89PNG\r\n\x1a\n")
    if content_type == "image/webp":
        return header[:4] == b"RIFF" and header[8:12] == b"WEBP"
    return False

def save_uploaded_photo(photo: UploadFile) -> str:
    extension = os.path.splitext(photo.filename or "")[1].lower()
    content_type = (photo.content_type or "").lower().strip()
    if extension not in PHOTO_CONTENT_TYPES:
        raise HTTPException(400, "Only JPG, PNG, and WEBP photos are allowed")
    if content_type != PHOTO_CONTENT_TYPES[extension]:
        raise HTTPException(400, "Photo extension and MIME type do not match")

    filename = f"{uuid.uuid4().hex}{extension}"
    path = os.path.join(UPLOAD_DIR, filename)
    size = 0
    header = bytearray()
    saved = False
    try:
        with open(path, "wb") as out:
            while True:
                chunk = photo.file.read(64 * 1024)
                if not chunk:
                    break
                size += len(chunk)
                if size > MAX_PHOTO_SIZE:
                    raise HTTPException(413, "Photo must be 5 MB or smaller")
                if len(header) < 12:
                    header.extend(chunk[:12 - len(header)])
                out.write(chunk)
        if not _has_valid_photo_signature(bytes(header), content_type):
            raise HTTPException(400, "Photo contents do not match the declared image type")
        saved = True
        return filename
    finally:
        if not saved and os.path.exists(path):
            os.remove(path)

def visible_query(db, user):
    q = db.query(MaintenanceRequest)
    if user.role == "student":
        q = q.filter(MaintenanceRequest.submitted_by == user.id)
    elif user.role == "department_secretary":
        profile = db.query(DepartmentSecretaryProfile).filter_by(user_id=user.id).first()
        if not profile or profile.assignment_status != "approved" or not profile.department_id:
            return q.filter(False)
        q = q.filter(
            MaintenanceRequest.responsible_department_id == profile.department_id
        )
    elif user.role == "maintenance_staff":
        profile = db.query(MaintenanceStaffProfile).filter_by(user_id=user.id).first()
        if not profile:
            return q.filter(False)
        q = q.join(MaintenanceAssignment).filter(MaintenanceAssignment.staff_id == profile.id).distinct()
    elif user.role != "maintenance_secretary":
        return q.filter(False)
    return q

@router.get("")
def list_requests(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    rows = visible_query(db, user).order_by(MaintenanceRequest.created_at.desc()).all()
    return [request_dict(r, user) for r in rows]

def request_dict(r, viewer: User | None = None):
    submitter = r.submitter
    viewer = viewer or submitter
    viewer_id = viewer.id if viewer else None
    owns_request = viewer_id == r.submitted_by
    is_student_submitter = bool(submitter and submitter.role == "student")
    mask_student = is_student_submitter and not owns_request
    student_profile = (
        submitter.student_profile
        if is_student_submitter and submitter.student_profile
        else None
    )
    submitter_name = (
        "Anonymous Student"
        if mask_student
        else f"{submitter.first_name} {submitter.last_name}" if submitter else ""
    )
    history = sorted(
        r.histories,
        key=lambda h: (
            h.changed_at.timestamp() if h.changed_at else float("-inf"),
            h.id or 0,
        ),
        reverse=True,
    )
    return {
        "id": r.id, "request_code": r.request_code,
        "submitted_by": None if mask_student else r.submitted_by,
        "is_own_request": owns_request,
        "submitter": submitter_name,
        "submitter_email": (
            submitter.email
            if is_student_submitter and owns_request and submitter
            else None
        ),
        "student_number": (
            student_profile.student_number
            if student_profile and owns_request
            else None
        ),
        "academic_department": (
            student_profile.academic_department.name
            if student_profile and student_profile.academic_department
            else None
        ),
        "request_type": r.request_type, "location": r.location, "description": r.description,
        "location_id": r.location_id,
        "custom_location_description": r.custom_location_description,
        "responsible_department_id": r.responsible_department_id,
        "responsible_department": r.responsible_department.name if r.responsible_department else None,
        "assigned_department_secretary_id": r.assigned_department_secretary_id,
        "assigned_department_secretary": (
            f"{r.assigned_department_secretary.user.first_name} "
            f"{r.assigned_department_secretary.user.last_name}"
            if r.assigned_department_secretary and r.assigned_department_secretary.user else None
        ),
        "additional_details": r.additional_details, "status": r.status,
        "budget_available": r.budget_available, "materials_available": r.materials_available,
        "department_remarks": r.department_remarks, "rejection_reason": r.rejection_reason,
        "created_at": r.created_at.isoformat() if r.created_at else None,
        "attachments": [{"id": a.id, "url": f"/uploads/{a.filename}",
                         "name": (
                             f"{'Progress' if a.attachment_type == 'progress' else 'Request'} photo"
                             if mask_student else a.original_filename
                         ),
                         "type": a.attachment_type,
                         "uploaded_at": a.uploaded_at.isoformat() if a.uploaded_at else None} for a in r.attachments],
        "history": [{"old_status": h.old_status, "new_status": h.new_status,
                     "actor": (
                         "Anonymous Student"
                         if h.actor and h.actor.role == "student" and h.actor.id != viewer_id
                         else f"{h.actor.first_name} {h.actor.last_name}" if h.actor else ""
                     ),
                     "remarks": h.remarks, "action": h.action,
                     "previous_department_id": h.previous_department_id,
                     "new_department_id": h.new_department_id,
                     "previous_department": h.previous_department.name if h.previous_department else None,
                     "new_department": h.new_department.name if h.new_department else None,
                     "previous_secretary_id": h.previous_secretary_id,
                     "new_secretary_id": h.new_secretary_id,
                     "previous_secretary": (
                         f"{h.previous_secretary.user.first_name} {h.previous_secretary.user.last_name}"
                         if h.previous_secretary and h.previous_secretary.user else None
                     ),
                     "new_secretary": (
                         f"{h.new_secretary.user.first_name} {h.new_secretary.user.last_name}"
                         if h.new_secretary and h.new_secretary.user else None
                     ),
                     "changed_at": h.changed_at.isoformat() if h.changed_at else None} for h in history],
        "assignments": [{"id": a.id, "staff_profile_id": a.staff_id,
                         "staff_name": f"{a.staff_profile.user.first_name} {a.staff_profile.user.last_name}" if a.staff_profile and a.staff_profile.user else "",
                         "acknowledged": a.acknowledged, "completion_remarks": a.completion_remarks,
                         "completed_at": a.completed_at.isoformat() if a.completed_at else None} for a in r.assignments]
    }

@router.post("")
def create_request(request_type: str = Form(...), location: str | None = Form(None),
                   location_id: int | None = Form(None),
                   custom_location_description: str | None = Form(None),
                   description: str = Form(...), additional_details: str = Form(""),
                   photo: UploadFile | None = File(None),
                   db: Session = Depends(get_db), user: User = Depends(require_roles("student", "department_secretary"))):
    if user.role == "student":
        from app.models.models import StudentProfile
        student_profile = db.query(StudentProfile).filter_by(user_id=user.id).first()
        if not student_profile or not student_profile.academic_department_id:
            raise HTTPException(409, "Confirm your academic department before submitting a request")

    campus_location = None
    responsible_department = None
    secretary_profile = None
    custom_location_description = (custom_location_description or "").strip() or None
    if location_id is not None:
        campus_location = db.query(CampusLocation).filter_by(id=location_id, is_active=True).first()
        if not campus_location:
            raise HTTPException(404, "Active campus location not found")
        location_label = campus_location.name
        if campus_location.building_name:
            location_label = f"{campus_location.building_name} - {campus_location.name}"
        if campus_location.department_id:
            responsible_department = db.query(Department).filter_by(
                id=campus_location.department_id, is_active=True
            ).first()
    else:
        location_label = "Other"
        custom_location_description = custom_location_description or (location or "").strip() or None
        if not custom_location_description:
            raise HTTPException(400, "Provide a description for the unlisted location")

    initial_status = "submitted_for_triage"
    if responsible_department:
        secretary_profile = (
            db.query(DepartmentSecretaryProfile)
            .join(User)
            .filter(
                DepartmentSecretaryProfile.department_id == responsible_department.id,
                DepartmentSecretaryProfile.assignment_status == "approved",
                User.is_active.is_(True),
                User.is_verified.is_(True),
            )
            .order_by(DepartmentSecretaryProfile.id)
            .first()
        )
        if secretary_profile:
            initial_status = "under_department_review"

    code = "WRF-" + uuid.uuid4().hex[:8].upper()
    req = MaintenanceRequest(request_code=code, submitted_by=user.id,
                             request_type=request_type, location=location_label,
                             location_id=campus_location.id if campus_location else None,
                             custom_location_description=custom_location_description,
                             responsible_department_id=responsible_department.id if responsible_department else None,
                             assigned_department_secretary_id=secretary_profile.id if secretary_profile else None,
                             description=description, additional_details=additional_details,
                             status=initial_status)
    db.add(req)
    db.flush()
    record_status(
        db, req, user, initial_status,
        "Request submitted and routed" if secretary_profile else
        "Request submitted for maintenance triage",
        action="request_submitted",
        new_department_id=responsible_department.id if responsible_department else None,
        new_secretary_id=secretary_profile.id if secretary_profile else None,
        initial=True,
    )
    if photo and photo.filename:
        filename = save_uploaded_photo(photo)
        db.add(RequestAttachment(request_id=req.id, uploaded_by=user.id,
                                 filename=filename, original_filename=photo.filename))
    notify(
        db, user.id, "Request submitted",
        f"{req.request_code} was submitted successfully",
        request_id=req.id, commit=False,
    )
    if secretary_profile:
        notify(
            db, secretary_profile.user_id, "New department maintenance request",
            f"{req.request_code} was routed to {responsible_department.name} for review.",
            request_id=req.id, commit=False,
        )
    else:
        admins = db.query(User).filter_by(role="maintenance_secretary", is_active=True).all()
        triage_reason = (
            f"Location: {custom_location_description}"
            if not campus_location else
            f"Location: {location_label}; no active approved department secretary is available."
        )
        for admin in admins:
            notify(db, admin.id, "Request requires maintenance triage",
                   f"{req.request_code} requires manual routing. {triage_reason}",
                   request_id=req.id, commit=False)
    db.commit()
    db.refresh(req)
    return request_dict(req, user)

@router.get("/{request_id}")
def get_request(request_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    req = db.query(MaintenanceRequest).filter_by(id=request_id).first()
    if not req:
        raise HTTPException(404, "Request not found")
    if not visible_query(db, user).filter(MaintenanceRequest.id == request_id).first():
        raise HTTPException(403, "You are not authorized to view this request")
    return request_dict(req, user)

@router.post("/{request_id}/department-review")
def department_review(request_id: int, data: DepartmentReview, db: Session = Depends(get_db),
                      user: User = Depends(require_roles("department_secretary"))):
    req = db.query(MaintenanceRequest).filter_by(id=request_id).first()
    if not req:
        raise HTTPException(404, "Request not found")
    profile = db.query(DepartmentSecretaryProfile).filter_by(user_id=user.id).first()
    if (
        not profile
        or profile.assignment_status != "approved"
        or not profile.department_id
        or req.responsible_department_id != profile.department_id
        or req.assigned_department_secretary_id != profile.id
    ):
        raise HTTPException(403, "This request is not assigned to your approved department account")
    if req.status != "under_department_review":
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
    notify(
        db, req.submitted_by, "Request forwarded",
        f"{req.request_code} was forwarded to maintenance",
        request_id=req.id, commit=False,
    )
    admins = db.query(User).filter_by(role="maintenance_secretary", is_active=True).all()
    for admin in admins:
        notify(
            db, admin.id, "Department review completed",
            f"{req.request_code} was forwarded for a maintenance decision.",
            request_id=req.id, commit=False,
        )
    db.commit()
    return {"message": "Request forwarded to maintenance secretary"}

@router.post("/{request_id}/triage")
def forward_triage_request(
    request_id: int,
    data: TriageForward,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("maintenance_secretary")),
):
    req = db.query(MaintenanceRequest).filter_by(id=request_id).first()
    if not req:
        raise HTTPException(404, "Request not found")
    if req.status not in ("submitted_for_triage", "submitted") or req.assigned_department_secretary_id:
        raise HTTPException(409, "This request is not awaiting manual routing")
    department = db.query(Department).filter_by(id=data.department_id, is_active=True).first()
    if not department:
        raise HTTPException(404, "Active department not found")
    secretary_profile = (
        db.query(DepartmentSecretaryProfile)
        .join(User)
        .filter(
            DepartmentSecretaryProfile.department_id == department.id,
            DepartmentSecretaryProfile.assignment_status == "approved",
            User.is_active.is_(True),
            User.is_verified.is_(True),
        )
        .order_by(DepartmentSecretaryProfile.id)
        .first()
    )
    if not secretary_profile:
        raise HTTPException(409, "No active approved Department Secretary is assigned to this department")

    previous_department_id = req.responsible_department_id
    previous_secretary_id = req.assigned_department_secretary_id
    req.responsible_department_id = department.id
    req.assigned_department_secretary_id = secretary_profile.id
    record_status(
        db, req, user, "under_department_review",
        data.remarks or f"Manually routed to {department.name}",
        action="triage_forwarded",
        previous_department_id=previous_department_id,
        new_department_id=department.id,
        previous_secretary_id=previous_secretary_id,
        new_secretary_id=secretary_profile.id,
    )
    notify(
        db, secretary_profile.user_id, "New department maintenance request",
        f"{req.request_code} was routed to {department.name} for review.",
        request_id=req.id, commit=False,
    )
    notify(
        db, req.submitted_by, "Request routed",
        f"{req.request_code} was forwarded to {department.name} for review.",
        request_id=req.id, commit=False,
    )
    db.commit()
    return {"message": "Request forwarded to the Department Secretary"}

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
    notify(
        db, req.submitted_by, "Request decision",
        f"{req.request_code} was {outcome}.", request_id=req.id,
    )
    return {"message": f"Request {outcome}"}

@router.post("/{request_id}/assign")
def assign_staff(request_id: int, data: AssignmentInput, db: Session = Depends(get_db),
                 user: User = Depends(require_roles("maintenance_secretary"))):
    req = db.query(MaintenanceRequest).filter_by(id=request_id).first()
    if not req:
        raise HTTPException(404, "Request not found")
    staff = db.query(MaintenanceStaffProfile).filter_by(id=data.staff_profile_id).first()
    if not staff:
        staff = db.query(MaintenanceStaffProfile).filter_by(
            user_id=data.staff_profile_id
        ).first()
    if not staff:
        raise HTTPException(404, "Maintenance staff profile not found")
    if not staff.user or not staff.user.is_active or not staff.user.is_verified:
        raise HTTPException(400, "Staff account is inactive or unverified")
    if req.status not in ("approved", "assigned", "in_progress"):
        raise HTTPException(400, "Only approved, assigned, or in-progress requests can be assigned")
    if any(a.staff_id == staff.id for a in req.assignments):
        raise HTTPException(400, "This staff member is already assigned to the request")
    db.add(MaintenanceAssignment(request_id=req.id, staff_id=staff.id, assigned_by=user.id))
    new_status = "assigned" if req.status == "approved" else req.status
    record_status(
        db, req, user, new_status,
        f"Assigned to {staff.user.first_name} {staff.user.last_name}",
    )
    db.commit()
    notify(
        db, staff.user_id, "New maintenance assignment",
        f"You have been assigned {req.request_code}", request_id=req.id,
    )
    return {"message": "Staff assigned successfully"}

@router.delete("/{request_id}/assign/{staff_profile_id}")
def unassign_staff(
    request_id: int,
    staff_profile_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("maintenance_secretary")),
):
    req = db.query(MaintenanceRequest).filter_by(id=request_id).first()
    if not req:
        raise HTTPException(404, "Request not found")
    if req.status not in ("assigned", "in_progress"):
        raise HTTPException(400, "Cannot unassign staff from a request in its current status")

    assignment = (
        db.query(MaintenanceAssignment)
        .filter_by(request_id=request_id, staff_id=staff_profile_id)
        .first()
    )
    if not assignment:
        raise HTTPException(404, "Staff assignment not found")
    if assignment.acknowledged is not False or assignment.completed_at is not None:
        raise HTTPException(400, "Cannot remove a staff member who has already started or completed work")

    staff_name = (
        f"{assignment.staff_profile.user.first_name} "
        f"{assignment.staff_profile.user.last_name}"
    )
    staff_user_id = assignment.staff_profile.user_id
    db.delete(assignment)
    db.flush()

    remaining_assignments = (
        db.query(MaintenanceAssignment)
        .filter_by(request_id=request_id)
        .count()
    )
    new_status = req.status if remaining_assignments else "approved"
    record_status(
        db, req, user, new_status,
        remarks=f"Unassigned {staff_name}",
    )
    notify(
        db, staff_user_id, "Assignment removed",
        f"Your assignment for {req.request_code} was removed.",
        request_id=req.id, commit=False,
    )
    db.commit()
    return {"message": "Staff member unassigned", "status": req.status}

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
    if data.status == "in_progress":
        if assignment.acknowledged:
            raise HTTPException(400, "You have already acknowledged this assignment")
        assignment.acknowledged = True
        new_status = "in_progress" if req.status == "assigned" else req.status
    else:
        if req.status != "in_progress":
            raise HTTPException(400, "Start the work before submitting it for verification")
        assignment.completion_remarks = data.remarks
        new_status = "awaiting_verification"
    record_status(db, req, user, new_status, data.remarks)
    db.commit()
    if new_status == "awaiting_verification":
        secretaries = db.query(User).filter(User.role == "maintenance_secretary", User.is_active == True).all()
        for secretary in secretaries:
            notify(
                db, secretary.id, "Completion awaiting verification",
                f"{req.request_code} is ready for verification",
                request_id=req.id,
            )
    return {"message": "Work status updated"}

@router.post("/{request_id}/verify-completion")
def verify_completion(
    request_id: int,
    data: VerificationReview | None = Body(None),
    approved: bool | None = Query(None),
    remarks: str | None = Query(None),
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("maintenance_secretary")),
):
    is_approved = data.approved if data is not None else approved
    final_remarks = (data.remarks if data is not None else remarks) or ""
    if is_approved is None:
        raise HTTPException(422, "approved is required")

    req = db.query(MaintenanceRequest).filter_by(id=request_id).first()
    if not req:
        raise HTTPException(404, "Request not found")
    if req.status != "awaiting_verification":
        raise HTTPException(400, "No completion is awaiting verification")
    if is_approved:
        record_status(db, req, user, "resolved", final_remarks or "Completion verified")
        for a in req.assignments:
            a.completed_at = datetime.now(timezone.utc)
    else:
        record_status(
            db, req, user, "in_progress",
            final_remarks or "Completion requires more work",
        )
        for a in req.assignments:
            a.completed_at = None
    db.commit()
    notify(
        db, req.submitted_by, "Maintenance update",
        f"{req.request_code}: {req.status}", request_id=req.id,
    )
    for a in req.assignments:
        notify(
            db, a.staff_profile.user_id, "Completion review",
            f"{req.request_code}: {req.status}", request_id=req.id,
        )
    return {"message": "Completion review saved", "status": req.status}

@router.post("/{request_id}/cancel")
def cancel_request(request_id: int, db: Session = Depends(get_db),
                   user: User = Depends(require_roles("student", "department_secretary"))):
    req = db.query(MaintenanceRequest).filter_by(id=request_id).first()
    if not req:
        raise HTTPException(404, "Request not found")
    if user.role == "student":
        if req.submitted_by != user.id:
            raise HTTPException(403, "You can only cancel your own request")
        cancellation_remarks = "Cancelled by submitter"
    else:
        if req.submitted_by == user.id:
            cancellation_remarks = "Cancelled by submitter"
        else:
            profile = db.query(DepartmentSecretaryProfile).filter_by(user_id=user.id).first()
            if (
                not profile
                or profile.assignment_status != "approved"
                or not profile.department_id
                or req.responsible_department_id != profile.department_id
                or req.assigned_department_secretary_id != profile.id
            ):
                raise HTTPException(
                    403,
                    "You can only cancel your own request or a request assigned to your department",
                )
            cancellation_remarks = "Cancelled by department secretary"
    if req.status in ("resolved", "rejected", "cancelled"):
        raise HTTPException(400, "This request can no longer be cancelled")
    record_status(db, req, user, "cancelled", cancellation_remarks)
    db.commit()
    notify(
        db, req.submitted_by, "Request cancelled",
        f"{req.request_code} was cancelled", request_id=req.id,
    )
    for a in req.assignments:
        notify(
            db, a.staff_profile.user_id, "Request cancelled",
            f"{req.request_code} was cancelled", request_id=req.id,
        )
    return {"message": "Request cancelled", "status": req.status}

@router.post("/{request_id}/upload")
def upload_progress_photo(request_id: int, photo: UploadFile = File(...),
                          db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    req = db.query(MaintenanceRequest).filter_by(id=request_id).first()
    if not req:
        raise HTTPException(404, "Request not found")
    if not visible_query(db, user).filter(MaintenanceRequest.id == request_id).first():
        raise HTTPException(403, "You are not authorized to access this request")
    if req.status in ("cancelled", "rejected", "resolved"):
        raise HTTPException(400, "Photos cannot be added to a closed request")
    filename = save_uploaded_photo(photo)
    db.add(RequestAttachment(request_id=req.id, uploaded_by=user.id, filename=filename,
                             original_filename=photo.filename, attachment_type="progress"))
    db.commit()
    return {"message": "Photo uploaded", "url": f"/uploads/{filename}"}
