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


def normalize_database_url(database_url: str) -> str:
    """Normalize cloud PostgreSQL URLs to SQLAlchemy psycopg v3 format.

    Cloud hosts (Render, Railway, Heroku, etc.) often provide `postgres://` or
    `postgresql://`. Converting those to `postgresql+psycopg://` ensures
    SQLAlchemy 2.x connects cleanly using psycopg3.
    """
    cleaned = database_url.strip()
    if cleaned.startswith("postgres://"):
        return "postgresql+psycopg://" + cleaned[len("postgres://"):]
    if cleaned.startswith("postgresql://"):
        return "postgresql+psycopg://" + cleaned[len("postgresql://"):]
    return cleaned


def create_db_engine(database_url: str) -> Engine:
    """Build a SQLAlchemy engine compatible with SQLite and PostgreSQL."""
    normalized_url = normalize_database_url(database_url)
    is_sqlite = normalized_url.lower().startswith("sqlite")
    connect_args: dict[str, object] = {}

    if is_sqlite:
        _ensure_sqlite_directory(normalized_url)
        connect_args["check_same_thread"] = False

    engine = create_engine(
        normalized_url,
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


def _ensure_schema_upgrades(target_engine: Engine) -> None:
    """Apply safe, idempotent SQLite column upgrades for pre-v1.2 databases.

    Legacy conversations without a user_id remain safely stored with user_id=NULL
    and are never visible to newly registered accounts.
    """
    if not str(target_engine.url).lower().startswith("sqlite"):
        return

    with target_engine.begin() as connection:
        rows = connection.execute(text("PRAGMA table_info(conversations)")).fetchall()
        if not rows:
            return
        column_names = {row[1] for row in rows}
        if "user_id" not in column_names:
            connection.execute(
                text(
                    "ALTER TABLE conversations ADD COLUMN user_id VARCHAR(36) "
                    "REFERENCES users(id) ON DELETE CASCADE"
                )
            )
        connection.execute(
            text("CREATE INDEX IF NOT EXISTS ix_conversations_user_id ON conversations(user_id)")
        )
        connection.execute(
            text(
                "CREATE INDEX IF NOT EXISTS ix_conversations_user_updated "
                "ON conversations(user_id, updated_at)"
            )
        )


def init_db(target_engine: Engine | None = None) -> None:
    """Create database tables and apply safe SQLite column upgrades.

    Note: Future production upgrades using PostgreSQL should run Alembic
    migrations instead of relying on create_all().
    """
    from backend import models  # noqa: F401 - ensures models are registered

    resolved_engine = target_engine or engine
    Base.metadata.create_all(bind=resolved_engine)
    _ensure_schema_upgrades(resolved_engine)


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
