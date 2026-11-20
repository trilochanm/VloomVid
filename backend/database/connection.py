from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase
from sqlalchemy.orm import sessionmaker

from backend.config import settings


class Base(DeclarativeBase):
    """
    Base class for all SQLAlchemy database models.
    """

    pass


def build_engine():
    """
    Build an engine from the configured database URL.

    The URL is sourced from environment variables via settings, and the
    connection remains compatible with local SQLite development while also
    supporting PostgreSQL deployments.
    """

    url = settings.DATABASE_URL
    engine_kwargs = {
        "future": True,
        "pool_pre_ping": True,
    }

    if url.startswith("sqlite"):
        engine_kwargs["connect_args"] = {"check_same_thread": False}

    return create_engine(url, **engine_kwargs)


DATABASE_URL = settings.DATABASE_URL
engine = build_engine()


SessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
    autocommit=False,
)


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
    from backend.database.models import UserDB, VideoJobDB

    Base.metadata.create_all(
        bind=engine
    )