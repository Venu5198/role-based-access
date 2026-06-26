"""
app/application/services/auth_service.py — Authentication business logic.

This is the Application Layer — it orchestrates:
  - Repository calls (data access)
  - Security handlers (JWT, Argon2id)
  - Email service
  - Business rule enforcement (account lock, email verification, policy)

No HTTP-specific code here — pure Python business logic.
"""
import uuid
from datetime import UTC, datetime, timedelta

import structlog

from app.application.schemas.auth import (
    ChangePasswordRequest,
    ForgotPasswordRequest,
    LoginRequest,
    RegisterRequest,
    ResetPasswordRequest,
    TokenResponse,
)
from app.config import settings
from app.core.exceptions import (
    AccountInactiveException,
    AccountLockedException,
    EmailNotVerifiedException,
    InvalidCredentialsException,
    PasswordPolicyException,
    TokenExpiredLinkException,
    TokenUsedException,
    UserNotFoundException,
    EmailAlreadyExistsException,
)
from app.domain.models.user import User
from app.infrastructure.email.email_service import email_service
from app.infrastructure.repositories.role_repository import RoleRepository
from app.infrastructure.repositories.token_repository import TokenRepository
from app.infrastructure.repositories.user_repository import UserRepository
from app.infrastructure.security.jwt_handler import jwt_handler
from app.infrastructure.security.password_handler import password_handler
from app.infrastructure.security.token_blacklist import token_blacklist

logger = structlog.get_logger(__name__)


