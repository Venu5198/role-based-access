"""
app/presentation/middleware/request_id.py — Injects a unique X-Request-ID
into every request and response. Used for distributed tracing and audit logs.
"""
import uuid

import structlog
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response


class RequestIDMiddleware(BaseHTTPMiddleware):
    """
    Attaches a UUID-based request ID to every request.
    - Reads X-Request-ID from incoming headers if present (for upstream tracing)
    - Otherwise generates a new UUID
    - Stores on request.state.request_id
    - Echoes back in response headers
    """

    async def dispatch(self, request: Request, call_next) -> Response:
        incoming = request.headers.get("X-Request-ID")
        request_id = incoming or str(uuid.uuid4())
        request.state.request_id = request_id

        # Bind to structlog context so all log statements include it
        structlog.contextvars.clear_contextvars()
        structlog.contextvars.bind_contextvars(request_id=request_id)

        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        return response
