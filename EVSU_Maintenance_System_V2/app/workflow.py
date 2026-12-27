from datetime import date, datetime, timezone
from typing import Literal

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field

from app.models import RequestUpdate

NEXT = {
    "pending": {"approved", "rejected"},
    "approved": {"in_progress", "on_hold"},
    "in_progress": {"on_hold", "completed"},
    "on_hold": {"approved", "in_progress"},
    "completed": set(),
    "rejected": set(),
}


class Review(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    status: Literal["approved", "rejected", "in_progress", "on_hold", "completed"] | None = None
    rejection_reason: str | None = Field(None, min_length=1)
    budget_status: Literal["not_assessed", "available", "unavailable"] | None = None
    materials_status: Literal["not_assessed", "available", "partially_available", "unavailable"] | None = None
    estimated_completion_date: date | None = None
    remarks: str | None = Field(None, min_length=1)


def record_update(db, item, actor_id, remarks):
    item.updated_at = datetime.now(timezone.utc)
    db.add(RequestUpdate(request_id=item.id, updated_by=actor_id, status=item.status,
                         remarks=remarks, created_at=item.updated_at))


def review(db, item, actor_id, change):
    allowed = NEXT[item.status]
    if not allowed or (change.status and change.status not in allowed):
        raise HTTPException(409, "Invalid request transition")
    if (change.status == "rejected") != bool(change.rejection_reason):
        raise HTTPException(422, "Provide a rejection reason only when rejecting a request")
    notes = []
    if change.status:
        notes.append(f"Status: {item.status} -> {change.status}")
        item.status = change.status
    if change.rejection_reason:
        notes.append("Reason: " + change.rejection_reason)
    for field in ("budget_status", "materials_status", "estimated_completion_date"):
        if field not in change.model_fields_set:
            continue
        value = getattr(change, field)
        if value is None and field != "estimated_completion_date":
            raise HTTPException(422, "Use not_assessed for unknown availability")
        old = getattr(item, field)
        if old != value:
            notes.append(f"{field}: {old or 'unset'} -> {value or 'unset'}")
            setattr(item, field, value)
    if change.remarks:
        notes.append(change.remarks)
    if not notes:
        raise HTTPException(422, "Provide a change or progress remarks")
    record_update(db, item, actor_id, "\n".join(notes))
    if item.status == "completed":
        item.completed_at = item.updated_at
