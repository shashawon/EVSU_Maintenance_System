from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.models import MaintenanceRequest, Notification, User
from app.security import get_current_user

router = APIRouter(prefix="/notifications", tags=["Notifications"])


def _archive_old_read_notifications(db: Session, user_id: int) -> bool:
    cutoff = datetime.now(timezone.utc) - timedelta(days=90)
    rows = (
        db.query(Notification)
        .filter(
            Notification.user_id == user_id,
            Notification.is_read.is_(True),
            Notification.deleted_at.is_(None),
            Notification.created_at < cutoff,
        )
        .all()
    )
    if not rows:
        return False
    archived_at = datetime.now(timezone.utc)
    for notification in rows:
        notification.deleted_at = archived_at
    return True


def _clearable_notifications(db: Session, user_id: int):
    closed_statuses = ("resolved", "rejected", "cancelled")
    return (
        db.query(Notification)
        .outerjoin(MaintenanceRequest, Notification.request_id == MaintenanceRequest.id)
        .filter(
            Notification.user_id == user_id,
            Notification.is_read.is_(True),
            Notification.deleted_at.is_(None),
            or_(
                Notification.request_id.is_(None),
                MaintenanceRequest.status.in_(closed_statuses),
            ),
        )
        .all()
    )


@router.get("")
def list_notifications(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    if _archive_old_read_notifications(db, user.id):
        db.commit()
    rows = (
        db.query(Notification)
        .filter(
            Notification.user_id == user.id,
            Notification.deleted_at.is_(None),
        )
        .order_by(Notification.created_at.desc(), Notification.id.desc())
        .all()
    )
    return [
        {
            "id": n.id,
            "title": n.title,
            "message": n.message,
            "request_id": n.request_id,
            "is_read": n.is_read,
            "created_at": n.created_at.isoformat() if n.created_at else None,
        }
        for n in rows
    ]


@router.get("/unread-count")
def unread_count(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    if _archive_old_read_notifications(db, user.id):
        db.commit()
    count = (
        db.query(Notification)
        .filter(
            Notification.user_id == user.id,
            Notification.deleted_at.is_(None),
            Notification.is_read.is_(False),
        )
        .count()
    )
    return {"unread_count": count}

@router.post("/{notification_id}/read")
def mark_read(notification_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    n = db.query(Notification).filter(
        Notification.id == notification_id,
        Notification.user_id == user.id,
        Notification.deleted_at.is_(None),
    ).first()
    if not n:
        raise HTTPException(404, "Notification not found")
    n.is_read = True
    db.commit()
    return {"message": "Marked as read"}

@router.post("/read-all")
def read_all(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    db.query(Notification).filter(
        Notification.user_id == user.id,
        Notification.deleted_at.is_(None),
    ).update({"is_read": True}, synchronize_session=False)
    db.commit()
    return {"message": "All notifications marked as read"}


@router.delete("/read")
def clear_read_notifications(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    if _archive_old_read_notifications(db, user.id):
        db.flush()
    notifications = _clearable_notifications(db, user.id)
    deleted_at = datetime.now(timezone.utc)
    for notification in notifications:
        notification.deleted_at = deleted_at
    db.commit()
    return {"cleared_count": len(notifications)}


@router.post("/restore")
def restore_recently_cleared(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(seconds=10)
    recent = (
        db.query(Notification)
        .filter(
            Notification.user_id == user.id,
            Notification.is_read.is_(True),
            Notification.deleted_at.isnot(None),
            Notification.deleted_at >= cutoff,
            Notification.created_at >= now - timedelta(days=90),
        )
        .all()
    )
    restored_count = 0
    for notification in recent:
        request = notification.request
        if request is not None and request.status not in ("resolved", "rejected", "cancelled"):
            continue
        notification.deleted_at = None
        restored_count += 1
    db.commit()
    return {"restored_count": restored_count}
