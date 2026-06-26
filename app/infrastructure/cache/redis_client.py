"""
app/infrastructure/cache/redis_client.py — Async Redis client singleton.
"""
import redis.asyncio as aioredis

from app.config import settings

# Single async connection pool shared across the app
redis_client: aioredis.Redis = aioredis.from_url(
    settings.REDIS_URL,
    encoding="utf-8",
    decode_responses=True,
)


async def get_redis() -> aioredis.Redis:
    """FastAPI dependency to inject the Redis client."""
    return redis_client
