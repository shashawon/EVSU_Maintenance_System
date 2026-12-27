# EVSU Maintenance System — V2 Database Design

**Approved scope:** centralized request management; no routing, triage or departmental forwarding. Two authenticated roles, anonymous public reporters, personnel records without specialization. This design is for a separate fresh PostgreSQL database named `evsu_maintenance_v2`. The existing system remains untouched.

## Entity-relationship diagram

```mermaid
erDiagram
    DEPARTMENTS o|--o{ USERS : includes
    USERS o|--o{ REQUESTS : submits
    LOCATIONS o|--o{ REQUESTS : identifies
    REQUESTS ||--o{ ASSIGNMENTS : has
    PERSONNEL ||--o{ ASSIGNMENTS : receives
    REQUESTS ||--o{ REQUEST_UPDATES : records
    USERS ||--o{ REQUEST_UPDATES : writes
    REQUESTS ||--o{ ATTACHMENTS : has
    USERS ||--o{ VERIFICATION_CODES : receives_by_email
    USERS ||--o{ AUDIT_LOGS : performs
```

## Data dictionary

PK means primary key, FK means foreign key, UQ means unique and NN means not null.
All IDs are integer identity columns. Optional describes SQL nullability. Both
submission routes require specific location details even when a location is selected.
See the [approved PostgreSQL definitions](EVSU_Maintenance_V2_Schema.sql) and
[SQLAlchemy mappings](../app/models.py) for defaults, indexes and checks.

| Table | Fields and types |
|---|---|
| departments | id PK; name varchar(150) NN UQ; is_active bool NN |
| locations | id PK; name varchar(180) NN UQ; is_active bool NN |
| users | id PK; full_name varchar(200) NN; email varchar(180) NN UQ; password_hash varchar(255) NN; role varchar(30) NN; department_id FK optional; is_verified bool NN; is_active bool NN; created_at timestamptz NN |
| personnel | id PK; full_name varchar(200) NN; is_active bool NN |
| requests | id PK; request_code varchar(40) NN UQ; submitted_by FK optional; request_type varchar(100) NN; location_id FK optional; location_details text optional; description text NN; status varchar(20) NN; budget_status varchar(20) NN; materials_status varchar(20) NN; estimated_completion_date date optional; completed_at timestamptz optional; created_at timestamptz NN; updated_at timestamptz NN |
| assignments | id PK; request_id FK NN; personnel_id FK NN; assigned_at timestamptz NN; UQ(request_id, personnel_id) |
| request_updates | id PK; request_id FK NN; updated_by FK NN; status varchar(20) NN; remarks text NN; created_at timestamptz NN |
| attachments | id PK; request_id FK NN; filename varchar(255) NN UQ; attachment_type varchar(15) NN; created_at timestamptz NN |
| verification_codes | id PK; email FK to users.email NN; code_hash varchar(255) NN; purpose varchar(15) NN; expires_at timestamptz NN; attempts integer NN; created_at timestamptz NN; UQ(email, purpose) |
| audit_logs | id PK; user_id FK NN; action varchar(120) NN; details text optional; created_at timestamptz NN |

## Business rules

- Anonymous submissions have submitted_by = NULL. The public form does not request identifying or contact information. No anonymous reporter account, IP log table, student profile, or external-person table.
- Department Secretary = registered users with a department. Maintenance Secretary = administrator without department association. New accounts default inactive until verified and approved. is_active serves as the approval/access toggle; no separate approval workflow table. Inactive verified accounts may be awaiting approval or deactivated; audit records distinguish administrative actions.
- Every public and secretary submission requires nonblank location_details, for example “Second floor, Computer Laboratory 2”. The SQL column remains nullable for schema compatibility. The application requires an active location_id for a predefined choice and stores NULL for Other / Unlisted. Setup seeds 12 predefined locations by name. Active locations are read-only and independent of departments. All requests go directly to MESO.
- Pending, approved, on_hold, in_progress, completed, rejected are the only request statuses. Typical flow pending → approved → in_progress → completed, with optional on_hold and rejection during screening. Closed statuses are terminal in normal operation. Status changes and resource updates are made by Maintenance Secretary.
- Budget: not_assessed, available, unavailable. Materials: not_assessed, available, partially_available, unavailable. Estimated date may remain unknown. Resource changes, date changes, rejection reasons and progress should be explained in request_updates; current values reside in requests.
- completed_at exists only for completed requests; use it for MAR. For Philippine campus monthly reporting use Asia/Manila date boundaries.
- Only Maintenance Secretary may add active personnel or remove existing assignments on approved, on_hold or in_progress requests. Each request/personnel pair is unique. Log changes in request_updates without changing status. Deactivating personnel preserves assignments. Workers have no user account, no specialization, no access to site beyond the public interface.
- Record administrative changes and request updates in the same transaction as the associated changes; application updates updated_at. No general notifications table, worker progress verification, or automatic reassignment.
- Tracking code generated using cryptographically secure random bytes in application: WRF- plus 32 uppercase hex digits. Do not expose sequential ID as the public lookup credential. Only sanitized status/details should be returned; no private remarks, user account data or unrestricted attachment access. Do not collect identities in public free text or photos; warn reporters.
- Require supporting photo in submission workflow and validate before accepting; images stored outside DB, filename metadata inside DB. Photo requirement, role-based authorization, approved account requirements, status transitions and requested updates are enforced in backend (not by cross-table SQL constraints).
- Use soft deactivation for reference entities/users; restrict physical deletion of operational history. Verification codes can be deleted after use/expiry.
- Retain hashed codes with expiry, attempt limits and server-side issuance cooldown; password hashes only, no plain-text password or OTP. Rate limit public submissions and tracking to reduce spam/abuse without retaining a public reporter identity in business records.

## Change summary

14 V1 tables → 10 V2 tables: 8 core and 2 supporting. Roles: two authenticated user roles plus anonymous reporting. No separate role profiles, staff logins, notification table, triage, academic-department confirmation, or department-to-location routing.

## Implementation notes and scope

Use the [setup guide](../README.md#database-setup) to initialize a fresh V2
database from the ORM. The SQL file describes the same ten tables and is not a
migration. Setup seeds the twelve [predefined locations](../README.md#predefined-locations).
There is no V1 import.

The initial receipt uses requests.created_at. Assignment removal deletes only
the current request/personnel link. The corresponding request_updates entry
retains the actor, timestamp, name and personnel ID. Monthly reports group
submissions by created_at and accomplishments by completed_at in Asia/Manila.
The verification email references users.email. Other foreign keys reference IDs.
