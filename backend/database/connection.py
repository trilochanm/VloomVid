import os
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase
from sqlalchemy.orm import sessionmaker

from backend.config import (
    DatabaseConfigurationError,
    canonical_database_comparison_key,
    is_protected_sqlite_path,
    resolve_database_url,
    settings,
)


class Base(DeclarativeBase):
    """
    Base class for all SQLAlchemy database models.
    """

    pass


def _resolve_active_database_url(*, allow_memory: bool = True) -> str:
    """Resolve and cross-check the active environment and settings DATABASE_URL."""
    env_raw = os.environ.get("DATABASE_URL")
    settings_raw = settings.DATABASE_URL

    if env_raw is not None:
        if not env_raw.strip():
            raise DatabaseConfigurationError(
                "DATABASE_URL environment variable is set but empty. "
                "Provide an explicit non-protected database URL."
            )
        resolved_env = resolve_database_url(env_raw, allow_memory=allow_memory)
        if (settings_raw or "").strip():
            resolved_settings = resolve_database_url(
                settings_raw, allow_memory=allow_memory
            )
            if canonical_database_comparison_key(
                resolved_env
            ) != canonical_database_comparison_key(resolved_settings):
                raise DatabaseConfigurationError(
                    "Database target mismatch between environment DATABASE_URL "
                    f"({resolved_env}) and application settings.DATABASE_URL "
                    f"({resolved_settings})."
                )
        return resolved_env

    return resolve_database_url(settings_raw, allow_memory=allow_memory)


def build_engine(database_url: str | None = None, *, allow_memory: bool = True):
    """
    Build an engine from the configured database URL.

    The URL is validated and canonicalized (resolving relative SQLite paths to
    absolute paths and rejecting protected databases) before creating an engine.
    """

    if database_url is None:
        url = _resolve_active_database_url(allow_memory=allow_memory)
    else:
        url = resolve_database_url(database_url, allow_memory=allow_memory)

    engine_kwargs = {
        "future": True,
        "pool_pre_ping": True,
    }

    if url.startswith("sqlite"):
        engine_kwargs["connect_args"] = {"check_same_thread": False}

    return create_engine(url, **engine_kwargs)


# Lazily initialized on first database use; importing this module never creates an engine.
DATABASE_URL: str = ""
engine = None
_engine_url: str = ""
_bound_sessionmaker = None
_bound_sessionmaker_engine = None


def _create_sessionmaker(bound_engine):
    return sessionmaker(
        bind=bound_engine,
        autoflush=False,
        autocommit=False,
    )


def _validate_external_engine(external_engine) -> None:
    """Reject externally injected engines that point to a protected SQLite path."""
    url = getattr(external_engine, "url", None)
    if url is None:
        return
    if url.get_backend_name() == "sqlite":
        db_name = url.database
        if db_name and db_name != ":memory:":
            candidate = Path(db_name).expanduser()
            if is_protected_sqlite_path(candidate):
                raise DatabaseConfigurationError(
                    f"Refusing to use engine targeting protected database path: {candidate.resolve()}."
                )


def reset_engine() -> None:
    """Dispose the cached engine (if any) and reset module engine/sessionmaker state."""
    global DATABASE_URL, engine, _engine_url, _bound_sessionmaker, _bound_sessionmaker_engine
    current = engine
    engine = None
    DATABASE_URL = ""
    _engine_url = ""
    _bound_sessionmaker = None
    _bound_sessionmaker_engine = None
    if current is not None:
        current.dispose()


def _ensure_engine():
    global DATABASE_URL, engine, _engine_url, _bound_sessionmaker, _bound_sessionmaker_engine

    # Preserve compatibility when an external caller/test explicitly injects a
    # custom engine onto this module, while still blocking protected SQLite paths
    # and keeping _bound_sessionmaker synchronized.
    if engine is not None and engine is not _bound_sessionmaker_engine:
        _validate_external_engine(engine)
        _bound_sessionmaker = _create_sessionmaker(engine)
        _bound_sessionmaker_engine = engine
        return engine

    resolved_url = _resolve_active_database_url(allow_memory=True)

    if engine is not None:
        if canonical_database_comparison_key(
            _engine_url
        ) != canonical_database_comparison_key(resolved_url):
            raise DatabaseConfigurationError(
                "DATABASE_URL changed after the database engine was initialized "
                f"(initialized: {_engine_url}, current: {resolved_url}). "
                "Call reset_engine() explicitly before switching database targets."
            )
        if _bound_sessionmaker is None or _bound_sessionmaker_engine is not engine:
            _bound_sessionmaker = _create_sessionmaker(engine)
            _bound_sessionmaker_engine = engine
        return engine

    new_engine = build_engine(resolved_url, allow_memory=True)
    engine = new_engine
    _engine_url = resolved_url
    DATABASE_URL = resolved_url
    _bound_sessionmaker = _create_sessionmaker(engine)
    _bound_sessionmaker_engine = engine
    return engine


def get_engine():
    """Return the validated, lazily initialized SQLAlchemy engine."""
    return _ensure_engine()


def SessionLocal():
    """
    Create a new SQLAlchemy session bound to the validated application engine.

    Fails safely if DATABASE_URL has not been explicitly configured or has
    drifted after initialization.
    """
    _ensure_engine()
    return _bound_sessionmaker()


def get_db():
    """
    Create and manage a database session.

    The request transaction is committed only when the
    request completes successfully. Any exception rolls
    the transaction back.
    """

    db = SessionLocal()

    try:
        yield db
        db.commit()

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


def init_db():
    """
    Create all database tables.
    """

    # Import models so SQLAlchemy knows about them.
    from backend.database.models import UserDB, VideoJobDB  # noqa: F401

    Base.metadata.create_all(
        bind=_ensure_engine()
    )