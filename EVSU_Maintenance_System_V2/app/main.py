"""Application startup performs no database operations."""

from fastapi import FastAPI

app = FastAPI(title="EVSU Maintenance System V2", version="2.0.0")


@app.get("/api/health")
def health():
    return {"status": "success", "application": app.title}
