"""
tests/security/test_jwt_security.py — JWT security-specific tests.
"""
import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession
from jose import jwt
import uuid
import base64
import json
from datetime import datetime, UTC, timedelta

from app.config import settings
from app.domain.enums import RoleEnum, TokenType
from app.infrastructure.security.jwt_handler import jwt_handler
from tests.integration.test_student_api import create_test_user, get_auth_headers


@pytest.mark.asyncio
async def test_jwt_algorithm_confusion_hs256_attack(client: AsyncClient, db_session: AsyncSession):
    # Create a user
    user = await create_test_user(db_session, "alg_confusion@sms.com", RoleEnum.PROFESSOR, "Maths")
    
    # Forge a JWT using HS256 with a random key (symmetric)
    payload = {
        "sub": str(user.id),
        "email": user.email,
        "role": "Professor",
        "department": "Maths",
        "permissions": ["view_student_basic"],
        "jti": str(uuid.uuid4()),
        "iat": int(datetime.now(UTC).timestamp()),
        "exp": int((datetime.now(UTC) + timedelta(minutes=15)).timestamp()),
        "token_type": "access",
    }
    
    # Symmetrically sign with a key (pretending the attacker tries to confuse the verification)
    confused_token = jwt.encode(payload, "attacker_symmetric_secret_key", algorithm="HS256")
    
    # Try to access /v1/me with this confused token
    headers = {"Authorization": f"Bearer {confused_token}"}
    response = await client.get("/v1/me", headers=headers)
    
    # Validation should fail, returning 401 Unauthorized
    assert response.status_code == 401
    assert response.json()["error"] == "INVALID_TOKEN"


@pytest.mark.asyncio
async def test_jwt_algorithm_none_attack(client: AsyncClient, db_session: AsyncSession):
    user = await create_test_user(db_session, "alg_none@sms.com", RoleEnum.PROFESSOR, "Maths")
    
    # Craft none token payload
    payload = {
        "sub": str(user.id),
        "email": user.email,
        "role": "Professor",
        "department": "Maths",
        "permissions": ["view_student_basic"],
        "jti": str(uuid.uuid4()),
        "iat": int(datetime.now(UTC).timestamp()),
        "exp": int((datetime.now(UTC) + timedelta(minutes=15)).timestamp()),
        "token_type": "access",
    }
    
    # Manually build the alg=none token to bypass python-jose's encoding check
    header_json = {"alg": "none", "typ": "JWT"}
    header_b64 = base64.urlsafe_b64encode(json.dumps(header_json).encode()).decode().rstrip("=")
    payload_b64 = base64.urlsafe_b64encode(json.dumps(payload).encode()).decode().rstrip("=")
    none_token = f"{header_b64}.{payload_b64}."
    
    headers = {"Authorization": f"Bearer {none_token}"}
    response = await client.get("/v1/me", headers=headers)
    assert response.status_code == 401
    assert response.json()["error"] == "INVALID_TOKEN"


@pytest.mark.asyncio
async def test_jwt_expired_token_returns_401_expired(client: AsyncClient, db_session: AsyncSession):
    user = await create_test_user(db_session, "expired_token@sms.com", RoleEnum.PROFESSOR, "Maths")
    
    # Create an expired token (exp in the past)
    payload = {
        "sub": str(user.id),
        "email": user.email,
        "role": "Professor",
        "department": "Maths",
        "permissions": ["view_student_basic"],
        "jti": str(uuid.uuid4()),
        "iat": int(datetime.now(UTC).timestamp()),
        "exp": int((datetime.now(UTC) - timedelta(seconds=10)).timestamp()),
        "token_type": "access",
    }
    expired_token = jwt.encode(payload, settings.private_key, algorithm="RS256")
    
    headers = {"Authorization": f"Bearer {expired_token}"}
    response = await client.get("/v1/me", headers=headers)
    assert response.status_code == 401
    assert response.json()["error"] == "TOKEN_EXPIRED"


@pytest.mark.asyncio
async def test_jwt_tampered_signature_returns_401_invalid(client: AsyncClient, db_session: AsyncSession):
    user = await create_test_user(db_session, "tamper_sig@sms.com", RoleEnum.PROFESSOR, "Maths")
    
    # Generate a valid token
    headers = await get_auth_headers(client, "tamper_sig@sms.com")
    valid_token = headers["Authorization"].split(" ")[1]
    
    # Tamper with the signature portion
    parts = valid_token.split(".")
    tampered_token = f"{parts[0]}.{parts[1]}." + "A" * 100
    
    headers = {"Authorization": f"Bearer {tampered_token}"}
    response = await client.get("/v1/me", headers=headers)
    assert response.status_code == 401
    assert response.json()["error"] == "INVALID_TOKEN"


@pytest.mark.asyncio
async def test_jwt_malformed_auth_header_returns_403(client: AsyncClient, db_session: AsyncSession):
    # No credentials (empty auth header) -> FastAPI HTTPBearer auto-error returns 403 Forbidden
    headers = {"Authorization": ""}
    response = await client.get("/v1/me", headers=headers)
    assert response.status_code == 403
    
    # No Bearer prefix -> returns 403 Forbidden
    headers = {"Authorization": "invalid_token_without_bearer"}
    response = await client.get("/v1/me", headers=headers)
    assert response.status_code == 403
