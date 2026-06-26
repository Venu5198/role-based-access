"""
app/infrastructure/security/token_blacklist.py — Redis-based JWT blacklist.

On logout, the access token's jti is stored in Redis with a TTL matching
the token's remaining lifetime. Every authenticated request checks Redis
before proceeding. This makes logout truly effective for JWTs.
"""
import uuid
from datetime import UTC, datetime

from app.infrastructure.cache.redis_client import redis_client


class TokenBlacklist:
    """Redis-backed JWT blacklist using jti (JWT ID) as the key."""

    PREFIX = "blacklist:jti:"

    async def blacklist_token(self, jti: str, expires_at: datetime) -> None:
        """
        Add a token's jti to the blacklist.
        TTL is set to the remaining valid lifetime of the token.
        """
        now = datetime.now(UTC)
        remaining_seconds = max(int((expires_at - now).total_seconds()), 1)
        key = f"{self.PREFIX}{jti}"
        await redis_client.setex(key, remaining_seconds, "1")

    async def is_blacklisted(self, jti: str) -> bool:
        """Returns True if the token's jti is in the blacklist."""
        key = f"{self.PREFIX}{jti}"
        result = await redis_client.get(key)
        return result is not None


# Singleton instance
token_blacklist = TokenBlacklist()
