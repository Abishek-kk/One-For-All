"""Engine, session factory and the FastAPI session dependency.

`create_app` builds one `Database` per application and keeps it on `app.state.database`. Nothing
connects at startup: the pool opens connections on first use, so the API starts (and reports
"not ready") even when PostgreSQL is down.
"""

from collections.abc import Iterator
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.core.exceptions import DatabaseNotConfiguredError


@dataclass(frozen=True)
class Database:
    engine: Engine
    session_factory: sessionmaker[Session]

    @classmethod
    def from_settings(cls, settings: Settings) -> "Database":
        if settings.DATABASE_URL is None:
            raise DatabaseNotConfiguredError()
        engine = create_engine(
            settings.DATABASE_URL.get_secret_value(),
            pool_size=settings.DATABASE_POOL_SIZE,
            max_overflow=settings.DATABASE_MAX_OVERFLOW,
            pool_timeout=settings.DATABASE_POOL_TIMEOUT,
            pool_recycle=settings.DATABASE_POOL_RECYCLE,
            # Test each pooled connection before use, so a restarted database is picked up.
            pool_pre_ping=True,
            # Keep bound parameter values out of exception messages and logs.
            hide_parameters=True,
            connect_args={
                "connect_timeout": settings.DATABASE_CONNECT_TIMEOUT,
                "application_name": "urban-atc-api",
                # Timestamps are stored as timestamptz; read them back in UTC.
                "options": "-c timezone=UTC",
            },
        )
        session_factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
        return cls(engine=engine, session_factory=session_factory)

    def ping(self) -> None:
        """Run `SELECT 1` on a real connection. Raises SQLAlchemyError if it fails."""
        with self.engine.connect() as connection:
            connection.execute(text("SELECT 1")).scalar_one()

    def dispose(self) -> None:
        self.engine.dispose()


def get_database(request: Request) -> Database | None:
    """The app's database, or None when DATABASE_URL is not set."""
    return request.app.state.database


def get_db(request: Request) -> Iterator[Session]:
    """One session per request. Closing it returns the connection to the pool and rolls back
    anything not committed, including after an error."""
    database = get_database(request)
    if database is None:
        raise DatabaseNotConfiguredError()
    with database.session_factory() as session:
        yield session


DatabaseDep = Annotated[Database | None, Depends(get_database)]
DbSession = Annotated[Session, Depends(get_db)]
