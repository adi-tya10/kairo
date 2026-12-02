import asyncio

from fastapi import APIRouter, status
from pydantic import BaseModel

from apps.api.app.core.database import (
    check_database_health,
    check_neo4j_health,
    check_redis_health,
)

router = APIRouter(tags=["Health"])


class HealthResponse(BaseModel):
    status: str
    service: str
    version: str
    postgresql: bool
    neo4j_graph: bool
    redis: bool


@router.get("/health", response_model=HealthResponse, status_code=status.HTTP_200_OK, operation_id="health_check_get")
async def health_check() -> HealthResponse:
    """
    Comprehensive health check covering PostgreSQL (Supabase), Neo4j AuraDB, and Redis.
    Runs infrastructure probes concurrently with bounded timeouts.
    """
    pg_ok, neo4j_ok, redis_ok = await asyncio.gather(
        check_database_health(timeout=1.5),
        check_neo4j_health(timeout=1.5),
        check_redis_health(timeout=1.5),
    )

    overall = "healthy" if (pg_ok and neo4j_ok and redis_ok) else "degraded"

    return HealthResponse(
        status=overall,
        service="kairo-api",
        version="0.1.0",
        postgresql=pg_ok,
        neo4j_graph=neo4j_ok,
        redis=redis_ok,
    )


@router.head("/health", status_code=status.HTTP_200_OK, operation_id="health_check_head", include_in_schema=False)
async def health_check_head() -> None:
    return None
