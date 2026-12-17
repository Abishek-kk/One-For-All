"""Alembic migration environment.

The database URL comes from the application settings (DATABASE_URL), and model metadata from
`app.models`, so migrations always match the app's configuration. Running a migration fails with
a clear message when DATABASE_URL is not set.

Programmatic use (tests) can pass, through `Config.attributes`:
  - "connection": an open SQLAlchemy connection to migrate, instead of DATABASE_URL
  - "database_url": the URL to render SQL for in offline (--sql) mode
  - "configure_logger": False to leave the caller's logging configuration alone
"""

from logging.config import fileConfig

from sqlalchemy import Connection, engine_from_config, pool

from alembic import context
from app.core.config import get_settings
from app.models import Base

config = context.config

if config.config_file_name is not None and config.attributes.get("configure_logger", True):
    fileConfig(config.config_file_name, disable_existing_loggers=False)

target_metadata = Base.metadata

# Tables owned by PostGIS itself. Autogenerate must never try to drop or alter them.
POSTGIS_TABLES = frozenset({"spatial_ref_sys"})


def include_name(name: str | None, type_: str, parent_names: object) -> bool:
    return not (type_ == "table" and name in POSTGIS_TABLES)


def _database_url() -> str:
    if url := config.attributes.get("database_url"):
        return url
    setting = get_settings().DATABASE_URL
    if setting is None or not setting.get_secret_value():
        raise RuntimeError("DATABASE_URL is not set. Add it to the environment or backend/.env.")
    return setting.get_secret_value()


def run_migrations_offline() -> None:
    """Emit SQL to stdout without connecting to a database."""
    context.configure(
        url=_database_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
        include_name=include_name,
    )
    with context.begin_transaction():
        context.run_migrations()


def _run_on(connection: Connection) -> None:
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        compare_type=True,
        include_name=include_name,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Connect to the database and apply migrations."""
    if (connection := config.attributes.get("connection")) is not None:
        _run_on(connection)
        return

    section = config.get_section(config.config_ini_section, {})
    section["sqlalchemy.url"] = _database_url()
    connectable = engine_from_config(section, prefix="sqlalchemy.", poolclass=pool.NullPool)
    with connectable.connect() as connection:
        _run_on(connection)


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
