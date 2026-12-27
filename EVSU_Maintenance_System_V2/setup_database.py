"""Initialize the approved schema in a fresh, already-created V2 database."""

import os

from passlib.context import CryptContext
from sqlalchemy import select

from app.database import engine
from sqlalchemy.orm import Session

from app.config import DATABASE_URL, V2_DATABASE_NAME
from app.models import Base, User


PASSWORD_CONTEXT = CryptContext(schemes=["bcrypt"], deprecated="auto")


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
            if occupied:
                raise RuntimeError("Setup requires an empty V2 database")
            connection.exec_driver_sql("SET LOCAL search_path TO public")
            Base.metadata.create_all(connection, checkfirst=False)
            with Session(connection) as session, session.begin():
                result = bootstrap_admin(session)
        print(f"V2 database ready, bootstrap admin {result}.")
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
