"""FastAPI application entry point."""

import time
from contextlib import asynccontextmanager

import structlog
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse

from app.api.v1.router import api_router
from app.clients.redis import redis_client
from app.clients.storage import storage_client
from app.clients.vector import vector_client
from app.config import settings
from app.db.session import close_db, init_db
from app.utils.exceptions import LegalRAGError
from app.utils.logging import setup_logging

logger = structlog.get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application startup and shutdown lifecycle."""
    # ── Startup ──
    setup_logging()
    logger.info("starting_application", env=settings.app_env)

    # Initialize database
    await init_db()
    logger.info("database_connected")

    # Initialize Redis (optional — rate limiting disabled if unavailable)
    try:
        await redis_client.connect()
        logger.info("redis_connected")
    except Exception as e:
        logger.warning("redis_init_failed", error=str(e))

    # Ensure Qdrant collection (optional)
    try:
        await vector_client.ensure_collection()
        logger.info("qdrant_ready")
    except Exception as e:
        logger.warning("qdrant_init_failed", error=str(e))

    # Ensure MinIO buckets (optional)
    try:
        await storage_client.ensure_buckets()
        logger.info("minio_ready")
    except Exception as e:
        logger.warning("minio_init_failed", error=str(e))

    # Preload embedding model (avoids cold-start on first request)
    try:
        from app.services.embeddings import embedding_service
        embedding_service.preload()
    except Exception as e:
        logger.warning("embedding_preload_failed", error=str(e))

    logger.info("application_ready")
    yield

    # ── Shutdown ──
    logger.info("shutting_down")
    try:
        await redis_client.disconnect()
    except Exception:
        pass
    await close_db()
    logger.info("shutdown_complete")


app = FastAPI(
    title=settings.app_name,
    version="0.1.0",
    docs_url="/api/docs" if settings.debug else None,
    redoc_url="/api/redoc" if settings.debug else None,
    openapi_url="/api/openapi.json" if settings.debug else None,
    lifespan=lifespan,
)

# ── Middleware ────────────────────────────────────────────────────────────

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"] if settings.debug else [settings.frontend_url],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Gzip compression for responses > 500 bytes
app.add_middleware(GZipMiddleware, minimum_size=500)


# Request timing middleware
@app.middleware("http")
async def add_request_timing(request: Request, call_next):
    start = time.monotonic()
    response = await call_next(request)
    duration = time.monotonic() - start
    response.headers["X-Request-Duration"] = f"{duration:.4f}"

    # Log slow requests
    if duration > 2.0:
        logger.warning(
            "slow_request",
            path=request.url.path,
            method=request.method,
            duration=round(duration, 3),
        )
    return response


# ── Exception Handlers ────────────────────────────────────────────────────


@app.exception_handler(LegalRAGError)
async def legal_rag_error_handler(request: Request, exc: LegalRAGError):
    """Handle all application-defined errors."""
    status_map = {
        "AuthenticationError": 401,
        "TokenExpiredError": 401,
        "FileValidationError": 400,
        "UnsupportedFileTypeError": 400,
        "FileTooLargeError": 413,
        "DuplicateContractError": 409,
        "ContractNotFoundError": 404,
        "ClauseNotFoundError": 404,
        "JobNotFoundError": 404,
        "LLMTimeoutError": 504,
        "LLMError": 502,
        "RetrievalUnavailableError": 503,
    }
    status_code = status_map.get(type(exc).__name__, 500)
    return JSONResponse(
        status_code=status_code,
        content={"error": type(exc).__name__, "detail": str(exc)},
    )


@app.exception_handler(Exception)
async def generic_error_handler(request: Request, exc: Exception):
    """Catch-all for unhandled exceptions."""
    logger.error(
        "unhandled_error",
        path=request.url.path,
        error=str(exc),
        exc_info=True,
    )
    return JSONResponse(
        status_code=500,
        content={"error": "InternalServerError", "detail": "An unexpected error occurred."},
    )


# ── Routes ────────────────────────────────────────────────────────────────

app.include_router(api_router, prefix="/api/v1")
