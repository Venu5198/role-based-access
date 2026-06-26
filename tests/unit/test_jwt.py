"""
tests/unit/test_jwt.py — JWT handler unit tests.
"""
import time
import uuid

import pytest
from jose import jwt

from app.config import settings
from app.core.exceptions import TokenExpiredException, TokenInvalidException
from app.domain.enums import TokenType
from app.infrastructure.security.jwt_handler import JWTHandler


@pytest.fixture
def handler():
    return JWTHandler()


class TestJWTAccessToken:
    def test_create_and_decode_access_token(self, handler):
        user_id = uuid.uuid4()
        token, jti = handler.create_access_token(
            user_id=user_id,
            email="test@example.com",
            role="Professor",
            department="Maths",
            permissions=["view_student_basic"],
        )
        payload = handler.decode_access_token(token)
        assert payload["sub"] == str(user_id)
        assert payload["email"] == "test@example.com"
        assert payload["role"] == "Professor"
        assert payload["department"] == "Maths"
        assert payload["token_type"] == TokenType.ACCESS
        assert payload["jti"] == str(jti)

    def test_access_token_rejects_refresh_token(self, handler):
        """Access token endpoint must reject refresh tokens (type confusion prevention)."""
        user_id = uuid.uuid4()
        refresh_token, _ = handler.create_refresh_token(user_id=user_id)
        with pytest.raises(TokenInvalidException):
            handler.decode_access_token(refresh_token)

    def test_refresh_token_rejects_access_token(self, handler):
        """Refresh token endpoint must reject access tokens."""
        user_id = uuid.uuid4()
        access_token, _ = handler.create_access_token(
            user_id=user_id,
            email="test@example.com",
            role="Admin",
            department=None,
            permissions=[],
        )
        with pytest.raises(TokenInvalidException):
            handler.decode_refresh_token(access_token)

    def test_tampered_signature_rejected(self, handler):
        """Tokens with tampered signatures must be rejected."""
        user_id = uuid.uuid4()
        token, _ = handler.create_access_token(
            user_id=user_id,
            email="test@example.com",
            role="Admin",
            department=None,
            permissions=[],
        )
        # Tamper with the token signature
        parts = token.split(".")
        tampered = f"{parts[0]}.{parts[1]}.invalidsignature"
        with pytest.raises(TokenInvalidException):
            handler.decode_access_token(tampered)

    def test_expired_token_raises_expired_exception(self, handler):
        """Expired tokens must raise TokenExpiredException (not InvalidException)."""
        user_id = uuid.uuid4()
        # Create token with negative expiry (already expired)
        from datetime import UTC, datetime, timedelta

        payload = {
            "sub": str(user_id),
            "email": "test@example.com",
            "role": "Admin",
            "department": None,
            "permissions": [],
            "jti": str(uuid.uuid4()),
            "iat": int(datetime.now(UTC).timestamp()),
            "exp": int((datetime.now(UTC) - timedelta(seconds=10)).timestamp()),
            "token_type": TokenType.ACCESS,
        }
        expired_token = jwt.encode(payload, settings.private_key, algorithm="RS256")
        with pytest.raises(TokenExpiredException):
            handler.decode_access_token(expired_token)

    def test_algorithm_pinning_rejects_none_alg(self, handler):
        """Must reject tokens with alg=none (algorithm substitution attack)."""
        import base64
        import json

        header = base64.urlsafe_b64encode(
            json.dumps({"alg": "none", "typ": "JWT"}).encode()
        ).rstrip(b"=").decode()
        payload_data = base64.urlsafe_b64encode(
            json.dumps({"sub": str(uuid.uuid4()), "token_type": "access"}).encode()
        ).rstrip(b"=").decode()
        none_token = f"{header}.{payload_data}."
        with pytest.raises(TokenInvalidException):
            handler.decode_access_token(none_token)
