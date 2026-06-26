"""
app/presentation/api/v1/auth.py — Authentication API endpoints.

All endpoints follow the clean architecture contract:
  - Validate request via Pydantic schema
  - Delegate to AuthService
  - Return response
  - No business logic here
"""
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.schemas.auth import (
    ChangePasswordRequest,
    ForgotPasswordRequest,
    LoginRequest,
    LogoutRequest,
    MessageResponse,
    RefreshTokenRequest,
    RegisterRequest,
    ResetPasswordRequest,
    TokenResponse,
    UserProfileResponse,
    VerifyEmailRequest,
)
from app.application.services.auth_service import AuthService
from app.core.dependencies import UserContext, get_current_user
from app.database import get_db
from app.infrastructure.repositories.role_repository import RoleRepository
from app.infrastructure.repositories.token_repository import TokenRepository
from app.infrastructure.repositories.user_repository import UserRepository

router = APIRouter(prefix="/v1", tags=["Authentication"])


def _get_auth_service(db: AsyncSession) -> AuthService:
    return AuthService(
        user_repo=UserRepository(db),
        token_repo=TokenRepository(db),
        role_repo=RoleRepository(db),
    )


def _get_client_ip(request: Request) -> str | None:
    forwarded = request.headers.get("X-Forwarded-For")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else None


# ── Register ──────────────────────────────────────────────────────────────────

@router.post(
    "/register",
    response_model=MessageResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register a new user",
    responses={
        201: {"description": "Registration successful"},
        409: {"description": "Email already exists"},
        400: {"description": "Password policy violation"},
        422: {"description": "Validation error"},
    },
)
async def register(
    request: Request,
    data: RegisterRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> MessageResponse:
    service = _get_auth_service(db)
    result = await service.register(
        data=data,
        ip_address=_get_client_ip(request),
        user_agent=request.headers.get("User-Agent"),
    )
    return MessageResponse(**result)


# ── Login ─────────────────────────────────────────────────────────────────────

@router.post(
    "/login",
    response_model=TokenResponse,
    summary="Login and receive JWT tokens",
    responses={
        200: {"description": "Login successful"},
        401: {"description": "Invalid credentials"},
        423: {"description": "Account locked"},
        403: {"description": "Email not verified / Account inactive"},
    },
)
async def login(
    request: Request,
    data: LoginRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> TokenResponse:
    service = _get_auth_service(db)
    return await service.login(
        data=data,
        ip_address=_get_client_ip(request),
        user_agent=request.headers.get("User-Agent"),
    )


# ── Refresh Token ─────────────────────────────────────────────────────────────

@router.post(
    "/token/refresh",
    response_model=TokenResponse,
    summary="Refresh access token using refresh token",
    responses={
        200: {"description": "New tokens issued"},
        401: {"description": "Invalid or expired refresh token"},
    },
)
async def refresh_token(
    data: RefreshTokenRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> TokenResponse:
    service = _get_auth_service(db)
    return await service.refresh(raw_refresh_token=data.refresh_token)


# ── Logout ────────────────────────────────────────────────────────────────────

@router.post(
    "/logout",
    response_model=MessageResponse,
    summary="Logout and revoke tokens",
    responses={
        200: {"description": "Logged out successfully"},
        401: {"description": "Not authenticated"},
    },
)
async def logout(
    request: Request,
    data: LogoutRequest,
    current_user: Annotated[UserContext, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> MessageResponse:
    from jose import jwt as jose_jwt
    service = _get_auth_service(db)

    # Get access token expiry for blacklisting
    auth_header = request.headers.get("Authorization", "")
    access_token = auth_header.removeprefix("Bearer ").strip()
    try:
        from app.config import settings
        payload = jose_jwt.decode(
            access_token, settings.public_key, algorithms=["RS256"],
            options={"verify_exp": False}
        )
        access_exp = payload.get("exp", 0)
    except Exception:
        access_exp = 0

    await service.logout(
        raw_refresh_token=data.refresh_token,
        access_jti=current_user.jti,
        access_exp=access_exp,
    )
    return MessageResponse(message="Logged out successfully.")


# ── Profile ───────────────────────────────────────────────────────────────────

@router.get(
    "/me",
    response_model=UserProfileResponse,
    summary="Get current user profile",
)
async def get_me(
    current_user: Annotated[UserContext, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> UserProfileResponse:
    user_repo = UserRepository(db)
    user = await user_repo.get_by_id(current_user.user_id)
    if user is None:
        from app.core.exceptions import UserNotFoundException
        raise UserNotFoundException()
    return UserProfileResponse(
        id=user.id,
        name=user.name,
        email=user.email,
        role=current_user.role_name,
        department=current_user.department,
        is_active=user.is_active,
        email_verified=user.email_verified,
        created_at=user.created_at,
    )


# ── Email Verification ────────────────────────────────────────────────────────

@router.post(
    "/verify-email",
    response_model=MessageResponse,
    summary="Verify email address using token from email",
)
async def verify_email(
    data: VerifyEmailRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> MessageResponse:
    service = _get_auth_service(db)
    await service.verify_email(plain_token=data.token)
    return MessageResponse(message="Email verified successfully. You can now log in.")


# ── Forgot Password ───────────────────────────────────────────────────────────

@router.post(
    "/forgot-password",
    response_model=MessageResponse,
    summary="Initiate password reset (sends email if account exists)",
)
async def forgot_password(
    data: ForgotPasswordRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> MessageResponse:
    service = _get_auth_service(db)
    await service.forgot_password(email=data.email)
    return MessageResponse(
        message="If an account with that email exists, a password reset link has been sent."
    )


# ── Reset Password ────────────────────────────────────────────────────────────

@router.post(
    "/reset-password",
    response_model=MessageResponse,
    summary="Reset password using token from email",
)
async def reset_password(
    data: ResetPasswordRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> MessageResponse:
    service = _get_auth_service(db)
    await service.reset_password(data=data)
    return MessageResponse(message="Password reset successfully. Please log in.")


# ── Change Password ───────────────────────────────────────────────────────────

@router.post(
    "/change-password",
    response_model=MessageResponse,
    summary="Change password for authenticated user",
)
async def change_password(
    data: ChangePasswordRequest,
    current_user: Annotated[UserContext, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> MessageResponse:
    service = _get_auth_service(db)
    await service.change_password(user_id=current_user.user_id, data=data)
    return MessageResponse(message="Password changed successfully. Please log in again.")
