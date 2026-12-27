# EVSU Maintenance System V2 — Agent Instructions

## Goal and authority

Simplify the existing EVSU Maintenance System following the instructor's presentation feedback. Keep It Simple, Stupid (KISS). This is a student project, not an enterprise workflow platform.

Use the repository's V1 source as the implementation reference and these approved V2 requirements as the target. Read `docs/EVSU_Maintenance_V2_Database_Design.md` and `docs/EVSU_Maintenance_V2_Schema.sql` before changing schema or backend code. If unavailable, stop and request the files; do not guess their contents. If requirements conflict, ask the user before changing the approved design.

## Work safely

- Work on a separate V2 Git branch/worktree; preserve V1, its original branch, local edits, database, and uploads.
- Use a fresh PostgreSQL database named `evsu_maintenance_v2`. Never run V2 schema operations or seed scripts against `evsu_maintenance_db` or any other existing database. Confirm the target database before writes.
- Never drop, reset, overwrite, migrate or import V1 data without separate explicit authorization. Do not modify the original database, production deployment, main branch or remote repository.
- Keep V2 environment configuration and uploads isolated. Do not print, commit, export or copy secrets into tracked files. Use an example configuration with placeholders and ignore real `.env` and upload contents.
- Inspect Git status first. If worktree is dirty, report it and ask before actions that could disturb existing changes. Do not automatically stash/reset/clean.
- Implement only the current prompted phase. Inspect relevant existing files, make small coherent changes, test them, summarize results, and stop at the checkpoint. Do not unexpectedly proceed to another phase.
- No extra frameworks, unnecessary dependencies, new features or major UI redesign. Reuse sound existing components. Maintain straightforward names and understandable code.

## Stack and architecture

Retain Python/FastAPI, Uvicorn, SQLAlchemy, PostgreSQL (psycopg2), Pydantic, vanilla HTML/CSS/JavaScript and locally bundled Lucide, bcrypt password hashing and JWT bearer authentication for registered users. Keep FastAPI serving both frontend and API. Retain Jinja2 + Playwright Chromium for MAR PDF. Preserve the modular monolith and simplify its existing routers/services rather than introduce microservices, React, or a new architecture.

## Roles and permissions (only two authenticated roles)

1. **Maintenance Secretary** (`maintenance_secretary`): central administrator. Receives and reviews ALL requests directly; approves or rejects (reason required), assesses budget/materials, sets or changes estimated accomplishment date, assigns/removes workers, records progress remarks/photos, marks completed, views history, generates MAR/report summaries, manages accounts, departments and personnel. Only admin may update operational requests.
2. **Department Secretary** (`department_secretary`): registers with EVSU institutional email, confirms email, receives simple admin account approval, submits requests on behalf of their department, views their own submissions and status/details. No review, forwarding, approval, triage, worker assignments or progress modification. One department association per account; no separate profile or approval workflow table.
3. **Public Reporter**: no account, role row, login, sign-up, name, email, phone, student number, academic department or other personal information collected. Submit issue, receive secret random tracking code, and track sanitized request status/details by code. Never expose other requests, account details, or internal/private remarks through public endpoints. Warn users not to include identities in free text or photos.

Personnel are records, not users. Exactly id, full_name, is_active. No specialization, contact data, login, staff dashboard or acknowledgement/verification flow. Only Maintenance Secretary may assign or remove personnel on approved, on_hold or in_progress requests. Allow multiple active personnel, prevent duplicates, preserve status and record every change in request_updates. Deactivation preserves existing assignments and department references.

## Approved data model

Ten tables, exactly as given in the approved SQL and design reference:
- `users`: id, full_name, email, password_hash, role, department_id, is_verified, is_active, created_at. Department Secretary must have department_id; admin must not. role is NOT nullable. Inactive new secretary accounts become active after verification and admin approval. Audit approval/deactivation. Bootstrap admin must be deliberately configured and verified/active; do not reset its password on each startup.
- `departments`: id, name, is_active.
- `locations`: id, name, is_active. Setup seeds 11 Main Campus (Don Felipe) choices and Luna Campus idempotently. Expose active locations read-only via GET /locations. No CRUD, campus table, hardcoded IDs or department association. Use an active location_id or NULL for Other / Unlisted. Always require location_details in the application.
- `personnel`: id, full_name, is_active.
- `requests`: id, request_code, submitted_by (nullable FK to users.id), request_type, location_id (nullable FK), location_details, description, status, budget_status, materials_status, estimated_completion_date, completed_at, created_at, updated_at. Public reporters are represented by submitted_by = NULL; never create a fake anonymous user.
- `assignments`: id, request_id, personnel_id, assigned_at; unique request/personnel pair.
- `request_updates`: id, request_id, updated_by, status, remarks, created_at; combines history/progress. updated_by must be admin. Initial anonymous receipt uses requests.created_at, not a fabricated actor.
- `attachments`: id, request_id, filename, attachment_type (initial/progress), created_at; files outside DB.
- `verification_codes`: id, email (FK to users.email), code_hash, purpose (signup/reset), expires_at, attempts, created_at; unique email/purpose.
- `audit_logs`: id, user_id, action, details, created_at. Account/admin activity only; avoid secrets and any public reporter identity.

