import os
from logging.config import fileConfig

from sqlalchemy import engine_from_config, pool, text

from alembic import context

from backend.config import resolve_and_verify_alembic_database_url, settings


# this is the Alembic Config object, which provides
# access to the values within the .ini file in use.
config = context.config

# Validate and cross-check the database target BEFORE importing application
# database modules so no unsafe or unnecessary engine initialization occurs.
resolved_database_url = resolve_and_verify_alembic_database_url(
    config_url=config.get_main_option("sqlalchemy.url"),
    settings_url=settings.DATABASE_URL,
    env_url=os.environ.get("DATABASE_URL"),
)

# Escape '%' for ConfigParser interpolation (e.g., percent-encoded PostgreSQL passwords).
config.set_main_option(
    "sqlalchemy.url",
    resolved_database_url.replace("%", "%%"),
)

from backend.database.connection import Base  # noqa: E402
from backend.database.models import UserDB, VideoJobDB  # noqa: E402, F401

# Interpret the config file for Python logging.
# This line sets up loggers basically.
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata

# other values from the config, defined by the needs of env.py,
# can be acquired:
# my_important_option = config.get_main_option("my_important_option")
# ... etc.


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode.

    This configures the context with just a URL
    and not an Engine, though an Engine is acceptable
    here as well.  By skipping the Engine creation
    we don't even need a DBAPI to be available.

    Calls to context.execute() here emit the given string to the
    script output.

    """
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations in 'online' mode.

    In this scenario we need to create an Engine
    and associate a connection with the context.

    """
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        context.configure(
            connection=connection, target_metadata=target_metadata
        )

        with context.begin_transaction():
            if connection.dialect.name == "postgresql":
                connection.execute(
                    text(
                        "CREATE TABLE IF NOT EXISTS alembic_version ("
                        "version_num VARCHAR(128) NOT NULL, "
                        "CONSTRAINT alembic_version_pkc PRIMARY KEY (version_num)"
                        ")"
                    )
                )
                connection.execute(
                    text(
                        "ALTER TABLE alembic_version "
                        "ALTER COLUMN version_num TYPE VARCHAR(128)"
                    )
                )
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
