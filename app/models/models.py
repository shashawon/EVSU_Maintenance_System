from sqlalchemy import (
    Column, Integer, String, Boolean, DateTime, ForeignKey, Text,
    Date, Numeric, UniqueConstraint
)
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from app.database import Base

class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True, index=True)
    first_name = Column(String(100), nullable=False)
    last_name = Column(String(100), nullable=False)
    email = Column(String(180), unique=True, nullable=False, index=True)
    password_hash = Column(String(255), nullable=True)
    avatar_filename = Column(String(255), nullable=True)
    email_notifications = Column(Boolean, default=True, nullable=False)
    role = Column(String(40), nullable=False, default="student")
    is_verified = Column(Boolean, default=False, nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    privacy_policy_version = Column(String(20), nullable=True)
    terms_version = Column(String(20), nullable=True)
    policies_accepted_at = Column(DateTime(timezone=True), nullable=True)
    policy_acceptance_required = Column(Boolean, default=False, nullable=False)

    student_profile = relationship("StudentProfile", back_populates="user", uselist=False, cascade="all, delete-orphan")
    department_profile = relationship("DepartmentSecretaryProfile", back_populates="user", uselist=False, cascade="all, delete-orphan")
    maintenance_secretary_profile = relationship("MaintenanceSecretaryProfile", back_populates="user", uselist=False, cascade="all, delete-orphan")
    staff_profile = relationship("MaintenanceStaffProfile", back_populates="user", uselist=False, cascade="all, delete-orphan")

class StudentProfile(Base):
    __tablename__ = "student_profiles"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    student_number = Column(String(50))
    course = Column(String(100))
    year_level = Column(String(50))
    academic_department_id = Column(Integer, ForeignKey("departments.id"), index=True)
    department_confirmed_at = Column(DateTime(timezone=True))
    user = relationship("User", back_populates="student_profile")
    academic_department = relationship("Department", back_populates="students")

class DepartmentSecretaryProfile(Base):
    __tablename__ = "department_secretary_profiles"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    department_name = Column(String(150))
    department_id = Column(Integer, ForeignKey("departments.id"), index=True)
    assignment_status = Column(String(20), nullable=False, default="unassigned")
    assigned_at = Column(DateTime(timezone=True))
    user = relationship("User", back_populates="department_profile")
    department = relationship("Department", back_populates="secretaries")


class Department(Base):
    __tablename__ = "departments"
    id = Column(Integer, primary_key=True)
    name = Column(String(150), unique=True, nullable=False)
    description = Column(Text)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    students = relationship("StudentProfile", back_populates="academic_department")
    secretaries = relationship("DepartmentSecretaryProfile", back_populates="department")
    locations = relationship("CampusLocation", back_populates="department")


class CampusLocation(Base):
    __tablename__ = "campus_locations"
    id = Column(Integer, primary_key=True)
    name = Column(String(180), nullable=False)
    building_name = Column(String(180))
    description = Column(Text)
    department_id = Column(Integer, ForeignKey("departments.id"), index=True)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    department = relationship("Department", back_populates="locations")
    requests = relationship("MaintenanceRequest", back_populates="campus_location")

class MaintenanceSecretaryProfile(Base):
    __tablename__ = "maintenance_secretary_profiles"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    office_name = Column(String(150))
    user = relationship("User", back_populates="maintenance_secretary_profile")

class MaintenanceStaffProfile(Base):
    __tablename__ = "maintenance_staff_profiles"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    specialization = Column(String(100))
    contact_number = Column(String(30))
    user = relationship("User", back_populates="staff_profile")

class VerificationCode(Base):
    __tablename__ = "verification_codes"
    id = Column(Integer, primary_key=True)
    email = Column(String(180), index=True, nullable=False)
    code_hash = Column(String(255), nullable=False)
    purpose = Column(String(30), default="signup")
    expires_at = Column(DateTime(timezone=True), nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    attempts = Column(Integer, nullable=False, default=0, server_default="0")

class MaintenanceRequest(Base):
    __tablename__ = "maintenance_requests"
    id = Column(Integer, primary_key=True, index=True)
    request_code = Column(String(30), unique=True, nullable=False, index=True)
    submitted_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    request_type = Column(String(100), nullable=False)
    location = Column(String(180), nullable=False)
    location_id = Column(Integer, ForeignKey("campus_locations.id"), index=True)
    responsible_department_id = Column(Integer, ForeignKey("departments.id"), index=True)
    assigned_department_secretary_id = Column(
        Integer, ForeignKey("department_secretary_profiles.id"), index=True
    )
    custom_location_description = Column(Text)
    description = Column(Text, nullable=False)
    additional_details = Column(Text)
    status = Column(String(50), default="submitted", nullable=False, index=True)
    budget_available = Column(Boolean)
    materials_available = Column(Boolean)
    department_remarks = Column(Text)
    rejection_reason = Column(Text)
    target_completion_date = Column(Date)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    submitter = relationship("User", foreign_keys=[submitted_by])
    campus_location = relationship("CampusLocation", back_populates="requests")
    responsible_department = relationship("Department", foreign_keys=[responsible_department_id])
    assigned_department_secretary = relationship(
        "DepartmentSecretaryProfile", foreign_keys=[assigned_department_secretary_id]
    )
    histories = relationship("RequestStatusHistory", back_populates="request", cascade="all, delete-orphan", order_by="RequestStatusHistory.changed_at")
    assignments = relationship("MaintenanceAssignment", back_populates="request", cascade="all, delete-orphan")
    attachments = relationship("RequestAttachment", back_populates="request", cascade="all, delete-orphan")

class RequestStatusHistory(Base):
    __tablename__ = "request_status_history"
    id = Column(Integer, primary_key=True)
    request_id = Column(Integer, ForeignKey("maintenance_requests.id", ondelete="CASCADE"), nullable=False)
    changed_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    old_status = Column(String(50))
    new_status = Column(String(50), nullable=False)
    remarks = Column(Text)
    action = Column(String(80))
    previous_department_id = Column(Integer, ForeignKey("departments.id"))
    new_department_id = Column(Integer, ForeignKey("departments.id"))
    previous_secretary_id = Column(Integer, ForeignKey("department_secretary_profiles.id"))
    new_secretary_id = Column(Integer, ForeignKey("department_secretary_profiles.id"))
    changed_at = Column(DateTime(timezone=True), server_default=func.now())
    request = relationship("MaintenanceRequest", back_populates="histories")
    actor = relationship("User")
    previous_department = relationship("Department", foreign_keys=[previous_department_id])
    new_department = relationship("Department", foreign_keys=[new_department_id])
    previous_secretary = relationship("DepartmentSecretaryProfile", foreign_keys=[previous_secretary_id])
    new_secretary = relationship("DepartmentSecretaryProfile", foreign_keys=[new_secretary_id])

class MaintenanceAssignment(Base):
    __tablename__ = "maintenance_assignments"
    __table_args__ = (
        UniqueConstraint("request_id", "staff_id", name="uq_request_staff_assignment"),
    )
    id = Column(Integer, primary_key=True)
    request_id = Column(Integer, ForeignKey("maintenance_requests.id", ondelete="CASCADE"), nullable=False)
    staff_id = Column(Integer, ForeignKey("maintenance_staff_profiles.id"), nullable=False)
    assigned_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    assigned_at = Column(DateTime(timezone=True), server_default=func.now())
    acknowledged = Column(Boolean, default=False)
    completion_remarks = Column(Text)
    completed_at = Column(DateTime(timezone=True))
    request = relationship("MaintenanceRequest", back_populates="assignments")
    staff_profile = relationship("MaintenanceStaffProfile")
    assigner = relationship("User")

class RequestAttachment(Base):
    __tablename__ = "request_attachments"
    id = Column(Integer, primary_key=True)
    request_id = Column(Integer, ForeignKey("maintenance_requests.id", ondelete="CASCADE"), nullable=False)
    uploaded_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    filename = Column(String(255), nullable=False)
    original_filename = Column(String(255), nullable=False)
    attachment_type = Column(String(30), default="request")
    uploaded_at = Column(DateTime(timezone=True), server_default=func.now())
    request = relationship("MaintenanceRequest", back_populates="attachments")
    uploader = relationship("User")

class Notification(Base):
    __tablename__ = "notifications"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    request_id = Column(Integer, ForeignKey("maintenance_requests.id", ondelete="CASCADE"), index=True)
    title = Column(String(180), nullable=False)
    message = Column(Text, nullable=False)
    is_read = Column(Boolean, default=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    deleted_at = Column(DateTime(timezone=True), nullable=True)
    user = relationship("User")
    request = relationship("MaintenanceRequest")

class AuditLog(Base):
    __tablename__ = "audit_logs"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"))
    action = Column(String(120), nullable=False)
    details = Column(Text)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    user = relationship("User")
