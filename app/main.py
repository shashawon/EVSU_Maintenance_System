"""Application startup performs no database operations."""

from pathlib import Path

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app import accounts, auth, directory, reports, requests, wrf

app = FastAPI(title="EVSU Maintenance System V2", version="2.0.0")
app.include_router(auth.router)
app.include_router(accounts.router)
app.include_router(requests.router)
app.include_router(directory.router)
app.include_router(reports.router)
app.include_router(wrf.router)
app.get("/locations", tags=["Locations"])(requests.active_locations)
static = Path(__file__).parent / "static"
app.mount("/static", StaticFiles(directory=static), name="static")


@app.get("/", include_in_schema=False)
def home():
    return FileResponse(static / "index.html")


@app.exception_handler(RequestValidationError)
async def invalid_input(request, error):
    # Default validation details may include passwords or verification codes.
    return JSONResponse(status_code=422, content={
        "detail": [{"loc": item["loc"], "msg": item["msg"]} for item in error.errors()]
    })


@app.get("/api/health")
def health():
    return {"status": "success", "application": app.title}
