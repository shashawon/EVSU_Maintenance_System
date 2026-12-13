# EVSU Maintenance System

A beginner-friendly campus maintenance request management system using:

- Python + FastAPI
- HTML, CSS, JavaScript
- PostgreSQL + SQLAlchemy
- Email verification codes
- Optional Google OAuth
- Role-based access for Student, Department Secretary, Maintenance Secretary, and Maintenance Staff
- Request tracking, assignments, notifications, photo uploads, PDF reports, and maintenance history

## 1. Requirements

Install Python 3.10+, PostgreSQL, pgAdmin 4, and VS Code.

## 2. Create the database

In pgAdmin, create a database named:

`evsu_maintenance_db`

## 3. Setup

Open this project folder in VS Code.

PowerShell:

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m playwright install chromium
Copy-Item .env.example .env
```

Edit `.env` and set your PostgreSQL password. Change the bootstrap account password before using the system.

## 4. Run

For an existing database, apply the non-destructive routing migration before
starting the updated application:

```powershell
psql -U postgres -d evsu_maintenance_db -f migrations/001_department_routing.sql
psql -U postgres -d evsu_maintenance_db -f migrations/002_notification_management.sql
psql -U postgres -d evsu_maintenance_db -f migrations/003_user_profile_settings.sql
psql -U postgres -d evsu_maintenance_db -f migrations/004_policy_acceptance.sql
```

Alternatively, open migrations 001 through 004 in pgAdmin and run them in order
against `evsu_maintenance_db`. The migrations add tables, columns, foreign keys,
and indexes. They preserve old text-based department and location values; they
do not guess mappings for existing requests or secretary accounts. Configure
those assignments in the admin screens after migration. Application startup
also idempotently adds the profile and policy-acceptance columns, the
notification request/deletion columns, and ensures the request foreign key
uses `ON DELETE CASCADE`. Explicit migrations remain the recommended schema
upgrade path for deployments.

New databases can be initialized with the existing startup table creation.
`Base.metadata.create_all()` does not replace the migration for an existing
database because it does not add columns to tables that already exist.

Start the application:

```powershell
uvicorn app.main:app --reload
```

Open:

- Sign in and registration: http://127.0.0.1:8000
- Authenticated app: http://127.0.0.1:8000/app
- API documentation: http://127.0.0.1:8000/docs
- Health check: http://127.0.0.1:8000/api/health

The first startup creates the database tables and a bootstrap Maintenance Secretary account using the values in `.env`.

## Department routing setup and manual checks

After signing in as the Maintenance Secretary, add departments and campus
locations from **Departments** and **Locations**. Assign each location its
responsible department; leave it unmapped when it should go to triage. These
are configurable records, not hardcoded campus data. For local test data, you
can create departments such as "Department of Computer Studies" and
"Engineering", with locations such as "IT Building" and "Engineering Building".

Create a Department Secretary from **Users**. The secretary must sign in and
submit a department assignment. Approve it from **Department Secretaries**.
Students must confirm their academic department on their first request; this
academic department is separate from the location's responsible department.

Check the full workflow with four accounts:

1. **Student:** confirm an academic department, submit against a mapped
   location, and verify that the request is assigned to its approved secretary.
2. **Department Secretary:** submit an assignment and confirm requests are
   unavailable until approval; review only requests routed to their department.
3. **Maintenance Secretary:** approve/reject assignments, configure departments
   and locations, review triage requests, forward requests, and manage the
   maintenance decision/staff workflow.
4. **Maintenance Staff:** verify only assigned requests appear, update work,
   and submit completion for verification.

Also submit a request using **Other / unlisted** and verify that it enters
`submitted_for_triage`. A mapped location without an active, approved secretary
also enters triage. The Maintenance Secretary can select a department and
forward it to that department's approved secretary.

Default bootstrap email and password are in `.env.example`. Change them immediately. The bootstrap account is a local development convenience; do not use a predictable password in production.

## 5. First-time login

Use the bootstrap Maintenance Secretary credentials configured in `.env`.

From the Maintenance Secretary dashboard > Users, create:
- Department Secretary accounts
- Maintenance Staff accounts

Students create their own accounts through Student Sign Up. They must verify their email before signing in.

## 6. Email verification

If SMTP is configured in `.env`, the four-digit code is sent by email. If SMTP is not configured, the code is printed in the terminal running Uvicorn. This is intended for local development only.

Set SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASSWORD, and SMTP_FROM for email delivery.
Set `PUBLIC_BASE_URL` to the public application origin when deploying outside
local development; verification emails link to the Privacy Notice and Terms,
and password reset emails link to the reset page.

## 7. Google OAuth (optional)

Create OAuth credentials in Google Cloud Console. Add:
- GOOGLE_CLIENT_ID
- GOOGLE_CLIENT_SECRET
- GOOGLE_REDIRECT_URI=http://127.0.0.1:8000/auth/google/callback

Add the exact redirect URI to your Google OAuth client configuration. Google sign-in only accepts verified EVSU institutional email addresses matching firstname.lastname@evsu.edu.ph.

## 8. Important development notes

- The `.env` file contains secrets. Never commit it or share it.
- Use HTTPS, a strong SECRET_KEY, secure cookie settings, rate limiting, and proper backup procedures before production deployment.
- This is a local development foundation, not a production-audited application.
- `Base.metadata.create_all()` creates missing tables. Use Alembic migrations for future schema changes.
- Staff account creation is restricted to the Maintenance Secretary.
- Student accounts cannot select their own role.
- Maintenance Secretary can approve/reject, assign staff, and verify completion.
- Staff can update assigned requests and submit completion for verification.
- Department Secretaries can submit requests and forward reviewed requests.

## 9. API overview

Authentication:
- POST `/auth/register`
- POST `/auth/verify`
- POST `/auth/resend-code`
- POST `/auth/login`
- POST `/auth/forgot-password`
- POST `/auth/reset-password`
- POST `/auth/google/complete-registration` (new Google accounts after policy acceptance)
- GET `/auth/google`
- GET `/auth/google/callback`

Users:
- GET `/users/me`
- GET `/users` (Maintenance Secretary)
- POST `/users/staff` (Maintenance Secretary)
- PATCH `/users/{user_id}/active` (Maintenance Secretary)

Requests:
- GET `/requests`
- POST `/requests`
- GET `/requests/{request_id}`
- POST `/requests/{request_id}/department-review`
- POST `/requests/{request_id}/decision`
- POST `/requests/{request_id}/assign`
- POST `/requests/{request_id}/staff-update`
- POST `/requests/{request_id}/verify-completion`
- POST `/requests/{request_id}/upload`

Notifications:
- GET `/notifications`
- GET `/notifications/unread-count`
- POST `/notifications/{notification_id}/read`
- POST `/notifications/read-all`
- DELETE `/notifications/read` (soft-delete read notifications)
- POST `/notifications/restore` (restore recently cleared notifications)

Reports:
- GET `/reports/summary`
- GET `/reports/monthly.pdf?month=12&year=2026`

The monthly PDF is rendered from a Jinja2 HTML template by Playwright using the prepared report data from `app/services/report_service.py`, including resolved requests completed in the selected month, formatted work descriptions, locations, and signature details. Install the Playwright Chromium browser once with the command above before generating PDFs.
The PDF template uses A4 portrait sizing and embeds the EVSU letterhead and footer artwork.

Policy and account pages:
- `/privacy-notice`
- `/terms`
- `/complete-registration` (new Google registrations only)
- `/reset-password`

New manual and Google registrations must accept Privacy Notice version 1.0 and
Terms version 1.0. Acceptance versions and timestamp are stored on the user
record. Accounts newly created by a Maintenance Secretary require both policy
acceptances on first sign-in. Existing accounts are not prompted. The sign-in,
application shell, legal pages, and password reset are separate documents;
application sidebar destinations can be opened directly by URL. Before
production, replace policy placeholders (effective dates, retention periods,
DPO and support contacts) and obtain EVSU review.

## 10. Workflow

1. Student submits a request.
2. Department Secretary reviews and records budget/material availability, then forwards it.
3. Maintenance Secretary approves or rejects it.
4. Maintenance Secretary assigns a Maintenance Staff member.
5. Staff acknowledges and updates work progress.
6. Staff submits completion for verification.
7. Maintenance Secretary verifies completion or returns it for rework.
8. Request is resolved and remains in maintenance history.
