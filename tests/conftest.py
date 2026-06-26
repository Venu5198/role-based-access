"""
tests/conftest.py — Shared pytest fixtures for async tests.
"""
import asyncio
import uuid
from typing import AsyncGenerator
from unittest.mock import AsyncMock, patch

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.database import Base, get_db
from app.main import app
from scripts.seed_data import seed

# Use an in-memory SQLite database for tests (fast, isolated per session)
TEST_DATABASE_URL = "sqlite+aiosqlite:///:memory:"


@pytest.fixture(scope="session")
def event_loop():
    """Create an event loop that persists for the entire test session."""
    loop = asyncio.new_event_loop()
    yield loop
    loop.close()


@pytest_asyncio.fixture(scope="session")
async def async_engine():
    engine = create_async_engine(TEST_DATABASE_URL, echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    
    # Seed the test database with standard roles, permissions, departments, and admin user
    async_session = async_sessionmaker(
        bind=engine, class_=AsyncSession, expire_on_commit=False
    )
    async with async_session() as session:
        await seed(session)

    yield engine
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await engine.dispose()


@pytest_asyncio.fixture
async def db_session(async_engine) -> AsyncGenerator[AsyncSession, None]:
    """Provides a transactional test DB session that rolls back after each test."""
    async_session = async_sessionmaker(
        bind=async_engine, class_=AsyncSession, expire_on_commit=False
    )
    async with async_session() as session:
        yield session
        await session.rollback()


@pytest_asyncio.fixture
async def client(db_session: AsyncSession) -> AsyncGenerator[AsyncClient, None]:
    """Test HTTP client with overridden DB dependency."""

    async def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://testserver"
    ) as ac:
        yield ac
    app.dependency_overrides.clear()


@pytest.fixture(autouse=True, scope="session")
def mock_redis():
    """
    Mock redis client calls so tests do not depend on a running Redis instance.
    Stores values in an in-memory dict.
    """
    import app.infrastructure.cache.redis_client as redis_module

    redis_store = {}

    async def fake_get(key):
        return redis_store.get(key)

    async def fake_setex(key, time, value):
        redis_store[key] = value
        return True

    async def fake_delete(*keys):
        count = 0
        for k in keys:
            if k in redis_store:
                del redis_store[k]
                count += 1
        return count

    with patch.object(redis_module.redis_client, "get", side_effect=fake_get), \
         patch.object(redis_module.redis_client, "setex", side_effect=fake_setex), \
         patch.object(redis_module.redis_client, "delete", side_effect=fake_delete):
        yield


@pytest.fixture
def email_spy(monkeypatch):
    """
    Fixture to capture sent email verification and password reset tokens.
    """
    from app.infrastructure.email.email_service import email_service

    captured_verification_tokens = []
    captured_reset_tokens = []

    orig_verif = email_service.send_verification_email
    orig_reset = email_service.send_password_reset_email

    async def spy_verif(to_email, name):
        plain, hashed = await orig_verif(to_email, name)
        captured_verification_tokens.append(plain)
        return plain, hashed

    async def spy_reset(to_email, name):
        plain, hashed = await orig_reset(to_email, name)
        captured_reset_tokens.append(plain)
        return plain, hashed

    monkeypatch.setattr(email_service, "send_verification_email", spy_verif)
    monkeypatch.setattr(email_service, "send_password_reset_email", spy_reset)

    class EmailSpy:
        @property
        def verification_token(self):
            return captured_verification_tokens[-1] if captured_verification_tokens else None

        @property
        def reset_token(self):
            return captured_reset_tokens[-1] if captured_reset_tokens else None

    return EmailSpy()

