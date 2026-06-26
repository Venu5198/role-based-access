"""
app/core/dependencies.py — FastAPI dependency injection factories.

Provides reusable dependencies for:
  - Extracting and validating the current user from JWT
  - Role-based access control checks
  - Permission checks
"""
import uuid
from dataclasses import dataclass, field
from typing import Annotated

import structlog
from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.exceptions import (
    InsufficientPermissionException,
    InsufficientRoleException,
    TokenBlacklistedException,
)
from app.domain.enums import RoleEnum
from app.infrastructure.security.jwt_handler import jwt_handler
from app.infrastructure.security.token_blacklist import token_blacklist

logger = structlog.get_logger(__name__)

# OAuth2 Bearer scheme — enforces Authorization: Bearer <token>
bearer_scheme = HTTPBearer(auto_error=True)


@dataclass
class UserContext:
    """
    Extracted and validated user context from JWT.
    Injected into every protected route via FastAPI Depends.
    """
    user_id: uuid.UUID
    email: str
    role: RoleEnum
    department: str | None
    permissions: list[str]
    jti: str

    @property
    def role_name(self) -> str:
        return self.role.value


async def get_current_user(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials, Depends(bearer_scheme)],
) -> UserContext:
    """
    FastAPI dependency: validates JWT and returns UserContext.
    Attaches user context to request.state for middleware use.
    """
    token = credentials.credentials

    # Decode and validate the token (raises TokenExpired/TokenInvalid)
    payload = jwt_handler.decode_access_token(token)

    jti = payload.get("jti", "")

    # Check Redis blacklist (covers logout and manual revocation)
    if await token_blacklist.is_blacklisted(jti):
        raise TokenBlacklistedException()

    role_str = payload.get("role", "")
    try:
        role = RoleEnum(role_str)
    except ValueError:
        from app.core.exceptions import TokenInvalidException
        raise TokenInvalidException(detail=f"Unknown role: {role_str}")

    ctx = UserContext(
        user_id=uuid.UUID(payload["sub"]),
        email=payload.get("email", ""),
        role=role,
        department=payload.get("department"),
        permissions=payload.get("permissions", []),
        jti=jti,
    )

    # Attach to request state for middleware access (audit logging etc.)
    request.state.user = ctx

    # Bind to structlog context for all log statements in this request
    structlog.contextvars.bind_contextvars(
        user_id=str(ctx.user_id),
        role=ctx.role_name,
        request_id=str(getattr(request.state, "request_id", "")),
    )

    return ctx


def require_roles(*roles: RoleEnum):
    """
    Dependency factory that enforces one of the given roles.
    Usage: Depends(require_roles(RoleEnum.ADMIN, RoleEnum.PRINCIPAL))
    """
    async def _check(
        current_user: Annotated[UserContext, Depends(get_current_user)]
    ) -> UserContext:
        if current_user.role not in roles:
            raise InsufficientRoleException(
                detail=f"Role '{current_user.role_name}' is not permitted for this action. "
                       f"Required: {[r.value for r in roles]}"
            )
        return current_user

    return _check


def require_permission(permission_code: str):
    """
    Dependency factory that enforces a specific permission code.
    Usage: Depends(require_permission(PermissionCode.MANAGE_OVERRIDES))
    """
    async def _check(
        current_user: Annotated[UserContext, Depends(get_current_user)]
    ) -> UserContext:
        if permission_code not in current_user.permissions:
            raise InsufficientPermissionException(
                detail=f"Permission '{permission_code}' is required."
            )
        return current_user

    return _check


# ── Convenience Shortcuts ─────────────────────────────────────────────────────

RequireAdmin = Depends(require_roles(RoleEnum.ADMIN))

RequireStaff = Depends(require_roles(
    RoleEnum.PROFESSOR,
    RoleEnum.ASSISTANT_PROFESSOR,
    RoleEnum.PRINCIPAL,
    RoleEnum.HOD,
    RoleEnum.DEAN,
    RoleEnum.CHAIRMAN,
    RoleEnum.ADMIN,
))
