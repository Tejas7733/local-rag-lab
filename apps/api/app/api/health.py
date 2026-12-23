"""Health check endpoints."""

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel

from app.db.session import db

router = APIRouter(tags=["health"])


class HealthResponse(BaseModel):
    """Health check response model."""

    status: str
    version: str
    database: str


class DetailedHealthResponse(HealthResponse):
    """Detailed health check response with database info."""

    database_version: str | None = None
    pgvector_version: str | None = None


@router.get("/health", response_model=HealthResponse)
async def health_check() -> HealthResponse:
    """
    Basic health check endpoint.

    Returns 200 OK if the service is running.
    Does not verify database connectivity (use /health/detailed for that).
    """
    from app.core.config import settings

    return HealthResponse(
        status="ok",
        version=settings.app_version,
        database="not_checked",
    )


@router.get("/health/detailed", response_model=DetailedHealthResponse)
async def detailed_health_check() -> DetailedHealthResponse:
    """
    Detailed health check including database connectivity.

    Returns 200 OK if service and database are healthy.
    Returns 503 Service Unavailable if database is unreachable.
    """
    from app.core.config import settings

    try:
        async with db.connection() as conn:
            # Check PostgreSQL version
            pg_version_result = await conn.execute("SELECT version()")
            pg_version_row = await pg_version_result.fetchone()
            pg_version = pg_version_row[0] if pg_version_row else None

            # Check pgvector version
            vector_version_result = await conn.execute(
                "SELECT extversion FROM pg_extension WHERE extname = 'vector'"
            )
            vector_version_row = await vector_version_result.fetchone()
            vector_version = vector_version_row[0] if vector_version_row else "not_installed"

        return DetailedHealthResponse(
            status="ok",
            version=settings.app_version,
            database="connected",
            database_version=pg_version.split(" ")[1] if pg_version else None,
            pgvector_version=vector_version,
        )
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "status": "degraded",
                "version": settings.app_version,
                "database": "disconnected",
                "error": "database connection failed",
            },
        ) from None


@router.get("/health/ready", response_model=HealthResponse)
async def readiness_check() -> HealthResponse:
    """
    Kubernetes-style readiness probe.

    Verifies database connectivity and returns 200 if ready to serve traffic.
    """
    from app.core.config import settings

    try:
        async with db.connection() as conn:
            await conn.execute("SELECT 1")
        return HealthResponse(
            status="ready",
            version=settings.app_version,
            database="connected",
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "status": "not_ready",
                "version": settings.app_version,
                "database": "disconnected",
            },
        ) from e
