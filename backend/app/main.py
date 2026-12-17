"""Urban ATC API application entry point: `uvicorn app.main:app --reload`."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import root
from app.api.v1.router import api_router
from app.auth.firebase import build_token_verifier
from app.core.config import Settings, get_settings
from app.core.exceptions import register_exception_handlers
from app.core.logging import configure_logging, get_logger
from app.db.session import Database
from app.intelligence.decision_agent import build_agent
from app.intelligence.decision_explainer import build_explainer
from app.intelligence.gemini import build_interpreter
from app.intelligence.priority_rules import PriorityConfig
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
    if app.state.token_verifier is None:
        logger.warning(
            "Firebase is not configured; protected endpoints answer 503 "
            "(set FIREBASE_PROJECT_ID and/or FIREBASE_CREDENTIALS_PATH)"
        )
    else:
        logger.info(
            "Firebase authentication configured",
            extra={"firebase_project": settings.FIREBASE_PROJECT_ID},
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
    # Firebase Admin initialises on the first verified request, never at import or startup.
    app.state.token_verifier = build_token_verifier(settings)
    # Gemini incident interpreter; None without GEMINI_API_KEY (analysis runs rule-based only).
    app.state.incident_interpreter = build_interpreter(settings)
    # The single central decision agent (UrbanATCDecisionAgent) for all four departments. Its
    # Gemini explanation step is None without GEMINI_API_KEY (decisions stay rule-based).
    app.state.decision_explainer = build_explainer(settings)
    # Its prioritisation weights and thresholds: defaults with the PRIORITY_* overrides; an
    # invalid configuration raises here, so the app does not start with it.
    app.state.decision_agent = build_agent(
        app.state.incident_interpreter,
        app.state.decision_explainer,
        PriorityConfig.from_overrides(settings.PRIORITY_WEIGHTS, settings.PRIORITY_THRESHOLDS),
    )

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
