"""
Module: middleware.rate_limit
Purpose: Redis-backed rate limiting per IP and per session
Part of: api-gateway
"""

import structlog
from fastapi import HTTPException, Request
from redis.asyncio import Redis

logger = structlog.get_logger()


class RateLimiter:
    """
    Sliding-window rate limiter backed by Redis.

    Uses INCR + EXPIRE pattern: atomic increment, set TTL on first hit.
    Returns 429 with Retry-After header when limit exceeded.
    """

    def __init__(self, redis_client: Redis, limit: int, window_seconds: int, key_prefix: str):
        self.redis = redis_client
        self.limit = limit
        self.window = window_seconds
        self.key_prefix = key_prefix

    async def check(self, identifier: str) -> None:
        """
        Check rate limit for the given identifier (IP or session ID).

        Raises HTTPException(429) if limit exceeded.
        """
        key = f"rl:{self.key_prefix}:{identifier}"
        pipe = self.redis.pipeline()
        pipe.incr(key)
        pipe.expire(key, self.window)
        results = await pipe.execute()
        count = results[0]

        if count > self.limit:
            logger.warning(
                "rate_limit_exceeded",
                key_prefix=self.key_prefix,
                identifier=identifier[:20],  # truncate for privacy
                count=count,
                limit=self.limit,
            )
            raise HTTPException(
                status_code=429,
                headers={"Retry-After": str(self.window)},
                detail={
                    "success": False,
                    "error": {
                        "code": "RATE_LIMIT_EXCEEDED",
                        "message": "Too many requests. Please slow down.",
                    },
                },
            )


def get_client_ip(request: Request) -> str:
    """
    Extract real client IP, respecting X-Forwarded-For from Nginx/Cloudflare.
    """
    forwarded_for = request.headers.get("X-Forwarded-For")
    if forwarded_for:
        return forwarded_for.split(",")[0].strip()
    return request.client.host if request.client else "unknown"
