"""
app/presentation/middleware/security_headers.py — Security response headers.

Adds enterprise-grade security headers to every HTTP response.
These headers defend against:
  - Clickjacking (X-Frame-Options)
  - MIME sniffing (X-Content-Type-Options)
  - XSS (Content-Security-Policy)
  - Protocol downgrade (HSTS)
  - Information leakage (Referrer-Policy, Server header removal)
"""
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Adds security headers to all responses."""

    HEADERS = {
        "X-Frame-Options": "DENY",
        "X-Content-Type-Options": "nosniff",
        "Referrer-Policy": "no-referrer",
        "Permissions-Policy": "geolocation=(), microphone=(), camera=()",
        "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'",
        "Cache-Control": "no-store",
        "Pragma": "no-cache",
        # HSTS: 1 year, include subdomains
        "Strict-Transport-Security": "max-age=31536000; includeSubDomains",
    }

    async def dispatch(self, request: Request, call_next) -> Response:
        response = await call_next(request)

        for header, value in self.HEADERS.items():
            response.headers[header] = value

        # Remove server identification header safely
        if "server" in response.headers:
            del response.headers["server"]
        if "x-powered-by" in response.headers:
            del response.headers["x-powered-by"]

        return response
