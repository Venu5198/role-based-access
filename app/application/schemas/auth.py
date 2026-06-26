"""
app/application/schemas/auth.py — Request/Response Pydantic models for auth APIs.
"""
import uuid
from datetime import datetime

from pydantic import BaseModel, EmailStr, Field, model_validator


class RegisterRequest(BaseModel):
    """POST /v1/register request body."""
    name: str = Field(..., min_length=2, max_length=255)
    email: EmailStr
    password: str = Field(..., min_length=8)
    confirm_password: str

    model_config = {"str_strip_whitespace": True}

    @model_validator(mode="after")
    def passwords_match(self) -> "RegisterRequest":
        if self.password != self.confirm_password:
            from app.core.exceptions import PasswordMismatchException
            raise PasswordMismatchException()
        return self


class LoginRequest(BaseModel):
    """POST /v1/login request body."""
    email: EmailStr
    password: str


class TokenResponse(BaseModel):
    """Successful login/refresh response."""
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int  # seconds


class RefreshTokenRequest(BaseModel):
    """POST /v1/token/refresh request body."""
    refresh_token: str


class LogoutRequest(BaseModel):
    """POST /v1/logout request body."""
    refresh_token: str


class VerifyEmailRequest(BaseModel):
    """POST /v1/verify-email request body."""
    token: str


class ForgotPasswordRequest(BaseModel):
    """POST /v1/forgot-password request body."""
    email: EmailStr


class ResetPasswordRequest(BaseModel):
    """POST /v1/reset-password request body."""
    token: str
    new_password: str = Field(..., min_length=8)
    confirm_password: str

    @model_validator(mode="after")
    def passwords_match(self) -> "ResetPasswordRequest":
        if self.new_password != self.confirm_password:
            from app.core.exceptions import PasswordMismatchException
            raise PasswordMismatchException()
        return self


class ChangePasswordRequest(BaseModel):
    """POST /v1/change-password request body."""
    current_password: str
    new_password: str = Field(..., min_length=8)
    confirm_password: str

    @model_validator(mode="after")
    def passwords_match(self) -> "ChangePasswordRequest":
        if self.new_password != self.confirm_password:
            from app.core.exceptions import PasswordMismatchException
            raise PasswordMismatchException()
        return self


class UserProfileResponse(BaseModel):
    """GET /v1/me response."""
    id: uuid.UUID
    name: str
    email: str
    role: str | None = None
    department: str | None = None
    is_active: bool
    email_verified: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class MessageResponse(BaseModel):
    """Generic success message response."""
    message: str