Use SQL constraints, FKs, defaults and indexes from approved schema. No separate requests tables by source; department is obtained from secretary's user record. Do not add a notification, role-profile, triage, specialization, supply inventory, budget ledger or procurement table. Do not add new columns/statuses without user approval. Use soft deactivation and retain operational history; no hard delete of request history.

## Request workflow and rules

Every submission goes directly to MESO. There is no automatic routing, triage, academic department confirmation, department assignment workflow for requests, departmental review/forwarding or staff verification.

Statuses:
- pending: new submission awaiting review
- approved: accepted as valid
- on_hold: awaiting budget, materials or another prerequisite
- in_progress: maintenance work underway
- completed: accomplished
- rejected: bogus, duplicate or otherwise declined

Typical path: pending -> approved -> in_progress -> completed. On hold may be applied to accepted work and resumed; rejected during screening, completed/rejected terminal in ordinary operation. Implement explicit transition validation in backend. Assignment and resource availability are separate attributes, not additional lifecycle statuses. No cancellation, reopening or general arbitrary status mutation unless separately approved.

The admin reviews submissions manually, validates evidence, rejects bogus/duplicate with a reason, assesses resources, estimates date, identifies workers, updates progress, and marks completion. Budget values: not_assessed, available, unavailable. Materials: not_assessed, available, partially_available, unavailable. Estimate may be null until determined. completed_at is set only at actual completion; record all operational changes (including resource/date changes and rejection reasons) in request_updates with useful remarks and updated_at in the same DB transaction. Do not fabricate completed_at from an estimate.

Initial submission requires type, specific nonblank location_details for both public and secretary requests (including predefined locations), description and supporting photo in the backend AND UI. Display category choices from existing system; validate server-side. No personal fields. Retain allowed JPG/JPEG/PNG/WEBP, MIME/signature validation, 5 MiB maximum, random safe filenames and cleanup on failed transactions. Do not expose all uploads via an unprotected static mount; serve authorized photos to admin/owning secretary and only deliberately public-safe data to tracking viewers.

Generate tracking code server-side: `WRF-` + `secrets.token_hex(16).upper()` (128 random bits). Unique DB constraint; retry on collision. Return only on successful submission; offer copy action. Code is a bearer lookup credential, not a sequential numeric ID. Public lookup matches full code, returns a limited response (status, type, location, submitted date, resource availability, expected/actual completion date and sanitized public-safe information), no users, raw internal audit/history remarks or unrestricted photos. Prefer submitting lookup code in a request body to minimize URL-log exposure. Avoid logging codes, request bodies or reporter identifiers in app logs. Add simple rate limiting for submit/track and login/code endpoints; no AI spam detection, no invasive identification, no separate persistent reporter identity. Document any limits of in-process rate limiting. Manual screening remains the primary approach.

## Authentication

Department Secretary signup selects an active department and uses verified institutional EVSU email. After verification, remain inactive until admin approves. Admin can activate/deactivate accounts and view associated department; no user-controlled role selection. Password auth for these accounts and admin, hashed passwords, signed expiring JWT, DB-backed active-role checks. Preserve password recovery and code safeguards (10-minute expiry, 60-second resend cooldown, max five failed attempts per code). Do not allow public reporters access to authenticated endpoints or access to another secretary's requests by ID.

The V2 schema does not include OAuth-only/passwordless accounts, user avatars, notification preferences or policy-version columns. Do not port these features unless requested; retain a simple public privacy notice and terms where useful, without claiming approval or collecting extra personal data. No dedicated notifications subsystem.

## Frontend

Use existing visual language and responsive layout. Public home provides Report an Issue, Track Request, and Secretary Sign In (with Department Secretary signup). Public reporting/tracking must not require JWT. Secretary portal: dashboard, submit, my requests/status/details, profile/account basics. Admin portal: dashboard, requests, history, personnel, accounts, departments, reports. Consolidate rather than add pages. Use role-specific actions, simple tables/forms and progress timeline; no unnecessary charts or navigation. Keep user-facing errors clear, support loading states and prevent duplicate submits. Backend is authorization source of truth.

## Reports

Retain Monthly Accomplishment Report PDF (Jinja2/Playwright) and simple monthly summary/accomplishment table without charts. Filter MAR by actual completed_at, not estimated date, using Asia/Manila month boundaries. Department Secretary requestor name/department where suitable; public requestor remains anonymous. No fabricated data and no personal information in public report. Preserve useful template and formatting; admin only may access MAR. Distinguish submission-month stats from completion-month accomplishments.

## Testing and definition of done

Test the current phase before proceeding. At minimum eventual tests must cover public submission without user row, required photo/location, valid/unknown public code, public tracking privacy, role and ownership checks, Secretary approval, direct central queue, invalid transition/rejection, resource assessment/estimates, multiple personnel and duplicate constraints, upload validation/access, completion/MAR month filtering, and V1 isolation. Use test database/fixtures only, never actual V1 DB. Separate static/unit verification from live DB/end-to-end tests; report unrun tests or blockers honestly.

At each checkpoint give: changed files, concise behavior changes, tests run/results, any limitations, next recommended phase. Do not commit/push/merge unless the user authorizes it; avoid broad changes outside the approved phase.
