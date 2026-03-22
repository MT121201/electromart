"""
Module: middleware.correlation
Purpose: Inject X-Request-ID correlation ID into every request and response
Part of: api-gateway
"""

import uuid

import structlog
from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware

logger = structlog.get_logger()


class CorrelationIdMiddleware(BaseHTTPMiddleware):
    """
    Attaches a unique request ID to every request.

    - Reads X-Request-ID from incoming headers (allows upstream to set it)
    - Generates a new UUID if not present
    - Binds the ID to structlog context (all log lines in this request include it)
    - Adds X-Request-ID to the response headers
    """

    async def dispatch(self, request: Request, call_next) -> Response:
        request_id = request.headers.get("X-Request-ID") or f"req_{uuid.uuid4().hex[:16]}"

        # Bind to structlog context for this request
        structlog.contextvars.clear_contextvars()
        structlog.contextvars.bind_contextvars(
            request_id=request_id,
            method=request.method,
            path=request.url.path,
        )

        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        return response
