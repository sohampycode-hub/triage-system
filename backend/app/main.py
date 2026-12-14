from contextlib import asynccontextmanager
import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.auth import router as auth_router
from app.api.external import router as external_router
from app.api.health import router as health_router
from app.api.operations import router as operations_router
from app.api.triage import router as triage_router
from app.core.config import settings
from app.core.database import AsyncSessionLocal  # <-- check session name
from app.middleware.audit_middleware import AuditTrailMiddleware
from app.services.triage_service import rehydrate_queue_from_db, runtime_state

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_: FastAPI):
    try:
        async with AsyncSessionLocal() as db:  # <-- check session name
            restored = await rehydrate_queue_from_db(db)
            logger.info("Rehydrated %s waiting patients into triage max-heap.", restored)
    except Exception:
        logger.exception("Failed to rehydrate triage queue from database on startup.")

    runtime_state.aging_runner.start()
    try:
        yield
    finally:
        await runtime_state.aging_runner.stop()


def create_app() -> FastAPI:
    app = FastAPI(
        title=settings.APP_NAME,
        version="0.18.0",
        docs_url="/docs",
        redoc_url="/redoc",
        lifespan=lifespan,
    )

    app.add_middleware(AuditTrailMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(health_router, prefix=settings.API_V1_PREFIX)
    app.include_router(auth_router, prefix=settings.API_V1_PREFIX)
    app.include_router(external_router, prefix=settings.API_V1_PREFIX)
    app.include_router(triage_router, prefix=settings.API_V1_PREFIX)
    app.include_router(operations_router, prefix=settings.API_V1_PREFIX)
    return app


app = create_app()