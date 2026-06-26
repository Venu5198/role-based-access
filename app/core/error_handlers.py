"""
app/core/error_handlers.py — Global exception handlers for FastAPI.

All errors are returned in a consistent envelope:
{
  "error": "ERROR_CODE",
  "message": "Human readable message",
  "details": [...],   // only for validation errors
  "request_id": "uuid"
}

No stack traces are exposed to clients in production.
"""
import uuid

import structlog
from fastapi import Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.exceptions import AppException

logger = structlog.get_logger(__name__)


def _get_request_id(request: Request) -> str:
    return str(getattr(request.state, "request_id", uuid.uuid4()))


async def app_exception_handler(request: Request, exc: AppException) -> JSONResponse:
    """Handles all custom AppException subclasses."""
    request_id = _get_request_id(request)
    logger.warning(
        "app_exception",
        error_code=exc.error_code,
        detail=exc.detail,
        path=request.url.path,
        method=request.method,
        request_id=request_id,
    )
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "error": exc.error_code,
            "message": exc.detail,
            "request_id": request_id,
        },
    )


async def validation_exception_handler(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    """Handles Pydantic v2 request validation errors."""
    request_id = _get_request_id(request)
    errors = []
    for err in exc.errors():
        errors.append({
            "field": " → ".join(str(loc) for loc in err["loc"]),
            "message": err["msg"],
            "type": err["type"],
        })
    logger.info(
        "validation_error",
        errors=errors,
        path=request.url.path,
        request_id=request_id,
    )
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        content={
            "error": "VALIDATION_ERROR",
            "message": "Request validation failed.",
            "details": errors,
            "request_id": request_id,
        },
    )


async def http_exception_handler(
    request: Request, exc: StarletteHTTPException
) -> JSONResponse:
    """Handles standard HTTP exceptions (404, 405, etc.)."""
    request_id = _get_request_id(request)
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "error": "HTTP_ERROR",
            "message": exc.detail or "An HTTP error occurred.",
            "request_id": request_id,
        },
    )


async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """Catch-all for any unhandled exception — never leaks internals."""
    request_id = _get_request_id(request)
    logger.exception(
        "unhandled_exception",
        error=str(exc),
        path=request.url.path,
        method=request.method,
        request_id=request_id,
    )
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={
            "error": "INTERNAL_ERROR",
            "message": "An unexpected error occurred. Please try again later.",
            "request_id": request_id,
        },
    )
