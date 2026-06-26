"""
app/infrastructure/repositories/user_repository.py — User data access.
"""
import hashlib
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.domain.models.user import User
from app.domain.models.audit import LoginHistory
from app.domain.models.token import EmailVerificationToken, PasswordResetToken


class UserRepository:
    """All database operations related to users."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def get_by_id(self, user_id: uuid.UUID) -> User | None:
        result = await self.db.execute(
            select(User).where(User.id == user_id, User.is_deleted == False)
        )
        return result.scalar_one_or_none()

    async def get_by_email(self, email: str) -> User | None:
        result = await self.db.execute(
            select(User).where(User.email == email.lower(), User.is_deleted == False)
        )
        return result.scalar_one_or_none()

    async def create(
        self,
        name: str,
        email: str,
        password_hash: str,
    ) -> User:
        user = User(
            name=name,
            email=email.lower(),
            password_hash=password_hash,
            is_active=False,
            email_verified=False,
        )
        self.db.add(user)
        await self.db.flush()
        await self.db.refresh(user)
        return user

    async def record_failed_login(self, user: User) -> None:
        """Increment failed attempts; lock account if threshold exceeded."""
        user.failed_attempts = (user.failed_attempts or 0) + 1
        if user.failed_attempts >= settings.MAX_FAILED_LOGINS:
            user.is_locked = True
            user.lock_until = datetime.now(UTC) + timedelta(
                minutes=settings.ACCOUNT_LOCK_MINUTES
            )
        await self.db.flush()

    async def reset_failed_login(self, user: User) -> None:
        """Clear failed attempts on successful login."""
        user.failed_attempts = 0
        user.is_locked = False
        user.lock_until = None
        await self.db.flush()

    async def update_password(self, user: User, new_hash: str) -> None:
        user.password_hash = new_hash
        user.updated_at = datetime.now(UTC)
        await self.db.flush()

    async def activate(self, user: User) -> None:
        user.email_verified = True
        user.is_active = True
        user.updated_at = datetime.now(UTC)
        await self.db.flush()

    async def soft_delete(self, user: User) -> None:
        user.is_deleted = True
        user.updated_at = datetime.now(UTC)
        await self.db.flush()

    # ── Login History ─────────────────────────────────────────────────────

    async def record_login_history(
        self,
        user_id: uuid.UUID | None,
        ip_address: str | None,
        user_agent: str | None,
        success: bool,
    ) -> None:
        history = LoginHistory(
            user_id=user_id,
            ip_address=ip_address,
            user_agent=user_agent,
            success=success,
        )
        self.db.add(history)
        await self.db.flush()

    # ── Email Verification ────────────────────────────────────────────────

    async def create_email_verification_token(
        self, user_id: uuid.UUID, token_hash: str
    ) -> None:
        expires_at = datetime.now(UTC) + timedelta(hours=24)
        record = EmailVerificationToken(
            user_id=user_id,
            token_hash=token_hash,
            expires_at=expires_at,
        )
        self.db.add(record)
        await self.db.flush()

    async def get_email_verification_token(
        self, plain_token: str
    ) -> EmailVerificationToken | None:
        token_hash = hashlib.sha256(plain_token.encode()).hexdigest()
        result = await self.db.execute(
            select(EmailVerificationToken).where(
                EmailVerificationToken.token_hash == token_hash,
                EmailVerificationToken.used == False,
            )
        )
        return result.scalar_one_or_none()

    # ── Password Reset ────────────────────────────────────────────────────

    async def create_password_reset_token(
        self, user_id: uuid.UUID, token_hash: str
    ) -> None:
        expires_at = datetime.now(UTC) + timedelta(hours=1)
        record = PasswordResetToken(
            user_id=user_id,
            token_hash=token_hash,
            expires_at=expires_at,
        )
        self.db.add(record)
        await self.db.flush()

    async def get_password_reset_token(
        self, plain_token: str
    ) -> PasswordResetToken | None:
        token_hash = hashlib.sha256(plain_token.encode()).hexdigest()
        result = await self.db.execute(
            select(PasswordResetToken).where(
                PasswordResetToken.token_hash == token_hash,
                PasswordResetToken.used == False,
            )
        )
        return result.scalar_one_or_none()
