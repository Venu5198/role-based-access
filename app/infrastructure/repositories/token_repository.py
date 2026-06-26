"""
app/infrastructure/repositories/token_repository.py — Refresh token data access.
"""
import hashlib
import uuid
from datetime import UTC, datetime

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.models.token import RefreshToken


class TokenRepository:
    """Database operations for refresh tokens."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def create_refresh_token(
        self,
        user_id: uuid.UUID,
        jti: uuid.UUID,
        raw_token: str,
        expires_at: datetime,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> RefreshToken:
        """Store a hashed refresh token. The raw token is never persisted."""
        token_hash = hashlib.sha256(raw_token.encode()).hexdigest()
        record = RefreshToken(
            user_id=user_id,
            token_hash=token_hash,
            jti=jti,
            expires_at=expires_at,
            ip_address=ip_address,
            user_agent=user_agent,
        )
        self.db.add(record)
        await self.db.flush()
        return record

    async def get_by_jti(self, jti: uuid.UUID) -> RefreshToken | None:
        result = await self.db.execute(
            select(RefreshToken).where(
                RefreshToken.jti == jti,
                RefreshToken.revoked == False,
                RefreshToken.expires_at > datetime.now(UTC),
            )
        )
        return result.scalar_one_or_none()

    async def revoke(self, token: RefreshToken) -> None:
        """Mark a refresh token as revoked (logout)."""
        token.revoked = True
        token.revoked_at = datetime.now(UTC)
        await self.db.flush()

    async def revoke_all_for_user(self, user_id: uuid.UUID) -> None:
        """Revoke all refresh tokens for a user (e.g., on password change)."""
        await self.db.execute(
            update(RefreshToken)
            .where(RefreshToken.user_id == user_id, RefreshToken.revoked == False)
            .values(revoked=True, revoked_at=datetime.now(UTC))
        )
