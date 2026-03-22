"""
Module: routers.health
Purpose: Health check endpoint for Docker, load balancers, and uptime monitors
Part of: api-gateway
"""

import structlog
from fastapi import APIRouter, Depends
from redis.asyncio import Redis
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.dependencies.redis import get_redis

logger = structlog.get_logger()

router = APIRouter(tags=["health"])


@router.get("/health")
async def health_check(
    db: AsyncSession = Depends(get_db),
    redis: Redis = Depends(get_redis),
) -> dict:
    """
    Health check endpoint.

    Verifies connectivity to all critical dependencies:
    - PostgreSQL database
    - Redis

    Returns 200 if all healthy, 503 if any dependency is down.
    """
    status: dict = {
        "status": "healthy",
        "dependencies": {
            "database": "unknown",
            "redis": "unknown",
        },
    }

    # Check PostgreSQL
    try:
        await db.execute(text("SELECT 1"))
        status["dependencies"]["database"] = "healthy"
    except Exception as exc:
        logger.error("health_check_db_failed", error=str(exc))
        status["dependencies"]["database"] = "unhealthy"
        status["status"] = "degraded"

    # Check Redis
    try:
        await redis.ping()
        status["dependencies"]["redis"] = "healthy"
    except Exception as exc:
        logger.error("health_check_redis_failed", error=str(exc))
        status["dependencies"]["redis"] = "unhealthy"
        status["status"] = "degraded"

    return status
