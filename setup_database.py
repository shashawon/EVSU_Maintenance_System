"""Initialize a fresh V2 database or supply missing predefined locations."""

import os

from passlib.context import CryptContext
from sqlalchemy import inspect, select
from sqlalchemy.dialects.postgresql import insert

from app.database import engine
from sqlalchemy.orm import Session

from app.config import DATABASE_URL, V2_DATABASE_NAME
from app.models import Base, Location, User


PASSWORD_CONTEXT = CryptContext(schemes=["bcrypt"], deprecated="auto")

LOCATIONS = (
    "Administration Building",
    "Registrar & Student Services",
    "Computer Studies / IT Building",
    "Engineering & Technology Buildings",
    "Education, Arts & Sciences Buildings",
    "Business, Entrepreneurship & Hospitality Buildings",
    "Campus Library / LRC",
    "Clinic / Health Services Unit",
    "Covered Court / Gymnasium",
    "AVR / Multi-Purpose Hall",
    "Campus Canteen, Grounds & Utilities",
    "Luna Campus",
)


def seed_locations(session):
    existing = set(session.scalars(select(Location.name)))
    missing = [{"name": name} for name in LOCATIONS if name not in existing]
    if missing:
        session.execute(insert(Location).values(missing).on_conflict_do_nothing(
            index_elements=[Location.name]
        ))


def check_existing_schema(connection):
    inspector = inspect(connection)
    schema = "public" if connection.dialect.name == "postgresql" else None
    if set(inspector.get_table_names(schema=schema)) != set(Base.metadata.tables):
        raise RuntimeError("Unexpected V2 tables. Refusing setup.")
    for name, table in Base.metadata.tables.items():
        columns = inspector.get_columns(name, schema=schema)
        if {col["name"] for col in columns} != set(table.columns.keys()):
            raise RuntimeError(f"Unexpected columns in {name}. Refusing setup.")


def bootstrap_admin(session: Session) -> str:
    """Create the configured admin once; never mutate an existing account."""
    email = os.getenv("V2_BOOTSTRAP_ADMIN_EMAIL", "").strip().lower()
    password = os.getenv("V2_BOOTSTRAP_ADMIN_PASSWORD", "")
    full_name = os.getenv("V2_BOOTSTRAP_ADMIN_FULL_NAME", "").strip()
    if not (email and password and full_name):
        return "skipped: explicit V2 bootstrap credentials are not configured"

    existing = session.scalar(select(User).where(User.email == email))
    if existing:
        if existing.role != "maintenance_secretary" or existing.department_id is not None:
            raise RuntimeError("Configured bootstrap email belongs to a non-admin V2 account")
        return "unchanged: configured admin account already exists"

    session.add(
        User(
            full_name=full_name,
            email=email,
            password_hash=PASSWORD_CONTEXT.hash(password),
            role="maintenance_secretary",
            department_id=None,
            is_verified=True,
            is_active=True,
        )
    )
    session.flush()
    return "created: configured V2 maintenance secretary"


def main() -> None:
    if DATABASE_URL.database != V2_DATABASE_NAME:
        raise RuntimeError("Refusing setup: configured database is not the V2 database")

    if not DATABASE_URL.username:
        raise RuntimeError("Configure V2_DB_USER before setup")

    try:
        with engine.begin() as connection:
            target = connection.exec_driver_sql("SELECT current_database()").scalar_one()
            if target != V2_DATABASE_NAME:
                raise RuntimeError("Refusing setup on an unexpected database")

            occupied = connection.exec_driver_sql("""
                SELECT EXISTS (
                    SELECT 1 FROM pg_catalog.pg_class c
                    JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
                    WHERE n.nspname !~ '^pg_' AND n.nspname <> 'information_schema'
                )
            """).scalar_one()
            connection.exec_driver_sql("SET LOCAL search_path TO public")
            if occupied:
                check_existing_schema(connection)
            else:
                Base.metadata.create_all(connection, checkfirst=False)
            with Session(connection) as session, session.begin():
                seed_locations(session)
                result = "skipped on rerun" if occupied else bootstrap_admin(session)
        print(f"V2 database ready, bootstrap admin {result}.")
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
