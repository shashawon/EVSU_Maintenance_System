# EVSU Maintenance System V2

Open this directory as the project root. Python 3.10 or newer is required.
FastAPI serves the public site, secretary portals, V2 API and monthly reports.
Use the repository root containing `app/main.py`. The archived V1 files under
`reference/v1` are excluded from application imports and V2 test discovery.

See the [ERD](docs/EVSU_Maintenance_V2_Database_Design.md#entity-relationship-diagram),
[data dictionary](docs/EVSU_Maintenance_V2_Database_Design.md#data-dictionary),
[approved SQL](docs/EVSU_Maintenance_V2_Schema.sql) and
[verification record](docs/VERIFICATION.md).

## Run locally in PowerShell

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m playwright install chromium
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
if (-not (Test-Path -LiteralPath .env)) { Copy-Item -LiteralPath .env.example -Destination .env }
```

Use the existing environment's Python path instead if you already have a
`venv` directory. Complete [database setup](#database-setup) and configure
[authentication](#authentication) before using the portals. Then start FastAPI.

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app
```

Open http://127.0.0.1:8000/ for the campus maintenance portal. Report an Issue
and Track Request work without signing in. Secretary Sign In opens the portal
for the authenticated role. The session token stays in the current browser tab.
Use /api/health to check the process and /docs for API inputs.
Startup and the tests work without PostgreSQL or credentials. Auth tests use
in-memory SQLite and mock email delivery. Health does not check PostgreSQL.

Run the separate browser workflow test with
`.\.venv\Scripts\python.exe -m unittest discover -s tests -p browser_flows.py`.
It starts a temporary loopback server, uses isolated fixtures and generates
a sample MAR download through Playwright.

## Authentication

Set V2_SECRET_KEY to a private random value of at least 32 characters in the
local .env. Set V2_SMTP_HOST, V2_SMTP_PORT and V2_SMTP_FROM for STARTTLS
delivery, plus V2_SMTP_USER and V2_SMTP_PASSWORD if the server requires login.
Configure an initial admin during setup. Signup requires an existing active department.

| Method and path | Purpose |
| --- | --- |
| GET /auth/departments | List active department choices |
| POST /auth/register | Submit full_name, department_id, firstname.lastname@evsu.edu.ph email and password as JSON |
| POST /auth/verify | Confirm email and six-digit code, then await approval |
| POST /auth/resend | Request another signup code by email |
| POST /auth/login | Exchange email and password for an eight-hour bearer token |
| POST /auth/forgot-password | Request a reset code by email |
| POST /auth/reset-password | Submit email, code and new_password. Previous tokens expire immediately |
| GET /accounts/me | Read your account with an Authorization Bearer token |
| GET /accounts | List accounts and departments as an administrator |
| PATCH /accounts/{user_id}/activation | Admin sets is_active to true for approval or reactivation, false for deactivation |

New passwords must contain at least eight characters and fit in 72 UTF-8 bytes.
Codes expire after ten minutes or five failed attempts. Resend waits 60 seconds.
Each auth POST allows ten requests per client IP and path per minute per process.
Counters reset on restart and are independent across workers. Shared IPs share limits.
The database enforces account state on each authenticated request.

## Personnel, departments and assignments

Only Maintenance Secretaries can use the following endpoints.

| Endpoint | Operations |
| --- | --- |
| /personnel | GET all records or POST a new record with `full_name` |
| /personnel/{id} | GET a record or PATCH `full_name` or `is_active` |
| /departments | GET all records or POST a new record with `name` |
| /departments/{id} | GET a record or PATCH `name` or `is_active` |
| /requests/admin/{id}/assignments/{personnel_id} | POST to assign or DELETE to remove |

Set `is_active` to false to deactivate or true to reactivate. Deactivation
preserves existing references. Department names are unique across active and
inactive records, ignoring case and repeated whitespace. Signup lists only
active departments. Several active workers can be assigned once each to an
approved, on_hold or in_progress request. Each addition or removal creates a
history entry and preserves status. Inactive workers can still be removed.

## Predefined locations

Anyone can retrieve active location IDs and names via `GET /locations`.
There are no location editing endpoints or department links. Setup seeds
the following Main Campus (Don Felipe) choices.

- Administration Building
- Registrar & Student Services
- Computer Studies / IT Building
- Engineering & Technology Buildings
- Education, Arts & Sciences Buildings
- Business, Entrepreneurship & Hospitality Buildings
- Campus Library / LRC
- Clinic / Health Services Unit
- Covered Court / Gymnasium
- AVR / Multi-Purpose Hall
- Campus Canteen, Grounds & Utilities

The twelfth choice is Luna Campus. Other / Unlisted has no database row.

## Maintenance requests

Send multipart form data with `request_type`, `description`, `photo` and nonblank `location_details`.
Include specific details such as “Second floor, Computer Laboratory 2” even for a predefined location. Select an active `location_id` from `GET /locations` or omit it for Other / Unlisted (stored as NULL).
Use JPG, JPEG, PNG or WEBP up to 5 MiB. Do not include identifying details in
text or photos. Every accepted submission enters the central MESO queue as pending.

| Method and path | Access and purpose |
| --- | --- |
| GET /requests/options | Public categories, active locations and privacy notice |
| POST /requests/public | Anonymous submission, even if a token is supplied |
| POST /requests/track | Public JSON lookup by full secret `request_code` |
| POST /requests/mine | Department Secretary submission |
| GET /requests/mine and /requests/mine/{id} | Secretary's own requests and details |
| GET /requests/admin and /requests/admin/{id} | Admin queue, evidence references, assigned personnel IDs and internal history |
| PATCH /requests/admin/{id} | Admin JSON update of status, resources, estimate or remarks |
| POST /requests/admin/{id}/progress | Admin multipart progress photo with remarks |
| GET /requests/attachments/{id} | Admin or submitting secretary only |

Keep the returned WRF code private. Tracking omits free text, identities, history
and evidence. Submission and tracking share the same rate limit policy as login,
with separate counters by endpoint. List endpoints accept offset and limit.

Review possible duplicates or spam manually. Reject pending requests with
`status` set to `rejected` and a nonblank `rejection_reason`, or mark them
`approved`. Approved work can start (`in_progress`) and then finish (`completed`).
Approved or ongoing work can go `on_hold` and return to approved or in progress.
Completed and rejected requests are closed. Only completion sets the actual time.
Pass null for `estimated_completion_date` to clear an estimate. Admin remarks
stay internal. Owners can see the status timeline and photos.

## Work Request Form

As Maintenance Secretary, open an approved, in-progress, on-hold or completed
request under Requests or History. Choose **Generate WRF** beside the request
number. Verify the location, description and print names, especially for
anonymous submissions. The Office Head starts blank. Printed names are
defaults only and do not signify approval.

Edit the shaded fields and checklist. The headcount starts at the number
assigned and can be adjusted independently. Partial or unassessed materials
leave both boxes empty. A finish date on unfinished work is labeled estimated.
If the form exceeds A4, shorten entries or explicitly select **List checked
personnel only**. Uncheck it to see the full roster again. The print and
download actions remain disabled while the form is too long.

**Print** opens the browser print dialog for the form alone. **Download PDF**
uses the same Chromium setup as the monthly report. The filename uses the
numeric request ID and generation date in Manila. Closing the form discards
the edits. No PDF or edits are saved to the application database or uploads.

Optional local configuration overrides the supplied template defaults through
`V2_WRF_RECOMMENDING`, `V2_WRF_APPROVER`, `V2_WRF_OFFICE_TITLE`,
`V2_WRF_RECOMMENDING_TITLE` and `V2_WRF_APPROVER_TITLE`. Restart the app after
changing these settings.

## Monthly reports

Maintenance Secretaries can use the following endpoints with a bearer token.

- `GET /reports/summary?month=12&year=2026` counts submissions by creation
  month and current status. The separate completion count and accomplishment
  rows include all work actually finished that month, even if submitted earlier.
- `GET /reports/monthly.pdf?month=12&year=2026` downloads the EVSU Monthly
  Accomplishment Report. Playwright uses its Chromium build and falls back to
  installed Chrome if the executable is missing.

Both use Asia/Manila midnight boundaries. Each completed request appears once
with all assigned personnel, including those later deactivated. Anonymous
entries omit reporter details and free text. The requestor signature stays
blank for signing. The V1 archive under reference/ is outside the runtime.

## Database setup

Review the [design](docs/EVSU_Maintenance_V2_Database_Design.md) and
[approved SQL](docs/EVSU_Maintenance_V2_Schema.sql). The setup script creates
the schema from SQLAlchemy metadata. Running the SQL separately is unnecessary.

1. In PostgreSQL, create a fresh empty database named `evsu_maintenance_v2`
   owned by a dedicated V2 role with permission to create tables in public.
   Keep the V1 server settings, database and uploads separate.
2. Set `V2_DB_HOST`, `V2_DB_PORT`, `V2_DB_USER` and `V2_DB_PASSWORD` in the
   local ignored `.env`. Process environment variables take precedence.
3. Before first initialization, set all three `V2_BOOTSTRAP_ADMIN_*` values.
   Use a valid email address, full name and strong password within bcrypt's
   72-byte limit. Missing values skip admin creation. Setup does not bootstrap
   on reruns, so check these settings before initializing an empty database.

Run `.\.venv\Scripts\python.exe setup_database.py`. Setup verifies the
connected database name. On an empty database it creates tables, locations and
the optional admin in one transaction. Remove bootstrap credentials afterward.
On reruns, setup checks the V2 table and column names and inserts only missing predefined locations. Existing IDs and inactive flags are preserved. It skips admin bootstrap and schema creation. Startup never creates accounts or resets passwords.

After startup, sign in as the Maintenance Secretary and add departments in
Campus management before inviting secretaries. Add workers in Personnel.

## Known limitations

- Health checks confirm application availability without testing database or SMTP access.
- The signup email format is limited to two alphabetic names separated by a dot.
- Public tracking codes are bearer credentials. Lost anonymous codes cannot
  be recovered through an account. Free text and photos may contain identifying
  details despite the warning. Photos are validated but metadata is not stripped.
- Rate limits are per process. Dashboard lists load all result pages.
- Setup compares existing table and column names only. It does not repair schema drift.
  See the [verification record](docs/VERIFICATION.md) for untested deployment scenarios.

## Portability

Copy this entire project directory including hidden templates and the uploads
placeholder. Recreate the virtual environment and local settings at the destination.
Keep credentials and uploaded files private. Uploads are not served by FastAPI.
