"""
app/main.py — FastAPI application factory.

Wires together:
  - Middleware pipeline (order matters)
  - Exception handlers
  - API routers
  - Lifespan events (startup/shutdown)
  - Rate limiting
  - CORS
  - OpenAPI documentation
"""
from contextlib import asynccontextmanager

import structlog
from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.config import settings
from app.core.error_handlers import (
    app_exception_handler,
    http_exception_handler,
    unhandled_exception_handler,
    validation_exception_handler,
)
from app.core.exceptions import AppException
from app.core.logging_config import configure_logging
from app.presentation.api.router import api_router
from app.presentation.middleware.audit_middleware import AuditMiddleware
from app.presentation.middleware.request_id import RequestIDMiddleware
from app.presentation.middleware.security_headers import SecurityHeadersMiddleware

logger = structlog.get_logger(__name__)

# ── Rate Limiter ──────────────────────────────────────────────────────────────
limiter = Limiter(key_func=get_remote_address)


# ── Application Lifespan ──────────────────────────────────────────────────────

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup and shutdown events."""
    configure_logging()
    logger.info(
        "application.starting",
        app_name=settings.APP_NAME,
        version=settings.APP_VERSION,
        env=settings.APP_ENV,
    )
    yield
    logger.info("application.shutdown")


# ── Application Factory ───────────────────────────────────────────────────────

def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""
    app = FastAPI(
        title=settings.APP_NAME,
        version=settings.APP_VERSION,
        description="""
## Secure Role-Based Student Management API

Enterprise-grade backend with:
- 🔐 **JWT Authentication** (RS256 asymmetric signing)
- 🛡️ **Role-Based Access Control** (RBAC)
- 🔎 **Field-Level Authorization** (each role sees only authorized fields)
- 📋 **Subject-Level Authorization** (professors see only their subject)
- 🚨 **Exception-Based Access** (admin-granted time-limited overrides)
- 🔒 **Argon2id Password Hashing** with pepper
- 📝 **Immutable Audit Logging**
- ⚡ **Refresh Token Rotation**
        """,
        openapi_url="/openapi.json",
        docs_url="/docs",
        redoc_url="/redoc",
        lifespan=lifespan,
        # Security scheme for Swagger UI
        swagger_ui_parameters={"persistAuthorization": True},
    )

    # ── Attach Rate Limiter ────────────────────────────────────────────────
    app.state.limiter = limiter
    app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

    # ── Middleware (outermost first → processed first on request) ──────────
    # 1. Request ID (must be first for correlation)
    app.add_middleware(RequestIDMiddleware)

    # 2. Security Headers (on all responses)
    app.add_middleware(SecurityHeadersMiddleware)

    # 3. CORS
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.allowed_origins_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
        expose_headers=["X-Request-ID"],
    )

    # 4. Audit Logging (after CORS/security headers)
    app.add_middleware(AuditMiddleware)

    # ── Exception Handlers ────────────────────────────────────────────────
    app.add_exception_handler(AppException, app_exception_handler)
    app.add_exception_handler(RequestValidationError, validation_exception_handler)
    app.add_exception_handler(StarletteHTTPException, http_exception_handler)
    app.add_exception_handler(Exception, unhandled_exception_handler)

    # ── API Routers ───────────────────────────────────────────────────────
    app.include_router(api_router)

    # ── Health Check ──────────────────────────────────────────────────────
    @app.get("/health", tags=["Health"], include_in_schema=False)
    async def health_check():
        return {"status": "healthy", "version": settings.APP_VERSION}

    return app


app = create_app()
