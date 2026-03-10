"""Health check endpoints."""

import time

from fastapi import APIRouter

from app.clients.llm import llm_client
from app.clients.redis import redis_client
from app.clients.storage import storage_client
from app.clients.vector import vector_client
from app.schemas.common import (
    DependencyHealth,
    DetailedHealthStatus,
    HealthStatus,
)

router = APIRouter()


@router.get("/health", response_model=HealthStatus)
async def health():
    """Quick health check."""
    return HealthStatus(status="healthy", version="0.1.0")


@router.get("/health/detailed", response_model=DetailedHealthStatus)
async def detailed_health():
    """Detailed health check — probes all dependencies."""
    deps: dict[str, DependencyHealth] = {}

    # PostgreSQL
    try:
        from app.db.session import engine

        start = time.monotonic()
        async with engine.connect() as conn:
            await conn.execute(
                __import__("sqlalchemy").text("SELECT 1")
            )
        latency = (time.monotonic() - start) * 1000
        deps["postgres"] = DependencyHealth(status="up", latency_ms=round(latency, 1))
    except Exception as e:
        deps["postgres"] = DependencyHealth(status="down", error=str(e))

    # Redis
    start = time.monotonic()
    redis_ok = await redis_client.health_check()
    latency = (time.monotonic() - start) * 1000
    deps["redis"] = DependencyHealth(
        status="up" if redis_ok else "down",
        latency_ms=round(latency, 1) if redis_ok else None,
    )

    # Qdrant
    start = time.monotonic()
    qdrant_ok = vector_client.health_check()
    latency = (time.monotonic() - start) * 1000
    deps["qdrant"] = DependencyHealth(
        status="up" if qdrant_ok else "down",
        latency_ms=round(latency, 1) if qdrant_ok else None,
    )

    # MinIO
    start = time.monotonic()
    minio_ok = await storage_client.health_check()
    latency = (time.monotonic() - start) * 1000
    deps["minio"] = DependencyHealth(
        status="up" if minio_ok else "down",
        latency_ms=round(latency, 1) if minio_ok else None,
    )

    # LLM
    start = time.monotonic()
    llm_ok = await llm_client.health_check()
    latency = (time.monotonic() - start) * 1000
    deps["llm"] = DependencyHealth(
        status="up" if llm_ok else "down",
        latency_ms=round(latency, 1) if llm_ok else None,
    )

    overall = "healthy" if all(d.status == "up" for d in deps.values()) else "degraded"

    return DetailedHealthStatus(
        status=overall,
        version="0.1.0",
        dependencies=deps,
    )
