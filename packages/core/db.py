from __future__ import annotations

from collections.abc import Generator
from contextlib import contextmanager

from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from packages.core.config import get_settings
from packages.core.logging import get_logger
from packages.core.models import Base

logger = get_logger(__name__)

_engine: Engine | None = None
_SessionLocal: sessionmaker[Session] | None = None


def normalize_database_url(database_url: str) -> str:
    """Normalize managed PaaS Postgres URLs (`postgres://`, `postgresql://`) to psycopg v3."""
    url = (database_url or "").strip()
    if url.startswith("postgres://"):
        return "postgresql+psycopg://" + url[len("postgres://") :]
    if url.startswith("postgresql://"):
        return "postgresql+psycopg://" + url[len("postgresql://") :]
    return url


def build_engine(database_url: str | None = None) -> Engine:
    settings = get_settings()
    url = normalize_database_url(database_url or settings.database_url)
    connect_args: dict = {}
    engine_kwargs: dict = {"pool_pre_ping": True, "future": True}
    if url.startswith("sqlite"):
        connect_args = {"check_same_thread": False}
    else:
        connect_args = {"connect_timeout": 10}
        engine_kwargs.update(
            {
                "pool_size": settings.db_pool_size,
                "max_overflow": settings.db_max_overflow,
                "pool_recycle": settings.db_pool_recycle_seconds,
            }
        )
    engine = create_engine(url, connect_args=connect_args, **engine_kwargs)

    if url.startswith("sqlite"):
        @event.listens_for(engine, "connect")
        def _set_sqlite_pragma(dbapi_connection, _connection_record):
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.execute("PRAGMA journal_mode=WAL")
            cursor.close()

    return engine


def get_engine() -> Engine:
    global _engine, _SessionLocal
    if _engine is None:
        _engine = build_engine()
        _SessionLocal = sessionmaker(bind=_engine, autoflush=False, autocommit=False, expire_on_commit=False)
    return _engine


def reset_engine(database_url: str | None = None) -> Engine:
    """Reconfigure global DB engine (used in tests or runtime config changes)."""
    global _engine, _SessionLocal
    if _engine is not None:
        _engine.dispose()
    _engine = build_engine(database_url)
    _SessionLocal = sessionmaker(bind=_engine, autoflush=False, autocommit=False, expire_on_commit=False)
    return _engine


def get_session_factory() -> sessionmaker[Session]:
    if _SessionLocal is None:
        get_engine()
    assert _SessionLocal is not None
    return _SessionLocal


def _ensure_additive_columns(engine: Engine) -> None:
    """Safely add newly introduced nullable/defaulted columns on existing SQLite/Postgres DBs."""
    inspector = inspect(engine)
    table_names = set(inspector.get_table_names())
    is_pg = engine.dialect.name == "postgresql"
    dt_type = "TIMESTAMPTZ" if is_pg else "DATETIME"

    migrations: dict[str, list[tuple[str, str]]] = {
        "notifications": [
            ("acknowledged_at", dt_type),
            ("acknowledged_by_type", "VARCHAR(32)"),
        ],
        "desktop_devices": [
            ("platform", "VARCHAR(32) NOT NULL DEFAULT 'unknown'"),
            ("token_expires_at", dt_type),
            ("revoked_at", dt_type),
        ],
    }

    with engine.begin() as conn:
        for table, cols in migrations.items():
            if table not in table_names:
                continue
            existing = {c["name"] for c in inspector.get_columns(table)}
            for col_name, col_ddl in cols:
                if col_name not in existing:
                    conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {col_name} {col_ddl}"))
        if "notifications" in table_names:
            conn.execute(
                text(
                    "CREATE INDEX IF NOT EXISTS ix_notifications_acknowledged_at "
                    "ON notifications (acknowledged_at)"
                )
            )


def init_db() -> None:
    settings = get_settings()
    engine = get_engine()
    if engine.dialect.name == "postgresql" and settings.enable_pgvector:
        with engine.begin() as conn:
            conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
    if not settings.should_auto_create_tables:
        logger.info(
            "db_auto_create_skipped",
            env=settings.env,
            hint="Run Alembic migrations (`alembic -c migrations/postgres/alembic.ini upgrade head`) before starting API.",
        )
        return
    Base.metadata.create_all(bind=engine)
    _ensure_additive_columns(engine)


def get_db() -> Generator[Session, None, None]:
    session = get_session_factory()()
    try:
        yield session
    finally:
        session.close()


@contextmanager
def db_session() -> Generator[Session, None, None]:
    session = get_session_factory()()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
