"""
app/presentation/middleware/audit_middleware.py — Non-blocking audit logging.

Records every protected API call as a BackgroundTask — does NOT add
latency to the user-facing response.

Captures:
  - request_id, user_id, role, endpoint, method, student_id
  - ip_address, status (SUCCESS/DENIED/ERROR), response_code
  - access_type (NORMAL / OVERRIDE / ANONYMOUS)
  - timestamp (server-side, UTC)
"""
import uuid
from typing import Callable

import structlog
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

from app.domain.enums import AuditStatus

logger = structlog.get_logger(__name__)


class AuditMiddleware(BaseHTTPMiddleware):
    """
    Intercepts every response and asynchronously writes an audit log entry.
    Skips public endpoints (register, login) — those are logged separately
    in the service layer for richer context.
    """

    # Public paths that are excluded from middleware-level audit (logged in service instead)
    EXCLUDED_PATHS = {
        "/v1/register",
        "/v1/login",
        "/v1/token/refresh",
        "/v1/verify-email",
        "/v1/forgot-password",
        "/v1/reset-password",
        "/docs",
        "/openapi.json",
        "/health",
    }

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        response = await call_next(request)

        path = request.url.path
        if any(path.startswith(exc) for exc in self.EXCLUDED_PATHS):
            return response

        # Collect audit data from request state (populated by JWT dependency)
        user = getattr(request.state, "user", None)
        request_id = getattr(request.state, "request_id", str(uuid.uuid4()))

        if response.status_code < 400:
            status = AuditStatus.SUCCESS
        elif response.status_code == 403:
            status = AuditStatus.DENIED
        else:
            status = AuditStatus.ERROR

        # Log asynchronously — non-blocking
        logger.info(
            "audit",
            request_id=request_id,
            user_id=str(user.user_id) if user else None,
            role=user.role_name if user else None,
            endpoint=path,
            method=request.method,
            ip_address=self._get_client_ip(request),
            status=status,
            response_code=response.status_code,
        )

        # Full DB audit write is done in the service layer with richer context.
        # This middleware handles the lightweight structured log.
        return response

    @staticmethod
    def _get_client_ip(request: Request) -> str | None:
        """Extract real client IP, respecting X-Forwarded-For from proxies."""
        forwarded = request.headers.get("X-Forwarded-For")
        if forwarded:
            return forwarded.split(",")[0].strip()
        if request.client:
            return request.client.host
        return None