class AuthService:
    """Handles all authentication flows."""

    def __init__(
        self,
        user_repo: UserRepository,
        token_repo: TokenRepository,
        role_repo: RoleRepository,
    ) -> None:
        self.user_repo = user_repo
        self.token_repo = token_repo
        self.role_repo = role_repo

    # ── Register ──────────────────────────────────────────────────────────

    async def register(
        self,
        data: RegisterRequest,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> dict:
        """
        Register a new user:
          1. Check email uniqueness
          2. Validate password policy
          3. Hash password (Argon2id + pepper)
          4. Create user (inactive until email verified)
          5. Send verification email
        """
        # Check uniqueness
        existing = await self.user_repo.get_by_email(data.email)
        if existing:
            raise EmailAlreadyExistsException()

        # Validate password policy
        violations = password_handler.validate_password_policy(data.password)
        if violations:
            raise PasswordPolicyException(violations)

        # Hash password
        password_hash = await password_handler.hash_password(data.password)

        # Create user
        user = await self.user_repo.create(
            name=data.name,
            email=data.email,
            password_hash=password_hash,
        )

        # Send verification email
        plain_token, token_hash = await email_service.send_verification_email(
            to_email=user.email, name=user.name
        )
        await self.user_repo.create_email_verification_token(user.id, token_hash)

        logger.info("user.registered", user_id=str(user.id), email=user.email)
        return {"message": "Registration successful. Please check your email to verify your account."}

    # ── Login ─────────────────────────────────────────────────────────────

    async def login(
        self,
        data: LoginRequest,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> TokenResponse:
        """
        Authenticate user and issue tokens:
          1. Find user by email
          2. Check account state (locked, verified, active)
          3. Verify password
          4. Check needs_rehash and re-hash if so
          5. Issue access + refresh tokens
          6. Record login history
        """
        user = await self.user_repo.get_by_email(data.email)

        if user is None:
            await self.user_repo.record_login_history(None, ip_address, user_agent, False)
            raise InvalidCredentialsException()

        # Check account lock
        if user.is_locked:
            lock_until = user.lock_until
            now = datetime.now(UTC)
            if lock_until and lock_until.tzinfo is None:
                now = now.replace(tzinfo=None)
            if lock_until and lock_until > now:
                raise AccountLockedException(
                    detail=f"Account locked until {user.lock_until.isoformat()}."
                )
            # Lock expired — auto-unlock
            await self.user_repo.reset_failed_login(user)

        # Verify password (raises InvalidCredentialsException on mismatch)
        try:
            await password_handler.verify_password(user.password_hash, data.password)
        except InvalidCredentialsException:
            await self.user_repo.record_failed_login(user)
            await self.user_repo.record_login_history(user.id, ip_address, user_agent, False)
            raise

        # Check email verification
        if not user.email_verified:
            raise EmailNotVerifiedException()

        # Check account active
        if not user.is_active:
            raise AccountInactiveException()

        # Rehash if parameters changed
        if password_handler.needs_rehash(user.password_hash):
            new_hash = await password_handler.hash_password(data.password)
            await self.user_repo.update_password(user, new_hash)
            logger.info("password.rehashed", user_id=str(user.id))

        # Reset failed attempts on success
        await self.user_repo.reset_failed_login(user)

        # Load role, permissions, department for JWT claims
        role_name, permissions, department = await self._load_user_claims(user)

        # Issue tokens
        access_token, access_jti = jwt_handler.create_access_token(
            user_id=user.id,
            email=user.email,
            role=role_name,
            department=department,
            permissions=permissions,
        )
        refresh_token_str, refresh_jti = jwt_handler.create_refresh_token(user_id=user.id)

        # Persist refresh token (hashed)
        expires_at = datetime.now(UTC) + timedelta(minutes=settings.REFRESH_TOKEN_EXPIRE_MINUTES)
        await self.token_repo.create_refresh_token(
            user_id=user.id,
            jti=refresh_jti,
            raw_token=refresh_token_str,
            expires_at=expires_at,
            ip_address=ip_address,
            user_agent=user_agent,
        )

        # Record successful login
        await self.user_repo.record_login_history(user.id, ip_address, user_agent, True)

        logger.info("user.logged_in", user_id=str(user.id), role=role_name)

        return TokenResponse(
            access_token=access_token,
            refresh_token=refresh_token_str,
            token_type="bearer",
            expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        )

    # ── Refresh Token ─────────────────────────────────────────────────────

    async def refresh(self, raw_refresh_token: str) -> TokenResponse:
        """
        Validate refresh token and issue a new access token.
        Implements refresh token rotation for security.
        """
        payload = jwt_handler.decode_refresh_token(raw_refresh_token)
        jti = uuid.UUID(payload["jti"])
        user_id = uuid.UUID(payload["sub"])

        # Validate against DB (not revoked, not expired)
        db_token = await self.token_repo.get_by_jti(jti)
        if db_token is None:
            raise InvalidCredentialsException(detail="Refresh token is invalid or revoked.")

        # Load user
        user = await self.user_repo.get_by_id(user_id)
        if user is None or not user.is_active:
            raise AccountInactiveException()

        # Load claims
        role_name, permissions, department = await self._load_user_claims(user)

        # Issue new access token
        access_token, _ = jwt_handler.create_access_token(
            user_id=user.id,
            email=user.email,
            role=role_name,
            department=department,
            permissions=permissions,
        )

        # Rotate refresh token (revoke old, issue new)
        await self.token_repo.revoke(db_token)
        new_refresh_str, new_jti = jwt_handler.create_refresh_token(user_id=user.id)
        expires_at = datetime.now(UTC) + timedelta(minutes=settings.REFRESH_TOKEN_EXPIRE_MINUTES)
        await self.token_repo.create_refresh_token(
            user_id=user.id,
            jti=new_jti,
            raw_token=new_refresh_str,
            expires_at=expires_at,
        )

        return TokenResponse(
            access_token=access_token,
            refresh_token=new_refresh_str,
            token_type="bearer",
            expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        )

    # ── Logout ────────────────────────────────────────────────────────────

    async def logout(
        self,
        raw_refresh_token: str,
        access_jti: str,
        access_exp: int,
    ) -> None:
        """
        Revoke refresh token from DB.
        Blacklist access token jti in Redis for remaining lifetime.
        """
        try:
            payload = jwt_handler.decode_refresh_token(raw_refresh_token)
            jti = uuid.UUID(payload["jti"])
            db_token = await self.token_repo.get_by_jti(jti)
            if db_token:
                await self.token_repo.revoke(db_token)
        except Exception:
            pass  # Logout should succeed even if refresh token is invalid

        # Blacklist access token
        exp_dt = datetime.fromtimestamp(access_exp, tz=UTC)
        await token_blacklist.blacklist_token(access_jti, exp_dt)
        logger.info("user.logged_out", access_jti=access_jti)

    # ── Email Verification ────────────────────────────────────────────────

    async def verify_email(self, plain_token: str) -> None:
        record = await self.user_repo.get_email_verification_token(plain_token)
        if record is None:
            raise TokenExpiredLinkException()
        if record.used:
            raise TokenUsedException()
        expires_at = record.expires_at
        now = datetime.now(UTC)
        if expires_at.tzinfo is None:
            now = now.replace(tzinfo=None)
        if expires_at < now:
            raise TokenExpiredLinkException()

        record.used = True
        user = await self.user_repo.get_by_id(record.user_id)
        if user:
            await self.user_repo.activate(user)
        logger.info("email.verified", user_id=str(record.user_id))

    # ── Forgot Password ───────────────────────────────────────────────────

    async def forgot_password(self, email: str) -> None:
        """
        Initiate password reset. Always returns success to prevent
        user enumeration attacks.
        """
        user = await self.user_repo.get_by_email(email)
        if user and not user.is_deleted:
            plain_token, token_hash = await email_service.send_password_reset_email(
                to_email=user.email, name=user.name
            )
            await self.user_repo.create_password_reset_token(user.id, token_hash)
        # Return success regardless of whether user exists
        logger.info("password.reset_requested", email=email)

    # ── Reset Password ────────────────────────────────────────────────────

    async def reset_password(self, data: ResetPasswordRequest) -> None:
        record = await self.user_repo.get_password_reset_token(data.token)
        if record is None or record.used:
            raise TokenExpiredLinkException()
        expires_at = record.expires_at
        now = datetime.now(UTC)
        if expires_at.tzinfo is None:
            now = now.replace(tzinfo=None)
        if expires_at < now:
            raise TokenExpiredLinkException()

        violations = password_handler.validate_password_policy(data.new_password)
        if violations:
            raise PasswordPolicyException(violations)

        user = await self.user_repo.get_by_id(record.user_id)
        if not user:
            raise UserNotFoundException()

        new_hash = await password_handler.hash_password(data.new_password)
        await self.user_repo.update_password(user, new_hash)
        record.used = True

        # Revoke all refresh tokens (force re-login everywhere)
        await self.token_repo.revoke_all_for_user(user.id)
        logger.info("password.reset_complete", user_id=str(user.id))

    # ── Change Password ───────────────────────────────────────────────────

    async def change_password(
        self, user_id: uuid.UUID, data: ChangePasswordRequest
    ) -> None:
        user = await self.user_repo.get_by_id(user_id)
        if not user:
            raise UserNotFoundException()

        await password_handler.verify_password(user.password_hash, data.current_password)

        violations = password_handler.validate_password_policy(data.new_password)
        if violations:
            raise PasswordPolicyException(violations)

        new_hash = await password_handler.hash_password(data.new_password)
        await self.user_repo.update_password(user, new_hash)

        # Revoke all refresh tokens — force re-login
        await self.token_repo.revoke_all_for_user(user.id)
        logger.info("password.changed", user_id=str(user_id))

    # ── Internal Helpers ──────────────────────────────────────────────────

    async def _load_user_claims(self, user: User) -> tuple[str, list[str], str | None]:
        """Load role name, effective permissions, and department for JWT claims."""
        # Role
        role_name = "Unknown"
        if user.user_roles:
            role_name = user.user_roles[0].role.name

        # Effective permissions (role + individual)
        permissions = await self.role_repo.get_user_effective_permissions(user.id, role_name)

        # Department
        dept = await self.role_repo.get_user_department(user.id)
        department = dept.name if dept else None

        return role_name, permissions, department
