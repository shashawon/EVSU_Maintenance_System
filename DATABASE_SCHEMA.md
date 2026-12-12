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

Existing databases must include the profile-photo and notification-preference columns
(the application also applies these idempotently at startup):

```sql
ALTER TABLE users ADD COLUMN avatar_filename VARCHAR(255);
ALTER TABLE users ADD COLUMN email_notifications BOOLEAN NOT NULL DEFAULT TRUE;
```
