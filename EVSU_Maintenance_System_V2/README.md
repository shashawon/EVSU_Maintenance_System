# EVSU Maintenance System V2

Open this directory as the project root. Python 3.10 or newer is required.
The database foundation includes a FastAPI health endpoint and offline schema tests.

## Run locally in PowerShell

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -m uvicorn app.main:app
```

Open http://127.0.0.1:8000/api/health to check the process. Startup and the
six tests work without a database or credentials. Health does not check PostgreSQL.

## Database setup

Review the [design](docs/EVSU_Maintenance_V2_Database_Design.md) and
[approved SQL](docs/EVSU_Maintenance_V2_Schema.sql). The setup script creates
the schema from SQLAlchemy metadata. Running the SQL separately is unnecessary.

Only after provisioning a fresh empty PostgreSQL database named
`evsu_maintenance_v2`, copy `.env.example` to `.env` and fill in the connection
settings for that database. Environment variables take precedence. Configure
all three bootstrap values to create a verified active maintenance secretary
during initialization. Leave them blank to skip creation.

Run `.\.venv\Scripts\python.exe setup_database.py` once. Setup verifies the
connected database and refuses existing user relations. It creates tables and
the optional admin in one transaction. Remove bootstrap credentials afterward.
Startup never creates accounts or resets passwords.

## Portability

Copy this entire project directory including hidden templates and the uploads
placeholder. Recreate the virtual environment and local settings at the destination.
Keep credentials and uploaded files private. Uploads are not served by FastAPI.
