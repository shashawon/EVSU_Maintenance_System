"""Configuration for the isolated V2 PostgreSQL database."""

import os
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy.engine import URL


PROJECT_ROOT = Path(__file__).resolve().parent.parent
UPLOAD_DIR = PROJECT_ROOT / "uploads"
load_dotenv(PROJECT_ROOT / ".env", interpolate=False)

V2_DATABASE_NAME = "evsu_maintenance_v2"
DATABASE_URL = URL.create(
    "postgresql+psycopg2",
    username=os.getenv("V2_DB_USER", ""),
    password=os.getenv("V2_DB_PASSWORD", ""),
    host=os.getenv("V2_DB_HOST", "localhost"),
    port=int(os.getenv("V2_DB_PORT", "5432")),
    database=V2_DATABASE_NAME,
)
