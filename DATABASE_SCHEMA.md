# Database tables

- users
- student_profiles
- department_secretary_profiles
- maintenance_secretary_profiles
- maintenance_staff_profiles
- verification_codes
- maintenance_requests
- request_status_history
- maintenance_assignments
- request_attachments
- notifications
- audit_logs

All profile tables use a one-to-one `user_id` foreign key to `users`.
Maintenance requests refer to the submitting user.
Request status history records the actor, old status, new status, remarks, and timestamp.
Assignments connect a request to a maintenance staff profile.
Attachments store file metadata; the files themselves are stored in `uploads/`.
