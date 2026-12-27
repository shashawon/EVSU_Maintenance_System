"""SQLAlchemy mapping for the approved ten-table V2 schema."""

from datetime import date, datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class Department(Base):
    __tablename__ = "departments"
    __table_args__ = (
        CheckConstraint("length(btrim(name)) > 0", name="ck_departments_name_nonblank"),
    )

    id: Mapped[int] = mapped_column(Integer, Identity(always=False), primary_key=True)
    name: Mapped[str] = mapped_column(String(150), nullable=False, unique=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("TRUE"))


class Location(Base):
    __tablename__ = "locations"
    __table_args__ = (
        CheckConstraint("length(btrim(name)) > 0", name="ck_locations_name_nonblank"),
    )

    id: Mapped[int] = mapped_column(Integer, Identity(always=False), primary_key=True)
    name: Mapped[str] = mapped_column(String(180), nullable=False, unique=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("TRUE"))


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("length(btrim(full_name)) > 0", name="ck_users_full_name_nonblank"),
        CheckConstraint("email = lower(email)", name="ck_users_email_lowercase"),
        CheckConstraint(
            "role IN ('maintenance_secretary', 'department_secretary')",
            name="ck_users_role",
        ),
        CheckConstraint(
            "(role = 'department_secretary' AND department_id IS NOT NULL) "
            "OR (role = 'maintenance_secretary' AND department_id IS NULL)",
            name="ck_users_role_department",
        ),
        CheckConstraint("NOT is_active OR is_verified", name="ck_users_active_verified"),
        Index("ix_users_department_id", "department_id"),
    )

    id: Mapped[int] = mapped_column(Integer, Identity(always=False), primary_key=True)
    full_name: Mapped[str] = mapped_column(String(200), nullable=False)
    email: Mapped[str] = mapped_column(String(180), nullable=False, unique=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(30), nullable=False)
    department_id: Mapped[int | None] = mapped_column(
        ForeignKey("departments.id", ondelete="RESTRICT"), nullable=True
    )
    is_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("FALSE"))
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("FALSE"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )


class Personnel(Base):
    __tablename__ = "personnel"
    __table_args__ = (
        CheckConstraint("length(btrim(full_name)) > 0", name="ck_personnel_full_name_nonblank"),
    )

    id: Mapped[int] = mapped_column(Integer, Identity(always=False), primary_key=True)
    full_name: Mapped[str] = mapped_column(String(200), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("TRUE"))


class Request(Base):
    __tablename__ = "requests"
    __table_args__ = (
        CheckConstraint("request_code ~ '^WRF-[0-9A-F]{32}$'", name="ck_requests_request_code"),
        CheckConstraint("length(btrim(request_type)) > 0", name="ck_requests_type_nonblank"),
        CheckConstraint("length(btrim(description)) > 0", name="ck_requests_description_nonblank"),
        CheckConstraint(
            "status IN ('pending', 'approved', 'on_hold', 'in_progress', 'completed', 'rejected')",
            name="ck_requests_status",
        ),
        CheckConstraint(
            "budget_status IN ('not_assessed', 'available', 'unavailable')",
            name="ck_requests_budget_status",
        ),
        CheckConstraint(
            "materials_status IN ('not_assessed', 'available', 'partially_available', 'unavailable')",
            name="ck_requests_materials_status",
        ),
        CheckConstraint(
            "location_id IS NOT NULL OR NULLIF(btrim(location_details), '') IS NOT NULL",
            name="ck_requests_location_present",
        ),
        CheckConstraint(
            "(status = 'completed') = (completed_at IS NOT NULL)",
            name="ck_requests_completed_at_status",
        ),
        Index("ix_requests_status_created", "status", text("created_at DESC")),
        Index(
            "ix_requests_completed_at",
            "completed_at",
            postgresql_where=text("status = 'completed'"),
        ),
        Index("ix_requests_submitted_by", "submitted_by"),
        Index("ix_requests_location_id", "location_id"),
    )

    id: Mapped[int] = mapped_column(Integer, Identity(always=False), primary_key=True)
    request_code: Mapped[str] = mapped_column(String(40), nullable=False, unique=True)
    submitted_by: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=True
    )
    request_type: Mapped[str] = mapped_column(String(100), nullable=False)
    location_id: Mapped[int | None] = mapped_column(
        ForeignKey("locations.id", ondelete="RESTRICT"), nullable=True
    )
    location_details: Mapped[str | None] = mapped_column(Text, nullable=True)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, server_default=text("'pending'"))
    budget_status: Mapped[str] = mapped_column(
        String(20), nullable=False, server_default=text("'not_assessed'")
    )
    materials_status: Mapped[str] = mapped_column(
        String(20), nullable=False, server_default=text("'not_assessed'")
    )
    estimated_completion_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )


class Assignment(Base):
    __tablename__ = "assignments"
    __table_args__ = (
        UniqueConstraint("request_id", "personnel_id", name="uq_assignments_request_personnel"),
        Index("ix_assignments_personnel", "personnel_id"),
    )

    id: Mapped[int] = mapped_column(Integer, Identity(always=False), primary_key=True)
    request_id: Mapped[int] = mapped_column(ForeignKey("requests.id", ondelete="RESTRICT"))
    personnel_id: Mapped[int] = mapped_column(ForeignKey("personnel.id", ondelete="RESTRICT"))
    assigned_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )


class RequestUpdate(Base):
    __tablename__ = "request_updates"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending', 'approved', 'on_hold', 'in_progress', 'completed', 'rejected')",
            name="ck_request_updates_status",
        ),
        CheckConstraint("length(btrim(remarks)) > 0", name="ck_request_updates_remarks_nonblank"),
        Index("ix_request_updates_request", "request_id", text("created_at DESC")),
    )

    id: Mapped[int] = mapped_column(Integer, Identity(always=False), primary_key=True)
    request_id: Mapped[int] = mapped_column(ForeignKey("requests.id", ondelete="RESTRICT"))
    updated_by: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    remarks: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )


class Attachment(Base):
    __tablename__ = "attachments"
    __table_args__ = (
        CheckConstraint(
            "attachment_type IN ('initial', 'progress')", name="ck_attachments_type"
        ),
        Index("ix_attachments_request", "request_id"),
    )

    id: Mapped[int] = mapped_column(Integer, Identity(always=False), primary_key=True)
    request_id: Mapped[int] = mapped_column(ForeignKey("requests.id", ondelete="RESTRICT"))
    filename: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)
    attachment_type: Mapped[str] = mapped_column(String(15), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )


class VerificationCode(Base):
    __tablename__ = "verification_codes"
    __table_args__ = (
        CheckConstraint("purpose IN ('signup', 'reset')", name="ck_verification_codes_purpose"),
        CheckConstraint("attempts BETWEEN 0 AND 5", name="ck_verification_codes_attempts"),
        UniqueConstraint("email", "purpose", name="uq_verification_codes_email_purpose"),
    )

    id: Mapped[int] = mapped_column(Integer, Identity(always=False), primary_key=True)
    email: Mapped[str] = mapped_column(
        ForeignKey("users.email", onupdate="CASCADE", ondelete="CASCADE"), nullable=False
    )
    code_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    purpose: Mapped[str] = mapped_column(String(15), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )


class AuditLog(Base):
    __tablename__ = "audit_logs"
    __table_args__ = (Index("ix_audit_logs_user", "user_id", text("created_at DESC")),)

    id: Mapped[int] = mapped_column(Integer, Identity(always=False), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    action: Mapped[str] = mapped_column(String(120), nullable=False)
    details: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )
