"""
app/infrastructure/security/jwt_handler.py — RS256 JWT encode/decode handler.

Uses asymmetric RS256 signing:
  - Private key (server-side only): signs tokens
  - Public key: verifies tokens

JWT Payload:
  sub, email, role, department, permissions, jti, iat, exp, token_type
"""
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from jose import JWTError, jwt
from jose.exceptions import ExpiredSignatureError, JWTClaimsError

from app.config import settings
from app.core.exceptions import (
    TokenExpiredException,
    TokenInvalidException,
)
from app.domain.enums import TokenType


class JWTHandler:
    """Handles JWT creation and validation using RS256 asymmetric signing."""

    ALGORITHM = "RS256"

    # ── Token Creation ─────────────────────────────────────────────────────

    def create_access_token(
        self,
        user_id: uuid.UUID,
        email: str,
        role: str,
        department: str | None,
        permissions: list[str],
    ) -> tuple[str, uuid.UUID]:
        """
        Creates a short-lived RS256-signed access token.
        Returns: (encoded_jwt, jti)
        """
        jti = uuid.uuid4()
        now = datetime.now(UTC)
        expire = now + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)

        payload: dict[str, Any] = {
            "sub": str(user_id),
            "email": email,
            "role": role,
            "department": department,
            "permissions": permissions,
            "jti": str(jti),
            "iat": int(now.timestamp()),
            "exp": int(expire.timestamp()),
            "token_type": TokenType.ACCESS,
        }

        encoded = jwt.encode(payload, settings.private_key, algorithm=self.ALGORITHM)
        return encoded, jti

    def create_refresh_token(
        self,
        user_id: uuid.UUID,
    ) -> tuple[str, uuid.UUID]:
        """
        Creates a long-lived refresh token.
        Returns: (encoded_jwt, jti)
        """
        jti = uuid.uuid4()
        now = datetime.now(UTC)
        expire = now + timedelta(minutes=settings.REFRESH_TOKEN_EXPIRE_MINUTES)

        payload: dict[str, Any] = {
            "sub": str(user_id),
            "jti": str(jti),
            "iat": int(now.timestamp()),
            "exp": int(expire.timestamp()),
            "token_type": TokenType.REFRESH,
        }

        encoded = jwt.encode(payload, settings.private_key, algorithm=self.ALGORITHM)
        return encoded, jti

    # ── Token Validation ───────────────────────────────────────────────────

    def decode_access_token(self, token: str) -> dict[str, Any]:
        """
        Decodes and validates an access token.
        Raises: TokenExpiredException | TokenInvalidException
        """
        return self._decode(token, expected_type=TokenType.ACCESS)

    def decode_refresh_token(self, token: str) -> dict[str, Any]:
        """
        Decodes and validates a refresh token.
        Raises: TokenExpiredException | TokenInvalidException
        """
        return self._decode(token, expected_type=TokenType.REFRESH)

    def _decode(self, token: str, expected_type: TokenType) -> dict[str, Any]:
        """Internal decode with algorithm pinning and type validation."""
        try:
            payload = jwt.decode(
                token,
                settings.public_key,
                algorithms=[self.ALGORITHM],  # Explicit list — prevents alg=none attack
                options={"verify_exp": True, "verify_iat": True},
            )
        except ExpiredSignatureError as exc:
            raise TokenExpiredException() from exc
        except (JWTError, JWTClaimsError) as exc:
            raise TokenInvalidException() from exc

        # Enforce token type — prevents refresh tokens from being used as access tokens
        if payload.get("token_type") != expected_type:
            raise TokenInvalidException(
                detail=f"Expected token type '{expected_type}', "
                       f"got '{payload.get('token_type')}'"
            )

        return payload


# Singleton instance
jwt_handler = JWTHandler()
