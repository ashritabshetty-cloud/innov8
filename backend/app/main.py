import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from app.api.endpoints import intelligent_scheduler as scheduler_endpoint
from app.api.endpoints import predictions as predictions_endpoint
from app.api.router import api_router
from app.core.config import get_settings
from app.core.exceptions import register_exception_handlers
from app.core.logging import logger
from app.database.seed import ensure_seed_data
from app.database.session import SessionLocal, engine
from app.database.base import Base
from app.services.ingestion.data_ingestion import ensure_data_sources_registered
from app.services.ingestion.data_scheduler import ingestion_scheduler
import app.models  # noqa: F401 - register ORM metadata


@asynccontextmanager
async def lifespan(_: FastAPI):
    settings = get_settings()
    logger.info("Starting %s (%s)", settings.APP_NAME, settings.APP_ENV)
    if os.environ.get("GREENSCHED_SKIP_STARTUP_SEED") != "1":
        try:
            if engine.dialect.name == "sqlite":
                # SQLite local-demo mode uses SQLAlchemy metadata instead of PostgreSQL migrations.
                Base.metadata.create_all(bind=engine)
            with SessionLocal() as db:
                ensure_seed_data(db)
                ensure_data_sources_registered(db)
            logger.info("Database schema verified and seed data ready.")
            ingestion_scheduler.start()
        except Exception as exc:
            logger.error("Startup database initialization failed: %s", exc)
            raise
    yield
    await ingestion_scheduler.stop()
    logger.info("Shutting down %s", settings.APP_NAME)


def create_app() -> FastAPI:
    settings = get_settings()

    app = FastAPI(
        title=settings.APP_NAME,
        version=settings.APP_VERSION,
        description=(
            "Carbon-aware workload scheduling platform for Indian data centres. "
            "Combines XGBoost/Scikit-learn grid carbon forecasting, multi-constraint optimization, "
            "PostgreSQL persistence, and SimPy discrete-event cluster simulation."
        ),
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def log_requests(request: Request, call_next):
        response = await call_next(request)
        logger.info("%s %s -> %s", request.method, request.url.path, response.status_code)
        return response

    register_exception_handlers(app)
    app.include_router(api_router, prefix=settings.API_V1_PREFIX)
    # Expose /api/predictions/* and /api/scheduler/* routes directly as requested
    app.include_router(predictions_endpoint.router, prefix="/api")
    app.include_router(scheduler_endpoint.router, prefix="/api")
    return app


app = create_app()
