"""
Module: middleware.error_handler
Purpose: Catch unhandled exceptions and return structured JSON error responses
Part of: api-gateway
"""

import structlog
from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

logger = structlog.get_logger()


class ErrorHandlerMiddleware(BaseHTTPMiddleware):
    """
    Global exception handler — ensures all unhandled exceptions return
    a structured JSON response with a request ID, never an HTML error page.
    """

    async def dispatch(self, request: Request, call_next) -> JSONResponse:
        try:
            return await call_next(request)
        except Exception as exc:
            request_id = request.headers.get("X-Request-ID", "unknown")
            logger.error(
                "unhandled_exception",
                error=str(exc),
                error_type=type(exc).__name__,
                path=request.url.path,
                method=request.method,
            )
            return JSONResponse(
                status_code=500,
                content={
                    "success": False,
                    "error": {
                        "code": "INTERNAL_SERVER_ERROR",
                        "message": "An unexpected error occurred. Our team has been notified.",
                    },
                    "meta": {"request_id": request_id},
                },
            )
