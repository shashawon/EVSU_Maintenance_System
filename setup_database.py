"""Create the configured PostgreSQL database and its application tables."""

import os

import psycopg2
from dotenv import load_dotenv
from psycopg2 import sql
from sqlalchemy import create_engine
from sqlalchemy.engine import URL


def main() -> None:
    load_dotenv()

    user = os.getenv("DB_USER", "postgres")
    password = os.getenv("DB_PASSWORD", "")
    host = os.getenv("DB_HOST", "localhost")
    port = int(os.getenv("DB_PORT", "5432"))
    database = os.getenv("DB_NAME", "evsu_maintenance_db")

    # Connect to PostgreSQL's default maintenance database to create the app DB.
    connection = psycopg2.connect(
        dbname="postgres", user=user, password=password, host=host, port=port
    )
    try:
        # CREATE DATABASE must run outside a transaction block.
        connection.autocommit = True
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1 FROM pg_database WHERE datname = %s", (database,))
            if cursor.fetchone() is None:
                cursor.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database)))
                print(f"Created database: {database}")
            else:
                print(f"Database already exists: {database}")
    finally:
        connection.close()

    database_url = URL.create(
        "postgresql+psycopg2",
        username=user,
        password=password,
        host=host,
        port=port,
        database=database,
    )
    engine = create_engine(database_url, pool_pre_ping=True)
    try:
        # Import models so SQLAlchemy registers every table before create_all.
        from app.database import Base
        from app import models  # noqa: F401

        Base.metadata.create_all(bind=engine)
        print("Application tables are ready.")
    finally:
        engine.dispose()


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print(f"Database setup failed: {error}")
        raise SystemExit(1)
