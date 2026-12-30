"""SQLAlchemy database connection and session management.

Uses SQLite for local development and is structured for seamless migration
to PostgreSQL by changing DATABASE_URL in environment configuration.
"""

from __future__ import annotations

from collections.abc import Generator
from pathlib import Path

from sqlalchemy import Engine, create_engine, event, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from backend.config import Settings, get_settings


class Base(DeclarativeBase):
    """Base class for all SQLAlchemy ORM models."""


def _ensure_sqlite_directory(database_url: str) -> None:
    """Create parent directory for file-based SQLite databases if missing."""
    prefix = "sqlite:///"
    if database_url.startswith(prefix) and ":memory:" not in database_url:
        db_path = Path(database_url[len(prefix):])
        if not db_path.is_absolute():
            db_path = Path.cwd() / db_path
        db_path.parent.mkdir(parents=True, exist_ok=True)


def create_db_engine(database_url: str) -> Engine:
    """Build a SQLAlchemy engine compatible with SQLite and PostgreSQL."""
    is_sqlite = database_url.lower().startswith("sqlite")
    connect_args: dict[str, object] = {}

    if is_sqlite:
        _ensure_sqlite_directory(database_url)
        connect_args["check_same_thread"] = False

    engine = create_engine(
        database_url,
        connect_args=connect_args,
        pool_pre_ping=True,
        future=True,
    )

    if is_sqlite:
        @event.listens_for(engine, "connect")
        def _set_sqlite_pragmas(dbapi_connection, _connection_record) -> None:
            cursor = dbapi_connection.cursor()
            # Enable foreign key constraints so ON DELETE CASCADE works in SQLite
            cursor.execute("PRAGMA foreign_keys=ON;")
            cursor.close()

    return engine


_settings: Settings = get_settings()
engine: Engine = create_db_engine(_settings.database_url)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def init_db(target_engine: Engine | None = None) -> None:
    """Create database tables if they do not exist.

    Note: Future production upgrades using PostgreSQL should run Alembic
    migrations instead of relying on create_all().
    """
    from backend import models  # noqa: F401 - ensures models are registered

    Base.metadata.create_all(bind=target_engine or engine)


def check_db_connection(target_engine: Engine | None = None) -> bool:
    """Run a lightweight query to verify database connectivity."""
    try:
        with (target_engine or engine).connect() as connection:
            connection.execute(text("SELECT 1"))
        return True
    except Exception:
        return False


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency yielding a scoped SQLAlchemy session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
