"""
Module: dependencies.redis
Purpose: Redis connection pool and FastAPI dependency
Part of: api-gateway
"""

from collections.abc import AsyncGenerator

import structlog
from redis.asyncio import Redis, from_url

from app.config import settings

logger = structlog.get_logger()

# Module-level pool — initialized at startup
_redis_pool: Redis | None = None


async def init_redis() -> None:
    """Initialize the Redis connection pool. Call at app startup."""
    global _redis_pool
    _redis_pool = from_url(
        settings.redis_url,
        encoding="utf-8",
        decode_responses=True,
        max_connections=20,
    )
    # Verify connectivity
    await _redis_pool.ping()
    logger.info("redis_connected", url=settings.redis_url.split("@")[-1])


async def close_redis() -> None:
    """Close the Redis connection pool. Call at app shutdown."""
    global _redis_pool
    if _redis_pool:
        await _redis_pool.aclose()
        logger.info("redis_disconnected")


async def get_redis() -> AsyncGenerator[Redis, None]:
    """
    FastAPI dependency — provides the shared Redis client.

    Usage:
        async def my_route(redis: Redis = Depends(get_redis)):
            ...
    """
    if _redis_pool is None:
        raise RuntimeError("Redis pool not initialized. Call init_redis() at startup.")
    yield _redis_pool
