"""Urban ATC API application entry point: `uvicorn app.main:app --reload`."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import root
from app.api.v1.router import api_router
from app.core.config import Settings, get_settings
from app.core.exceptions import register_exception_handlers
from app.core.logging import configure_logging, get_logger
from app.db.session import Database
from app.schemas.common import ErrorResponse

logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings: Settings = app.state.settings
    logger.info(
        "Application starting",
        extra={"environment": settings.ENVIRONMENT, "version": settings.APP_VERSION},
    )
    database: Database | None = app.state.database
    if database is None:
        logger.warning("DATABASE_URL is not set; database features are unavailable")
    else:
        url = settings.database_url_parts
        # Host and database name only, never the credentials.
        logger.info(
            "Database configured",
            extra={"db_host": url.host if url else None, "db_name": url.database if url else None},
        )
    yield
    if database is not None:
        database.dispose()
    logger.info("Application stopped")


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.LOG_LEVEL, json_output=settings.ENVIRONMENT != "development")

    app = FastAPI(
        title=settings.APP_NAME,
        description=settings.APP_DESCRIPTION,
        version=settings.APP_VERSION,
        debug=settings.DEBUG,
        lifespan=lifespan,
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
        responses={
            404: {"model": ErrorResponse, "description": "Not found"},
            500: {"model": ErrorResponse, "description": "Internal error"},
        },
    )
    app.state.settings = settings
    # The engine connects lazily, so the app starts even when the database is down.
    app.state.database = Database.from_settings(settings) if settings.DATABASE_URL else None

    if settings.CORS_ORIGINS:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.CORS_ORIGINS,
            allow_credentials="*" not in settings.CORS_ORIGINS,
            allow_methods=["*"],
            allow_headers=["*"],
        )

    register_exception_handlers(app)
    app.include_router(root.router)
    app.include_router(api_router, prefix=settings.API_V1_PREFIX)
    return app


app = create_app()
