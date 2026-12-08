@echo off
setlocal
cd /d "%~dp0"

if exist "venv\Scripts\python.exe" (
    set "PYTHON=venv\Scripts\python.exe"
) else (
    set "PYTHON=python"
)

if not exist ".env" (
    echo ERROR: .env file not found.
    echo Copy your environment example to .env and configure DB_USER, DB_PASSWORD, DB_HOST, DB_PORT, and DB_NAME.
    pause
    exit /b 1
)

"%PYTHON%" setup_database.py
if errorlevel 1 (
    echo.
    echo Database setup did not complete. Check that PostgreSQL is running, the credentials in .env are correct, and dependencies are installed.
    pause
    exit /b 1
)

echo.
echo Database setup complete. Starting the application...
"%PYTHON%" -m uvicorn app.main:app --reload
if errorlevel 1 (
    echo The database is ready, but the application could not start.
    pause
    exit /b 1
)

endlocal
